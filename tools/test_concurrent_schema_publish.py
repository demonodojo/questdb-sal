#!/usr/bin/env python3
"""Compare concurrent schema publication in SAL HTTP and Rust PostgreSQL Wire."""

import argparse
import concurrent.futures
import json
import os
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def process_resources(pid):
    status = Path(f"/proc/{pid}/status").read_text()
    values = {}
    for line in status.splitlines():
        if line.startswith("VmRSS:"):
            values["rss_kib"] = int(line.split()[1])
        elif line.startswith("VmHWM:"):
            values["rss_peak_kib"] = int(line.split()[1])
    stat_tail = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    ticks = int(stat_tail[11]) + int(stat_tail[12])
    values["cpu_seconds"] = ticks / os.sysconf("SC_CLK_TCK")
    io = Path(f"/proc/{pid}/io").read_text().splitlines()
    for line in io:
        key, value = line.split(":", 1)
        if key in ("read_bytes", "write_bytes"):
            values[key] = int(value.strip())
    return values


def exact(sock, size):
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise RuntimeError("PostgreSQL connection closed mid-message")
        data.extend(chunk)
    return bytes(data)


def read_message(sock):
    kind = exact(sock, 1)
    size = struct.unpack("!I", exact(sock, 4))[0]
    if size < 4 or size > 16 * 1024 * 1024:
        raise RuntimeError(f"invalid PostgreSQL message length {size}")
    return kind, exact(sock, size - 4)


def connect_pg(port):
    sock = socket.create_connection(("127.0.0.1", port), timeout=30)
    payload = struct.pack("!I", 196608) + b"user\0postgres\0\0"
    sock.sendall(struct.pack("!I", len(payload) + 4) + payload)
    while True:
        kind, _ = read_message(sock)
        if kind == b"Z":
            return sock


def pg_query(port, sql):
    with connect_pg(port) as sock:
        payload = sql.encode() + b"\0"
        sock.sendall(b"Q" + struct.pack("!I", len(payload) + 4) + payload)
        messages = []
        while True:
            kind, body = read_message(sock)
            messages.append((kind.decode(), body.hex()))
            if kind == b"Z":
                return {"ok": all(message[0] != "E" for message in messages), "messages": messages}


def http_query(base, sql):
    url = base + "/exec?" + urllib.parse.urlencode({"query": sql})
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            status, body = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, body = error.code, error.read()
    try:
        result = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        result = {"raw": body.decode("utf-8", "replace")}
    return {"ok": status == 200 and "error" not in result, "status": status, "response": result}


def verify_empty_table(base, name):
    result = http_query(base, f"SELECT * FROM {name}")
    body = result["response"]
    columns = body.get("columns", [])
    valid_shape = (
        len(columns) == 1
        and columns[0].get("name") == "id"
        and columns[0].get("type") == "INT"
        and body.get("dataset") == []
        and body.get("count") == 0
    )
    return {
        "ok": result["ok"] and valid_shape,
        "status": result["status"],
        "columns": columns,
        "dataset": body.get("dataset"),
        "count": body.get("count"),
    }


def wait_http(base, process):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"SAL server exited: {process.returncode}")
        try:
            with urllib.request.urlopen(base + "/health", timeout=0.2) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.025)
    raise RuntimeError("SAL HTTP server did not start")


def wait_pg(port, process):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Rust server exited: {process.returncode}")
        try:
            sock = connect_pg(port)
            sock.close()
            return
        except OSError:
            time.sleep(0.025)
    raise RuntimeError("Rust PostgreSQL Wire server did not start")


def concurrent_round(engine, create, verify, names):
    started = time.perf_counter_ns()
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(names)) as pool:
        creates = list(pool.map(create, names))
    visibility = [verify(name) for name in names]
    elapsed_ms = (time.perf_counter_ns() - started) / 1_000_000
    return {
        "engine": engine,
        "creates": creates,
        "all_creates_succeeded": all(item["ok"] for item in creates),
        "visibility": visibility,
        "all_tables_visible": all(visibility),
        "elapsed_ms": elapsed_ms,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sal-bin", required=True)
    parser.add_argument("--rust-bin", required=True)
    parser.add_argument("--sal-commit", default="worktree")
    parser.add_argument("--rust-commit", required=True)
    parser.add_argument("--fixture", default="tests/fixtures/h1")
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    fixture = Path(args.fixture).resolve()
    with tempfile.TemporaryDirectory(prefix="qdb-concurrent-schema-") as temp:
        root = Path(temp)
        sal_data, rust_data = root / "sal-data", root / "rust-data"
        shutil.copytree(fixture, sal_data)
        shutil.copytree(fixture, rust_data)
        sal_http_port, rust_http_port, rust_pg_port = free_port(), free_port(), free_port()
        sal_base = f"http://127.0.0.1:{sal_http_port}"
        rust_http_base = f"http://127.0.0.1:{rust_http_port}"
        sal = subprocess.Popen(
            [args.sal_bin, "server", str(sal_data), str(sal_http_port)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        rust = subprocess.Popen(
            [args.rust_bin, "serve", "--data-dir", str(rust_data), "--http-bind", f"127.0.0.1:{rust_http_port}", "--pg-bind", f"127.0.0.1:{rust_pg_port}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        rounds = []
        resources_before = {}
        resources_after = {}
        try:
            wait_http(sal_base, sal)
            wait_http(rust_http_base, rust)
            wait_pg(rust_pg_port, rust)
            resources_before = {"sal": process_resources(sal.pid), "rust": process_resources(rust.pid)}
            for round_index in range(args.rounds):
                names = [f"parallel_{round_index}_{index}" for index in range(args.concurrency)]
                sql_by_name = {name: f"CREATE TABLE {name} (id INT NOT NULL)" for name in names}
                sal_result = concurrent_round(
                    "SAL",
                    lambda name: http_query(sal_base, sql_by_name[name]),
                    lambda name: verify_empty_table(sal_base, name),
                    names,
                )
                rust_result = concurrent_round(
                    "Rust",
                    lambda name: pg_query(rust_pg_port, sql_by_name[name]),
                    lambda name: verify_empty_table(rust_http_base, name),
                    names,
                )
                rounds.append({"sal": sal_result, "rust": rust_result})
                for engine_result in (sal_result, rust_result):
                    if not engine_result["all_creates_succeeded"] or not engine_result["all_tables_visible"]:
                        raise RuntimeError(f"concurrent DDL failed in {engine_result['engine']} round {round_index}")
                sal_shape = [{key: item[key] for key in ("columns", "dataset", "count")} for item in sal_result["visibility"]]
                rust_shape = [{key: item[key] for key in ("columns", "dataset", "count")} for item in rust_result["visibility"]]
                if sal_shape != rust_shape:
                    raise RuntimeError(f"empty-table query results differ in round {round_index}")
            resources_after = {"sal": process_resources(sal.pid), "rust": process_resources(rust.pid)}
        finally:
            for process in (sal, rust):
                process.terminate()
            for process in (sal, rust):
                process.wait(timeout=5)
        output = {
            "sal_commit": args.sal_commit,
            "rust_commit": args.rust_commit,
            "fixture": str(fixture),
            "sql_template": "CREATE TABLE parallel_<round>_<index> (id INT NOT NULL)",
            "rounds": rounds,
            "resources_before": resources_before,
            "resources_after": resources_after,
            "result": "match",
            "comparison_note": "Concurrent DDL is sent through SAL HTTP and Rust PostgreSQL Wire; both engines are then checked through HTTP SELECT * for valid empty-table metadata and dataset.",
        }
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps({"result": output["result"], "rounds": args.rounds, "concurrent_ddl": args.concurrency}))


if __name__ == "__main__":
    main()
