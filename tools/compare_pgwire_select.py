#!/usr/bin/env python3
"""Compare simple PostgreSQL SELECT packets from the SAL and Rust servers."""

import argparse
import json
import shutil
import socket
import struct
import subprocess
import tempfile
import time
from pathlib import Path


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def read_exact(sock, size):
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise RuntimeError("PostgreSQL connection closed mid-message")
        data.extend(chunk)
    return bytes(data)


def read_message(sock):
    kind = read_exact(sock, 1)
    length = struct.unpack("!I", read_exact(sock, 4))[0]
    if length < 4 or length > 16 * 1024 * 1024:
        raise RuntimeError(f"invalid PostgreSQL message length {length}")
    return kind, read_exact(sock, length - 4)


def wait_for_server(command, port, label):
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if process.poll() is not None:
            detail = process.stderr.read().decode(errors="replace")
            raise RuntimeError(f"{label} exited before listening: {detail}")
        try:
            sock = socket.create_connection(("127.0.0.1", port), timeout=0.2)
            sock.close()
            return process
        except OSError:
            time.sleep(0.025)
    process.terminate()
    raise RuntimeError(f"{label} did not listen on port {port}")


def frame(kind, body):
    return kind + struct.pack("!I", len(body) + 4) + body


def query_server(command, port, sql, label, protocol, params, setup_sql):
    process = wait_for_server(command, port, label)
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=3) as sock:
            startup = struct.pack("!I", 196608) + b"user\0postgres\0\0"
            sock.sendall(struct.pack("!I", len(startup) + 4) + startup)
            while True:
                kind, _ = read_message(sock)
                if kind == b"Z":
                    break
            for setup in setup_sql:
                setup_body = setup.encode() + b"\0"
                sock.sendall(frame(b"Q", setup_body))
                while True:
                    kind, body = read_message(sock)
                    if kind == b"E":
                        raise RuntimeError(f"{label} setup SQL failed: {body!r}")
                    if kind == b"Z":
                        break
            if protocol == "simple":
                query = sql.encode() + b"\0"
                sock.sendall(frame(b"Q", query))
            else:
                query = sql.encode() + b"\0"
                parse = b"\0" + query + struct.pack("!h", 0)
                bind_body = bytearray(b"\0\0" + struct.pack("!hh", 0, len(params)))
                for value in params:
                    if value is None:
                        bind_body.extend(struct.pack("!i", -1))
                    else:
                        encoded = value.encode("utf-8")
                        bind_body.extend(struct.pack("!i", len(encoded)))
                        bind_body.extend(encoded)
                bind_body.extend(struct.pack("!h", 0))
                bind = bytes(bind_body)
                describe = b"P\0"
                execute = b"\0" + struct.pack("!I", 0)
                sock.sendall(frame(b"P", parse) + frame(b"B", bind) + frame(b"D", describe) + frame(b"E", execute) + frame(b"S", b""))
            result = []
            while True:
                kind, body = read_message(sock)
                result.append((kind, body))
                if kind == b"Z":
                    break
            sock.sendall(b"X" + struct.pack("!I", 4))
            return result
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
    parser.add_argument("--sql", default="SELECT * FROM sensors")
    parser.add_argument("--protocol", choices=("simple", "extended"), default="simple")
    parser.add_argument("--param", action="append", default=[], help="text Bind parameter; repeat for multiple parameters")
    parser.add_argument("--setup-sql", action="append", default=[], help="simple-query setup statement; repeat as needed")
    parser.add_argument("--sal-commit", default="worktree")
    parser.add_argument("--rust-commit", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    root = Path(args.data_dir).resolve()
    with tempfile.TemporaryDirectory(prefix="qdb-pgwire-diff-") as temp:
        sal_root = Path(temp) / "sal-data"
        rust_root = Path(temp) / "rust-data"
        shutil.copytree(root, sal_root)
        shutil.copytree(root, rust_root)
        sal_port, rust_pg_port, rust_http_port = free_port(), free_port(), free_port()
        sal_command = [args.sal_bin, "pg-server", str(sal_root), str(sal_port)]
        rust_command = [
            args.rust_bin,
            "serve",
            "--data-dir",
            str(rust_root),
            "--http-bind",
            f"127.0.0.1:{rust_http_port}",
            "--pg-bind",
            f"127.0.0.1:{rust_pg_port}",
        ]
        sal_result = query_server(sal_command, sal_port, args.sql, "SAL", args.protocol, args.param, args.setup_sql)
        rust_result = query_server(rust_command, rust_pg_port, args.sql, "Rust", args.protocol, args.param, args.setup_sql)
    matches = sal_result == rust_result
    if args.sql == "SELECT * FROM sensors" and root.name == "h1":
        kinds = [kind for kind, _ in sal_result]
        expected = [b"T", b"D", b"D", b"D", b"D", b"C", b"Z"]
        if args.protocol == "extended":
            expected = [b"1", b"2"] + expected
        if kinds != expected:
            raise RuntimeError(f"expected RowDescription, 4 rows, CommandComplete and ReadyForQuery; got {kinds!r}")
        description_index = 2 if args.protocol == "extended" else 0
        if struct.unpack("!h", sal_result[description_index][1][:2])[0] != 13:
            raise RuntimeError("expected 13 result columns")
        if sal_result[-2][1] != b"SELECT 4\0":
            raise RuntimeError(f"expected SELECT 4 completion tag; got {sal_result[-2][1]!r}")
    result = {
        "sql": args.sql,
        "parameters": args.param,
        "setup_sql": args.setup_sql,
        "data_dir": str(root),
        "sal_commit": args.sal_commit,
        "rust_commit": args.rust_commit,
        "fixture_manifest_sha256": __import__("hashlib").sha256((root / "SHA256SUMS").read_bytes()).hexdigest(),
        "protocol": f"PostgreSQL v3 {args.protocol}-query; SQL response packets through ReadyForQuery",
        "exact_packet_match": matches,
        "sal_packets": [{"kind": kind.decode(), "body_hex": body.hex()} for kind, body in sal_result],
        "rust_packets": [{"kind": kind.decode(), "body_hex": body.hex()} for kind, body in rust_result],
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"exact_packet_match": matches, "packets": len(sal_result)}))
    if not matches:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
