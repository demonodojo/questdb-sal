#!/usr/bin/env python3
"""Exercise HTTP ALTER TABLE ADD COLUMN, backfill, defaults and rejection."""

import json
import argparse
import shutil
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--server-bin", required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="qdb-sal-http-alter-") as temp:
        root = Path(temp)
        data_dir = root / "data"
        fixture = Path("tests/fixtures/h1").resolve()
        shutil.copytree(fixture, data_dir)
        port = free_port()
        process = subprocess.Popen(
            [args.server_bin, "server", str(data_dir), str(port)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        base = f"http://127.0.0.1:{port}"

        def query(sql):
            url = base + "/exec?" + urllib.parse.urlencode({"query": sql})
            try:
                with urllib.request.urlopen(url, timeout=5) as response:
                    return response.status, json.loads(response.read())
            except urllib.error.HTTPError as error:
                return error.code, json.loads(error.read())

        try:
            deadline = time.monotonic() + 10
            while True:
                if process.poll() is not None:
                    raise RuntimeError(process.stderr.read().decode(errors="replace"))
                try:
                    with urllib.request.urlopen(base + "/health", timeout=0.2):
                        break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise RuntimeError("SAL HTTP server did not start")
                    time.sleep(0.025)

            assert query("CREATE TABLE alter_http_probe (id int, title text)")[0] == 200
            assert query("INSERT INTO alter_http_probe (id, title) VALUES (4, 'Ada')")[0] == 200
            assert query(
                "ALTER TABLE alter_http_probe ADD COLUMN active boolean NOT NULL DEFAULT false"
            )[0] == 200
            status, result = query("SELECT * FROM alter_http_probe")
            assert status == 200 and [column["name"] for column in result["columns"]] == ["id", "title", "active"], result
            assert result["dataset"] == [[4, "Ada", False]], result
            assert query(
                "ALTER TABLE alter_http_probe ADD COLUMN IF NOT EXISTS active boolean DEFAULT true"
            )[0] == 200
            assert query(
                "ALTER TABLE alter_http_probe ADD COLUMN required text NOT NULL"
            )[0] == 400
            assert query("INSERT INTO alter_http_probe (id, title) VALUES (5, 'Grace')")[0] == 200
            status, result = query("SELECT * FROM alter_http_probe")
            assert status == 200 and result["dataset"] == [[4, "Ada", False], [5, "Grace", False]], result
            assert query("ALTER TABLE alter_http_probe ADD COLUMN slug text UNIQUE")[0] == 200
            assert query(
                "INSERT INTO alter_http_probe (id, title, slug) VALUES (6, 'Katherine', 'same')"
            )[0] == 200
            assert query(
                "INSERT INTO alter_http_probe (id, title, slug) VALUES (7, 'Dorothy', 'same')"
            )[0] == 400
            assert query(
                "ALTER TABLE alter_http_probe ADD COLUMN repeated text UNIQUE DEFAULT 'duplicate'"
            )[0] == 400
            status, result = query("SELECT * FROM alter_http_probe")
            assert status == 200 and len(result["columns"]) == 4 and len(result["dataset"]) == 3, result
            assert query("CREATE TABLE alter_http_named (id int, code text)")[0] == 200
            assert query("INSERT INTO alter_http_named (id, code) VALUES (1, 'one')")[0] == 200
            assert query("INSERT INTO alter_http_named (id, code) VALUES (2, 'two')")[0] == 200
            assert query("ALTER TABLE alter_http_named ADD CONSTRAINT alter_http_named_code_key UNIQUE (code)")[0] == 200
            assert query("INSERT INTO alter_http_named (id, code) VALUES (3, 'one')")[0] == 400
            assert query("INSERT INTO alter_http_named (id, code) VALUES (4, 'four')")[0] == 200
            assert query("CREATE TABLE alter_http_named_bad (code text)")[0] == 200
            assert query("INSERT INTO alter_http_named_bad (code) VALUES ('same')")[0] == 200
            assert query("INSERT INTO alter_http_named_bad (code) VALUES ('same')")[0] == 200
            assert query("ALTER TABLE alter_http_named_bad ADD CONSTRAINT alter_http_named_bad_code_key UNIQUE (code)")[0] == 400
            assert query("CREATE TABLE alter_http_fk_parent (id int PRIMARY KEY)")[0] == 200
            assert query("INSERT INTO alter_http_fk_parent (id) VALUES (1)")[0] == 200
            assert query("CREATE TABLE alter_http_fk_child (parent_id int REFERENCES alter_http_fk_parent(id))")[0] == 200
            assert query("INSERT INTO alter_http_fk_child (parent_id) VALUES (1)")[0] == 200
            assert query("INSERT INTO alter_http_fk_child (parent_id) VALUES (9)")[0] == 400
            assert query("DELETE FROM alter_http_fk_parent WHERE id = 1")[0] == 400
            assert query("ALTER TABLE alter_http_fk_child DROP CONSTRAINT alter_http_fk_child_parent_id_fkey")[0] == 200
            assert query("DELETE FROM alter_http_fk_parent WHERE id = 1")[0] == 200
            print("HTTP ALTER COLUMN backfill/default/constraints/error checks: PASS")
        finally:
            process.terminate()
            process.wait(timeout=3)


if __name__ == "__main__":
    main()
