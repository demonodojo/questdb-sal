#!/usr/bin/env python3
"""Run simple and extended queries through the sibling pgsal client."""

import argparse
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path


CLIENT = '''import "pgsal/pg.sal"
import "io/io.sal"

fn check_result(r: &PgResult) -> Int
    if pg_ok(r) == 0
        return 1
    if pg_rows(r) != 4
        return 2
    if pg_cols(r) != 13
        return 3
    if pg_col_name(r, 0).eq(&"ts") == 0 || pg_col_name(r, 9).eq(&"note") == 0
        return 2
    if pg_is_null(r, 1, 9) != 1 || pg_get(r, 0, 10).eq(&"madrid") == 0
        return 3
    if pg_get(r, 3, 11).eq(&"0123456789ABCDEF") == 0
        return 4
    0

fn main() -> Int ! io, alloc
    c = pg_connect(&"127.0.0.1", PORT, &"postgres", &"", &"postgres")
    if pg_conn_ok(&c) == 0
        return 1
    implicit_drop = pg_query(&c, &"DROP TABLE IF EXISTS implicit_batch_missing_a; DROP TABLE IF EXISTS implicit_batch_missing_b")
    implicit_create = pg_query(&c, &"CREATE TABLE implicit_batch_rows (id int PRIMARY KEY)")
    implicit_insert = pg_query(&c, &"INSERT INTO implicit_batch_rows VALUES (1); INSERT INTO implicit_batch_rows VALUES (2)")
    implicit_before_failure = pg_query(&c, &"SELECT * FROM implicit_batch_rows")
    implicit_failure = pg_query(&c, &"INSERT INTO implicit_batch_rows VALUES (3); INSERT INTO implicit_batch_rows VALUES (1); INSERT INTO implicit_batch_rows VALUES (4)")
    implicit_after_failure = pg_query(&c, &"SELECT * FROM implicit_batch_rows")
    implicit_cleanup = pg_query(&c, &"DROP TABLE IF EXISTS implicit_batch_rows; DROP TABLE IF EXISTS implicit_batch_missing_b")
    if pg_ok(&implicit_drop) == 0 || pg_ok(&implicit_create) == 0 || pg_ok(&implicit_insert) == 0 || pg_ok(&implicit_before_failure) == 0 || pg_rows(&implicit_before_failure) != 2 || pg_ok(&implicit_failure) != 0 || pg_ok(&implicit_after_failure) == 0 || pg_rows(&implicit_after_failure) != 2 || pg_ok(&implicit_cleanup) == 0
        Fd.new(2).write_str(&("implicit batch: " + pg_error(&implicit_failure) + " / before=" + pg_rows(&implicit_before_failure).to_str() + " after=" + pg_rows(&implicit_after_failure).to_str()))
        return 2
    simple = pg_query(&c, &"SELECT * FROM sensors")
    if check_result(&simple) != 0
        Fd.new(2).write_str(&pg_error(&simple))
        return 10 + check_result(&simple)
    params = List.new[String]()
    extended = pg_query_params(&c, &"SELECT * FROM sensors", &params)
    if check_result(&extended) != 0
        return 20 + check_result(&extended)
    params.push(d"héllo")
    matched = pg_query_params(&c, &"SELECT 1 FROM sensors WHERE tag = $1", &params)
    if pg_ok(&matched) == 0 || pg_rows(&matched) != 1 || pg_cols(&matched) != 1 || pg_get(&matched, 0, 0).eq(&"1") == 0
        Fd.new(2).write_str(&pg_error(&matched))
        return 30
    missing = List.new[String]()
    missing.push(d"O'Reilly")
    unmatched = pg_query_params(&c, &"SELECT 1 FROM sensors WHERE tag = $1", &missing)
    if pg_ok(&unmatched) == 0 || pg_rows(&unmatched) != 0 || pg_cols(&unmatched) != 1
        return 31
    empty = List.new[String]()
    empty.push(d"")
    empty_match = pg_query_params(&c, &"SELECT 1 FROM sensors WHERE tag = $1", &empty)
    if pg_ok(&empty_match) == 0 || pg_rows(&empty_match) != 0 || pg_cols(&empty_match) != 1
        Fd.new(2).write_str(&("empty param result rows=" + pg_rows(&empty_match).to_str() + " cols=" + pg_cols(&empty_match).to_str() + " " + pg_error(&empty_match)))
        return 32
    migration_batch = pg_query(&c, &"BEGIN; CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now()); INSERT INTO schema_migrations (version) VALUES ('00;1'); COMMIT")
    if pg_ok(&migration_batch) == 0
        Fd.new(2).write_str(&pg_error(&migration_batch))
        return 40
    serial_table = pg_query(&c, &"CREATE TABLE seawater_serial (id bigserial PRIMARY KEY)")
    if pg_ok(&serial_table) == 0
        return 55
    serial_insert = pg_query(&c, &"INSERT INTO seawater_serial DEFAULT VALUES")
    if pg_ok(&serial_insert) == 0
        Fd.new(2).write_str(&pg_error(&serial_insert))
        return 56
    serial_row = pg_query(&c, &"SELECT * FROM seawater_serial")
    if pg_ok(&serial_row) == 0 || pg_rows(&serial_row) != 1 || pg_get(&serial_row, 0, 0).eq(&"1") == 0
        return 57
    seawater_find_params = List.new[String]()
    seawater_find_params.push(d"1")
    seawater_find = pg_query_params(&c, &"SELECT to_jsonb(t)::text FROM (SELECT t.* FROM \\"seawater_serial\\" t WHERE t.\\"id\\" = $1 LIMIT 1) t", &seawater_find_params)
    if pg_ok(&seawater_find) == 0 || pg_rows(&seawater_find) != 1 || pg_get(&seawater_find, 0, 0).index_of(&d"id") < 0
        Fd.new(2).write_str(&("Seawater find wrapper: " + pg_error(&seawater_find)))
        return 58
    seawater_missing_params = List.new[String]()
    seawater_missing_params.push(d"999")
    seawater_missing = pg_query_params(&c, &"SELECT to_jsonb(t)::text FROM (SELECT t.* FROM \\"seawater_serial\\" t WHERE t.\\"id\\" = $1 LIMIT 1) t", &seawater_missing_params)
    if pg_ok(&seawater_missing) == 0 || pg_rows(&seawater_missing) != 0
        Fd.new(2).write_str(&("Seawater missing find wrapper: " + pg_error(&seawater_missing)))
        return 59
    seawater_update_table = pg_query(&c, &"CREATE TABLE seawater_record_update (id bigserial PRIMARY KEY, title text NOT NULL, updated_at timestamptz NOT NULL DEFAULT now())")
    seawater_update_insert = pg_query(&c, &"INSERT INTO seawater_record_update (title) VALUES ('before')")
    seawater_update = pg_query(&c, &"WITH w AS (UPDATE seawater_record_update SET title = 'changed', updated_at = now() WHERE id = 1 RETURNING *) SELECT to_jsonb(w)::text FROM w")
    seawater_update_rows = pg_query(&c, &"SELECT * FROM seawater_record_update")
    seawater_update_missing = pg_query(&c, &"WITH w AS (UPDATE seawater_record_update SET title = 'missing', updated_at = now() WHERE id = 999 RETURNING *) SELECT to_jsonb(w)::text FROM w")
    if pg_ok(&seawater_update_table) == 0 || pg_ok(&seawater_update_insert) == 0 || pg_ok(&seawater_update) == 0 || pg_rows(&seawater_update) != 1 || pg_get(&seawater_update, 0, 0).index_of(&d"changed") < 0 || pg_ok(&seawater_update_rows) == 0 || pg_rows(&seawater_update_rows) != 1 || pg_get(&seawater_update_rows, 0, 1).eq(&"changed") == 0 || pg_get(&seawater_update_rows, 0, 2).len() == 0 || pg_ok(&seawater_update_missing) == 0 || pg_rows(&seawater_update_missing) != 0
        Fd.new(2).write_str(&("Seawater UPDATE RETURNING: " + pg_error(&seawater_update)))
        return 60
    seawater_delete_table = pg_query(&c, &"CREATE TABLE seawater_record_delete (id bigserial PRIMARY KEY, title text NOT NULL)")
    seawater_delete_insert = pg_query(&c, &"INSERT INTO seawater_record_delete (title) VALUES ('deleted'), ('kept')")
    seawater_delete = pg_query(&c, &"WITH w AS (DELETE FROM seawater_record_delete WHERE id = 1 RETURNING *) SELECT to_jsonb(w)::text FROM w")
    seawater_delete_missing_params = List.new[String]()
    seawater_delete_missing_params.push(d"999")
    seawater_delete_missing = pg_query_params(&c, &"WITH w AS (DELETE FROM seawater_record_delete WHERE id = $1 RETURNING *) SELECT to_jsonb(w)::text FROM w", &seawater_delete_missing_params)
    seawater_delete_rows = pg_query(&c, &"SELECT * FROM seawater_record_delete")
    if pg_ok(&seawater_delete_table) == 0 || pg_ok(&seawater_delete_insert) == 0 || pg_ok(&seawater_delete) == 0 || pg_rows(&seawater_delete) != 1 || pg_get(&seawater_delete, 0, 0).index_of(&d"deleted") < 0 || pg_ok(&seawater_delete_missing) == 0 || pg_rows(&seawater_delete_missing) != 0 || pg_ok(&seawater_delete_rows) == 0 || pg_rows(&seawater_delete_rows) != 1 || pg_get(&seawater_delete_rows, 0, 1).eq(&"kept") == 0
        Fd.new(2).write_str(&("Seawater DELETE RETURNING: " + pg_error(&seawater_delete) + " missing=" + pg_error(&seawater_delete_missing)))
        return 64
    direct_delete_table = pg_query(&c, &"CREATE TABLE direct_delete_returning (id int, value text)")
    direct_delete_seed = pg_query(&c, &"INSERT INTO direct_delete_returning VALUES (1, 'one'), (2, 'two'), (3, 'three')")
    direct_delete = pg_query(&c, &"DELETE FROM direct_delete_returning WHERE id < 3 RETURNING *")
    direct_delete_remaining = pg_query(&c, &"SELECT * FROM direct_delete_returning")
    if pg_ok(&direct_delete_table) == 0 || pg_ok(&direct_delete_seed) == 0 || pg_ok(&direct_delete) == 0 || pg_rows(&direct_delete) != 2 || pg_get(&direct_delete, 0, 0).eq(&"1") == 0 || pg_get(&direct_delete, 0, 1).eq(&"one") == 0 || pg_get(&direct_delete, 1, 0).eq(&"2") == 0 || pg_get(&direct_delete, 1, 1).eq(&"two") == 0 || pg_affected(&direct_delete) != 2 || pg_ok(&direct_delete_remaining) == 0 || pg_rows(&direct_delete_remaining) != 1 || pg_get(&direct_delete_remaining, 0, 0).eq(&"3") == 0
        Fd.new(2).write_str(&("DELETE RETURNING multi-row: " + pg_error(&direct_delete) + " rows=" + pg_rows(&direct_delete).to_str()))
        return 65
    direct_delete_begin = pg_query(&c, &"BEGIN")
    direct_delete_extended_params = List.new[String]()
    direct_delete_extended_params.push(d"3")
    direct_delete_extended = pg_query_params(&c, &"DELETE FROM direct_delete_returning WHERE id = $1 RETURNING *", &direct_delete_extended_params)
    direct_delete_rollback = pg_query(&c, &"ROLLBACK")
    direct_delete_restored = pg_query(&c, &"SELECT * FROM direct_delete_returning")
    direct_delete_missing_params = List.new[String]()
    direct_delete_missing_params.push(d"999")
    direct_delete_missing = pg_query_params(&c, &"DELETE FROM direct_delete_returning WHERE id = $1 RETURNING *", &direct_delete_missing_params)
    if pg_ok(&direct_delete_begin) == 0 || pg_ok(&direct_delete_extended) == 0 || pg_rows(&direct_delete_extended) != 1 || pg_get(&direct_delete_extended, 0, 1).eq(&"three") == 0 || pg_ok(&direct_delete_rollback) == 0 || pg_ok(&direct_delete_restored) == 0 || pg_rows(&direct_delete_restored) != 1 || pg_ok(&direct_delete_missing) == 0 || pg_rows(&direct_delete_missing) != 0
        Fd.new(2).write_str(&("DELETE RETURNING extended/rollback: " + pg_error(&direct_delete_extended) + " rollback=" + pg_error(&direct_delete_rollback)))
        return 66
    returning_parent_table = pg_query(&c, &"CREATE TABLE returning_parent (id int PRIMARY KEY)")
    returning_child_table = pg_query(&c, &"CREATE TABLE returning_child (id int, parent_id int REFERENCES returning_parent(id))")
    returning_parent_seed = pg_query(&c, &"INSERT INTO returning_parent VALUES (1)")
    returning_child_seed = pg_query(&c, &"INSERT INTO returning_child VALUES (10, 1)")
    returning_restrict = pg_query(&c, &"DELETE FROM returning_parent WHERE id = 1 RETURNING *")
    returning_parent_after = pg_query(&c, &"SELECT * FROM returning_parent")
    if pg_ok(&returning_parent_table) == 0 || pg_ok(&returning_child_table) == 0 || pg_ok(&returning_parent_seed) == 0 || pg_ok(&returning_child_seed) == 0 || pg_ok(&returning_restrict) != 0 || pg_rows(&returning_restrict) != 0 || pg_ok(&returning_parent_after) == 0 || pg_rows(&returning_parent_after) != 1
        Fd.new(2).write_str(&("DELETE RETURNING constraint atomicity: " + pg_error(&returning_restrict)))
        return 67
    direct_update_table = pg_query(&c, &"CREATE TABLE direct_update_returning (id int, value text)")
    direct_update_seed = pg_query(&c, &"INSERT INTO direct_update_returning VALUES (1, 'one'), (2, 'two'), (3, 'three')")
    direct_update = pg_query(&c, &"UPDATE direct_update_returning SET id = 9, value = 'changed' WHERE id < 3 RETURNING *")
    direct_update_after = pg_query(&c, &"SELECT * FROM direct_update_returning")
    if pg_ok(&direct_update_table) == 0 || pg_ok(&direct_update_seed) == 0 || pg_ok(&direct_update) == 0 || pg_rows(&direct_update) != 2 || pg_get(&direct_update, 0, 0).eq(&"9") == 0 || pg_get(&direct_update, 0, 1).eq(&"changed") == 0 || pg_get(&direct_update, 1, 0).eq(&"9") == 0 || pg_get(&direct_update, 1, 1).eq(&"changed") == 0 || pg_affected(&direct_update) != 2 || pg_ok(&direct_update_after) == 0 || pg_get(&direct_update_after, 0, 1).eq(&"changed") == 0 || pg_get(&direct_update_after, 2, 1).eq(&"three") == 0
        Fd.new(2).write_str(&("UPDATE RETURNING multi-row: " + pg_error(&direct_update) + " rows=" + pg_rows(&direct_update).to_str()))
        return 68
    direct_update_params = List.new[String]()
    direct_update_params.push(d"9")
    direct_update_extended = pg_query_params(&c, &"UPDATE direct_update_returning SET id = 8, value = 'rolled' WHERE id = $1 RETURNING *", &direct_update_params)
    direct_update_begin = pg_query(&c, &"BEGIN")
    direct_update_txn_params = List.new[String]()
    direct_update_txn_params.push(d"8")
    direct_update_txn = pg_query_params(&c, &"UPDATE direct_update_returning SET id = 7, value = 'txn' WHERE id = $1 RETURNING *", &direct_update_txn_params)
    direct_update_rollback = pg_query(&c, &"ROLLBACK")
    direct_update_restored = pg_query(&c, &"SELECT * FROM direct_update_returning")
    direct_update_commit_begin = pg_query(&c, &"BEGIN")
    direct_update_commit_rows = pg_query(&c, &"UPDATE direct_update_returning SET value = 'committed' WHERE id = 8 RETURNING *")
    direct_update_commit = pg_query(&c, &"COMMIT")
    direct_update_committed = pg_query(&c, &"SELECT * FROM direct_update_returning")
    direct_update_batch_rollback = pg_query(&c, &"BEGIN; UPDATE direct_update_returning SET value = 'batch-rollback' WHERE id = 8 RETURNING *; ROLLBACK")
    direct_update_batch_rollback_state = pg_query(&c, &"SELECT * FROM direct_update_returning")
    direct_update_batch_commit = pg_query(&c, &"BEGIN; UPDATE direct_update_returning SET value = 'batch-commit' WHERE id = 8 RETURNING *; COMMIT")
    direct_update_batch_committed_state = pg_query(&c, &"SELECT * FROM direct_update_returning")
    direct_update_batch_chain = pg_query(&c, &"BEGIN; UPDATE direct_update_returning SET value = 'batch-chain' WHERE id = 8 RETURNING *; UPDATE direct_update_returning SET value = 'later' WHERE id = 9; SELECT * FROM direct_update_returning; COMMIT")
    direct_update_batch_chain_state = pg_query(&c, &"SELECT * FROM direct_update_returning")
    direct_update_batch_rollback_chain = pg_query(&c, &"BEGIN; UPDATE direct_update_returning SET value = 'rollback-chain' WHERE id = 8 RETURNING *; SELECT * FROM direct_update_returning; ROLLBACK")
    direct_update_batch_rollback_chain_state = pg_query(&c, &"SELECT * FROM direct_update_returning")
    direct_update_missing = pg_query(&c, &"UPDATE direct_update_returning SET value = 'missing' WHERE id = 999 RETURNING *")
    if pg_ok(&direct_update_extended) == 0 || pg_rows(&direct_update_extended) != 2 || pg_get(&direct_update_extended, 0, 0).eq(&"8") == 0 || pg_ok(&direct_update_begin) == 0 || pg_ok(&direct_update_txn) == 0 || pg_rows(&direct_update_txn) != 2 || pg_get(&direct_update_txn, 0, 0).eq(&"7") == 0 || pg_ok(&direct_update_rollback) == 0 || pg_ok(&direct_update_restored) == 0 || pg_get(&direct_update_restored, 0, 0).eq(&"8") == 0 || pg_get(&direct_update_restored, 0, 1).eq(&"rolled") == 0 || pg_ok(&direct_update_commit_begin) == 0 || pg_ok(&direct_update_commit_rows) == 0 || pg_rows(&direct_update_commit_rows) != 2 || pg_ok(&direct_update_commit) == 0 || pg_ok(&direct_update_committed) == 0 || pg_get(&direct_update_committed, 0, 1).eq(&"committed") == 0 || pg_ok(&direct_update_batch_rollback) == 0 || pg_ok(&direct_update_batch_rollback_state) == 0 || pg_get(&direct_update_batch_rollback_state, 0, 1).eq(&"committed") == 0 || pg_ok(&direct_update_batch_commit) == 0 || pg_ok(&direct_update_batch_committed_state) == 0 || pg_get(&direct_update_batch_committed_state, 0, 1).eq(&"batch-commit") == 0 || pg_ok(&direct_update_batch_chain) == 0 || pg_rows(&direct_update_batch_chain) != 5 || pg_ok(&direct_update_batch_chain_state) == 0 || pg_get(&direct_update_batch_chain_state, 0, 1).eq(&"batch-chain") == 0 || pg_ok(&direct_update_batch_rollback_chain) == 0 || pg_ok(&direct_update_batch_rollback_chain_state) == 0 || pg_get(&direct_update_batch_rollback_chain_state, 0, 1).eq(&"batch-chain") == 0 || pg_ok(&direct_update_missing) == 0 || pg_rows(&direct_update_missing) != 0
        Fd.new(2).write_str(&("UPDATE RETURNING transaction commit/rollback: ext=" + pg_error(&direct_update_extended) + " txn=" + pg_error(&direct_update_txn) + " commit_rows=" + pg_error(&direct_update_commit_rows) + " commit=" + pg_error(&direct_update_commit) + " batch_rollback=" + pg_error(&direct_update_batch_rollback) + " batch_commit=" + pg_error(&direct_update_batch_commit) + " batch_chain=" + pg_error(&direct_update_batch_chain) + " batch_rollback_chain=" + pg_error(&direct_update_batch_rollback_chain) + " missing=" + pg_error(&direct_update_missing)))
        return 69
    partial_returning_table = pg_query(&c, &"CREATE TABLE partial_returning_rows (id int, value text, extra text)")
    partial_returning_seed = pg_query(&c, &"INSERT INTO partial_returning_rows VALUES (1, 'one', 'uno'), (2, 'two', 'dos')")
    partial_returning_update = pg_query(&c, &"UPDATE partial_returning_rows SET value = 'changed' WHERE id < 3 RETURNING extra, id")
    partial_returning_params = List.new[String]()
    partial_returning_params.push(d"2")
    partial_returning_extended = pg_query_params(&c, &"UPDATE partial_returning_rows SET extra = 'extended' WHERE id = $1 RETURNING value, extra", &partial_returning_params)
    partial_returning_missing = pg_query(&c, &"UPDATE partial_returning_rows SET value = 'must-not-write' WHERE id = 1 RETURNING missing")
    partial_returning_missing_extended_params = List.new[String]()
    partial_returning_missing_extended_params.push(d"1")
    partial_returning_missing_extended = pg_query_params(&c, &"UPDATE partial_returning_rows SET value = 'must-not-write' WHERE id = $1 RETURNING missing", &partial_returning_missing_extended_params)
    partial_returning_txn_begin = pg_query(&c, &"BEGIN")
    partial_returning_txn_params = List.new[String]()
    partial_returning_txn_params.push(d"2")
    partial_returning_txn_update = pg_query_params(&c, &"UPDATE partial_returning_rows SET extra = 'rolled' WHERE id = $1 RETURNING id, extra", &partial_returning_txn_params)
    partial_returning_txn_rollback = pg_query(&c, &"ROLLBACK")
    partial_returning_txn_verify = pg_query(&c, &"SELECT * FROM partial_returning_rows")
    partial_returning_batch = pg_query(&c, &"BEGIN; UPDATE partial_returning_rows SET value = 'batch' WHERE id = 2 RETURNING extra, id; COMMIT")
    partial_returning_batch_verify = pg_query(&c, &"SELECT * FROM partial_returning_rows")
    partial_returning_verify = pg_query(&c, &"SELECT * FROM partial_returning_rows")
    partial_returning_delete = pg_query(&c, &"DELETE FROM partial_returning_rows WHERE id = 1 RETURNING extra, id")
    partial_returning_delete_verify = pg_query(&c, &"SELECT * FROM partial_returning_rows")
    if pg_ok(&partial_returning_table) == 0 || pg_ok(&partial_returning_seed) == 0 || pg_ok(&partial_returning_update) == 0 || pg_rows(&partial_returning_update) != 2 || pg_cols(&partial_returning_update) != 2 || pg_col_name(&partial_returning_update, 0).eq(&"extra") == 0 || pg_col_name(&partial_returning_update, 1).eq(&"id") == 0 || pg_get(&partial_returning_update, 0, 0).eq(&"uno") == 0 || pg_get(&partial_returning_update, 1, 1).eq(&"2") == 0 || pg_ok(&partial_returning_extended) == 0 || pg_rows(&partial_returning_extended) != 1 || pg_cols(&partial_returning_extended) != 2 || pg_col_name(&partial_returning_extended, 0).eq(&"value") == 0 || pg_col_name(&partial_returning_extended, 1).eq(&"extra") == 0 || pg_get(&partial_returning_extended, 0, 0).eq(&"changed") == 0 || pg_get(&partial_returning_extended, 0, 1).eq(&"extended") == 0 || pg_ok(&partial_returning_missing) != 0 || pg_rows(&partial_returning_missing) != 0 || pg_ok(&partial_returning_missing_extended) != 0 || pg_rows(&partial_returning_missing_extended) != 0 || pg_ok(&partial_returning_txn_begin) == 0 || pg_ok(&partial_returning_txn_update) == 0 || pg_rows(&partial_returning_txn_update) != 1 || pg_cols(&partial_returning_txn_update) != 2 || pg_col_name(&partial_returning_txn_update, 0).eq(&"id") == 0 || pg_col_name(&partial_returning_txn_update, 1).eq(&"extra") == 0 || pg_ok(&partial_returning_txn_rollback) == 0 || pg_ok(&partial_returning_txn_verify) == 0 || pg_get(&partial_returning_txn_verify, 1, 2).eq(&"extended") == 0 || pg_ok(&partial_returning_batch) == 0 || pg_ok(&partial_returning_batch_verify) == 0 || pg_get(&partial_returning_batch_verify, 1, 1).eq(&"batch") == 0 || pg_ok(&partial_returning_verify) == 0 || pg_get(&partial_returning_verify, 0, 1).eq(&"changed") == 0 || pg_ok(&partial_returning_delete) == 0 || pg_rows(&partial_returning_delete) != 1 || pg_cols(&partial_returning_delete) != 2 || pg_col_name(&partial_returning_delete, 0).eq(&"extra") == 0 || pg_get(&partial_returning_delete, 0, 1).eq(&"1") == 0 || pg_ok(&partial_returning_delete_verify) == 0 || pg_rows(&partial_returning_delete_verify) != 1 || pg_get(&partial_returning_delete_verify, 0, 0).eq(&"2") == 0
        Fd.new(2).write_str(&("partial RETURNING: update=" + pg_error(&partial_returning_update) + " extended=" + pg_error(&partial_returning_extended) + " missing=" + pg_error(&partial_returning_missing) + " missing_extended=" + pg_error(&partial_returning_missing_extended) + " txn=" + pg_error(&partial_returning_txn_update) + " batch=" + pg_error(&partial_returning_batch) + " delete=" + pg_error(&partial_returning_delete)))
        return 70
    mutation_null_table = pg_query(&c, &"CREATE TABLE seawater_mutation_null (id int, value text)")
    mutation_null_seed = pg_query(&c, &"INSERT INTO seawater_mutation_null VALUES (1, NULL), (2, 'keep'), (3, NULL)")
    mutation_null_update = pg_query(&c, &"UPDATE seawater_mutation_null SET value = 'filled' WHERE value IS NULL")
    mutation_null_updated_rows = pg_query(&c, &"SELECT * FROM seawater_mutation_null")
    mutation_not_null_delete = pg_query(&c, &"DELETE FROM seawater_mutation_null WHERE value IS NOT NULL")
    mutation_null_empty = pg_query(&c, &"SELECT * FROM seawater_mutation_null")
    if pg_ok(&mutation_null_table) == 0 || pg_ok(&mutation_null_seed) == 0 || pg_ok(&mutation_null_update) == 0 || pg_affected(&mutation_null_update) != 2 || pg_ok(&mutation_null_updated_rows) == 0 || pg_rows(&mutation_null_updated_rows) != 3 || pg_ok(&mutation_not_null_delete) == 0 || pg_affected(&mutation_not_null_delete) != 3 || pg_ok(&mutation_null_empty) == 0 || pg_rows(&mutation_null_empty) != 0
        Fd.new(2).write_str(&("IS NULL mutation: update=" + pg_error(&mutation_null_update) + " affected=" + pg_affected(&mutation_null_update).to_str() + " rows=" + pg_rows(&mutation_null_updated_rows).to_str() + " delete=" + pg_error(&mutation_not_null_delete) + " affected=" + pg_affected(&mutation_not_null_delete).to_str() + " remaining=" + pg_rows(&mutation_null_empty).to_str()))
        return 63
    mutation_and_table = pg_query(&c, &"CREATE TABLE seawater_mutation_and (id int, tenant int, value text)")
    mutation_and_seed = pg_query(&c, &"INSERT INTO seawater_mutation_and VALUES (1, 1, NULL), (2, 1, 'keep'), (3, 2, NULL)")
    mutation_and_update = pg_query(&c, &"UPDATE seawater_mutation_and SET value = 'filled' WHERE tenant = 1 AND value IS NULL")
    mutation_and_verify = pg_query(&c, &"SELECT * FROM seawater_mutation_and")
    mutation_and_delete = pg_query(&c, &"DELETE FROM seawater_mutation_and WHERE tenant = 1 AND value IS NOT NULL")
    mutation_and_remaining = pg_query(&c, &"SELECT * FROM seawater_mutation_and")
    if pg_ok(&mutation_and_table) == 0 || pg_ok(&mutation_and_seed) == 0 || pg_ok(&mutation_and_update) == 0 || pg_affected(&mutation_and_update) != 1 || pg_ok(&mutation_and_verify) == 0 || pg_rows(&mutation_and_verify) != 3 || pg_get(&mutation_and_verify, 0, 0).eq(&"1") == 0 || pg_get(&mutation_and_verify, 0, 2).eq(&"filled") == 0 || pg_ok(&mutation_and_delete) == 0 || pg_affected(&mutation_and_delete) != 2 || pg_ok(&mutation_and_remaining) == 0 || pg_rows(&mutation_and_remaining) != 1 || pg_get(&mutation_and_remaining, 0, 0).eq(&"3") == 0
        Fd.new(2).write_str(&("AND mutation: update=" + pg_error(&mutation_and_update) + " affected=" + pg_affected(&mutation_and_update).to_str() + " verify=" + pg_error(&mutation_and_verify) + " delete=" + pg_error(&mutation_and_delete) + " affected=" + pg_affected(&mutation_and_delete).to_str()))
        return 64
    mutation_in_table = pg_query(&c, &"CREATE TABLE seawater_mutation_in (id int, value text)")
    mutation_in_seed = pg_query(&c, &"INSERT INTO seawater_mutation_in VALUES (1, 'one'), (2, 'two'), (3, 'three'), (4, 'four'), (5, 'five')")
    mutation_in_update = pg_query(&c, &"UPDATE seawater_mutation_in SET value = 'selected' WHERE id IN (1, 3, 5) AND value IS NOT NULL")
    mutation_in_rows = pg_query(&c, &"SELECT * FROM seawater_mutation_in")
    mutation_not_in_delete = pg_query(&c, &"DELETE FROM seawater_mutation_in WHERE id NOT IN (1, 3, 5)")
    mutation_not_in_null_delete = pg_query(&c, &"DELETE FROM seawater_mutation_in WHERE id NOT IN (99, NULL)")
    mutation_in_remaining = pg_query(&c, &"SELECT * FROM seawater_mutation_in")
    if pg_ok(&mutation_in_table) == 0 || pg_ok(&mutation_in_seed) == 0 || pg_ok(&mutation_in_update) == 0 || pg_affected(&mutation_in_update) != 3 || pg_ok(&mutation_in_rows) == 0 || pg_rows(&mutation_in_rows) != 5 || pg_get(&mutation_in_rows, 0, 1).eq(&"selected") == 0 || pg_get(&mutation_in_rows, 2, 1).eq(&"selected") == 0 || pg_get(&mutation_in_rows, 4, 1).eq(&"selected") == 0 || pg_ok(&mutation_not_in_delete) == 0 || pg_affected(&mutation_not_in_delete) != 2 || pg_ok(&mutation_not_in_null_delete) == 0 || pg_affected(&mutation_not_in_null_delete) != 3 || pg_ok(&mutation_in_remaining) == 0 || pg_rows(&mutation_in_remaining) != 0
        Fd.new(2).write_str(&("IN mutation: update=" + pg_error(&mutation_in_update) + " affected=" + pg_affected(&mutation_in_update).to_str() + " NOT IN=" + pg_error(&mutation_not_in_delete) + " affected=" + pg_affected(&mutation_not_in_delete).to_str() + " NULL NOT IN=" + pg_error(&mutation_not_in_null_delete) + " remaining=" + pg_rows(&mutation_in_remaining).to_str()))
        return 65
    mutation_neq_table = pg_query(&c, &"CREATE TABLE seawater_mutation_neq (id int, value text)")
    mutation_neq_seed = pg_query(&c, &"INSERT INTO seawater_mutation_neq VALUES (1, 'one'), (2, 'two'), (3, 'three')")
    mutation_neq_update = pg_query(&c, &"UPDATE seawater_mutation_neq SET value = 'other' WHERE id <> 2")
    mutation_neq_rows = pg_query(&c, &"SELECT * FROM seawater_mutation_neq")
    mutation_neq_delete = pg_query(&c, &"DELETE FROM seawater_mutation_neq WHERE value <> 'two'")
    mutation_neq_remaining = pg_query(&c, &"SELECT * FROM seawater_mutation_neq")
    if pg_ok(&mutation_neq_table) == 0 || pg_ok(&mutation_neq_seed) == 0 || pg_ok(&mutation_neq_update) == 0 || pg_affected(&mutation_neq_update) != 2 || pg_ok(&mutation_neq_rows) == 0 || pg_rows(&mutation_neq_rows) != 3 || pg_get(&mutation_neq_rows, 0, 1).eq(&"other") == 0 || pg_get(&mutation_neq_rows, 1, 1).eq(&"two") == 0 || pg_ok(&mutation_neq_delete) == 0 || pg_affected(&mutation_neq_delete) != 2 || pg_ok(&mutation_neq_remaining) == 0 || pg_rows(&mutation_neq_remaining) != 1 || pg_get(&mutation_neq_remaining, 0, 0).eq(&"2") == 0
        Fd.new(2).write_str(&("<> mutation: update=" + pg_error(&mutation_neq_update) + " affected=" + pg_affected(&mutation_neq_update).to_str() + " select=" + pg_error(&mutation_neq_rows) + " rows=" + pg_rows(&mutation_neq_rows).to_str() + " first=" + pg_get(&mutation_neq_rows, 0, 0) + ":" + pg_get(&mutation_neq_rows, 0, 1) + " second=" + pg_get(&mutation_neq_rows, 1, 0) + ":" + pg_get(&mutation_neq_rows, 1, 1) + " delete=" + pg_error(&mutation_neq_delete) + " affected=" + pg_affected(&mutation_neq_delete).to_str() + " remain=" + pg_error(&mutation_neq_remaining) + " rows=" + pg_rows(&mutation_neq_remaining).to_str() + " id=" + pg_get(&mutation_neq_remaining, 0, 0)))
        return 66
    mutation_like_table = pg_query(&c, &"CREATE TABLE seawater_mutation_like (id int, value text)")
    mutation_like_seed = pg_query(&c, &"INSERT INTO seawater_mutation_like VALUES (1, 'Alpha'), (2, 'alphabet'), (3, 'ALpha'), (4, 'A%tail'), (5, 'A_tail'), (6, 'Atail'), (7, 'βeta'), (8, NULL)")
    mutation_like_prefix = pg_query(&c, &"UPDATE seawater_mutation_like SET value = 'prefix' WHERE value LIKE 'Al%'")
    mutation_ilike_prefix = pg_query(&c, &"UPDATE seawater_mutation_like SET value = 'folded' WHERE value ILIKE 'al%'")
    mutation_like_escape = pg_query(&c, &"UPDATE seawater_mutation_like SET value = 'escaped' WHERE value LIKE 'A\\%tail'")
    mutation_like_one_codepoint = pg_query(&c, &"UPDATE seawater_mutation_like SET value = 'unicode' WHERE value LIKE '_eta'")
    mutation_like_rows = pg_query(&c, &"SELECT * FROM seawater_mutation_like")
    mutation_like_bad_type = pg_query(&c, &"UPDATE seawater_mutation_like SET id = 9 WHERE id LIKE '1%'")
    mutation_like_after_bad_type = pg_query(&c, &"SELECT * FROM seawater_mutation_like")
    if pg_ok(&mutation_like_table) == 0 || pg_ok(&mutation_like_seed) == 0 || pg_ok(&mutation_like_prefix) == 0 || pg_affected(&mutation_like_prefix) != 2 || pg_ok(&mutation_ilike_prefix) == 0 || pg_affected(&mutation_ilike_prefix) != 1 || pg_ok(&mutation_like_escape) == 0 || pg_affected(&mutation_like_escape) != 1 || pg_ok(&mutation_like_one_codepoint) == 0 || pg_affected(&mutation_like_one_codepoint) != 1 || pg_ok(&mutation_like_rows) == 0 || pg_get(&mutation_like_rows, 0, 1).eq(&"prefix") == 0 || pg_get(&mutation_like_rows, 2, 1).eq(&"folded") == 0 || pg_get(&mutation_like_rows, 3, 1).eq(&"escaped") == 0 || pg_get(&mutation_like_rows, 6, 1).eq(&"unicode") == 0 || pg_is_null(&mutation_like_rows, 7, 1) != 1 || pg_ok(&mutation_like_bad_type) != 0 || pg_ok(&mutation_like_after_bad_type) == 0 || pg_get(&mutation_like_after_bad_type, 0, 0).eq(&"1") == 0
        Fd.new(2).write_str(&("LIKE mutation: prefix=" + pg_error(&mutation_like_prefix) + " affected=" + pg_affected(&mutation_like_prefix).to_str() + " ILIKE=" + pg_error(&mutation_ilike_prefix) + " escape=" + pg_error(&mutation_like_escape) + " unicode=" + pg_error(&mutation_like_one_codepoint) + " bad_type=" + pg_error(&mutation_like_bad_type)))
        return 99
    seawater_count_table = pg_query(&c, &"CREATE TABLE seawater_count (id bigserial PRIMARY KEY, title text, published boolean)")
    seawater_count_insert_one = pg_query(&c, &"INSERT INTO seawater_count (title, published) VALUES ('first', true)")
    seawater_count_insert_two = pg_query(&c, &"INSERT INTO seawater_count (title, published) VALUES ('second', false)")
    seawater_count_all = pg_query(&c, &"SELECT count(*) FROM seawater_count t")
    seawater_count_filtered = pg_query(&c, &"SELECT count(*) FROM seawater_count t WHERE t.title = 'second'")
    seawater_count_params = List.new[String]()
    seawater_count_params.push(d"second")
    seawater_count_bound = pg_query_params(&c, &"SELECT count(*) FROM seawater_count t WHERE t.title = $1", &seawater_count_params)
    seawater_count_empty_table = pg_query(&c, &"CREATE TABLE seawater_count_empty (id int)")
    seawater_count_empty = pg_query(&c, &"SELECT count(*) FROM seawater_count_empty t")
    if pg_ok(&seawater_count_table) == 0 || pg_ok(&seawater_count_insert_one) == 0 || pg_ok(&seawater_count_insert_two) == 0 || pg_ok(&seawater_count_all) == 0 || pg_cols(&seawater_count_all) != 1 || pg_col_name(&seawater_count_all, 0).eq(&"count()") == 0 || pg_get(&seawater_count_all, 0, 0).eq(&"2") == 0 || pg_ok(&seawater_count_filtered) == 0 || pg_get(&seawater_count_filtered, 0, 0).eq(&"1") == 0 || pg_ok(&seawater_count_bound) == 0 || pg_get(&seawater_count_bound, 0, 0).eq(&"1") == 0 || pg_ok(&seawater_count_empty_table) == 0 || pg_ok(&seawater_count_empty) == 0 || pg_rows(&seawater_count_empty) != 1 || pg_get(&seawater_count_empty, 0, 0).eq(&"0") == 0
        Fd.new(2).write_str(&("Seawater count(*): " + pg_error(&seawater_count_all) + " / " + pg_error(&seawater_count_filtered) + " / " + pg_error(&seawater_count_bound) + " / " + pg_error(&seawater_count_empty)))
        return 61
    seawater_pluck_table = pg_query(&c, &"CREATE TABLE seawater_pluck (id bigserial PRIMARY KEY, title text)")
    seawater_pluck_insert_one = pg_query(&c, &"INSERT INTO seawater_pluck (title) VALUES ('uno')")
    seawater_pluck_insert_two = pg_query(&c, &"INSERT INTO seawater_pluck (title) VALUES ('O''Reilly')")
    seawater_pluck_insert_null = pg_query(&c, &"INSERT INTO seawater_pluck (title) VALUES (NULL)")
    seawater_pluck = pg_query(&c, &"SELECT coalesce(jsonb_agg(x.\\\"title\\\"), '[]'::jsonb)::text FROM (SELECT t.* FROM \\\"seawater_pluck\\\" t ORDER BY t.\\\"id\\\" ASC) x")
    seawater_pluck_empty = pg_query(&c, &"SELECT coalesce(jsonb_agg(x.\\\"title\\\"), '[]'::jsonb)::text FROM (SELECT t.* FROM \\\"seawater_pluck\\\" t WHERE t.\\\"id\\\" > 10) x")
    if pg_ok(&seawater_pluck_table) == 0 || pg_ok(&seawater_pluck_insert_one) == 0 || pg_ok(&seawater_pluck_insert_two) == 0 || pg_ok(&seawater_pluck_insert_null) == 0 || pg_ok(&seawater_pluck) == 0 || pg_cols(&seawater_pluck) != 1 || pg_col_name(&seawater_pluck, 0).eq(&"coalesce") == 0 || pg_get(&seawater_pluck, 0, 0).eq(&"[\\"uno\\",\\"O'Reilly\\",null]") == 0 || pg_ok(&seawater_pluck_empty) == 0 || pg_get(&seawater_pluck_empty, 0, 0).eq(&"[]") == 0
        Fd.new(2).write_str(&("Seawater pluck: " + pg_error(&seawater_pluck) + " / " + pg_get(&seawater_pluck, 0, 0) + " / " + pg_error(&seawater_pluck_empty)))
        return 62
    assoc_parent_table = pg_query(&c, &"CREATE TABLE seawater_assoc_parent (id bigserial PRIMARY KEY, title text)")
    assoc_child_table = pg_query(&c, &"CREATE TABLE seawater_assoc_child (id bigserial PRIMARY KEY, parent_id bigint, body text)")
    assoc_parent_one = pg_query(&c, &"INSERT INTO seawater_assoc_parent (title) VALUES ('Primero')")
    assoc_parent_two = pg_query(&c, &"INSERT INTO seawater_assoc_parent (title) VALUES ('Sin hijos')")
    assoc_params = List.new[String]()
    assoc_children = pg_query_params(&c, &"INSERT INTO seawater_assoc_child (parent_id, body) VALUES (1, 'uno'), (1, 'dos, también O''Reilly')", &assoc_params)
    assoc_has_many = pg_query_params(&c, &"SELECT coalesce(jsonb_agg(t), '[]'::jsonb)::text FROM (SELECT t.* FROM \\"seawater_assoc_child\\" t WHERE t.\\"parent_id\\" = 1) t", &assoc_params)
    assoc_belongs_to = pg_query_params(&c, &"SELECT to_jsonb(t)::text FROM (SELECT * FROM \\"seawater_assoc_parent\\" WHERE \\"id\\" = 1 LIMIT 1) t LIMIT 1", &assoc_params)
    assoc_with_many = pg_query_params(&c, &"SELECT coalesce(jsonb_agg(t), '[]'::jsonb)::text FROM (SELECT t.*, coalesce((SELECT jsonb_agg(c) FROM \\"seawater_assoc_child\\" c WHERE c.\\"parent_id\\" = t.id), '[]'::jsonb) AS \\"comments\\" FROM \\"seawater_assoc_parent\\" t ORDER BY t.\\"id\\" ASC) t", &assoc_params)
    assoc_with_many_first = pg_query_params(&c, &"SELECT to_jsonb(t)::text FROM (SELECT t.*, coalesce((SELECT jsonb_agg(c) FROM \\"seawater_assoc_child\\" c WHERE c.\\"parent_id\\" = t.id), '[]'::jsonb) AS \\"comments\\" FROM \\"seawater_assoc_parent\\" t WHERE t.\\"id\\" = 2 LIMIT 1) t", &assoc_params)
    if pg_ok(&assoc_parent_table) == 0 || pg_ok(&assoc_child_table) == 0 || pg_ok(&assoc_parent_one) == 0 || pg_ok(&assoc_parent_two) == 0 || pg_ok(&assoc_children) == 0 || pg_ok(&assoc_has_many) == 0 || pg_ok(&assoc_belongs_to) == 0 || pg_ok(&assoc_with_many) == 0 || pg_ok(&assoc_with_many_first) == 0 || pg_get(&assoc_has_many, 0, 0).index_of(&d"dos") < 0 || pg_get(&assoc_belongs_to, 0, 0).index_of(&d"Primero") < 0 || pg_get(&assoc_with_many, 0, 0).index_of(&d"comments") < 0 || pg_get(&assoc_with_many_first, 0, 0).index_of(&d"[]") < 0
        Fd.new(2).write_str(&("Seawater associations: " + pg_error(&assoc_has_many) + " / has_many=" + pg_get(&assoc_has_many, 0, 0) + " / " + pg_get(&assoc_belongs_to, 0, 0) + " / " + pg_error(&assoc_with_many) + " / " + pg_error(&assoc_with_many_first)))
        return 63
    seawater_page_table = pg_query(&c, &"CREATE TABLE seawater_page (id int, value text)")
    seawater_page_seed = pg_query(&c, &"INSERT INTO seawater_page VALUES (1, 'first'), (2, 'second'), (3, 'third')")
    seawater_page_sql = &"SELECT coalesce(jsonb_agg(t), '[]'::jsonb)::text FROM (SELECT t.* FROM \\"seawater_page\\" t ORDER BY t.\\"id\\" ASC LIMIT 1 OFFSET 1) t"
    seawater_page_simple = pg_query(&c, seawater_page_sql)
    seawater_page_params = List.new[String]()
    seawater_page_extended = pg_query_params(&c, seawater_page_sql, &seawater_page_params)
    seawater_page_empty = pg_query(&c, &"SELECT coalesce(jsonb_agg(t), '[]'::jsonb)::text FROM (SELECT t.* FROM \\"seawater_page\\" t ORDER BY t.\\"id\\" ASC LIMIT 2 OFFSET 8) t")
    seawater_page_first = pg_query(&c, &"SELECT coalesce(jsonb_agg(t), '[]'::jsonb)::text FROM (SELECT t.* FROM \\"seawater_page\\" t ORDER BY t.\\"id\\" ASC LIMIT 1 OFFSET 0) t")
    if pg_ok(&seawater_page_table) == 0 || pg_ok(&seawater_page_seed) == 0 || pg_ok(&seawater_page_simple) == 0 || pg_get(&seawater_page_simple, 0, 0).index_of(&d"\\"id\\":2") < 0 || pg_get(&seawater_page_simple, 0, 0).index_of(&d"second") < 0 || pg_ok(&seawater_page_extended) == 0 || pg_get(&seawater_page_extended, 0, 0).index_of(&d"\\"id\\":2") < 0 || pg_ok(&seawater_page_empty) == 0 || pg_get(&seawater_page_empty, 0, 0).eq(&d"[]") == 0 || pg_ok(&seawater_page_first) == 0 || pg_get(&seawater_page_first, 0, 0).index_of(&d"\\"id\\":1") < 0
        Fd.new(2).write_str(&("Seawater OFFSET: " + pg_error(&seawater_page_simple) + " / simple=" + pg_get(&seawater_page_simple, 0, 0) + " / extended=" + pg_get(&seawater_page_extended, 0, 0) + " / beyond=" + pg_get(&seawater_page_empty, 0, 0)))
        return 85
    atomic_table = pg_query(&c, &"CREATE TABLE seawater_multi_atomic (id int PRIMARY KEY, title text)")
    atomic_params = List.new[String]()
    atomic_bad_batch = pg_query_params(&c, &"INSERT INTO seawater_multi_atomic (id, title) VALUES (1, 'valid'), (1, 'duplicate')", &atomic_params)
    atomic_after = pg_query(&c, &"SELECT * FROM seawater_multi_atomic")
    if pg_ok(&atomic_table) == 0 || pg_ok(&atomic_bad_batch) != 0 || pg_ok(&atomic_after) == 0 || pg_rows(&atomic_after) != 0
        Fd.new(2).write_str(&("Multi-row INSERT atomicity: " + pg_error(&atomic_bad_batch) + " / rows=" + pg_rows(&atomic_after).to_str()))
        return 64
    txn_table = pg_query(&c, &"CREATE TABLE seawater_txn (id int PRIMARY KEY, value text NOT NULL)")
    if pg_ok(&txn_table) == 0
        Fd.new(2).write_str(&pg_error(&txn_table))
        return 70
    txn_begin = pg_query(&c, &"BEGIN")
    if pg_ok(&txn_begin) == 0
        return 71
    txn_insert = pg_query(&c, &"INSERT INTO seawater_txn (id, value) VALUES (1, 'before')")
    if pg_ok(&txn_insert) == 0
        Fd.new(2).write_str(&pg_error(&txn_insert))
        return 72
    txn_update = pg_query(&c, &"UPDATE seawater_txn SET value = 'after' WHERE id = 1")
    if pg_ok(&txn_update) == 0
        Fd.new(2).write_str(&pg_error(&txn_update))
        return 73
    txn_delete = pg_query(&c, &"DELETE FROM seawater_txn WHERE id = 1")
    if pg_ok(&txn_delete) == 0
        Fd.new(2).write_str(&pg_error(&txn_delete))
        return 74
    txn_rollback = pg_query(&c, &"ROLLBACK")
    if pg_ok(&txn_rollback) == 0
        return 75
    txn_after_rollback = pg_query(&c, &"SELECT * FROM seawater_txn")
    if pg_ok(&txn_after_rollback) == 0 || pg_rows(&txn_after_rollback) != 0
        Fd.new(2).write_str(&("transaction rollback query failed rows=" + pg_rows(&txn_after_rollback).to_str() + " " + pg_error(&txn_after_rollback)))
        return 76
    txn_commit_begin = pg_query(&c, &"BEGIN")
    if pg_ok(&txn_commit_begin) == 0
        return 77
    txn_commit_insert = pg_query(&c, &"INSERT INTO seawater_txn (id, value) VALUES (2, 'committed')")
    if pg_ok(&txn_commit_insert) == 0
        return 78
    txn_commit_update = pg_query(&c, &"UPDATE seawater_txn SET value = 'final' WHERE id = 2")
    if pg_ok(&txn_commit_update) == 0
        return 79
    txn_commit = pg_query(&c, &"COMMIT")
    if pg_ok(&txn_commit) == 0
        Fd.new(2).write_str(&pg_error(&txn_commit))
        return 80
    txn_after_commit = pg_query(&c, &"SELECT * FROM seawater_txn")
    if pg_ok(&txn_after_commit) == 0 || pg_rows(&txn_after_commit) != 1 || pg_get(&txn_after_commit, 0, 0).eq(&"2") == 0 || pg_get(&txn_after_commit, 0, 1).eq(&"final") == 0
        return 81
    alter_begin = pg_query(&c, &"BEGIN")
    if pg_ok(&alter_begin) == 0
        return 118
    alter_add = pg_query(&c, &"ALTER TABLE seawater_txn ADD COLUMN active boolean NOT NULL DEFAULT false")
    if pg_ok(&alter_add) == 0
        Fd.new(2).write_str(&pg_error(&alter_add))
        return 119
    alter_backfill = pg_query(&c, &"SELECT * FROM seawater_txn")
    if pg_ok(&alter_backfill) == 0 || pg_cols(&alter_backfill) != 3 || pg_rows(&alter_backfill) != 1 || pg_get(&alter_backfill, 0, 2).eq(&"f") == 0
        Fd.new(2).write_str(&("ALTER backfill cols=" + pg_cols(&alter_backfill).to_str() + " rows=" + pg_rows(&alter_backfill).to_str() + " value=" + pg_get(&alter_backfill, 0, 2) + " error=" + pg_error(&alter_backfill)))
        return 120
    alter_noop = pg_query(&c, &"ALTER TABLE seawater_txn ADD COLUMN IF NOT EXISTS active boolean DEFAULT true")
    if pg_ok(&alter_noop) == 0
        return 121
    alter_commit = pg_query(&c, &"COMMIT")
    if pg_ok(&alter_commit) == 0
        return 122
    alter_insert = pg_query(&c, &"INSERT INTO seawater_txn (id, value) VALUES (3, 'defaulted')")
    if pg_ok(&alter_insert) == 0
        Fd.new(2).write_str(&pg_error(&alter_insert))
        return 123
    alter_default_row = pg_query(&c, &"SELECT * FROM seawater_txn")
    if pg_ok(&alter_default_row) == 0 || pg_rows(&alter_default_row) != 2 || pg_get(&alter_default_row, 1, 2).eq(&"f") == 0
        return 124
    alter_cleanup_row = pg_query(&c, &"DELETE FROM seawater_txn WHERE id = 3")
    if pg_ok(&alter_cleanup_row) == 0
        return 129
    alter_rollback_begin = pg_query(&c, &"BEGIN")
    if pg_ok(&alter_rollback_begin) == 0
        return 125
    alter_rollback_add = pg_query(&c, &"ALTER TABLE seawater_txn ADD COLUMN note text DEFAULT 'new'")
    if pg_ok(&alter_rollback_add) == 0
        return 126
    alter_rollback = pg_query(&c, &"ROLLBACK")
    if pg_ok(&alter_rollback) == 0
        return 127
    alter_after_rollback = pg_query(&c, &"SELECT * FROM seawater_txn")
    if pg_ok(&alter_after_rollback) == 0 || pg_cols(&alter_after_rollback) != 3 || pg_rows(&alter_after_rollback) != 1
        return 128
    unique_table = pg_query(&c, &"CREATE TABLE seawater_alter_unique (id int)")
    if pg_ok(&unique_table) == 0
        return 130
    unique_seed = pg_query(&c, &"INSERT INTO seawater_alter_unique (id) VALUES (1)")
    if pg_ok(&unique_seed) == 0
        return 131
    unique_begin = pg_query(&c, &"BEGIN")
    if pg_ok(&unique_begin) == 0
        return 132
    unique_add = pg_query(&c, &"ALTER TABLE seawater_alter_unique ADD COLUMN code text UNIQUE")
    if pg_ok(&unique_add) == 0
        Fd.new(2).write_str(&pg_error(&unique_add))
        return 133
    unique_commit = pg_query(&c, &"COMMIT")
    if pg_ok(&unique_commit) == 0
        return 134
    unique_insert = pg_query(&c, &"INSERT INTO seawater_alter_unique (id, code) VALUES (2, 'same')")
    if pg_ok(&unique_insert) == 0
        Fd.new(2).write_str(&pg_error(&unique_insert))
        return 135
    unique_duplicate = pg_query(&c, &"INSERT INTO seawater_alter_unique (id, code) VALUES (3, 'same')")
    if pg_ok(&unique_duplicate) != 0
        Fd.new(2).write_str(&"duplicate UNIQUE value unexpectedly succeeded")
        return 136
    unique_duplicate_message = pg_error(&unique_duplicate)
    if unique_duplicate_message.index_of(&d"23505") < 0 || unique_duplicate_message.index_of(&d"seawater_alter_unique_code_key") < 0
        Fd.new(2).write_str(&unique_duplicate_message)
        return 250
    unique_rows = pg_query(&c, &"SELECT * FROM seawater_alter_unique")
    if pg_ok(&unique_rows) == 0 || pg_rows(&unique_rows) != 2 || pg_cols(&unique_rows) != 2
        return 137
    named_table = pg_query(&c, &"CREATE TABLE seawater_named_unique (id int, code text)")
    if pg_ok(&named_table) == 0
        return 148
    named_seed = pg_query(&c, &"INSERT INTO seawater_named_unique (id, code) VALUES (1, 'alpha')")
    named_seed_two = pg_query(&c, &"INSERT INTO seawater_named_unique (id, code) VALUES (2, 'beta')")
    if pg_ok(&named_seed) == 0 || pg_ok(&named_seed_two) == 0
        return 149
    named_begin = pg_query(&c, &"BEGIN")
    named_add = pg_query(&c, &"ALTER TABLE seawater_named_unique ADD CONSTRAINT seawater_named_code_key UNIQUE (code)")
    if pg_ok(&named_begin) == 0 || pg_ok(&named_add) == 0
        Fd.new(2).write_str(&pg_error(&named_add))
        return 150
    named_commit = pg_query(&c, &"COMMIT")
    if pg_ok(&named_commit) == 0
        return 151
    named_duplicate = pg_query(&c, &"INSERT INTO seawater_named_unique (id, code) VALUES (3, 'alpha')")
    if pg_ok(&named_duplicate) != 0
        Fd.new(2).write_str(&pg_error(&named_duplicate))
        return 152
    named_duplicate_message = pg_error(&named_duplicate)
    if named_duplicate_message.index_of(&d"23505") < 0 || named_duplicate_message.index_of(&d"seawater_named_code_key") < 0
        Fd.new(2).write_str(&named_duplicate_message)
        return 251
    named_after = pg_query(&c, &"INSERT INTO seawater_named_unique (id, code) VALUES (4, 'gamma')")
    if pg_ok(&named_after) == 0
        Fd.new(2).write_str(&pg_error(&named_after))
        return 153
    named_reloaded = pg_query(&c, &"SELECT * FROM seawater_named_unique")
    if pg_ok(&named_reloaded) == 0 || pg_rows(&named_reloaded) != 3
        return 154
    named_bad = pg_query(&c, &"CREATE TABLE seawater_named_bad (code text)")
    bad_seed_one = pg_query(&c, &"INSERT INTO seawater_named_bad (code) VALUES ('duplicate')")
    bad_seed_two = pg_query(&c, &"INSERT INTO seawater_named_bad (code) VALUES ('duplicate')")
    bad_add = pg_query(&c, &"ALTER TABLE seawater_named_bad ADD CONSTRAINT seawater_named_bad_key UNIQUE (code)")
    if pg_ok(&named_bad) == 0 || pg_ok(&bad_seed_one) == 0 || pg_ok(&bad_seed_two) == 0 || pg_ok(&bad_add) != 0
        Fd.new(2).write_str(&pg_error(&bad_add))
        return 155
    primary_table = pg_query(&c, &"CREATE TABLE seawater_alter_primary (id int)")
    if pg_ok(&primary_table) == 0
        return 138
    primary_seed = pg_query(&c, &"INSERT INTO seawater_alter_primary (id) VALUES (1)")
    if pg_ok(&primary_seed) == 0
        return 139
    primary_failed_begin = pg_query(&c, &"BEGIN")
    if pg_ok(&primary_failed_begin) == 0
        return 140
    primary_null_add = pg_query(&c, &"ALTER TABLE seawater_alter_primary ADD COLUMN code text PRIMARY KEY")
    if pg_ok(&primary_null_add) != 0
        return 141
    primary_failed_rollback = pg_query(&c, &"ROLLBACK")
    if pg_ok(&primary_failed_rollback) == 0
        return 142
    primary_no_change = pg_query(&c, &"SELECT * FROM seawater_alter_primary")
    if pg_ok(&primary_no_change) == 0 || pg_cols(&primary_no_change) != 1
        return 143
    primary_begin = pg_query(&c, &"BEGIN")
    if pg_ok(&primary_begin) == 0
        return 144
    primary_add = pg_query(&c, &"ALTER TABLE seawater_alter_primary ADD COLUMN code text PRIMARY KEY DEFAULT 'base'")
    if pg_ok(&primary_add) == 0
        Fd.new(2).write_str(&pg_error(&primary_add))
        return 145
    primary_commit = pg_query(&c, &"COMMIT")
    if pg_ok(&primary_commit) == 0
        return 146
    primary_duplicate = pg_query(&c, &"INSERT INTO seawater_alter_primary (id) VALUES (2)")
    if pg_ok(&primary_duplicate) != 0
        Fd.new(2).write_str(&"duplicate PRIMARY KEY value unexpectedly succeeded")
        return 147
    named_primary = pg_query(&c, &"CREATE TABLE seawater_named_primary (id int, code text)")
    named_primary_one = pg_query(&c, &"INSERT INTO seawater_named_primary (id, code) VALUES (1, 'alpha')")
    named_primary_two = pg_query(&c, &"INSERT INTO seawater_named_primary (id, code) VALUES (2, 'beta')")
    if pg_ok(&named_primary) == 0 || pg_ok(&named_primary_one) == 0 || pg_ok(&named_primary_two) == 0
        return 220
    named_primary_begin = pg_query(&c, &"BEGIN")
    named_primary_add = pg_query(&c, &"ALTER TABLE seawater_named_primary ADD CONSTRAINT seawater_named_code_pk PRIMARY KEY (code)")
    if pg_ok(&named_primary_begin) == 0 || pg_ok(&named_primary_add) == 0
        Fd.new(2).write_str(&pg_error(&named_primary_add))
        return 221
    named_primary_commit = pg_query(&c, &"COMMIT")
    if pg_ok(&named_primary_commit) == 0
        return 222
    named_primary_duplicate = pg_query(&c, &"INSERT INTO seawater_named_primary (id, code) VALUES (3, 'alpha')")
    named_primary_null = pg_query(&c, &"INSERT INTO seawater_named_primary (id, code) VALUES (3, NULL)")
    if pg_ok(&named_primary_duplicate) != 0 || pg_ok(&named_primary_null) != 0
        Fd.new(2).write_str(&pg_error(&named_primary_duplicate))
        return 223
    named_primary_duplicate_message = pg_error(&named_primary_duplicate)
    named_primary_null_message = pg_error(&named_primary_null)
    if named_primary_duplicate_message.index_of(&d"23505") < 0 || named_primary_duplicate_message.index_of(&d"seawater_named_code_pk") < 0 || named_primary_null_message.index_of(&d"23502") < 0 || named_primary_null_message.index_of(&d"seawater_named_primary") < 0
        Fd.new(2).write_str(&(named_primary_duplicate_message + " / " + named_primary_null_message))
        return 252
    named_primary_error_begin = pg_query(&c, &"BEGIN")
    named_primary_error_insert = pg_query(&c, &"INSERT INTO seawater_named_primary (id, code) VALUES (4, 'alpha')")
    named_primary_error_query = pg_query(&c, &"SELECT * FROM seawater_named_primary")
    named_primary_error_rollback = pg_query(&c, &"ROLLBACK")
    named_primary_error_rows = pg_query(&c, &"SELECT * FROM seawater_named_primary")
    if pg_ok(&named_primary_error_begin) == 0 || pg_ok(&named_primary_error_insert) != 0 || pg_error(&named_primary_error_insert).index_of(&d"23505") < 0 || pg_ok(&named_primary_error_query) != 0 || pg_error(&named_primary_error_query).index_of(&d"25P02") < 0 || pg_ok(&named_primary_error_rollback) == 0 || pg_ok(&named_primary_error_rows) == 0 || pg_rows(&named_primary_error_rows) != 2
        Fd.new(2).write_str(&(pg_error(&named_primary_error_insert) + " / " + pg_error(&named_primary_error_query)))
        return 254
    named_primary_rows = pg_query(&c, &"SELECT * FROM seawater_named_primary")
    if pg_ok(&named_primary_rows) == 0 || pg_rows(&named_primary_rows) != 2
        return 224
    composite_primary = pg_query(&c, &"CREATE TABLE seawater_composite_primary (tenant_id int, external_id int)")
    composite_add = pg_query(&c, &"ALTER TABLE seawater_composite_primary ADD CONSTRAINT seawater_composite_pk PRIMARY KEY (tenant_id, external_id)")
    composite_one = pg_query(&c, &"INSERT INTO seawater_composite_primary VALUES (1, 10)")
    composite_two = pg_query(&c, &"INSERT INTO seawater_composite_primary VALUES (1, 20)")
    composite_three = pg_query(&c, &"INSERT INTO seawater_composite_primary VALUES (2, 10)")
    composite_duplicate = pg_query(&c, &"INSERT INTO seawater_composite_primary VALUES (1, 10)")
    composite_null = pg_query(&c, &"INSERT INTO seawater_composite_primary VALUES (3, NULL)")
    composite_rows = pg_query(&c, &"SELECT * FROM seawater_composite_primary")
    if pg_ok(&composite_primary) == 0 || pg_ok(&composite_add) == 0 || pg_ok(&composite_one) == 0 || pg_ok(&composite_two) == 0 || pg_ok(&composite_three) == 0 || pg_ok(&composite_duplicate) != 0 || pg_ok(&composite_null) != 0 || pg_ok(&composite_rows) == 0 || pg_rows(&composite_rows) != 3
        Fd.new(2).write_str(&pg_error(&composite_add))
        return 226
    composite_duplicate_message = pg_error(&composite_duplicate)
    composite_null_message = pg_error(&composite_null)
    if composite_duplicate_message.index_of(&d"23505") < 0 || composite_duplicate_message.index_of(&d"seawater_composite_pk") < 0 || composite_null_message.index_of(&d"23502") < 0
        Fd.new(2).write_str(&(composite_duplicate_message + " / " + composite_null_message))
        return 253
    primary_rollback = pg_query(&c, &"CREATE TABLE seawater_primary_rollback (code text)")
    primary_rollback_seed = pg_query(&c, &"INSERT INTO seawater_primary_rollback (code) VALUES ('same')")
    primary_rollback_begin = pg_query(&c, &"BEGIN")
    primary_rollback_add = pg_query(&c, &"ALTER TABLE seawater_primary_rollback ADD CONSTRAINT seawater_primary_rollback_pk PRIMARY KEY (code)")
    primary_rollback_done = pg_query(&c, &"ROLLBACK")
    primary_rollback_duplicate = pg_query(&c, &"INSERT INTO seawater_primary_rollback (code) VALUES ('same')")
    if pg_ok(&primary_rollback) == 0 || pg_ok(&primary_rollback_seed) == 0 || pg_ok(&primary_rollback_begin) == 0 || pg_ok(&primary_rollback_add) == 0 || pg_ok(&primary_rollback_done) == 0 || pg_ok(&primary_rollback_duplicate) == 0
        Fd.new(2).write_str(&pg_error(&primary_rollback_add))
        return 225
    drop_table = pg_query(&c, &"CREATE TABLE seawater_drop_constraint (id int, code text)")
    drop_seed_one = pg_query(&c, &"INSERT INTO seawater_drop_constraint (id, code) VALUES (1, 'one')")
    drop_seed_two = pg_query(&c, &"INSERT INTO seawater_drop_constraint (id, code) VALUES (2, 'two')")
    drop_add = pg_query(&c, &"ALTER TABLE seawater_drop_constraint ADD CONSTRAINT seawater_drop_code_key UNIQUE (code)")
    drop_begin = pg_query(&c, &"BEGIN")
    drop_rollback = pg_query(&c, &"ALTER TABLE seawater_drop_constraint DROP CONSTRAINT seawater_drop_code_key")
    drop_abort = pg_query(&c, &"ROLLBACK")
    drop_still_unique = pg_query(&c, &"INSERT INTO seawater_drop_constraint (id, code) VALUES (3, 'one')")
    if pg_ok(&drop_table) == 0 || pg_ok(&drop_seed_one) == 0 || pg_ok(&drop_seed_two) == 0 || pg_ok(&drop_add) == 0 || pg_ok(&drop_begin) == 0 || pg_ok(&drop_rollback) == 0 || pg_ok(&drop_abort) == 0 || pg_ok(&drop_still_unique) != 0
        Fd.new(2).write_str(&pg_error(&drop_rollback))
        return 226
    drop_commit_begin = pg_query(&c, &"BEGIN")
    drop_commit = pg_query(&c, &"ALTER TABLE seawater_drop_constraint DROP CONSTRAINT seawater_drop_code_key")
    drop_commit_done = pg_query(&c, &"COMMIT")
    drop_now_allows_duplicate = pg_query(&c, &"INSERT INTO seawater_drop_constraint (id, code) VALUES (4, 'one')")
    drop_if_exists = pg_query(&c, &"ALTER TABLE seawater_drop_constraint DROP CONSTRAINT IF EXISTS missing_constraint")
    drop_missing = pg_query(&c, &"ALTER TABLE seawater_drop_constraint DROP CONSTRAINT missing_constraint")
    if pg_ok(&drop_commit_begin) == 0 || pg_ok(&drop_commit) == 0 || pg_ok(&drop_commit_done) == 0 || pg_ok(&drop_now_allows_duplicate) == 0 || pg_ok(&drop_if_exists) == 0 || pg_ok(&drop_missing) != 0
        Fd.new(2).write_str(&pg_error(&drop_missing))
        return 227
    drop_pk_table = pg_query(&c, &"CREATE TABLE seawater_drop_primary (code text)")
    drop_pk_seed = pg_query(&c, &"INSERT INTO seawater_drop_primary (code) VALUES ('same')")
    drop_pk_unique = pg_query(&c, &"ALTER TABLE seawater_drop_primary ADD CONSTRAINT seawater_drop_code_unique UNIQUE (code)")
    drop_pk_add = pg_query(&c, &"ALTER TABLE seawater_drop_primary ADD CONSTRAINT seawater_drop_code_pk PRIMARY KEY (code)")
    drop_pk_done = pg_query(&c, &"ALTER TABLE seawater_drop_primary DROP CONSTRAINT seawater_drop_code_pk")
    drop_pk_duplicate = pg_query(&c, &"INSERT INTO seawater_drop_primary (code) VALUES ('same')")
    drop_pk_null = pg_query(&c, &"INSERT INTO seawater_drop_primary (code) VALUES (NULL)")
    drop_unique_done = pg_query(&c, &"ALTER TABLE seawater_drop_primary DROP CONSTRAINT seawater_drop_code_unique")
    drop_pk_duplicate_allowed = pg_query(&c, &"INSERT INTO seawater_drop_primary (code) VALUES ('same')")
    drop_pk_null_still_rejected = pg_query(&c, &"INSERT INTO seawater_drop_primary (code) VALUES (NULL)")
    if pg_ok(&drop_pk_table) == 0 || pg_ok(&drop_pk_seed) == 0 || pg_ok(&drop_pk_unique) == 0 || pg_ok(&drop_pk_add) == 0 || pg_ok(&drop_pk_done) == 0 || pg_ok(&drop_pk_duplicate) != 0 || pg_ok(&drop_pk_null) != 0 || pg_ok(&drop_unique_done) == 0 || pg_ok(&drop_pk_duplicate_allowed) == 0 || pg_ok(&drop_pk_null_still_rejected) != 0
        Fd.new(2).write_str(&pg_error(&drop_pk_null_still_rejected))
        return 228
    fk_parent = pg_query(&c, &"CREATE TABLE seawater_fk_parent (id int PRIMARY KEY)")
    fk_parent_seed = pg_query(&c, &"INSERT INTO seawater_fk_parent (id) VALUES (1)")
    fk_child = pg_query(&c, &"CREATE TABLE seawater_fk_child (id int, parent_id int)")
    fk_child_seed = pg_query(&c, &"INSERT INTO seawater_fk_child (id, parent_id) VALUES (1, 1)")
    fk_child_null = pg_query(&c, &"INSERT INTO seawater_fk_child (id, parent_id) VALUES (2, NULL)")
    fk_inline_child = pg_query(&c, &"CREATE TABLE seawater_fk_inline_child (id int, parent_id int REFERENCES seawater_fk_parent(id))")
    fk_inline_seed = pg_query(&c, &"INSERT INTO seawater_fk_inline_child (id, parent_id) VALUES (1, 1)")
    fk_inline_orphan = pg_query(&c, &"INSERT INTO seawater_fk_inline_child (id, parent_id) VALUES (2, 99)")
    fk_inline_wrong_type = pg_query(&c, &"CREATE TABLE seawater_fk_inline_bad_type (parent_id text REFERENCES seawater_fk_parent(id))")
    fk_nonunique_parent = pg_query(&c, &"CREATE TABLE seawater_fk_nonunique_parent (id int)")
    fk_inline_nonunique = pg_query(&c, &"CREATE TABLE seawater_fk_inline_nonunique (parent_id int REFERENCES seawater_fk_nonunique_parent(id))")
    fk_begin = pg_query(&c, &"BEGIN")
    fk_add = pg_query(&c, &"ALTER TABLE seawater_fk_child ADD CONSTRAINT seawater_fk_child_parent_fk FOREIGN KEY (parent_id) REFERENCES seawater_fk_parent (id)")
    if pg_ok(&fk_add) == 0
        Fd.new(2).write_str(&pg_error(&fk_add))
        return 232
    fk_commit = pg_query(&c, &"COMMIT")
    fk_orphan_insert = pg_query(&c, &"INSERT INTO seawater_fk_child (id, parent_id) VALUES (3, 99)")
    fk_orphan_update = pg_query(&c, &"UPDATE seawater_fk_child SET parent_id = 99 WHERE id = 1")
    fk_error_begin = pg_query(&c, &"BEGIN")
    fk_error_insert = pg_query(&c, &"INSERT INTO seawater_fk_child (id, parent_id) VALUES (4, 99)")
    fk_error_aborted_query = pg_query(&c, &"SELECT * FROM seawater_fk_child")
    fk_error_rollback = pg_query(&c, &"ROLLBACK")
    fk_error_after_rollback = pg_query(&c, &"SELECT * FROM seawater_fk_child")
    fk_parent_delete = pg_query(&c, &"DELETE FROM seawater_fk_parent WHERE id = 1")
    fk_parent_update = pg_query(&c, &"UPDATE seawater_fk_parent SET id = 2 WHERE id = 1")
    fk_parent_drop = pg_query(&c, &"DROP TABLE seawater_fk_parent")
    if pg_ok(&fk_parent) == 0 || pg_ok(&fk_parent_seed) == 0 || pg_ok(&fk_child) == 0 || pg_ok(&fk_child_seed) == 0 || pg_ok(&fk_child_null) == 0 || pg_ok(&fk_inline_child) == 0 || pg_ok(&fk_inline_seed) == 0 || pg_ok(&fk_nonunique_parent) == 0 || pg_ok(&fk_begin) == 0
        return 237
    if pg_ok(&fk_inline_orphan) != 0 || pg_ok(&fk_inline_wrong_type) != 0 || pg_ok(&fk_inline_nonunique) != 0
        Fd.new(2).write_str(&pg_error(&fk_inline_wrong_type))
        return 239
    if pg_ok(&fk_commit) == 0
        Fd.new(2).write_str(&pg_error(&fk_commit))
        return 238
    if pg_ok(&fk_orphan_insert) != 0 || pg_ok(&fk_orphan_update) != 0
        Fd.new(2).write_str(&pg_error(&fk_orphan_insert))
        return 233
    fk_orphan_message = pg_error(&fk_orphan_insert)
    fk_update_message = pg_error(&fk_orphan_update)
    if fk_orphan_message.index_of(&d"23503") < 0 || fk_orphan_message.index_of(&d"seawater_fk_child_parent_fk") < 0 || fk_update_message.index_of(&d"23503") < 0 || fk_update_message.index_of(&d"seawater_fk_child_parent_fk") < 0
        Fd.new(2).write_str(&("FK diagnostics: " + fk_orphan_message + " / " + fk_update_message))
        return 247
    if pg_ok(&fk_error_begin) == 0 || pg_ok(&fk_error_insert) != 0 || pg_error(&fk_error_insert).index_of(&d"23503") < 0 || pg_ok(&fk_error_aborted_query) != 0 || pg_error(&fk_error_aborted_query).index_of(&d"25P02") < 0 || pg_ok(&fk_error_rollback) == 0 || pg_ok(&fk_error_after_rollback) == 0 || pg_rows(&fk_error_after_rollback) != 2
        Fd.new(2).write_str(&("FK transaction did not recover: " + pg_error(&fk_error_insert) + " / " + pg_error(&fk_error_aborted_query)))
        return 249
    fk_parent_delete_error = pg_error(&fk_parent_delete)
    fk_parent_update_error = pg_error(&fk_parent_update)
    fk_parent_drop_error = pg_error(&fk_parent_drop)
    if pg_ok(&fk_parent_delete) != 0 || fk_parent_delete_error.index_of(&d"00000") < 0 || fk_parent_delete_error.index_of(&d"cannot delete `seawater_fk_parent` row referenced by `") < 0
        Fd.new(2).write_str(&fk_parent_delete_error)
        return 234
    if pg_ok(&fk_parent_update) != 0 || fk_parent_update_error.index_of(&d"00000") < 0 || fk_parent_update_error.index_of(&d"cannot delete `seawater_fk_parent` row referenced by `") < 0
        Fd.new(2).write_str(&fk_parent_update_error)
        return 235
    if pg_ok(&fk_parent_drop) != 0 || fk_parent_drop_error.index_of(&d"00000") < 0 || fk_parent_drop_error.index_of(&d"cannot drop table `seawater_fk_parent` while foreign keys reference it") < 0
        Fd.new(2).write_str(&fk_parent_drop_error)
        return 236
    fk_drop = pg_query(&c, &"ALTER TABLE seawater_fk_child DROP CONSTRAINT seawater_fk_child_parent_fk")
    fk_inline_drop = pg_query(&c, &"ALTER TABLE seawater_fk_inline_child DROP CONSTRAINT seawater_fk_inline_child_parent_id_fkey")
    fk_parent_delete_after_drop = pg_query(&c, &"DELETE FROM seawater_fk_parent WHERE id = 1")
    fk_orphan_after_drop = pg_query(&c, &"INSERT INTO seawater_fk_child (id, parent_id) VALUES (4, 99)")
    if pg_ok(&fk_drop) == 0 || pg_ok(&fk_inline_drop) == 0 || pg_ok(&fk_parent_delete_after_drop) == 0 || pg_ok(&fk_orphan_after_drop) == 0
        Fd.new(2).write_str(&pg_error(&fk_drop))
        return 230
    composite_parent = pg_query(&c, &"CREATE TABLE seawater_composite_parent (id int, a int, b int)")
    composite_parent_pk = pg_query(&c, &"ALTER TABLE seawater_composite_parent ADD CONSTRAINT seawater_composite_parent_pk PRIMARY KEY (a, b)")
    composite_parent_one = pg_query(&c, &"INSERT INTO seawater_composite_parent VALUES (1, 1, 10)")
    composite_parent_two = pg_query(&c, &"INSERT INTO seawater_composite_parent VALUES (2, 1, 20)")
    composite_child = pg_query(&c, &"CREATE TABLE seawater_composite_child (id int, x int, y int)")
    composite_child_one = pg_query(&c, &"INSERT INTO seawater_composite_child VALUES (100, 1, 10)")
    composite_child_two = pg_query(&c, &"INSERT INTO seawater_composite_child VALUES (200, 1, 20)")
    composite_child_null = pg_query(&c, &"INSERT INTO seawater_composite_child VALUES (300, 1, NULL)")
    composite_fk = pg_query(&c, &"ALTER TABLE seawater_composite_child ADD CONSTRAINT seawater_composite_fk FOREIGN KEY (x, y) REFERENCES seawater_composite_parent(a, b)")
    composite_partial = pg_query(&c, &"INSERT INTO seawater_composite_child VALUES (400, 1, 30)")
    composite_update_child = pg_query(&c, &"UPDATE seawater_composite_child SET y = 30 WHERE id = 100")
    composite_delete_parent = pg_query(&c, &"DELETE FROM seawater_composite_parent WHERE id = 1")
    composite_update_parent = pg_query(&c, &"UPDATE seawater_composite_parent SET b = 11 WHERE id = 1")
    composite_rows = pg_query(&c, &"SELECT * FROM seawater_composite_child")
    if pg_ok(&composite_parent) == 0 || pg_ok(&composite_parent_pk) == 0 || pg_ok(&composite_parent_one) == 0 || pg_ok(&composite_parent_two) == 0 || pg_ok(&composite_child) == 0 || pg_ok(&composite_child_one) == 0 || pg_ok(&composite_child_two) == 0 || pg_ok(&composite_child_null) == 0 || pg_ok(&composite_fk) == 0
        Fd.new(2).write_str(&pg_error(&composite_fk))
        return 240
    if pg_ok(&composite_partial) != 0 || pg_ok(&composite_update_child) != 0 || pg_ok(&composite_delete_parent) != 0 || pg_ok(&composite_update_parent) != 0 || pg_ok(&composite_rows) == 0 || pg_rows(&composite_rows) != 3
        Fd.new(2).write_str(&pg_error(&composite_partial))
        return 241
    composite_fk_drop = pg_query(&c, &"ALTER TABLE seawater_composite_child DROP CONSTRAINT seawater_composite_fk")
    composite_orphan_after_drop = pg_query(&c, &"INSERT INTO seawater_composite_child VALUES (400, 1, 30)")
    composite_pk_drop = pg_query(&c, &"ALTER TABLE seawater_composite_parent DROP CONSTRAINT seawater_composite_parent_pk")
    composite_duplicate_after_pk_drop = pg_query(&c, &"INSERT INTO seawater_composite_parent VALUES (3, 1, 10)")
    if pg_ok(&composite_fk_drop) == 0 || pg_ok(&composite_orphan_after_drop) == 0 || pg_ok(&composite_pk_drop) == 0 || pg_ok(&composite_duplicate_after_pk_drop) == 0
        Fd.new(2).write_str(&pg_error(&composite_pk_drop))
        return 242
    composite_cascade_parent = pg_query(&c, &"CREATE TABLE seawater_composite_cascade_parent (id int, a int, b int)")
    composite_cascade_parent_pk = pg_query(&c, &"ALTER TABLE seawater_composite_cascade_parent ADD CONSTRAINT seawater_composite_cascade_parent_pk PRIMARY KEY (a, b)")
    composite_cascade_parent_row = pg_query(&c, &"INSERT INTO seawater_composite_cascade_parent VALUES (1, 1, 10)")
    composite_cascade_child = pg_query(&c, &"CREATE TABLE seawater_composite_cascade_child (id int, x int, y int)")
    composite_cascade_child_pk = pg_query(&c, &"ALTER TABLE seawater_composite_cascade_child ADD CONSTRAINT seawater_composite_cascade_child_pk PRIMARY KEY (x, y)")
    composite_cascade_child_fk = pg_query(&c, &"ALTER TABLE seawater_composite_cascade_child ADD CONSTRAINT seawater_composite_cascade_child_fk FOREIGN KEY (x, y) REFERENCES seawater_composite_cascade_parent(a, b) ON DELETE CASCADE ON UPDATE CASCADE")
    composite_cascade_child_row = pg_query(&c, &"INSERT INTO seawater_composite_cascade_child VALUES (100, 1, 10)")
    composite_cascade_grandchild = pg_query(&c, &"CREATE TABLE seawater_composite_cascade_grandchild (id int, u int, v int)")
    composite_cascade_grandchild_fk = pg_query(&c, &"ALTER TABLE seawater_composite_cascade_grandchild ADD CONSTRAINT seawater_composite_cascade_grandchild_fk FOREIGN KEY (u, v) REFERENCES seawater_composite_cascade_child(x, y) ON DELETE CASCADE ON UPDATE CASCADE")
    composite_cascade_grandchild_row = pg_query(&c, &"INSERT INTO seawater_composite_cascade_grandchild VALUES (1000, 1, 10)")
    composite_cascade_update = pg_query(&c, &"UPDATE seawater_composite_cascade_parent SET b = 11 WHERE id = 1")
    composite_cascade_child_check = pg_query(&c, &"SELECT * FROM seawater_composite_cascade_child")
    composite_cascade_grandchild_check = pg_query(&c, &"SELECT * FROM seawater_composite_cascade_grandchild")
    composite_cascade_rollback_begin = pg_query(&c, &"BEGIN")
    composite_cascade_rollback_update = pg_query(&c, &"UPDATE seawater_composite_cascade_parent SET b = 12 WHERE id = 1")
    composite_cascade_rollback_child = pg_query(&c, &"SELECT * FROM seawater_composite_cascade_child")
    composite_cascade_rollback = pg_query(&c, &"ROLLBACK")
    composite_cascade_after_rollback = pg_query(&c, &"SELECT * FROM seawater_composite_cascade_child")
    composite_cascade_delete = pg_query(&c, &"DELETE FROM seawater_composite_cascade_parent WHERE id = 1")
    composite_cascade_child_empty = pg_query(&c, &"SELECT * FROM seawater_composite_cascade_child")
    composite_cascade_grandchild_empty = pg_query(&c, &"SELECT * FROM seawater_composite_cascade_grandchild")
    if pg_ok(&composite_cascade_parent) == 0 || pg_ok(&composite_cascade_parent_pk) == 0 || pg_ok(&composite_cascade_parent_row) == 0 || pg_ok(&composite_cascade_child) == 0 || pg_ok(&composite_cascade_child_pk) == 0 || pg_ok(&composite_cascade_child_fk) == 0 || pg_ok(&composite_cascade_child_row) == 0 || pg_ok(&composite_cascade_grandchild) == 0 || pg_ok(&composite_cascade_grandchild_fk) == 0 || pg_ok(&composite_cascade_grandchild_row) == 0 || pg_ok(&composite_cascade_update) == 0 || pg_ok(&composite_cascade_child_check) == 0 || pg_rows(&composite_cascade_child_check) != 1 || pg_ok(&composite_cascade_grandchild_check) == 0 || pg_rows(&composite_cascade_grandchild_check) != 1
        Fd.new(2).write_str(&pg_error(&composite_cascade_update))
        return 243
    if pg_ok(&composite_cascade_rollback_begin) == 0 || pg_ok(&composite_cascade_rollback_update) == 0 || pg_ok(&composite_cascade_rollback_child) == 0 || pg_ok(&composite_cascade_rollback) == 0 || pg_ok(&composite_cascade_after_rollback) == 0 || pg_ok(&composite_cascade_delete) == 0 || pg_ok(&composite_cascade_child_empty) == 0 || pg_rows(&composite_cascade_child_empty) != 0 || pg_ok(&composite_cascade_grandchild_empty) == 0 || pg_rows(&composite_cascade_grandchild_empty) != 0
        Fd.new(2).write_str(&pg_error(&composite_cascade_rollback_update))
        return 244
    create_composite_parent = pg_query(&c, &"CREATE TABLE seawater_create_composite_parent (a int, b int, c int, CONSTRAINT seawater_create_composite_parent_pk PRIMARY KEY (a, b))")
    create_composite_parent_seed = pg_query(&c, &"INSERT INTO seawater_create_composite_parent VALUES (1, 10, 100)")
    create_composite_child = pg_query(&c, &"CREATE TABLE seawater_create_composite_child (x int, y int, CONSTRAINT seawater_create_composite_child_pk PRIMARY KEY (x, y), CONSTRAINT seawater_create_composite_child_fk FOREIGN KEY (x, y) REFERENCES seawater_create_composite_parent(a, b) ON DELETE CASCADE ON UPDATE CASCADE)")
    create_composite_child_seed = pg_query(&c, &"INSERT INTO seawater_create_composite_child VALUES (1, 10)")
    create_composite_null_table = pg_query(&c, &"CREATE TABLE seawater_create_composite_null_child (x int, y int, CONSTRAINT seawater_create_composite_null_fk FOREIGN KEY (x, y) REFERENCES seawater_create_composite_parent(a, b))")
    create_composite_child_null = pg_query(&c, &"INSERT INTO seawater_create_composite_null_child VALUES (1, NULL)")
    create_composite_grandchild = pg_query(&c, &"CREATE TABLE seawater_create_composite_grandchild (u int, v int, CONSTRAINT seawater_create_composite_grandchild_fk FOREIGN KEY (u, v) REFERENCES seawater_create_composite_child(x, y) ON DELETE CASCADE ON UPDATE CASCADE)")
    create_composite_grandchild_seed = pg_query(&c, &"INSERT INTO seawater_create_composite_grandchild VALUES (1, 10)")
    create_composite_bad = pg_query(&c, &"INSERT INTO seawater_create_composite_child VALUES (1, 11)")
    create_composite_partial_target = pg_query(&c, &"CREATE TABLE seawater_create_composite_bad_target (x int, CONSTRAINT bad_target_fk FOREIGN KEY (x) REFERENCES seawater_create_composite_parent(a))")
    create_composite_nonkey_target = pg_query(&c, &"CREATE TABLE seawater_create_composite_nonkey_target (x int, CONSTRAINT nonkey_fk FOREIGN KEY (x) REFERENCES seawater_create_composite_parent(c))")
    create_composite_missing_child = pg_query(&c, &"CREATE TABLE seawater_create_composite_missing_child (x int, CONSTRAINT missing_child_fk FOREIGN KEY (missing) REFERENCES seawater_create_composite_parent(a, b))")
    create_composite_wrong_arity = pg_query(&c, &"CREATE TABLE seawater_create_composite_wrong_arity (x int, y int, z int, CONSTRAINT wrong_arity_fk FOREIGN KEY (x, y, z) REFERENCES seawater_create_composite_parent(a, b))")
    create_composite_wrong_type = pg_query(&c, &"CREATE TABLE seawater_create_composite_wrong_type (x text, y int, CONSTRAINT wrong_type_fk FOREIGN KEY (x, y) REFERENCES seawater_create_composite_parent(a, b))")
    create_composite_update = pg_query(&c, &"UPDATE seawater_create_composite_parent SET b = 12 WHERE a = 1")
    create_composite_child_check = pg_query(&c, &"SELECT * FROM seawater_create_composite_child")
    create_composite_grandchild_check = pg_query(&c, &"SELECT * FROM seawater_create_composite_grandchild")
    create_composite_rollback_begin = pg_query(&c, &"BEGIN")
    create_composite_rollback_update = pg_query(&c, &"UPDATE seawater_create_composite_parent SET b = 13 WHERE a = 1")
    create_composite_rollback = pg_query(&c, &"ROLLBACK")
    create_composite_delete = pg_query(&c, &"DELETE FROM seawater_create_composite_parent WHERE a = 1")
    create_composite_child_empty = pg_query(&c, &"SELECT * FROM seawater_create_composite_child")
    create_composite_grandchild_empty = pg_query(&c, &"SELECT * FROM seawater_create_composite_grandchild")
    if pg_ok(&create_composite_parent) == 0 || pg_ok(&create_composite_parent_seed) == 0 || pg_ok(&create_composite_child) == 0 || pg_ok(&create_composite_child_seed) == 0 || pg_ok(&create_composite_null_table) == 0 || pg_ok(&create_composite_child_null) == 0 || pg_ok(&create_composite_grandchild) == 0 || pg_ok(&create_composite_grandchild_seed) == 0 || pg_ok(&create_composite_update) == 0 || pg_ok(&create_composite_child_check) == 0 || pg_rows(&create_composite_child_check) != 1 || pg_ok(&create_composite_grandchild_check) == 0 || pg_rows(&create_composite_grandchild_check) != 1 || pg_ok(&create_composite_rollback_begin) == 0 || pg_ok(&create_composite_rollback_update) == 0 || pg_ok(&create_composite_rollback) == 0 || pg_ok(&create_composite_delete) == 0 || pg_ok(&create_composite_child_empty) == 0 || pg_rows(&create_composite_child_empty) != 0 || pg_ok(&create_composite_grandchild_empty) == 0 || pg_rows(&create_composite_grandchild_empty) != 0
        Fd.new(2).write_str(&("create composite parent=" + pg_error(&create_composite_parent) + " child=" + pg_error(&create_composite_child) + " child seed=" + pg_error(&create_composite_child_seed) + " grandchild=" + pg_error(&create_composite_grandchild) + " update=" + pg_error(&create_composite_update) + " rollback=" + pg_error(&create_composite_rollback) + " delete=" + pg_error(&create_composite_delete) + " rows=" + pg_rows(&create_composite_child_empty).to_str()))
        Fd.new(2).write_str(&pg_error(&create_composite_child))
        return 245
    if pg_ok(&create_composite_bad) != 0 || pg_ok(&create_composite_partial_target) != 0 || pg_ok(&create_composite_nonkey_target) != 0 || pg_ok(&create_composite_missing_child) != 0 || pg_ok(&create_composite_wrong_arity) != 0 || pg_ok(&create_composite_wrong_type) != 0
        return 246
    create_composite_bad_message = pg_error(&create_composite_bad)
    if create_composite_bad_message.index_of(&d"23503") < 0 || create_composite_bad_message.index_of(&d"seawater_create_composite_child_fk") < 0
        Fd.new(2).write_str(&("Composite FK diagnostic: " + create_composite_bad_message))
        return 248
    fk_rollback_child = pg_query(&c, &"CREATE TABLE seawater_fk_rollback_child (parent_id int)")
    fk_rollback_begin = pg_query(&c, &"BEGIN")
    fk_rollback_add = pg_query(&c, &"ALTER TABLE seawater_fk_rollback_child ADD CONSTRAINT fk_rollback FOREIGN KEY (parent_id) REFERENCES seawater_fk_parent (id)")
    fk_rollback = pg_query(&c, &"ROLLBACK")
    fk_rollback_orphan = pg_query(&c, &"INSERT INTO seawater_fk_rollback_child (parent_id) VALUES (99)")
    if pg_ok(&fk_rollback_child) == 0 || pg_ok(&fk_rollback_begin) == 0 || pg_ok(&fk_rollback_add) == 0 || pg_ok(&fk_rollback) == 0 || pg_ok(&fk_rollback_orphan) == 0
        Fd.new(2).write_str(&pg_error(&fk_rollback_add))
        return 231
    cascade_parent = pg_query(&c, &"CREATE TABLE seawater_cascade_parent (id int PRIMARY KEY)")
    cascade_parent_one = pg_query(&c, &"INSERT INTO seawater_cascade_parent VALUES (1)")
    cascade_parent_two = pg_query(&c, &"INSERT INTO seawater_cascade_parent VALUES (2)")
    cascade_child = pg_query(&c, &"CREATE TABLE seawater_cascade_child (id int PRIMARY KEY, parent_id int REFERENCES seawater_cascade_parent(id) ON DELETE CASCADE ON UPDATE CASCADE)")
    cascade_child_seed = pg_query(&c, &"INSERT INTO seawater_cascade_child VALUES (10, 1)")
    cascade_alter = pg_query(&c, &"CREATE TABLE seawater_cascade_alter (id int PRIMARY KEY, parent_id int)")
    cascade_alter_seed = pg_query(&c, &"INSERT INTO seawater_cascade_alter VALUES (20, 1)")
    cascade_alter_fk = pg_query(&c, &"ALTER TABLE seawater_cascade_alter ADD CONSTRAINT seawater_cascade_alter_fk FOREIGN KEY (parent_id) REFERENCES seawater_cascade_parent(id) ON DELETE CASCADE ON UPDATE CASCADE")
    cascade_grandchild = pg_query(&c, &"CREATE TABLE seawater_cascade_grandchild (id int PRIMARY KEY, child_id int REFERENCES seawater_cascade_child(id) ON DELETE CASCADE ON UPDATE CASCADE)")
    cascade_grandchild_seed = pg_query(&c, &"INSERT INTO seawater_cascade_grandchild VALUES (100, 10)")
    cascade_audit = pg_query(&c, &"CREATE TABLE seawater_cascade_audit (parent_id int REFERENCES seawater_cascade_parent(id))")
    cascade_audit_seed = pg_query(&c, &"INSERT INTO seawater_cascade_audit VALUES (2)")
    cascade_parent_update = pg_query(&c, &"UPDATE seawater_cascade_parent SET id = 11 WHERE id = 1")
    cascade_child_update = pg_query(&c, &"SELECT * FROM seawater_cascade_child")
    cascade_alter_update = pg_query(&c, &"SELECT * FROM seawater_cascade_alter")
    cascade_begin = pg_query(&c, &"BEGIN")
    cascade_rollback_delete = pg_query(&c, &"DELETE FROM seawater_cascade_parent WHERE id = 11")
    cascade_rollback_read = pg_query(&c, &"SELECT * FROM seawater_cascade_grandchild")
    cascade_rollback = pg_query(&c, &"ROLLBACK")
    cascade_rollback_check = pg_query(&c, &"SELECT * FROM seawater_cascade_grandchild")
    cascade_child_key_update = pg_query(&c, &"UPDATE seawater_cascade_child SET id = 12 WHERE id = 10")
    cascade_grandchild_update = pg_query(&c, &"SELECT * FROM seawater_cascade_grandchild")
    cascade_restrict = pg_query(&c, &"DELETE FROM seawater_cascade_parent WHERE id = 2")
    cascade_restrict_check = pg_query(&c, &"SELECT * FROM seawater_cascade_parent")
    cascade_delete_audit = pg_query(&c, &"DELETE FROM seawater_cascade_audit WHERE parent_id = 2")
    cascade_delete = pg_query(&c, &"DELETE FROM seawater_cascade_parent WHERE id = 11")
    cascade_child_empty = pg_query(&c, &"SELECT * FROM seawater_cascade_child")
    cascade_alter_empty = pg_query(&c, &"SELECT * FROM seawater_cascade_alter")
    cascade_grandchild_empty = pg_query(&c, &"SELECT * FROM seawater_cascade_grandchild")
    cascade_delete_second = pg_query(&c, &"DELETE FROM seawater_cascade_parent WHERE id = 2")
    cascade_self = pg_query(&c, &"CREATE TABLE seawater_cascade_self (id int PRIMARY KEY, parent_id int REFERENCES seawater_cascade_self(id) ON DELETE CASCADE ON UPDATE CASCADE)")
    cascade_self_root = pg_query(&c, &"INSERT INTO seawater_cascade_self VALUES (1, NULL)")
    cascade_self_child = pg_query(&c, &"INSERT INTO seawater_cascade_self VALUES (2, 1)")
    cascade_self_update = pg_query(&c, &"UPDATE seawater_cascade_self SET id = 10 WHERE id = 1")
    cascade_self_updated = pg_query(&c, &"SELECT * FROM seawater_cascade_self")
    cascade_self_delete = pg_query(&c, &"DELETE FROM seawater_cascade_self WHERE id = 10")
    cascade_self_empty = pg_query(&c, &"SELECT * FROM seawater_cascade_self")
    if pg_ok(&cascade_parent) == 0 || pg_ok(&cascade_parent_one) == 0 || pg_ok(&cascade_parent_two) == 0 || pg_ok(&cascade_child) == 0 || pg_ok(&cascade_child_seed) == 0 || pg_ok(&cascade_alter) == 0 || pg_ok(&cascade_alter_seed) == 0 || pg_ok(&cascade_alter_fk) == 0 || pg_ok(&cascade_grandchild) == 0 || pg_ok(&cascade_grandchild_seed) == 0 || pg_ok(&cascade_audit) == 0 || pg_ok(&cascade_audit_seed) == 0 || pg_ok(&cascade_parent_update) == 0 || pg_ok(&cascade_child_update) == 0 || pg_rows(&cascade_child_update) != 1 || pg_get(&cascade_child_update, 0, 1).eq(&"11") == 0 || pg_ok(&cascade_alter_update) == 0 || pg_get(&cascade_alter_update, 0, 1).eq(&"11") == 0
        Fd.new(2).write_str(&pg_error(&cascade_child_update))
        return 240
    if pg_ok(&cascade_begin) == 0 || pg_ok(&cascade_rollback_delete) == 0 || pg_ok(&cascade_rollback_read) == 0 || pg_rows(&cascade_rollback_read) != 0 || pg_ok(&cascade_rollback) == 0 || pg_ok(&cascade_rollback_check) == 0 || pg_rows(&cascade_rollback_check) != 1
        Fd.new(2).write_str(&("cascade rollback sequence failed; begin=" + pg_error(&cascade_begin) + " delete=" + pg_error(&cascade_rollback_delete) + " read=" + pg_error(&cascade_rollback_read) + " rollback=" + pg_error(&cascade_rollback) + " check=" + pg_error(&cascade_rollback_check) + " rows=" + pg_rows(&cascade_rollback_read).to_str() + "/" + pg_rows(&cascade_rollback_check).to_str() + "\\n"))
        return 241
    if pg_ok(&cascade_child_key_update) == 0 || pg_ok(&cascade_grandchild_update) == 0 || pg_get(&cascade_grandchild_update, 0, 1).eq(&"12") == 0
        Fd.new(2).write_str(&pg_error(&cascade_grandchild_update))
        return 242
    if pg_ok(&cascade_restrict) != 0 || pg_ok(&cascade_restrict_check) == 0 || pg_rows(&cascade_restrict_check) != 2 || pg_ok(&cascade_delete_audit) == 0 || pg_ok(&cascade_delete) == 0 || pg_ok(&cascade_child_empty) == 0 || pg_rows(&cascade_child_empty) != 0 || pg_ok(&cascade_alter_empty) == 0 || pg_rows(&cascade_alter_empty) != 0 || pg_ok(&cascade_grandchild_empty) == 0 || pg_rows(&cascade_grandchild_empty) != 0 || pg_ok(&cascade_delete_second) == 0 || pg_ok(&cascade_self) == 0 || pg_ok(&cascade_self_root) == 0 || pg_ok(&cascade_self_child) == 0 || pg_ok(&cascade_self_update) == 0 || pg_ok(&cascade_self_updated) == 0 || pg_get(&cascade_self_updated, 1, 1).eq(&"10") == 0 || pg_ok(&cascade_self_delete) == 0 || pg_ok(&cascade_self_empty) == 0 || pg_rows(&cascade_self_empty) != 0
        Fd.new(2).write_str(&pg_error(&cascade_restrict))
        return 243
    ddl_rollback_begin = pg_query(&c, &"BEGIN")
    if pg_ok(&ddl_rollback_begin) == 0
        return 114
    ddl_rollback_create = pg_query(&c, &"CREATE TABLE seawater_txn_ddl_rollback (id int)")
    if pg_ok(&ddl_rollback_create) == 0
        return 115
    ddl_rollback = pg_query(&c, &"ROLLBACK")
    if pg_ok(&ddl_rollback) == 0
        return 116
    ddl_rollback_absent = pg_query(&c, &"SELECT * FROM seawater_txn_ddl_rollback")
    if pg_ok(&ddl_rollback_absent) != 0
        return 117
    ddl_begin = pg_query(&c, &"BEGIN")
    if pg_ok(&ddl_begin) == 0
        return 101
    ddl_create = pg_query(&c, &"CREATE TABLE seawater_txn_ddl (id int NOT NULL)")
    if pg_ok(&ddl_create) == 0
        Fd.new(2).write_str(&pg_error(&ddl_create))
        return 102
    ddl_insert = pg_query(&c, &"INSERT INTO seawater_txn_ddl (id) VALUES (7)")
    if pg_ok(&ddl_insert) == 0
        return 103
    ddl_commit = pg_query(&c, &"COMMIT")
    if pg_ok(&ddl_commit) == 0
        return 104
    ddl_visible = pg_query(&c, &"SELECT * FROM seawater_txn_ddl")
    if pg_ok(&ddl_visible) == 0 || pg_rows(&ddl_visible) != 1 || pg_get(&ddl_visible, 0, 0).eq(&"7") == 0
        return 105
    ddl_drop_rollback_begin = pg_query(&c, &"BEGIN")
    if pg_ok(&ddl_drop_rollback_begin) == 0
        return 106
    ddl_drop_rollback_drop = pg_query(&c, &"DROP TABLE seawater_txn_ddl")
    if pg_ok(&ddl_drop_rollback_drop) == 0
        return 107
    ddl_drop_rollback = pg_query(&c, &"ROLLBACK")
    if pg_ok(&ddl_drop_rollback) == 0
        return 108
    ddl_after_rollback = pg_query(&c, &"SELECT * FROM seawater_txn_ddl")
    if pg_ok(&ddl_after_rollback) == 0 || pg_rows(&ddl_after_rollback) != 1
        return 109
    ddl_drop_commit_begin = pg_query(&c, &"BEGIN")
    if pg_ok(&ddl_drop_commit_begin) == 0
        return 110
    ddl_drop_commit_drop = pg_query(&c, &"DROP TABLE seawater_txn_ddl")
    if pg_ok(&ddl_drop_commit_drop) == 0
        return 111
    ddl_drop_commit = pg_query(&c, &"COMMIT")
    if pg_ok(&ddl_drop_commit) == 0
        return 112
    ddl_after_commit = pg_query(&c, &"SELECT * FROM seawater_txn_ddl")
    if pg_ok(&ddl_after_commit) != 0
        return 113
    constraint_begin = pg_query(&c, &"BEGIN")
    if pg_ok(&constraint_begin) == 0
        return 82
    constraint_update = pg_query(&c, &"UPDATE seawater_txn SET value = NULL WHERE id = 2")
    if pg_ok(&constraint_update) != 0
        Fd.new(2).write_str(&"NOT NULL violation unexpectedly succeeded")
        return 83
    aborted_query = pg_query(&c, &"SELECT * FROM seawater_txn")
    if pg_ok(&aborted_query) != 0
        Fd.new(2).write_str(&"query unexpectedly succeeded in aborted transaction")
        return 84
    constraint_rollback = pg_query(&c, &"ROLLBACK")
    if pg_ok(&constraint_rollback) == 0
        return 85
    after_constraint_rollback = pg_query(&c, &"SELECT * FROM seawater_txn")
    if pg_ok(&after_constraint_rollback) == 0 || pg_rows(&after_constraint_rollback) != 1 || pg_get(&after_constraint_rollback, 0, 1).eq(&"final") == 0
        return 86
    failed_commit_begin = pg_query(&c, &"BEGIN")
    if pg_ok(&failed_commit_begin) == 0
        return 91
    failed_commit_update = pg_query(&c, &"UPDATE seawater_txn SET value = NULL WHERE id = 2")
    if pg_ok(&failed_commit_update) != 0
        return 92
    failed_commit = pg_query(&c, &"COMMIT")
    if pg_ok(&failed_commit) != 0
        return 93
    after_failed_commit = pg_query(&c, &"SELECT * FROM seawater_txn")
    if pg_ok(&after_failed_commit) == 0 || pg_rows(&after_failed_commit) != 1 || pg_get(&after_failed_commit, 0, 1).eq(&"final") == 0
        return 94
    ddl_again = pg_query(&c, &"BEGIN; CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now()); COMMIT")
    if pg_ok(&ddl_again) == 0
        return 41
    rollback_batch = pg_query(&c, &"BEGIN; CREATE TABLE rolled_back (id int); ROLLBACK")
    if pg_ok(&rollback_batch) == 0
        return 42
    rolled_back = pg_query(&c, &"SELECT * FROM rolled_back")
    if pg_ok(&rolled_back) != 0
        return 43
    failed_batch = pg_query(&c, &"BEGIN; CREATE TABLE failed_batch (id int); INSERT INTO missing_batch_table (id) VALUES (1); COMMIT")
    if pg_ok(&failed_batch) != 0
        return 44
    failed_table = pg_query(&c, &"SELECT * FROM failed_batch")
    if pg_ok(&failed_table) != 0
        return 45
    failed_batch_rollback = pg_query(&c, &"ROLLBACK")
    if pg_ok(&failed_batch_rollback) == 0
        return 98
    missing_version = pg_query_params(&c, &"SELECT 1 FROM schema_migrations WHERE version = $1", &List.new[String]())
    if pg_ok(&missing_version) != 0
        return 46
    version = List.new[String]()
    version.push(d"00;1")
    migration = pg_query_params(&c, &"SELECT 1 FROM schema_migrations WHERE version = $1", &version)
    if pg_ok(&migration) == 0 || pg_rows(&migration) != 1 || pg_cols(&migration) != 1 || pg_get(&migration, 0, 0).eq(&"1") == 0
        Fd.new(2).write_str(&pg_error(&migration))
        return 47
    row = pg_query(&c, &"SELECT * FROM schema_migrations")
    if pg_ok(&row) == 0 || pg_rows(&row) != 1 || pg_cols(&row) != 2 || pg_get(&row, 0, 0).eq(&"00;1") == 0 || pg_is_null(&row, 0, 1) != 0 || pg_get(&row, 0, 1).len() == 0
        return 48
    pg_close(&c)
    reopened = pg_connect(&"127.0.0.1", PORT, &"postgres", &"", &"postgres")
    if pg_conn_ok(&reopened) == 0
        return 49
    durable = pg_query(&reopened, &"SELECT * FROM schema_migrations")
    if pg_ok(&durable) == 0 || pg_rows(&durable) != 1 || pg_cols(&durable) != 2 || pg_get(&durable, 0, 0).eq(&"00;1") == 0 || pg_is_null(&durable, 0, 1) != 0
        return 50
    begin_session = pg_query(&reopened, &"BEGIN")
    if pg_ok(&begin_session) == 0
        return 62
    session_update = pg_query(&reopened, &"UPDATE schema_migrations SET version = 'session-rollback' WHERE version = '00;1'")
    if pg_ok(&session_update) == 0
        Fd.new(2).write_str(&pg_error(&session_update))
        return 63
    staged_read = pg_query(&reopened, &"SELECT 1 FROM schema_migrations WHERE version = 'session-rollback'")
    if pg_ok(&staged_read) == 0 || pg_rows(&staged_read) != 1
        return 64
    rollback_session = pg_query(&reopened, &"ROLLBACK")
    if pg_ok(&rollback_session) == 0
        return 65
    committed_state_read = pg_query(&reopened, &"SELECT 1 FROM schema_migrations WHERE version = '00;1'")
    if pg_ok(&committed_state_read) == 0 || pg_rows(&committed_state_read) != 1
        return 66
    begin_session_commit = pg_query(&reopened, &"BEGIN")
    if pg_ok(&begin_session_commit) == 0
        return 67
    session_params = List.new[String]()
    session_params.push(d"session-extended")
    session_params.push(d"00;1")
    extended_session_update = pg_query_params(&reopened, &"UPDATE schema_migrations SET version = $1 WHERE version = $2", &session_params)
    if pg_ok(&extended_session_update) == 0
        return 68
    extended_staged_read = pg_query(&reopened, &"SELECT 1 FROM schema_migrations WHERE version = 'session-extended'")
    if pg_ok(&extended_staged_read) == 0 || pg_rows(&extended_staged_read) != 1
        return 69
    rollback_extended_session = pg_query(&reopened, &"ROLLBACK")
    if pg_ok(&rollback_extended_session) == 0
        return 70
    begin_session_failed = pg_query(&reopened, &"BEGIN")
    if pg_ok(&begin_session_failed) == 0
        return 71
    bad_session_update = pg_query(&reopened, &"UPDATE schema_migrations SET missing_column = 'bad' WHERE version = '00;1'")
    if pg_ok(&bad_session_update) != 0
        return 72
    aborted_session_query = pg_query(&reopened, &"SELECT * FROM schema_migrations")
    if pg_ok(&aborted_session_query) != 0
        return 73
    rollback_failed_session = pg_query(&reopened, &"ROLLBACK")
    if pg_ok(&rollback_failed_session) == 0
        return 74
    begin_disconnect = pg_query(&reopened, &"BEGIN")
    if pg_ok(&begin_disconnect) == 0
        return 75
    disconnect_update = pg_query(&reopened, &"UPDATE schema_migrations SET version = 'disconnect-discard' WHERE version = '00;1'")
    if pg_ok(&disconnect_update) == 0
        return 76
    pg_close(&reopened)
    after_disconnect = pg_connect(&"127.0.0.1", PORT, &"postgres", &"", &"postgres")
    if pg_conn_ok(&after_disconnect) == 0
        return 77
    disconnect_state = pg_query(&after_disconnect, &"SELECT 1 FROM schema_migrations WHERE version = '00;1'")
    if pg_ok(&disconnect_state) == 0 || pg_rows(&disconnect_state) != 1
        return 78
    reopened = after_disconnect
    committed_update = pg_query(&reopened, &"BEGIN; UPDATE schema_migrations SET version = 'txn-commit' WHERE version = '00;1'; COMMIT")
    if pg_ok(&committed_update) == 0
        Fd.new(2).write_str(&pg_error(&committed_update))
        return 58
    committed_lookup = pg_query(&reopened, &"SELECT 1 FROM schema_migrations WHERE version = 'txn-commit'")
    if pg_ok(&committed_lookup) == 0 || pg_rows(&committed_lookup) != 1
        return 59
    rolled_back_update = pg_query(&reopened, &"BEGIN; UPDATE schema_migrations SET version = 'txn-rollback' WHERE version = 'txn-commit'; ROLLBACK")
    if pg_ok(&rolled_back_update) == 0
        Fd.new(2).write_str(&pg_error(&rolled_back_update))
        return 60
    rollback_lookup = pg_query(&reopened, &"SELECT 1 FROM schema_migrations WHERE version = 'txn-commit'")
    if pg_ok(&rollback_lookup) == 0 || pg_rows(&rollback_lookup) != 1
        return 61
    update_params = List.new[String]()
    update_params.push(d"00;2")
    update_params.push(d"txn-commit")
    updated = pg_query_params(&reopened, &"UPDATE schema_migrations SET version = $1 WHERE version = $2", &update_params)
    if pg_ok(&updated) == 0
        Fd.new(2).write_str(&pg_error(&updated))
        return 51
    updated_version = List.new[String]()
    updated_version.push(d"00;2")
    updated_lookup = pg_query_params(&reopened, &"SELECT 1 FROM schema_migrations WHERE version = $1", &updated_version)
    if pg_ok(&updated_lookup) == 0 || pg_rows(&updated_lookup) != 1
        return 52
    deleted = pg_query_params(&reopened, &"DELETE FROM schema_migrations WHERE version = $1", &updated_version)
    if pg_ok(&deleted) == 0 || pg_affected(&deleted) != 1
        Fd.new(2).write_str(&pg_error(&deleted))
        return 53
    empty_ledger = pg_query(&reopened, &"SELECT * FROM schema_migrations")
    if pg_ok(&empty_ledger) == 0 || pg_rows(&empty_ledger) != 0 || pg_cols(&empty_ledger) != 2
        return 54
    extended_in_table = pg_query(&reopened, &"CREATE TABLE seawater_extended_in (id int, value text)")
    extended_in_seed = pg_query(&reopened, &"INSERT INTO seawater_extended_in VALUES (1, 'one'), (2, 'two'), (3, 'three')")
    extended_in_params = List.new[String]()
    extended_in_params.push(d"selected")
    extended_in_params.push(d"1")
    extended_in_params.push(d"3")
    extended_in_update = pg_query_params(&reopened, &"UPDATE seawater_extended_in SET value = $1 WHERE id IN ($2, $3)", &extended_in_params)
    extended_in_read = pg_query(&reopened, &"SELECT * FROM seawater_extended_in")
    extended_not_in_params = List.new[String]()
    extended_not_in_params.push(d"1")
    extended_not_in_params.push(d"3")
    extended_not_in_delete = pg_query_params(&reopened, &"DELETE FROM seawater_extended_in WHERE id NOT IN ($1, $2)", &extended_not_in_params)
    extended_in_remaining = pg_query(&reopened, &"SELECT * FROM seawater_extended_in")
    if pg_ok(&extended_in_table) == 0 || pg_ok(&extended_in_seed) == 0 || pg_ok(&extended_in_update) == 0 || pg_affected(&extended_in_update) != 2 || pg_ok(&extended_in_read) == 0 || pg_rows(&extended_in_read) != 3 || pg_get(&extended_in_read, 0, 1).eq(&"selected") == 0 || pg_get(&extended_in_read, 2, 1).eq(&"selected") == 0 || pg_ok(&extended_not_in_delete) == 0 || pg_affected(&extended_not_in_delete) != 1 || pg_ok(&extended_in_remaining) == 0 || pg_rows(&extended_in_remaining) != 2 || pg_get(&extended_in_remaining, 0, 0).eq(&"1") == 0 || pg_get(&extended_in_remaining, 1, 0).eq(&"3") == 0
        Fd.new(2).write_str(&("extended IN mutation: update=" + pg_error(&extended_in_update) + " affected=" + pg_affected(&extended_in_update).to_str() + " NOT IN=" + pg_error(&extended_not_in_delete) + " affected=" + pg_affected(&extended_not_in_delete).to_str() + " remaining=" + pg_rows(&extended_in_remaining).to_str()))
        return 79
    batch_error_chain = pg_query(&reopened, &"BEGIN; UPDATE direct_update_returning SET value = 'error-chain' WHERE id = 8 RETURNING *; UPDATE direct_update_returning SET value = 'later-error' WHERE id = 8 RETURNING missing; COMMIT")
    if pg_ok(&batch_error_chain) != 0
        return 95
    pg_close(&reopened)
    error_reopened = pg_connect(&"127.0.0.1", PORT, &"postgres", &"", &"postgres")
    if pg_conn_ok(&error_reopened) == 0
        return 96
    batch_error_state = pg_query(&error_reopened, &"SELECT * FROM direct_update_returning")
    if pg_ok(&batch_error_state) == 0 || pg_get(&batch_error_state, 0, 1).eq(&"batch-chain") == 0
        return 97
    pg_close(&error_reopened)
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
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    sal_bin = Path(args.sal_bin)
    if not sal_bin.is_absolute():
        sal_bin = repo / sal_bin
    server_bin = Path(args.server_bin)
    if not server_bin.is_absolute():
        server_bin = repo / server_bin
    pgsal = (repo.parent / "pgsal").resolve()
    salkit = (repo.parent / "salkit").resolve()
    fixture = Path(args.fixture)
    if not fixture.is_absolute():
        fixture = repo / fixture
    fixture = fixture.resolve()
    port = free_port()
    with tempfile.TemporaryDirectory(prefix="qdb-pgsal-client-") as temp:
        project = Path(temp)
        database = project / "data"
        shutil.copytree(fixture, database)
        (project / "Sal.toml").write_text(
            '[package]\nname = "qdb-pgsal-probe"\nversion = "0.1.0"\n\n'
            '[dependencies]\nio = { std = "io" }\n'
            f'salkit = {{ path = "{salkit}" }}\npgsal = {{ path = "{pgsal}" }}\n'
        )
        (project / "main.sal").write_text(CLIENT.replace("PORT", str(port)))
        subprocess.run([str(sal_bin), "install"], cwd=project, check=True)
        executable = project / "client"
        subprocess.run([str(sal_bin), "build", "main.sal", "-o", str(executable)], cwd=project, check=True)
        server = subprocess.Popen([str(server_bin), "pg-server", str(database), str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            deadline = time.monotonic() + 8
            while True:
                if server.poll() is not None:
                    raise RuntimeError(f"server exited: {server.stderr.read().decode(errors='replace')}")
                try:
                    probe = socket.create_connection(("127.0.0.1", port), timeout=0.2)
                    probe.close()
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise RuntimeError("PostgreSQL listener did not start")
                    time.sleep(0.025)
            subprocess.run([str(executable)], cwd=project, check=True)
            pending = [
                database / ".qdb-sal-db-old",
                database / ".qdb-sal-db-new",
            ]
            pending.extend(database.glob(".qdb-sal-session-txn-*"))
            if any(path.exists() for path in pending):
                raise RuntimeError(f"transaction publication left staging paths: {pending!r}")
        finally:
            server.terminate()
            try:
                server.wait(timeout=2)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
    print("pgsal simple + extended + bound scalar-filter smoke: PASS")


if __name__ == "__main__":
    main()
