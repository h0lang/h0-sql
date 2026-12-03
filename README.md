# h0-sql

**A ~135 KB zero-dependency native relational SQL database engine & CLI written in pure [H0](https://github.com/h0lang/h0) — `CREATE TABLE [IF NOT EXISTS]`, `INSERT`, `SELECT [DISTINCT]`, `INNER JOIN`, `WHERE`, `GROUP BY` + `COUNT`/`SUM`/`AVG`/`MIN`/`MAX`, `ORDER BY`, `LIMIT`/`OFFSET`, `UPDATE`, `DELETE`, `DROP TABLE`, `.tables`/`.schema`, JSON/CSV/Table output, and `.h0sql` disk persistence in a single static binary.**

[![h0-sql CI](https://github.com/h0lang/h0-sql/actions/workflows/ci.yml/badge.svg)](https://github.com/h0lang/h0-sql/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/h0lang/h0-sql?label=release)](https://github.com/h0lang/h0-sql/releases/latest)
[![Built with H0](https://img.shields.io/badge/built%20with-H0%20Tape-ff4e7f)](https://h0lang.com)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)

`h0-sql` compiles 9 pure-H0 modules (`src/h0-sql.h0`, `src/sql-ext.h0`, and the 7 `std/sql-*.h0` engine modules) into a single **~112 KB static Linux ELF64 (PIE)** or **~123 KB Windows PE64** executable with **zero external dependencies** (no SQLite C library, no libc, no runtime).

> Prebuilt Linux x64 and Windows x64 binaries are attached to [GitHub Releases](https://github.com/h0lang/h0-sql/releases/latest).

---

## Supported SQL & CLI Features

- **DDL**: `CREATE TABLE [IF NOT EXISTS] name (col TYPE, ...)` (`INT`/`INTEGER`, `REAL`/`FLOAT`/`DOUBLE`, `TEXT`/`VARCHAR`/`CHAR`, `BLOB`, `NULL`), `DROP TABLE [IF EXISTS] name`
- **DML**: `INSERT INTO name [(cols)] VALUES (...), (...)`, `UPDATE name SET col = val [, ...] [WHERE expr]`, `DELETE FROM name [WHERE expr]`
- **Queries**: `SELECT [DISTINCT] expr, ... FROM tbl [INNER JOIN tbl2 ON cond] [WHERE cond] [ORDER BY expr [ASC|DESC], ...] [LIMIT n [OFFSET m]]` with arithmetic (`+`, `-`, `*`, `/`), comparisons, `AND`/`OR`/`NOT`, `IS NULL`/`IS NOT NULL`, `IN`, `BETWEEN`, and `*` projection expansion
- **Aggregates & Grouping**: `COUNT(*)`, `COUNT(col)`, `SUM(col)`, `AVG(col)`, `MIN(col)`, `MAX(col)`, `AS` aliases, `GROUP BY col`, and `ORDER BY` by alias, column, or 1-based ordinal (with `LIMIT`/`OFFSET`)
- **Meta Commands**: `.tables` (lists tables & live row counts), `.schema` (prints `CREATE TABLE` DDL for all tables)
- **Output Formats**: `--table` (default), `--csv` (RFC-4180 quoting), `--json` (JSON array of row arrays)
- **Disk Persistence**: `--db path.h0sql` replays saved DDL/DML on startup and journals every mutating statement across restarts
- **Input Modes**: `-c "SQL"`, `script.sql` file, or `stdin`

## Build & Run

```sh
git clone https://github.com/h0lang/h0.git
git clone https://github.com/h0lang/h0-sql.git
cd h0-sql

# Linux x64 (~112 KB static PIE ELF64)
../h0/h0 build "$PWD/src/h0-sql.h0" --with "$PWD/src/sql-ext.h0" -o h0-sql

# Run inline SQL with JSON output
./h0-sql --json -c "CREATE TABLE t (id INT, name TEXT); INSERT INTO t VALUES (1, 'H0'); SELECT * FROM t;"

# Persist across runs with --db
./h0-sql --db app.h0sql -c "CREATE TABLE users (id INT, name TEXT); INSERT INTO users VALUES (1, 'Alice');"
./h0-sql --db app.h0sql --table -c "SELECT * FROM users;"

# Run test & sqlite3 equivalence suite
python3 -B tests/test-sql.py ./h0-sql
```

## License

Apache 2.0 — part of the [Project H0](https://h0lang.com) native ecosystem.
