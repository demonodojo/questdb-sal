#!/usr/bin/env python3
"""Reproducible HTTP UPDATE/DELETE latency and resource benchmark for SAL, Rust, QuestDB."""
import argparse
import hashlib
import json
import os
import platform
import statistics
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def http_sql(base, sql):
    url = base + "/exec?" + urllib.parse.urlencode({"query": sql})
    started = time.perf_counter_ns()
    request = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read()
            status = response.status
    except urllib.error.HTTPError as exc:
        body = exc.read()
        status = exc.code
    elapsed = (time.perf_counter_ns() - started) / 1_000_000
    if status != 200:
        raise RuntimeError(f"HTTP {status} for {sql!r}: {body[:500]!r}")
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        parsed = {"raw": body.decode("utf-8", "replace")}
    if "error" in parsed:
        raise RuntimeError(f"SQL error for {sql!r}: {parsed['error']}")
    return elapsed, parsed


def proc_stats(pid):
    if not pid:
        return None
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


def wait_ready(base, kind, process):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if process and process.poll() is not None:
            raise RuntimeError(f"server exited early: {process.args}")
        try:
            query = "SELECT 1" if kind == "questdb" else None
            url = base + ("/exec?" + urllib.parse.urlencode({"query": query}) if query else "/health")
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    response.read()
                    return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError(f"server did not become ready: {base}")


def percentile(values, fraction):
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    index = (len(ordered) - 1) * fraction
    lower = int(index)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower)


def summarize(samples):
    latencies = [sample["latency_ms"] for sample in samples]
    return {
        "operations": len(latencies),
        "latency_ms_p50": percentile(latencies, 0.50),
        "latency_ms_p99": percentile(latencies, 0.99),
        "latency_ms_min": min(latencies),
        "latency_ms_max": max(latencies),
        "latency_ms_stdev": statistics.stdev(latencies) if len(latencies) > 1 else 0.0,
        "throughput_ops_per_second": 1000 / statistics.mean(latencies),
    }


def result_rows(result):
    if "row_count" in result:
        return result["row_count"]
    if "dataset" in result:
        return len(result["dataset"])
    raise RuntimeError(f"query response has no row count: {result}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sal-bin", required=True)
    parser.add_argument("--rust-bin", required=True)
    parser.add_argument("--questdb-jar", required=True)
    parser.add_argument("--java", required=True)
    parser.add_argument("--rust-commit", required=True)
    parser.add_argument("--sal-commit", required=True)
    parser.add_argument("--repetitions", type=int, default=10)
    parser.add_argument("--rows", type=int, default=8)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="qdb-crud-bench-") as temp:
        root = Path(temp)
        logs = (root / "logs").open("w")
        ports = {"sal": 19142, "rust": 19143, "questdb": 19144}
        endpoints = {name: f"http://127.0.0.1:{port}" for name, port in ports.items()}
        commands = {
            "sal": [args.sal_bin, "server", str(root / "sal"), str(ports["sal"])],
            "rust": [args.rust_bin, "serve", "--data-dir", str(root / "rust"), "--http-bind", f"127.0.0.1:{ports['rust']}"] ,
        }
        processes = {}
        try:
            for name, command in commands.items():
                processes[name] = subprocess.Popen(command, stdout=logs, stderr=logs)
            quest_root = root / "questdb"
            (quest_root / "conf").mkdir(parents=True)
            (quest_root / "conf" / "server.conf").write_text(
                f"http.enabled=true\nhttp.bind.to=127.0.0.1:{ports['questdb']}\nhttp.min.enabled=false\n"
                "pg.enabled=false\nline.tcp.enabled=false\nline.udp.enabled=false\nline.http.enabled=false\n"
                "telemetry.enabled=false\ncairo.wal.enabled.default=false\nquery.timeout.sec=60\n"
            )
            java_args = [
                args.java, "-Dcontainerized=false", "-ea", "-XX:+UnlockExperimentalVMOptions", "-XX:+UseParallelGC",
                "--sun-misc-unsafe-memory-access=allow", "--enable-native-access=io.questdb",
                "--add-opens=java.base/java.lang=io.questdb", "--add-opens=java.base/java.lang.reflect=io.questdb",
                "--add-opens=java.base/java.nio=io.questdb", "--add-opens=java.base/java.time.zone=io.questdb",
                "--add-exports=java.base/jdk.internal.vm=io.questdb", "-p", args.questdb_jar,
                "-m", "io.questdb/io.questdb.ServerMain", "-d", str(quest_root),
            ]
            processes["questdb"] = subprocess.Popen(java_args, stdout=logs, stderr=logs)
            for engine in endpoints:
                wait_ready(endpoints[engine], engine, processes[engine])

            for engine, endpoint in endpoints.items():
                print(f"benchmarking {engine}", flush=True)
                # One unmeasured warmup for each mutation type.
                unsupported = {}
                for suffix, mutation in (("warm_u", "UPDATE"), ("warm_d", "DELETE")):
                    table = "bench_" + suffix
                    http_sql(endpoint, f"CREATE TABLE {table} (id BIGINT, value INT)")
                    for row in range(args.rows):
                        http_sql(endpoint, f"INSERT INTO {table} (id, value) VALUES ({row}, {row})")
                    statement = f"UPDATE {table} SET value = 999 WHERE id = 4" if mutation == "UPDATE" else f"DELETE FROM {table} WHERE id = 4"
                    try:
                        http_sql(endpoint, statement)
                    except RuntimeError as error:
                        unsupported[mutation] = str(error)
                samples = {"UPDATE": [], "DELETE": []}
                tables = []
                for repetition in range(args.repetitions):
                    update_table = f"bench_u_{repetition}"
                    delete_table = f"bench_d_{repetition}"
                    for table in (update_table, delete_table):
                        http_sql(endpoint, f"CREATE TABLE {table} (id BIGINT, value INT)")
                        for row in range(args.rows):
                            http_sql(endpoint, f"INSERT INTO {table} (id, value) VALUES ({row}, {row})")
                    tables.append((update_table, delete_table))
                before = proc_stats(processes[engine].pid)
                for repetition, (update_table, delete_table) in enumerate(tables):
                    if "UPDATE" not in unsupported:
                        latency, _ = http_sql(endpoint, f"UPDATE {update_table} SET value = 999 WHERE id = 4")
                        samples["UPDATE"].append({"repetition": repetition, "latency_ms": latency})
                    if "DELETE" not in unsupported:
                        latency, _ = http_sql(endpoint, f"DELETE FROM {delete_table} WHERE id = 4")
                        samples["DELETE"].append({"repetition": repetition, "latency_ms": latency})
                for repetition, (update_table, delete_table) in enumerate(tables):
                    _, updated = http_sql(endpoint, f"SELECT id, value FROM {update_table} ORDER BY id")
                    updated_dataset = updated.get("dataset", [])
                    updated_target = [row for row in updated_dataset if row[0] == 4]
                    if result_rows(updated) != args.rows or len(updated_target) != 1 or updated_target[0][1] != 999:
                        raise RuntimeError(f"{engine} produced incorrect UPDATE rows at repetition {repetition}")
                    if "DELETE" not in unsupported:
                        _, deleted = http_sql(endpoint, f"SELECT id, value FROM {delete_table} ORDER BY id")
                        deleted_dataset = deleted.get("dataset", [])
                        deleted_has_target = any(row[0] == 4 for row in deleted_dataset)
                    else:
                        deleted = {"row_count": args.rows}
                        deleted_has_target = True
                    expected_delete_count = args.rows if "DELETE" in unsupported else args.rows - 1
                    if result_rows(deleted) != expected_delete_count or deleted_has_target == ("DELETE" not in unsupported):
                        raise RuntimeError(f"{engine} produced incorrect rows at repetition {repetition}")
                after = proc_stats(processes[engine].pid)
                results = {
                    kind: ({"summary": summarize(values), "samples": values} if values else
                           {"status": "unsupported", "reason": unsupported.get(kind, "no successful samples"), "samples": values})
                    for kind, values in samples.items()
                }
                results["process_resources_before"] = before
                results["process_resources_after"] = after
                results["process_resource_delta"] = {
                    key: after[key] - before[key] for key in ("cpu_seconds", "read_bytes", "write_bytes")
                }
                results["process_rss_kib_peak"] = after["rss_kib_peak"]
                benchmark[engine] = results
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
        output = {
            "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "machine": platform.platform(),
            "architecture": platform.machine(),
            "cpu_count": os.cpu_count(),
            "python": platform.python_version(),
            "scenario": {"rows_per_table": args.rows, "repetitions": args.repetitions, "warmups_per_operation": 1,
                         "sql_update": "UPDATE t SET value = 999 WHERE id = 4", "sql_delete": "DELETE FROM t WHERE id = 4",
                         "http": "GET /exec with percent-encoded query; one measured mutation/request",
                         "rust_adapter": "benchmark-only minimal HTTP shim calls the exact qdb-server/src/crud.rs::execute function; the stock Rust HTTP /exec only handles qdb-sql SELECT",
                         "resource_scope": "process counters captured around mutation requests and post-run correctness SELECTs; setup and warmup excluded; Linux /proc io byte counters may remain zero on overlay filesystems"},
            "versions": {"questdb_rust_commit": args.rust_commit, "sal_commit": args.sal_commit,
                         "sal_source_worktree_dirty": True,
                         "questdb": "OSS 10.1.0", "questdb_jar_sha256": hashlib.sha256(Path(args.questdb_jar).read_bytes()).hexdigest()},
            "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "rust_adapter_sha256": hashlib.sha256((Path(__file__).parent / "benchmark/rust_crud_http/src/main.rs").read_bytes()).hexdigest(),
            "engines": benchmark,
            "limitations": ["p99 uses linear interpolation over the small sample count", "resource counters cover the server process, not its short-lived sync subprocesses"],
        }
        Path(args.output).write_text(json.dumps(output, indent=2) + "\n")
        print(json.dumps({engine: {op: val.get("summary", {"status": val.get("status"), "reason": val.get("reason")}) for op, val in data.items() if op in ("UPDATE", "DELETE")} for engine, data in benchmark.items()}, indent=2))


if __name__ == "__main__":
    benchmark = {}
    main()
