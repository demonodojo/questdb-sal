#!/usr/bin/env python3
"""Run the Seawater blog migration task against the SAL PGWire server."""

import argparse
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path


PROBE = '''import "seawater/migrate.sal"
import "seawater/model.sal"
import "app/models/post.sal"
import "pgsal/pg.sal"
import "io/io.sal"

fn main() -> Int ! io, alloc
    db = Db.new()
    first = db_migrate(&mut db, &"db/migrate")
    if first != 1
        Fd.new(2).write_str(&("first migrate=" + first.to_str() + " error=" + db_last_error(&db)))
        return 1
    second = db_migrate(&mut db, &"db/migrate")
    if second != 0
        Fd.new(2).write_str(&("second migrate=" + second.to_str() + " error=" + db_last_error(&db)))
        return 2
    params = List.new[String]()
    params.push(d"001")
    found = db_scalar_p(&mut db, &"SELECT 1 FROM schema_migrations WHERE version = $1", &params)
    if found.eq(&"1") == 0
        Fd.new(2).write_str(&("ledger lookup=" + found + " error=" + db_last_error(&db)))
        return 3
    posts = db_query(&mut db, &"SELECT * FROM posts")
    if pg_ok(&posts) == 0 || pg_rows(&posts) != 0 || pg_cols(&posts) != 4
        Fd.new(2).write_str(&pg_error(&posts))
        return 4
    attrs = Kv.new()
    attrs.set(&"title", d"First post")
    attrs.set(&"body", d"from Seawater")
    candidate = Post.build(&attrs)
    saved = candidate.save(&mut db)
    if saved.id() != 1 || saved.title.eq(&d"First post") == 0 || saved.body.eq(&d"from Seawater") == 0
        Fd.new(2).write_str(&("Post.save create id=" + saved.id().to_str() + " error=" + db_last_error(&db)))
        return 8
    saved.title = d"O'Reilly cafe"
    updated = saved.save(&mut db)
    if updated.id() != 1 || updated.title.eq(&d"O'Reilly cafe") == 0
        Fd.new(2).write_str(&("Post.save update id=" + updated.id().to_str() + " error=" + db_last_error(&db)))
        return 9
    found_post = Post.find(&mut db, 1)
    if found_post.id() != 1 || found_post.title.eq(&d"O'Reilly cafe") == 0
        Fd.new(2).write_str(&("Post.find id=" + found_post.id().to_str() + " title=" + found_post.title + " error=" + db_last_error(&db)))
        return 11
    all_posts = Post.all(&mut db)
    if all_posts.index_of(&d"O'Reilly cafe") < 0
        Fd.new(2).write_str(&("Post.all=" + all_posts + " error=" + db_last_error(&db)))
        return 12
    filtered_posts = model_where(&mut db, &"posts", &"title", &d"O'Reilly cafe", &"id DESC")
    if filtered_posts.index_of(&d"O'Reilly cafe") < 0
        Fd.new(2).write_str(&("model_where=" + filtered_posts + " error=" + db_last_error(&db)))
        return 13
    missing_post = Post.find(&mut db, 999)
    if missing_post.id() != 0
        Fd.new(2).write_str(&("Post.find missing id=" + missing_post.id().to_str()))
        return 14
    removed = updated.destroy(&mut db)
    remaining_posts = db_query(&mut db, &"SELECT * FROM posts")
    if removed != 1 || pg_ok(&remaining_posts) == 0 || pg_rows(&remaining_posts) != 0
        Fd.new(2).write_str(&("model_delete affected=" + removed.to_str() + " rows=" + pg_rows(&remaining_posts).to_str() + " error=" + pg_error(&remaining_posts)))
        return 10
    empty_posts = Post.all(&mut db)
    if empty_posts.eq(&d"[]") == 0
        Fd.new(2).write_str(&("Post.all empty=" + empty_posts + " error=" + db_last_error(&db)))
        return 15
    empty_filter = model_where(&mut db, &"posts", &"title", &d"missing", &"id DESC")
    if empty_filter.eq(&d"[]") == 0
        Fd.new(2).write_str(&("model_where empty=" + empty_filter + " error=" + db_last_error(&db)))
        return 16
    defaults_insert = db_query(&mut db, &"INSERT INTO posts (title) VALUES ('defaults')")
    if pg_ok(&defaults_insert) == 0
        Fd.new(2).write_str(&("INSERT default error=" + pg_error(&defaults_insert)))
        return 17
    defaults_row = db_query(&mut db, &"SELECT * FROM posts")
    if pg_ok(&defaults_row) == 0 || pg_rows(&defaults_row) != 1 || pg_get(&defaults_row, 0, 2).len() != 0 || pg_is_null(&defaults_row, 0, 2) != 0 || pg_is_null(&defaults_row, 0, 3) != 0
        Fd.new(2).write_str(&("insert defaults row error=" + pg_error(&defaults_row)))
        return 18
    null_insert = db_query(&mut db, &"INSERT INTO posts (body) VALUES ('missing title')")
    if pg_ok(&null_insert) != 0 || pg_error(&null_insert).index_of(&d"null value in column \\"title\\" of relation \\"posts\\" violates not-null constraint") < 0
        Fd.new(2).write_str(&("NOT NULL insert was not rejected: " + pg_error(&null_insert)))
        return 19
    explicit_null_default = db_query(&mut db, &"INSERT INTO posts (title, body) VALUES ('explicit null', NULL)")
    if pg_ok(&explicit_null_default) != 0 || pg_error(&explicit_null_default).index_of(&d"null value in column \\"body\\" of relation \\"posts\\" violates not-null constraint") < 0
        Fd.new(2).write_str(&("explicit NULL did not bypass DEFAULT: " + pg_error(&explicit_null_default)))
        return 21
    null_update = db_query(&mut db, &"UPDATE posts SET title = NULL WHERE id = 1")
    if pg_ok(&null_update) != 0 || pg_error(&null_update).index_of(&d"null value in column \\"title\\" of relation \\"posts\\" violates not-null constraint") < 0
        Fd.new(2).write_str(&("NOT NULL update was not rejected: " + pg_error(&null_update)))
        return 20
    rolled_back = db_rollback(&mut db, &"db/migrate")
    if rolled_back != 1
        Fd.new(2).write_str(&("rollback=" + rolled_back.to_str() + " error=" + db_last_error(&db)))
        return 5
    posts_after = db_query(&mut db, &"SELECT * FROM posts")
    if pg_ok(&posts_after) != 0
        return 6
    ledger_after = db_scalar_p(&mut db, &"SELECT 1 FROM schema_migrations WHERE version = $1", &params)
    if ledger_after.len() != 0
        return 7
    db_disconnect(&mut db)
    Fd.new(1).write_str(&"Seawater Post CRUD + db_migrate/db_rollback: PASS")
    0
'''


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--server-bin", required=True)
    parser.add_argument("--sal-bin", default="../sal/target/debug/sal")
    parser.add_argument("--fixture", default="tests/fixtures/h1")
    parser.add_argument("--migrations", default="../seawater/examples/blog/db/migrate")
    parser.add_argument("--record-demo", action="store_true", help="also run the Seawater blog Record/Query demo")
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    sal_bin = Path(args.sal_bin)
    if not sal_bin.is_absolute():
        sal_bin = (repo / sal_bin).resolve()
    standard_bin = sal_bin.parent / "standard"
    server_bin = Path(args.server_bin).resolve()
    fixture = Path(args.fixture)
    if not fixture.is_absolute():
        fixture = repo / fixture
    migrations = Path(args.migrations)
    if not migrations.is_absolute():
        migrations = (repo / migrations).resolve()
    salkit = (repo.parent / "salkit").resolve()
    pgsal = (repo.parent / "pgsal").resolve()
    seawater = (repo.parent / "seawater").resolve()

    with tempfile.TemporaryDirectory(prefix="qdb-seawater-migrations-") as temp:
        root = Path(temp)
        data = root / "data"
        shutil.copytree(fixture, data)
        project = root / "probe"
        (project / "db").mkdir(parents=True)
        (project / "app" / "models").mkdir(parents=True)
        shutil.copy2(seawater / "examples" / "blog" / "app" / "models" / "post.sal", project / "app" / "models" / "post.sal")
        shutil.copytree(migrations, project / "db" / "migrate")
        (project / "Sal.toml").write_text(
            '[package]\nname = "seawater-migrate-probe"\nversion = "0.1.0"\n\n'
            '[dependencies]\nio = { std = "io" }\nreflect = { std = "reflect" }\n'
            f'salkit = {{ path = "{salkit}" }}\n'
            f'pgsal = {{ path = "{pgsal}" }}\n'
            f'seawater = {{ path = "{seawater}" }}\n'
        )
        probe = project / "main.sal"
        probe.write_text(PROBE)
        subprocess.run([str(sal_bin), "install"], cwd=project, check=True)
        subprocess.run([str(sal_bin), "check", str(probe)], cwd=project, check=True)
        subprocess.run([str(standard_bin), "check", str(probe)], cwd=project, check=True)
        executable = project / "migrate-probe"
        subprocess.run([str(sal_bin), "build", str(probe), "-o", str(executable)], cwd=project, check=True)
        record_demo = project / "record-demo"
        if args.record_demo:
            record_demo_source = seawater / "examples" / "blog" / "tasks" / "record_demo.sal"
            subprocess.run([str(sal_bin), "check", str(record_demo_source)], cwd=project, check=True)
            subprocess.run([str(sal_bin), "build", str(record_demo_source), "-o", str(record_demo)], cwd=project, check=True)

        port = free_port()
        server = subprocess.Popen(
            [str(server_bin), "pg-server", str(data), str(port)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        try:
            deadline = time.monotonic() + 8
            while True:
                if server.poll() is not None:
                    raise RuntimeError(server.stderr.read().decode(errors="replace"))
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                        break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise RuntimeError("PGWire listener did not start")
                    time.sleep(0.025)
            env = os.environ.copy()
            env.update(DB_HOST="127.0.0.1", DB_PORT=str(port), DB_USER="postgres", DB_PASSWORD="postgres", DB_NAME="postgres")
            subprocess.run([str(executable)], cwd=project, env=env, check=True)
            if args.record_demo:
                demo = subprocess.run([str(record_demo)], cwd=project, env=env, check=True, capture_output=True, text=True)
                lines = demo.stdout.splitlines()
                required = [
                    "2 save=1 id=1",
                    "4 save=1 id=2",
                    "5 find persisted=1 cambios=0",
                    "6 cambios=1 save=1 title=Primero editado",
                    "7 no existe persisted=0",
                    '8 has_many=[{"id":1,"article_id":1,"body":"uno"},{"id":2,"article_id":1,"body":"dos"}]',
                    "9 belongs_to=Primero editado",
                    "10 count=2 where=1",
                    '11 pluck=["Primero editado","Segundo"]',
                    '12 with_many={"id":1,"title":"Primero editado"',
                    "13 update_all=2",
                    "14 publicados=2",
                    '15 page=[{"id":2,"title":"Segundo"',
                    "16 en tx: count=1",
                    "17 tras rollback: count=2",
                    "18 destroy=1 delete_all=2",
                ]
                missing = [prefix for prefix in required if not any(line.startswith(prefix) for line in lines)]
                if missing:
                    raise RuntimeError(f"Seawater record_demo missed CRUD results {missing}:\n{demo.stdout}")
                known_model_gaps = [
                    "1 invalido save=0 errores=0",
                    "3 slug duplicado save=1 err=",
                ]
                observed_gaps = [prefix for prefix in known_model_gaps if any(line.startswith(prefix) for line in lines)]
                if len(observed_gaps) != len(known_model_gaps):
                    raise RuntimeError(f"Seawater model-validation output changed; inspect it before updating the harness:\n{demo.stdout}")
                print("Seawater blog Record/Query CRUD: PASS")
                print("Known Seawater model-validation gaps observed: presence/unique validation (outside questdb-sal)")
        finally:
            server.terminate()
            try:
                server.wait(timeout=3)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
            server_error = server.stderr.read().decode(errors="replace")
            if server.returncode not in (0, -15) or server_error:
                print("server stderr:", server_error)


if __name__ == "__main__":
    main()
