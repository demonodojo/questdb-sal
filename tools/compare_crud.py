#!/usr/bin/env python3
"""Compare deterministic CRUD effects in SAL and the Rust CRUD executor."""
import argparse
import json
import socket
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


def request(url, sql=None):
    if sql is None:
        req = urllib.request.Request(url)
    elif "/query" in url:
        req = urllib.request.Request(url, data=sql.encode(), method="POST")
    else:
        req = urllib.request.Request(url + "?" + urllib.parse.urlencode({"query": sql}))
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            status, body = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, body = error.code, error.read()
    try:
        parsed = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        parsed = {"raw": body.decode("utf-8", "replace")}
    return {"status": status, "body": parsed}


def wait_ready(base, process):
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"server exited with status {process.returncode}")
        try:
            if request(base + "/health")["status"] == 200:
                return
        except (OSError, TimeoutError):
            pass
        time.sleep(0.2)
    raise RuntimeError(f"server did not become ready at {base}")


def rows_for(result, engine):
    body = result["body"]
    if result["status"] != 200 or "error" in body:
        return {"status": result["status"]}
    if engine == "sal":
        names = [column["name"] for column in body["columns"]]
        indexes = [names.index(name) for name in ("id", "note", "score")]
        return [[row[index] for index in indexes] for row in body["dataset"]]
    return body["dataset"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sal-bin", required=True)
    parser.add_argument("--rust-bin", required=True)
    parser.add_argument("--rust-commit", required=True)
    parser.add_argument("--sal-commit", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    sal_port, rust_port = free_port(), free_port()
    while rust_port == sal_port:
        rust_port = free_port()
    with tempfile.TemporaryDirectory(prefix="qdb-crud-diff-") as temp:
        root = Path(temp)
        logs = (root / "servers.log").open("w")
        processes = {
            "sal": subprocess.Popen([args.sal_bin, "server", str(root / "sal"), str(sal_port)], stdout=logs, stderr=logs),
            "rust": subprocess.Popen([args.rust_bin, "serve", "--data-dir", str(root / "rust"), "--http-bind", f"127.0.0.1:{rust_port}"], stdout=logs, stderr=logs),
        }
        bases = {"sal": f"http://127.0.0.1:{sal_port}", "rust": f"http://127.0.0.1:{rust_port}"}
        trace = []
        mismatch = None
        try:
            for engine in processes:
                wait_ready(bases[engine], processes[engine])
            statements = [
                "CREATE TABLE items (id BIGINT, note TEXT, score INT)",
                "INSERT INTO items (id, note, score) VALUES (1, 'uno', 5)",
                "INSERT INTO items (id, note, score) VALUES (2, '東京', 9)",
                "INSERT INTO items (id, note, score) VALUES (3, NULL, 12)",
                "UPDATE items SET note = 'editado' WHERE note = '東京'",
                "UPDATE items SET score = 99 WHERE id >= 2",
                "UPDATE items SET score = 7 WHERE id = 99",
                "UPDATE items SET score = 'invalid' WHERE id = 2",
                "DELETE FROM items WHERE score != 99",
                "DELETE FROM items WHERE id < 0",
                "DROP TABLE missing",
                "DROP TABLE items",
                "DROP TABLE IF EXISTS items",
            ]
            for sql in statements:
                results = {"sal": request(bases["sal"] + "/exec", sql),
                           "rust": request(bases["rust"] + "/exec", sql)}
                outcome = {name: {"status": item["status"], "response": item["body"]}
                           for name, item in results.items()}
                if results["sal"]["status"] != results["rust"]["status"]:
                    mismatch = f"HTTP status differs for {sql}"
                sal_failed = results["sal"]["status"] >= 400 or "error" in results["sal"]["body"]
                rust_failed = results["rust"]["status"] >= 400 or "error" in results["rust"]["body"]
                if sal_failed != rust_failed:
                    mismatch = f"success/error behavior differs for {sql}"
                snapshot_sql = "SELECT id, note, score FROM items ORDER BY id"
                snapshots = {name: request(base + ("/exec" if name == "sal" else "/exec"), snapshot_sql)
                             for name, base in bases.items()}
                normalized = {name: rows_for(item, name) for name, item in snapshots.items()}
                trace.append({"sql": sql, "mutation": outcome, "rows": normalized})
                if normalized["sal"] != normalized["rust"]:
                    mismatch = f"row values differ after {sql}"
                    break
                if mismatch:
                    break
        finally:
            for process in processes.values():
                process.terminate()
            for process in processes.values():
                process.wait(timeout=15)
            logs.close()
        output = {
            "questdb_rust_commit": args.rust_commit,
            "sal_commit": args.sal_commit,
                "comparison": "same SQL statements against independent temporary databases; compare HTTP status and ordered SELECT values (id,note); Rust shim exposes no column metadata",
            "statements": [entry["sql"] for entry in trace],
            "trace": trace,
            "result": "mismatch" if mismatch else "match",
            "mismatch": mismatch,
        }
        Path(args.output).write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps({"result": output["result"], "mismatch": mismatch, "steps": len(trace)}, ensure_ascii=False))
        if mismatch:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
