#!/usr/bin/env python3
"""Compare multi-message PostgreSQL transaction sessions against Rust."""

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


def connect(port):
    sock = socket.create_connection(("127.0.0.1", port), timeout=5)
    startup = struct.pack("!I", 196608) + b"user\0postgres\0\0"
    sock.sendall(struct.pack("!I", len(startup) + 4) + startup)
    while True:
        kind, _ = read_message(sock)
        if kind == b"Z":
            return sock


def query(sock, sql):
    sock.sendall(frame(b"Q", sql.encode() + b"\0"))
    packets = []
    while True:
        kind, body = read_message(sock)
        packets.append((kind, body))
        if kind == b"Z":
            return packets


def run_engine(command, port, label, setup, sequence):
    process = start_server(command, port, label)
    try:
        with connect(port) as sock:
            for statement in setup:
                packets = query(sock, statement)
                if any(kind == b"E" for kind, _ in packets):
                    raise RuntimeError(f"{label} setup failed for {statement!r}: {packets!r}")
            results = []
            for statement in sequence:
                if statement == "<DISCONNECT>":
                    sock.close()
                    sock = connect(port)
                    results.append([])
                else:
                    try:
                        results.append(query(sock, statement))
                    except Exception as error:
                        process.terminate()
                        process.wait(timeout=2)
                        detail = process.stderr.read().decode(errors="replace")
                        raise RuntimeError(f"{label} connection failed while executing {statement!r}: {detail}") from error
            return results
    finally:
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def encode_sequence(results):
    return [
        [{"kind": kind.decode(), "body_hex": body.hex()} for kind, body in packets]
        for packets in results
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sal-bin", required=True)
    parser.add_argument("--rust-bin", required=True)
    parser.add_argument("--data-dir", default="tests/fixtures/h1")
    parser.add_argument("--sal-commit", default="worktree")
    parser.add_argument("--rust-commit", required=True)
    parser.add_argument("--append-setup-sql", action="append", default=[])
    parser.add_argument("--append-query", action="append", default=[])
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    root = Path(args.data_dir).resolve()
    setup = [
        "CREATE TABLE tx_rows (id int PRIMARY KEY, value text NOT NULL)",
        "CREATE TABLE named_constraint_rows (id int, value text)",
        "INSERT INTO named_constraint_rows (id, value) VALUES (1, 'one')",
        "INSERT INTO named_constraint_rows (id, value) VALUES (2, 'two')",
        "CREATE TABLE named_rollback_rows (id int, value text)",
        "CREATE TABLE named_duplicate_rows (id int, value text)",
        "INSERT INTO named_duplicate_rows (id, value) VALUES (1, 'same')",
        "INSERT INTO named_duplicate_rows (id, value) VALUES (2, 'same')",
        "CREATE TABLE named_primary_rows (id int, value text)",
        "INSERT INTO named_primary_rows (id, value) VALUES (1, 'one')",
        "INSERT INTO named_primary_rows (id, value) VALUES (2, 'two')",
        "CREATE TABLE primary_rollback_rows (value text)",
        "INSERT INTO primary_rollback_rows VALUES ('same')",
        "CREATE TABLE primary_null_rows (value text)",
        "INSERT INTO primary_null_rows VALUES (NULL)",
        "CREATE TABLE primary_duplicate_rows (value text)",
        "INSERT INTO primary_duplicate_rows VALUES ('same')",
        "INSERT INTO primary_duplicate_rows VALUES ('same')",
        "CREATE TABLE primary_existing_rows (value text PRIMARY KEY)",
        "CREATE TABLE drop_constraint_rows (id int, value text)",
        "INSERT INTO drop_constraint_rows (id, value) VALUES (1, 'one')",
        "INSERT INTO drop_constraint_rows (id, value) VALUES (2, 'two')",
        "ALTER TABLE drop_constraint_rows ADD CONSTRAINT drop_constraint_rows_value_key UNIQUE (value)",
        "CREATE TABLE drop_primary_rows (id int PRIMARY KEY, value text)",
        "INSERT INTO drop_primary_rows (id, value) VALUES (1, 'one')",
        "CREATE TABLE drop_both_rows (value text NOT NULL)",
        "INSERT INTO drop_both_rows VALUES ('same')",
        "ALTER TABLE drop_both_rows ADD CONSTRAINT drop_both_rows_value_key UNIQUE (value)",
        "ALTER TABLE drop_both_rows ADD CONSTRAINT drop_both_rows_value_pk PRIMARY KEY (value)",
        "CREATE TABLE fk_parent_rows (id int PRIMARY KEY)",
        "INSERT INTO fk_parent_rows (id) VALUES (1)",
        "CREATE TABLE fk_child_rows (id int, parent_id int)",
        "INSERT INTO fk_child_rows (id, parent_id) VALUES (1, 1)",
        "INSERT INTO fk_child_rows (id, parent_id) VALUES (2, NULL)",
        "CREATE TABLE fk_inline_child_rows (id int, parent_id int REFERENCES fk_parent_rows(id))",
        "INSERT INTO fk_inline_child_rows (id, parent_id) VALUES (1, 1)",
        "CREATE TABLE cascade_parent_rows (id int PRIMARY KEY)",
        "INSERT INTO cascade_parent_rows VALUES (1)",
        "INSERT INTO cascade_parent_rows VALUES (2)",
        "CREATE TABLE cascade_child_rows (id int PRIMARY KEY, parent_id int REFERENCES cascade_parent_rows(id) ON DELETE CASCADE ON UPDATE CASCADE)",
        "INSERT INTO cascade_child_rows VALUES (10, 1)",
        "INSERT INTO cascade_child_rows VALUES (20, 2)",
        "CREATE TABLE cascade_alter_rows (id int PRIMARY KEY, parent_id int)",
        "INSERT INTO cascade_alter_rows VALUES (30, 1)",
        "ALTER TABLE cascade_alter_rows ADD CONSTRAINT cascade_alter_fk FOREIGN KEY (parent_id) REFERENCES cascade_parent_rows(id) ON DELETE CASCADE ON UPDATE CASCADE",
        "CREATE TABLE cascade_grandchild_rows (id int PRIMARY KEY, child_id int REFERENCES cascade_child_rows(id) ON DELETE CASCADE ON UPDATE CASCADE)",
        "INSERT INTO cascade_grandchild_rows VALUES (100, 10)",
        "INSERT INTO cascade_grandchild_rows VALUES (200, 20)",
        "CREATE TABLE cascade_audit_rows (parent_id int REFERENCES cascade_parent_rows(id))",
        "INSERT INTO cascade_audit_rows VALUES (2)",
        "CREATE TABLE cascade_self_rows (id int PRIMARY KEY, parent_id int REFERENCES cascade_self_rows(id) ON DELETE CASCADE ON UPDATE CASCADE)",
        "INSERT INTO cascade_self_rows VALUES (1, NULL)",
        "INSERT INTO cascade_self_rows VALUES (2, 1)",
        "CREATE TABLE fk_bad_child_rows (parent_id int)",
        "INSERT INTO fk_bad_child_rows (parent_id) VALUES (99)",
        "CREATE TABLE fk_rollback_rows (parent_id int)",
        "CREATE TABLE fk_nonunique_parent (id int)",
        "CREATE TABLE fk_nonunique_child (parent_id int)",
        "CREATE TABLE composite_pk_rows (tenant_id int, external_id int)",
        "INSERT INTO composite_pk_rows VALUES (1, 10)",
        "INSERT INTO composite_pk_rows VALUES (1, 20)",
        "INSERT INTO composite_pk_rows VALUES (2, 10)",
        "ALTER TABLE composite_pk_rows ADD CONSTRAINT composite_pk PRIMARY KEY (tenant_id, external_id)",
        "CREATE TABLE composite_fk_parent (id int, a int, b int)",
        "INSERT INTO composite_fk_parent VALUES (1, 1, 10)",
        "INSERT INTO composite_fk_parent VALUES (2, 1, 20)",
        "ALTER TABLE composite_fk_parent ADD CONSTRAINT composite_fk_parent_pk PRIMARY KEY (a, b)",
        "CREATE TABLE composite_fk_child (id int, x int, y int)",
        "INSERT INTO composite_fk_child VALUES (100, 1, 10)",
        "INSERT INTO composite_fk_child VALUES (200, 1, 20)",
        "INSERT INTO composite_fk_child VALUES (300, 1, NULL)",
        "ALTER TABLE composite_fk_child ADD CONSTRAINT composite_fk FOREIGN KEY (x, y) REFERENCES composite_fk_parent(a, b)",
        "CREATE TABLE composite_cascade_parent (id int, a int, b int)",
        "ALTER TABLE composite_cascade_parent ADD CONSTRAINT composite_cascade_parent_pk PRIMARY KEY (a, b)",
        "INSERT INTO composite_cascade_parent VALUES (1, 1, 10)",
        "CREATE TABLE composite_cascade_child (id int, x int, y int)",
        "ALTER TABLE composite_cascade_child ADD CONSTRAINT composite_cascade_child_pk PRIMARY KEY (x, y)",
        "ALTER TABLE composite_cascade_child ADD CONSTRAINT composite_cascade_child_fk FOREIGN KEY (x, y) REFERENCES composite_cascade_parent(a, b) ON DELETE CASCADE ON UPDATE CASCADE",
        "INSERT INTO composite_cascade_child VALUES (100, 1, 10)",
        "CREATE TABLE composite_cascade_grandchild (id int, u int, v int)",
        "ALTER TABLE composite_cascade_grandchild ADD CONSTRAINT composite_cascade_grandchild_fk FOREIGN KEY (u, v) REFERENCES composite_cascade_child(x, y) ON DELETE CASCADE ON UPDATE CASCADE",
        "INSERT INTO composite_cascade_grandchild VALUES (1000, 1, 10)",
        "CREATE TABLE create_composite_parent (a int, b int, c int, CONSTRAINT create_composite_parent_pk PRIMARY KEY (a, b))",
        "INSERT INTO create_composite_parent VALUES (1, 10, 100)",
        "CREATE TABLE create_composite_child (x int, y int, CONSTRAINT create_composite_child_pk PRIMARY KEY (x, y), CONSTRAINT create_composite_child_fk FOREIGN KEY (x, y) REFERENCES create_composite_parent(a, b) ON DELETE CASCADE ON UPDATE CASCADE)",
        "INSERT INTO create_composite_child VALUES (1, 10)",
        "CREATE TABLE create_composite_null_child (x int, y int, CONSTRAINT create_composite_null_fk FOREIGN KEY (x, y) REFERENCES create_composite_parent(a, b))",
        "INSERT INTO create_composite_null_child VALUES (1, NULL)",
        "CREATE TABLE create_composite_grandchild (u int, v int, CONSTRAINT create_composite_grandchild_fk FOREIGN KEY (u, v) REFERENCES create_composite_child(x, y) ON DELETE CASCADE ON UPDATE CASCADE)",
        "INSERT INTO create_composite_grandchild VALUES (1, 10)",
    ]
    setup.extend(args.append_setup_sql)
    sequence = [
        "BEGIN",
        "INSERT INTO tx_rows (id, value) VALUES (1, 'before')",
        "UPDATE tx_rows SET value = 'updated' WHERE id = 1",
        "DELETE FROM tx_rows WHERE id = 1",
        "SELECT * FROM tx_rows",
        "ROLLBACK",
        "SELECT * FROM tx_rows",
        "INSERT INTO composite_pk_rows VALUES (2, 20)",
        "INSERT INTO composite_pk_rows VALUES (1, 10)",
        "INSERT INTO composite_pk_rows VALUES (3, NULL)",
        "SELECT * FROM composite_pk_rows",
        "INSERT INTO composite_fk_child VALUES (400, 1, 30)",
        "UPDATE composite_fk_child SET y = 30 WHERE id = 100",
        "DELETE FROM composite_fk_parent WHERE id = 1",
        "UPDATE composite_fk_parent SET b = 11 WHERE id = 1",
        "SELECT * FROM composite_fk_child",
        "ALTER TABLE composite_fk_child DROP CONSTRAINT composite_fk",
        "INSERT INTO composite_fk_child VALUES (400, 1, 30)",
        "ALTER TABLE composite_fk_parent DROP CONSTRAINT composite_fk_parent_pk",
        "INSERT INTO composite_fk_parent VALUES (3, 1, 10)",
        "UPDATE composite_cascade_parent SET b = 11 WHERE id = 1",
        "SELECT * FROM composite_cascade_child",
        "SELECT * FROM composite_cascade_grandchild",
        "UPDATE create_composite_parent SET b = 12 WHERE a = 1",
        "SELECT * FROM create_composite_child",
        "SELECT * FROM create_composite_grandchild",
        "BEGIN",
        "UPDATE create_composite_parent SET b = 13 WHERE a = 1",
        "ROLLBACK",
        "SELECT * FROM create_composite_child",
        "CREATE TABLE create_composite_nonkey_target (x int, CONSTRAINT nonkey_fk FOREIGN KEY (x) REFERENCES create_composite_parent(c))",
        "CREATE TABLE create_composite_partial_target (x int, CONSTRAINT partial_fk FOREIGN KEY (x) REFERENCES create_composite_parent(a))",
        "DELETE FROM create_composite_parent WHERE a = 1",
        "SELECT * FROM create_composite_child",
        "SELECT * FROM create_composite_grandchild",
        "SELECT * FROM create_composite_null_child",
        "BEGIN",
        "UPDATE composite_cascade_parent SET b = 12 WHERE id = 1",
        "SELECT * FROM composite_cascade_child",
        "ROLLBACK",
        "SELECT * FROM composite_cascade_child",
        "DELETE FROM composite_cascade_parent WHERE id = 1",
        "SELECT * FROM composite_cascade_child",
        "SELECT * FROM composite_cascade_grandchild",
        "BEGIN",
        "CREATE TABLE txn_ddl_rollback (id int)",
        "ROLLBACK",
        "BEGIN",
        "INSERT INTO tx_rows (id, value) VALUES (2, 'before')",
        "UPDATE tx_rows SET value = 'committed' WHERE id = 2",
        "SELECT * FROM tx_rows",
        "COMMIT",
        "SELECT * FROM tx_rows",
        "BEGIN",
        "CREATE TABLE txn_ddl_rows (id int NOT NULL)",
        "INSERT INTO txn_ddl_rows (id) VALUES (7)",
        "COMMIT",
        "SELECT * FROM txn_ddl_rows",
        "BEGIN",
        "ALTER TABLE named_constraint_rows ADD CONSTRAINT named_constraint_rows_value_key UNIQUE (value)",
        "SELECT * FROM named_constraint_rows",
        "COMMIT",
        "INSERT INTO named_constraint_rows (id, value) VALUES (3, 'one')",
        "INSERT INTO named_constraint_rows (id, value) VALUES (4, 'four')",
        "SELECT * FROM named_constraint_rows",
        "BEGIN",
        "ALTER TABLE named_rollback_rows ADD CONSTRAINT named_rollback_rows_value_key UNIQUE (value)",
        "ROLLBACK",
        "INSERT INTO named_rollback_rows (id, value) VALUES (1, 'same')",
        "INSERT INTO named_rollback_rows (id, value) VALUES (2, 'same')",
        "SELECT * FROM named_rollback_rows",
        "ALTER TABLE named_duplicate_rows ADD CONSTRAINT named_duplicate_rows_value_key UNIQUE (value)",
        "SELECT * FROM named_duplicate_rows",
        "BEGIN",
        "ALTER TABLE named_primary_rows ADD CONSTRAINT named_primary_rows_value_pk PRIMARY KEY (value)",
        "SELECT * FROM named_primary_rows",
        "COMMIT",
        "INSERT INTO named_primary_rows (id, value) VALUES (3, 'one')",
        "INSERT INTO named_primary_rows (id, value) VALUES (3, NULL)",
        "ALTER TABLE named_primary_rows ADD CONSTRAINT named_primary_rows_second_pk PRIMARY KEY (value)",
        "SELECT * FROM named_primary_rows",
        "BEGIN",
        "ALTER TABLE primary_rollback_rows ADD CONSTRAINT primary_rollback_rows_pk PRIMARY KEY (value)",
        "ROLLBACK",
        "INSERT INTO primary_rollback_rows VALUES ('same')",
        "SELECT * FROM primary_rollback_rows",
        "ALTER TABLE primary_null_rows ADD CONSTRAINT primary_null_rows_pk PRIMARY KEY (value)",
        "SELECT * FROM primary_null_rows",
        "ALTER TABLE primary_duplicate_rows ADD CONSTRAINT primary_duplicate_rows_pk PRIMARY KEY (value)",
        "SELECT * FROM primary_duplicate_rows",
        "ALTER TABLE primary_existing_rows ADD CONSTRAINT primary_existing_rows_second_pk PRIMARY KEY (value)",
        "SELECT * FROM primary_existing_rows",
        "BEGIN",
        "ALTER TABLE drop_constraint_rows DROP CONSTRAINT drop_constraint_rows_value_key",
        "ROLLBACK",
        "INSERT INTO drop_constraint_rows (id, value) VALUES (3, 'one')",
        "BEGIN",
        "ALTER TABLE drop_constraint_rows DROP CONSTRAINT drop_constraint_rows_value_key",
        "COMMIT",
        "INSERT INTO drop_constraint_rows (id, value) VALUES (4, 'one')",
        "ALTER TABLE drop_constraint_rows DROP CONSTRAINT IF EXISTS missing_constraint",
        "ALTER TABLE drop_constraint_rows DROP CONSTRAINT missing_constraint",
        "ALTER TABLE drop_primary_rows DROP CONSTRAINT drop_primary_rows_pkey",
        "INSERT INTO drop_primary_rows (id, value) VALUES (1, 'duplicate key')",
        "INSERT INTO drop_primary_rows (id, value) VALUES (2, NULL)",
        "SELECT * FROM drop_primary_rows",
        "ALTER TABLE drop_both_rows DROP CONSTRAINT drop_both_rows_value_pk",
        "INSERT INTO drop_both_rows VALUES ('same')",
        "INSERT INTO drop_both_rows VALUES (NULL)",
        "ALTER TABLE drop_both_rows DROP CONSTRAINT drop_both_rows_value_key",
        "INSERT INTO drop_both_rows VALUES ('same')",
        "INSERT INTO drop_both_rows VALUES (NULL)",
        "SELECT * FROM drop_both_rows",
        "ALTER TABLE fk_bad_child_rows ADD CONSTRAINT fk_bad_child_fk FOREIGN KEY (parent_id) REFERENCES fk_parent_rows (id)",
        "INSERT INTO fk_bad_child_rows (parent_id) VALUES (98)",
        "ALTER TABLE fk_nonunique_child ADD CONSTRAINT fk_nonunique_fk FOREIGN KEY (parent_id) REFERENCES fk_nonunique_parent (id)",
        "BEGIN",
        "ALTER TABLE fk_rollback_rows ADD CONSTRAINT fk_rollback_rows_fk FOREIGN KEY (parent_id) REFERENCES fk_parent_rows (id)",
        "ROLLBACK",
        "INSERT INTO fk_rollback_rows (parent_id) VALUES (99)",
        "BEGIN",
        "ALTER TABLE fk_child_rows ADD CONSTRAINT fk_child_rows_parent_fk FOREIGN KEY (parent_id) REFERENCES fk_parent_rows (id)",
        "COMMIT",
        "INSERT INTO fk_child_rows (id, parent_id) VALUES (3, 99)",
        "UPDATE fk_child_rows SET parent_id = 99 WHERE id = 1",
        "INSERT INTO fk_child_rows (id, parent_id) VALUES (4, NULL)",
        "DELETE FROM fk_parent_rows WHERE id = 1",
        "UPDATE fk_parent_rows SET id = 2 WHERE id = 1",
        "DROP TABLE fk_parent_rows",
        "ALTER TABLE fk_child_rows DROP CONSTRAINT fk_child_rows_parent_fk",
        "DELETE FROM fk_parent_rows WHERE id = 1",
        "INSERT INTO fk_child_rows (id, parent_id) VALUES (5, 99)",
        "SELECT * FROM fk_child_rows",
        "INSERT INTO fk_inline_child_rows (id, parent_id) VALUES (2, 99)",
        "DELETE FROM fk_parent_rows WHERE id = 1",
        "ALTER TABLE fk_inline_child_rows DROP CONSTRAINT fk_inline_child_rows_parent_id_fkey",
        "DELETE FROM fk_parent_rows WHERE id = 1",
        "INSERT INTO fk_inline_child_rows (id, parent_id) VALUES (3, 99)",
        "SELECT * FROM fk_inline_child_rows",
        "UPDATE cascade_parent_rows SET id = 11 WHERE id = 1",
        "SELECT * FROM cascade_child_rows",
        "SELECT * FROM cascade_alter_rows",
        "SELECT * FROM cascade_grandchild_rows",
        "UPDATE cascade_child_rows SET id = 12 WHERE id = 10",
        "SELECT * FROM cascade_grandchild_rows",
        "BEGIN",
        "DELETE FROM cascade_parent_rows WHERE id = 11",
        "SELECT * FROM cascade_grandchild_rows",
        "ROLLBACK",
        "SELECT * FROM cascade_parent_rows",
        "DELETE FROM cascade_parent_rows WHERE id = 11",
        "SELECT * FROM cascade_child_rows",
        "SELECT * FROM cascade_alter_rows",
        "SELECT * FROM cascade_grandchild_rows",
        "UPDATE cascade_self_rows SET id = 10 WHERE id = 1",
        "SELECT * FROM cascade_self_rows",
        "DELETE FROM cascade_self_rows WHERE id = 10",
        "SELECT * FROM cascade_self_rows",
        "DELETE FROM cascade_parent_rows WHERE id = 2",
        "SELECT * FROM cascade_parent_rows",
        "SELECT * FROM cascade_child_rows",
        "DELETE FROM cascade_audit_rows WHERE parent_id = 2",
        "DELETE FROM cascade_parent_rows WHERE id = 2",
        "SELECT * FROM cascade_child_rows",
        "SELECT * FROM cascade_grandchild_rows",
        "BEGIN",
        "ALTER TABLE txn_ddl_rows ADD COLUMN active boolean NOT NULL DEFAULT false",
        "SELECT * FROM txn_ddl_rows",
        "ALTER TABLE txn_ddl_rows ADD COLUMN IF NOT EXISTS active boolean DEFAULT true",
        "COMMIT",
        "SELECT * FROM txn_ddl_rows",
        "INSERT INTO txn_ddl_rows (id) VALUES (8)",
        "SELECT * FROM txn_ddl_rows",
        "BEGIN",
        "ALTER TABLE txn_ddl_rows ADD COLUMN code text UNIQUE",
        "SELECT * FROM txn_ddl_rows",
        "COMMIT",
        "INSERT INTO txn_ddl_rows (id, code) VALUES (9, 'unique')",
        "SELECT * FROM txn_ddl_rows",
        "BEGIN",
        "ALTER TABLE txn_ddl_rows ADD COLUMN primary_code text PRIMARY KEY",
        "ROLLBACK",
        "SELECT * FROM txn_ddl_rows",
        "BEGIN",
        "ALTER TABLE txn_ddl_rows ADD COLUMN note text DEFAULT 'new'",
        "ROLLBACK",
        "SELECT * FROM txn_ddl_rows",
        "BEGIN",
        "DROP TABLE txn_ddl_rows",
        "ROLLBACK",
        "SELECT * FROM txn_ddl_rows",
        "BEGIN",
        "DROP TABLE txn_ddl_rows",
        "COMMIT",
        "BEGIN",
        "UPDATE tx_rows SET value = NULL WHERE id = 2",
        "SELECT * FROM tx_rows",
        "ROLLBACK",
        "SELECT * FROM tx_rows",
        "BEGIN",
        "UPDATE tx_rows SET value = NULL WHERE id = 2",
        "COMMIT",
        "SELECT * FROM tx_rows",
        "BEGIN",
        "DELETE FROM tx_rows WHERE id = 2",
        "COMMIT",
        "SELECT * FROM tx_rows",
        "BEGIN",
        "INSERT INTO tx_rows (id, value) VALUES (3, 'uncommitted')",
        "<DISCONNECT>",
        "SELECT * FROM tx_rows",
    ]
    sequence.extend(args.append_query)
    with tempfile.TemporaryDirectory(prefix="qdb-pgwire-session-diff-") as temp:
        temp_root = Path(temp)
        sal_root, rust_root = temp_root / "sal-data", temp_root / "rust-data"
        shutil.copytree(root, sal_root)
        shutil.copytree(root, rust_root)
        sal_port, rust_port, http_port = free_port(), free_port(), free_port()
        sal = run_engine(
            [args.sal_bin, "pg-server", str(sal_root), str(sal_port)],
            sal_port,
            "SAL",
            setup,
            sequence,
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
            setup,
            sequence,
        )
    matches = sal == rust
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            {
                "setup_sql": setup,
                "queries_in_order_on_one_connection": sequence,
                "fixture": str(root),
                "sal_commit": args.sal_commit,
                "rust_commit": args.rust_commit,
                "exact_packet_match_per_query": [a == b for a, b in zip(sal, rust)],
                "exact_packet_match": matches,
                "sal_packets": encode_sequence(sal),
                "rust_packets": encode_sequence(rust),
            },
            indent=2,
        )
        + "\n"
    )
    print(json.dumps({"exact_packet_match": matches, "queries": len(sequence)}))
    if not matches:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
