# Fixture `days`

- Source: `../questdb-rust/tests/fixtures/h2/db/days` at questdb-rust commit `2164a0a9b2d0b8b7104ccfb132e74d561d9c78c4`.
- Writer/oracle: QuestDB OSS 10.1.0, commit `e11c837f8a169b533540bd6fa57ef3d520b68ad9`.
- Table: `days`, `PARTITION BY DAY`, WAL disabled, four rows across `2020-01-02` and active partition `2020-01-03.1` (name transaction suffix 1).
- `load.sql` records the deterministic creation/inserts. The binary table files were copied unchanged; the Rust expected-output corpus was not copied.
- `SHA256SUMS` contains hashes relative to this directory. Verify with `sha256sum -c SHA256SUMS`.
