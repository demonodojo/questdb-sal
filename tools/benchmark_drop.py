#!/usr/bin/env python3
"""Measure native DROP TABLE latency on SAL, Rust CRUD, and QuestDB 10.1.0."""
import argparse
import hashlib
import json
import os
import platform
import statistics
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark_crud as common


def http_sql_allow_missing(base, sql):
    url = base + "/exec?" + urllib.parse.urlencode({"query": sql})
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            body = response.read()
            status = response.status
    except urllib.error.HTTPError as error:
        body = error.read()
        status = error.code
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        parsed = {"raw": body.decode("utf-8", "replace")}
    return status, parsed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sal-bin", required=True)
    parser.add_argument("--rust-bin", required=True)
    parser.add_argument("--questdb-jar", required=True)
    parser.add_argument("--java", required=True)
    parser.add_argument("--rust-commit", required=True)
    parser.add_argument("--sal-commit", required=True)
    parser.add_argument("--repetitions", type=int, default=10)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="qdb-drop-bench-") as temp:
        root = Path(temp)
        logs = (root / "servers.log").open("w")
        ports = {}
        for name in ("sal", "rust", "questdb"):
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                ports[name] = sock.getsockname()[1]
        endpoints = {name: f"http://127.0.0.1:{port}" for name, port in ports.items()}
        processes = {
            "sal": subprocess.Popen([args.sal_bin, "server", str(root / "sal"), str(ports["sal"])], stdout=logs, stderr=logs),
            "rust": subprocess.Popen([args.rust_bin, "serve", "--data-dir", str(root / "rust"), "--http-bind", f"127.0.0.1:{ports['rust']}"], stdout=logs, stderr=logs),
        }
        try:
            quest_root = root / "questdb"
            (quest_root / "conf").mkdir(parents=True)
            (quest_root / "conf" / "server.conf").write_text(
                f"http.enabled=true\nhttp.bind.to=127.0.0.1:{ports['questdb']}\nhttp.min.enabled=false\n"
                "pg.enabled=false\nline.tcp.enabled=false\nline.udp.enabled=false\nline.http.enabled=false\n"
                "telemetry.enabled=false\ncairo.wal.enabled.default=false\nquery.timeout.sec=60\n"
            )
            java_args = [args.java, "-Dcontainerized=false", "-ea", "-XX:+UnlockExperimentalVMOptions",
                         "-XX:+UseParallelGC", "--sun-misc-unsafe-memory-access=allow", "--enable-native-access=io.questdb",
                         "--add-opens=java.base/java.lang=io.questdb", "--add-opens=java.base/java.lang.reflect=io.questdb",
                         "--add-opens=java.base/java.nio=io.questdb", "--add-opens=java.base/java.time.zone=io.questdb",
                         "--add-exports=java.base/jdk.internal.vm=io.questdb", "-p", args.questdb_jar,
                         "-m", "io.questdb/io.questdb.ServerMain", "-d", str(quest_root)]
            processes["questdb"] = subprocess.Popen(java_args, stdout=logs, stderr=logs)
            for name, base in endpoints.items():
                common.wait_ready(base, name, processes[name])
            benchmark = {}
            for engine, base in endpoints.items():
                names = [f"drop_warm_{engine}"] + [f"drop_{engine}_{i}" for i in range(args.repetitions)]
                for table in names:
                    common.http_sql(base, f"CREATE TABLE {table} (id BIGINT, value INT)")
                    common.http_sql(base, f"INSERT INTO {table} (id, value) VALUES (1, 7)")
                common.http_sql(base, f"DROP TABLE {names[0]}")
                samples = []
                before = common.proc_stats(processes[engine].pid)
                for index, table in enumerate(names[1:]):
                    latency, _ = common.http_sql(base, f"DROP TABLE {table}")
                    samples.append({"repetition": index, "latency_ms": latency})
                after = common.proc_stats(processes[engine].pid)
                for table in names:
                    status, result = http_sql_allow_missing(base, f"SELECT * FROM {table}")
                    if status == 200 and "error" not in result:
                        raise RuntimeError(f"{engine} retained dropped table {table}")
                benchmark[engine] = {
                    "summary": common.summarize(samples),
                    "samples": samples,
                    "process_resources_before": before,
                    "process_resources_after": after,
                    "process_resource_delta": {key: after[key] - before[key]
                                               for key in ("cpu_seconds", "read_bytes", "write_bytes")},
                    "process_rss_kib_peak": after["rss_kib_peak"],
                }
            output = {
                "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "machine": platform.platform(),
                "architecture": platform.machine(),
                "cpu_count": os.cpu_count(),
                "scenario": {"operation": "DROP TABLE", "repetitions": args.repetitions,
                             "warmups": 1, "schema": "(id BIGINT, value INT)", "rows_per_table": 1,
                             "http": "GET /exec with identical SQL; setup and post-drop SELECT validation excluded",
                             "questdb": "isolated QuestDB OSS 10.1.0 process and temporary root"},
                "versions": {"questdb_rust_commit": args.rust_commit, "sal_commit": args.sal_commit,
                             "questdb": "OSS 10.1.0",
                             "questdb_jar_sha256": hashlib.sha256(Path(args.questdb_jar).read_bytes()).hexdigest()},
                "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "engines": benchmark,
            }
            Path(args.output).write_text(json.dumps(output, indent=2) + "\n")
            print(json.dumps({engine: values["summary"] for engine, values in benchmark.items()}, indent=2))
        finally:
            for process in processes.values():
                process.terminate()
            for process in processes.values():
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            logs.close()


if __name__ == "__main__":
    main()
