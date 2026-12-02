#!/usr/bin/env python3
"""Benchmark repeated PostgreSQL v3 statements for SAL and Rust."""

import argparse
import json
import os
import platform
import shutil
import socket
import statistics
import struct
import subprocess
import tempfile
import time
from pathlib import Path

SQL = "SELECT * FROM sensors"


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def exact(sock, size):
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise RuntimeError("server closed a PostgreSQL connection")
        data.extend(chunk)
    return bytes(data)


def message(sock):
    kind = exact(sock, 1)
    length = struct.unpack("!I", exact(sock, 4))[0]
    return kind, exact(sock, length - 4)


def connect(port):
    sock = socket.create_connection(("127.0.0.1", port), timeout=5)
    startup = struct.pack("!I", 196608) + b"user\0postgres\0\0"
    sock.sendall(struct.pack("!I", len(startup) + 4) + startup)
    while True:
        kind, _ = message(sock)
        if kind == b"Z":
            return sock


def frame(kind, body):
    return kind + struct.pack("!I", len(body) + 4) + body


def query(sock, protocol, sql_text, params, allow_sql_errors=False):
    sql = sql_text.encode() + b"\0"
    if protocol == "simple":
        sock.sendall(frame(b"Q", sql))
    else:
        parse = b"\0" + sql + struct.pack("!h", 0)
        bind_body = bytearray(b"\0\0" + struct.pack("!hh", 0, len(params)))
        for value in params:
            encoded = value.encode("utf-8")
            bind_body.extend(struct.pack("!i", len(encoded)))
            bind_body.extend(encoded)
        bind_body.extend(struct.pack("!h", 0))
        bind = bytes(bind_body)
        sock.sendall(frame(b"P", parse) + frame(b"B", bind) + frame(b"D", b"P\0") + frame(b"E", b"\0" + struct.pack("!I", 0)) + frame(b"S", b""))
    kinds = []
    while True:
        kind, body = message(sock)
        kinds.append(kind)
        if kind == b"E" and not allow_sql_errors:
            raise RuntimeError(f"SQL failed: {body!r}")
        if kind == b"Z":
            break
    if not kinds or kinds[-1] != b"Z" or (protocol == "extended" and kinds[:2] != [b"1", b"2"]):
        raise RuntimeError(f"unexpected PostgreSQL response packet sequence: {kinds!r}")


def proc_stats(pid):
    base = Path(f"/proc/{pid}")
    status = (base / "status").read_text()
    stat = (base / "stat").read_text().split()
    io = (base / "io").read_text().splitlines()
    values = {line.split(":", 1)[0]: line.split(":", 1)[1].strip() for line in status.splitlines() if ":" in line}
    io_values = {line.split(":", 1)[0]: int(line.split(":", 1)[1]) for line in io if ":" in line}
    ticks = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
    return {
        "rss_kib_current": int(values.get("VmRSS", "0 kB").split()[0]),
        "rss_kib_peak": int(values.get("VmHWM", "0 kB").split()[0]),
        "cpu_seconds": (int(stat[13]) + int(stat[14])) / ticks,
        "read_bytes": io_values.get("read_bytes", 0),
        "write_bytes": io_values.get("write_bytes", 0),
    }


def percentile(values, fraction):
    ordered = sorted(values)
    pos = (len(ordered) - 1) * fraction
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


def run_engine(name, command, port, repetitions, iterations, protocol, sql_sequence, params, setup_sql, allow_sql_errors):
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 10
        while True:
            if process.poll() is not None:
                raise RuntimeError(f"{name} exited: {process.stderr.read().decode(errors='replace')}")
            try:
                probe = socket.create_connection(("127.0.0.1", port), timeout=0.2)
                probe.close()
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise RuntimeError(f"{name} did not listen on port {port}")
                time.sleep(0.025)
        sock = connect(port)
        for setup in setup_sql:
            query(sock, "simple", setup, [])
        for _ in range(10):
            for sql in sql_sequence:
                query(sock, protocol, sql, params, allow_sql_errors)
        before = proc_stats(process.pid)
        repetitions_raw = []
        all_latencies = []
        for repetition in range(repetitions):
            started = time.perf_counter_ns()
            latencies = []
            for _ in range(iterations):
                one = time.perf_counter_ns()
                for sql in sql_sequence:
                    query(sock, protocol, sql, params, allow_sql_errors)
                latencies.append((time.perf_counter_ns() - one) / 1_000_000)
            elapsed = (time.perf_counter_ns() - started) / 1_000_000_000
            all_latencies.extend(latencies)
            repetitions_raw.append({
                "latency_ms": latencies,
                "elapsed_seconds": elapsed,
                "throughput_ops_per_second": iterations / elapsed,
            })
        after = proc_stats(process.pid)
        sock.close()
        return {
            "warmup_queries": 10,
            "repetitions": repetitions_raw,
            "latency_ms_p50": percentile(all_latencies, 0.50),
            "latency_ms_p99": percentile(all_latencies, 0.99),
            "latency_ms_min": min(all_latencies),
            "latency_ms_max": max(all_latencies),
            "latency_ms_stdev": statistics.stdev(all_latencies),
            "throughput_ops_per_second_median": statistics.median(r["throughput_ops_per_second"] for r in repetitions_raw),
            "resources_before": before,
            "resources_after": after,
        }
    finally:
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sal-bin", required=True)
    parser.add_argument("--rust-bin", required=True)
    parser.add_argument("--data-dir", default="tests/fixtures/h1")
    parser.add_argument("--sal-commit", required=True)
    parser.add_argument("--rust-commit", required=True)
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--iterations", type=int, default=100)
    parser.add_argument("--protocol", choices=("simple", "extended"), default="simple")
    parser.add_argument("--sql", default=SQL)
    parser.add_argument("--session-query", action="append", default=[], help="query in order for one measured operation; repeat to measure a transaction spanning messages")
    parser.add_argument("--param", action="append", default=[])
    parser.add_argument("--setup-sql", action="append", default=[], help="simple-query setup run once on each isolated data copy")
    parser.add_argument("--allow-sql-errors", action="store_true", help="include ErrorResponse queries in timed session sequences; correctness must be verified separately")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    sql_sequence = args.session_query if args.session_query else [args.sql]
    if len(sql_sequence) > 1 and args.protocol != "simple":
        parser.error("--session-query sequences currently require --protocol simple")
    root = Path(args.data_dir).resolve()
    with tempfile.TemporaryDirectory(prefix="qdb-pgwire-benchmark-") as temp:
        temp_root = Path(temp)
        sal_root = temp_root / "sal-data"
        rust_root = temp_root / "rust-data"
        shutil.copytree(root, sal_root)
        shutil.copytree(root, rust_root)
        sal_port, rust_pg_port, rust_http_port = free_port(), free_port(), free_port()
        sal_command = [args.sal_bin, "pg-server", str(sal_root), str(sal_port)]
        rust_command = [args.rust_bin, "serve", "--data-dir", str(rust_root), "--http-bind", f"127.0.0.1:{rust_http_port}", "--pg-bind", f"127.0.0.1:{rust_pg_port}"]
        result = {
            "scenario": args.sql if len(sql_sequence) == 1 and not args.session_query else sql_sequence,
            "queries_per_operation": len(sql_sequence),
            "setup_sql": args.setup_sql,
            "allow_sql_errors": args.allow_sql_errors,
            "parameters": args.param,
            "fixture": str(root),
            "data_isolation": "separate temporary fixture copies for SAL and Rust; source fixture is read-only",
            "host": platform.platform(),
            "sal_commit": args.sal_commit,
            "rust_commit": args.rust_commit,
            "repetitions": args.repetitions,
            "iterations_per_repetition": args.iterations,
            "warmup_repetitions": 1,
            "protocol": args.protocol,
            "measurement": "single persistent loopback PostgreSQL v3 connection; request-to-ReadyForQuery latency; SQL scenario in `scenario`",
            "sal": run_engine("SAL", sal_command, sal_port, args.repetitions, args.iterations, args.protocol, sql_sequence, args.param, args.setup_sql, args.allow_sql_errors),
            "rust": run_engine("Rust", rust_command, rust_pg_port, args.repetitions, args.iterations, args.protocol, sql_sequence, args.param, args.setup_sql, args.allow_sql_errors),
            "questdb_10_1_0": "not run; no QuestDB process configured for this scenario",
        }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({engine: result[engine]["latency_ms_p50"] for engine in ("sal", "rust")}))


if __name__ == "__main__":
    main()
