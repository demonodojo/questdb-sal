#!/usr/bin/env python3
"""Compare parameterized IN/NOT IN mutations over extended PGWire with Rust."""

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
    length = struct.unpack("!I", exact(sock, 4))[0]
    if length < 4 or length > 16 * 1024 * 1024:
        raise RuntimeError(f"invalid PostgreSQL message length {length}")
    return kind, exact(sock, length - 4)


def frame(kind, body):
    return kind + struct.pack("!I", len(body) + 4) + body


def connect(port):
    sock = socket.create_connection(("127.0.0.1", port), timeout=5)
    startup = struct.pack("!I", 196608) + b"user\0postgres\0\0"
    sock.sendall(struct.pack("!I", len(startup) + 4) + startup)
    while read_message(sock)[0] != b"Z":
        pass
    return sock


def simple_query(sock, sql):
    sock.sendall(frame(b"Q", sql.encode() + b"\0"))
    packets = []
    while True:
        packet = read_message(sock)
        packets.append(packet)
        if packet[0] == b"Z":
            return packets


def extended_query(sock, sql, params):
    parse = b"\0" + sql.encode() + b"\0" + struct.pack("!H", 0)
    bind = b"\0\0" + struct.pack("!H", 0) + struct.pack("!H", len(params))
    for param in params:
        bind += struct.pack("!i", len(param)) + param
    bind += struct.pack("!H", 0)
    execute = b"\0" + struct.pack("!I", 0)
    sock.sendall(
        frame(b"P", parse)
        + frame(b"B", bind)
        + frame(b"E", execute)
        + frame(b"S", b"")
    )
    packets = []
    while True:
        packet = read_message(sock)
        packets.append(packet)
        if packet[0] == b"Z":
            return packets


def start_server(command, port, label):
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if process.poll() is not None:
            detail = process.stderr.read().decode(errors="replace")
            raise RuntimeError(f"{label} exited before listening: {detail}")
        try:
            probe = socket.create_connection(("127.0.0.1", port), timeout=0.2)
            probe.close()
            return process
        except OSError:
            time.sleep(0.025)
    process.terminate()
    raise RuntimeError(f"{label} did not listen on port {port}")


def run_engine(command, port, label):
    process = start_server(command, port, label)
    try:
        with connect(port) as sock:
            for sql in (
                "CREATE TABLE ext_in (id int, value text)",
                "INSERT INTO ext_in VALUES (1, 'one'), (2, 'two'), (3, 'three')",
            ):
                packets = simple_query(sock, sql)
                if any(kind == b"E" for kind, _ in packets):
                    raise RuntimeError(f"{label} setup failed for {sql!r}: {packets!r}")
            results = [
                extended_query(
                    sock,
                    "UPDATE ext_in SET value = $1 WHERE id IN ($2, $3)",
                    [b"selected", b"1", b"3"],
                ),
                simple_query(sock, "SELECT * FROM ext_in"),
                extended_query(
                    sock,
                    "DELETE FROM ext_in WHERE id NOT IN ($1, $2)",
                    [b"1", b"3"],
                ),
                simple_query(sock, "SELECT * FROM ext_in"),
            ]
            if any(kind == b"E" for result in results for kind, _ in result):
                raise RuntimeError(f"{label} mutation failed: {results!r}")
            return results
    finally:
        process.terminate()
        process.wait(timeout=3)


def serialize(results):
    return [
        [{"kind": kind.decode(), "body_hex": body.hex()} for kind, body in result]
        for result in results
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sal-bin", required=True)
    parser.add_argument("--rust-bin", required=True)
    parser.add_argument("--rust-commit", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    fixture = root / "tests/fixtures/h1"
    with tempfile.TemporaryDirectory(prefix="qdb-pgwire-extended-diff-") as temp:
        temp_root = Path(temp)
        sal_root, rust_root = temp_root / "sal-data", temp_root / "rust-data"
        shutil.copytree(fixture, sal_root)
        shutil.copytree(fixture, rust_root)
        sal_port, rust_port, http_port = free_port(), free_port(), free_port()
        sal = run_engine(
            [args.sal_bin, "pg-server", str(sal_root), str(sal_port)], sal_port, "SAL"
        )
        rust = run_engine(
            [
                args.rust_bin,
                "serve",
                "--data-dir",
                str(rust_root),
                "--http-bind",
                f"127.0.0.1:{http_port}",
                "--pg-bind",
                f"127.0.0.1:{rust_port}",
            ],
            rust_port,
            "Rust",
        )
    output = {
        "rust_commit": args.rust_commit,
        "fixture": "tests/fixtures/h1",
        "scenario": [
            "UPDATE ext_in SET value = $1 WHERE id IN ($2, $3); params selected, 1, 3",
            "SELECT * FROM ext_in",
            "DELETE FROM ext_in WHERE id NOT IN ($1, $2); params 1, 3",
            "SELECT * FROM ext_in",
        ],
        "exact_packet_match": sal == rust,
        "sal_packets": serialize(sal),
        "rust_packets": serialize(rust),
    }
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(output, indent=2) + "\n")
    print(f"exact_packet_match={output['exact_packet_match']}")
    if not output["exact_packet_match"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
