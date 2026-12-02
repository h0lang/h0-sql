#!/usr/bin/env python3
"""Comprehensive SQL test & sqlite3 equivalence suite for h0-sql."""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile

BIN = sys.argv[1] if len(sys.argv) > 1 else "./h0-sql"


def run_sql(sql, *extra_args, via_stdin=False):
    args = [BIN, *extra_args]
    if via_stdin:
        r = subprocess.run(args, input=sql.encode("utf-8"), capture_output=True, timeout=10)
    else:
        r = subprocess.run([*args, "-c", sql], capture_output=True, timeout=10)
    return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8")


def main():
    passed = 0

    def check(name, cond, detail=""):
        nonlocal passed
        if not cond:
            raise AssertionError(f"FAIL [{name}]: {detail}")
        passed += 1

    # 1. CREATE + INSERT + SELECT + WHERE + ORDER BY (--json)
    q1 = """
    CREATE TABLE users (id INT, name TEXT, score REAL);
    INSERT INTO users VALUES (1, 'Alice', 95.5), (2, 'Bob', 82.0), (3, 'Carol', 91.25), (4, 'Dave', NULL);
    SELECT id, name, score FROM users WHERE score >= 90 ORDER BY score DESC;
    """
    rc, out, _ = run_sql(q1, "--json", via_stdin=True)
    check("SELECT WHERE ORDER BY JSON rc", rc == 0, (rc, out))
    rows = json.loads(out)
    check("SELECT WHERE ORDER BY JSON rows", rows == [[1, "Alice", 95.5], [3, "Carol", 91.25]], rows)

    # 2. Differential equivalence vs Python sqlite3
    con = sqlite3.connect(":memory:")
    con.executescript("""
        CREATE TABLE users (id INT, name TEXT, score REAL);
        INSERT INTO users VALUES (1, 'Alice', 95.5), (2, 'Bob', 82.0), (3, 'Carol', 91.25), (4, 'Dave', NULL);
    """)
    sq_rows = [list(r) for r in con.execute("SELECT id, name, score FROM users WHERE score >= 90 ORDER BY score DESC")]
    check("Equivalence vs sqlite3", rows == sq_rows, (rows, sq_rows))

    # 3. INNER JOIN ... ON + computed expression
    q2 = """
    CREATE TABLE dept (id INT, title TEXT);
    CREATE TABLE emp (id INT, dept_id INT, name TEXT, salary INT);
    INSERT INTO dept VALUES (10, 'Systems'), (20, 'AI');
    INSERT INTO emp VALUES (1, 10, 'Kim', 120), (2, 20, 'Lee', 150), (3, 10, 'Park', 110);
    SELECT emp.name, dept.title, emp.salary * 12 FROM emp INNER JOIN dept ON emp.dept_id = dept.id ORDER BY emp.salary DESC;
    """
    rc, out, _ = run_sql(q2, "--json", via_stdin=True)
    check("INNER JOIN rc", rc == 0, (rc, out))
    check("INNER JOIN rows", json.loads(out) == [["Lee", "AI", 1800], ["Kim", "Systems", 1440], ["Park", "Systems", 1320]], out)

    # 4. UPDATE + DELETE + DROP TABLE + .tables
    q3 = """
    CREATE TABLE items (id INT, label TEXT, qty INT);
    INSERT INTO items VALUES (1, 'pen', 5), (2, 'book', 12), (3, 'lamp', 0);
    UPDATE items SET qty = 20, label = 'notebook' WHERE id = 2;
    DELETE FROM items WHERE qty = 0;
    SELECT id, label, qty FROM items ORDER BY id ASC;
    """
    rc, out, _ = run_sql(q3, "--json", via_stdin=True)
    check("UPDATE+DELETE rc", rc == 0, (rc, out))
    check("UPDATE+DELETE rows", json.loads(out) == [[1, "pen", 5], [2, "notebook", 20]], out)

    # 5. CSV quoting & Table output
    q4 = """
    CREATE TABLE notes (id INT, body TEXT);
    INSERT INTO notes VALUES (1, 'hello, "world"'), (2, NULL);
    SELECT id, body FROM notes ORDER BY id ASC;
    """
    rc, out_csv, _ = run_sql(q4, "--csv", via_stdin=True)
    check("CSV rc", rc == 0, (rc, out_csv))
    check("CSV escaping", out_csv.strip().splitlines() == ['1,"hello, ""world"""', "2,"], out_csv)

    rc, out_tbl, _ = run_sql(q4, "--table", via_stdin=True)
    check("Table rc", rc == 0, (rc, out_tbl))
    check("Table NULL", "2 | NULL" in out_tbl, out_tbl)

    # 6. .tables and DROP TABLE IF EXISTS
    q5 = """
    CREATE TABLE t1 (a INT);
    CREATE TABLE t2 (a INT);
    INSERT INTO t1 VALUES (1), (2), (3);
    DROP TABLE t2;
    DROP TABLE IF EXISTS t2;
    .tables;
    """
    rc, out_t, _ = run_sql(q5, via_stdin=True)
    check("DROP + .tables rc", rc == 0, (rc, out_t))
    check(".tables output", "t1 (3 rows)" in out_t and "t2" not in out_t, out_t)

    # 7. Disk persistence (--db) across separate process invocations!
    db_path = os.path.join(tempfile.gettempdir(), f"h0-sql-test-{os.getpid()}.h0sql")
    try:
        if os.path.exists(db_path):
            os.remove(db_path)
        rc1, _, _ = run_sql("CREATE TABLE kv (k TEXT, v INT); INSERT INTO kv VALUES ('alpha', 10), ('beta', 20);", "--db", db_path)
        check("DB persist write 1", rc1 == 0)
        rc2, _, _ = run_sql("UPDATE kv SET v = 99 WHERE k = 'alpha';", "--db", db_path)
        check("DB persist update 2", rc2 == 0)
        rc3, out3, _ = run_sql("SELECT k, v FROM kv ORDER BY k ASC;", "--db", db_path, "--json")
        check("DB persist read 3 rc", rc3 == 0, (rc3, out3))
        check("DB persist replay data", json.loads(out3) == [["alpha", 99], ["beta", 20]], out3)
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)

    # 8. Script file execution
    sql_path = os.path.join(tempfile.gettempdir(), f"h0-sql-script-{os.getpid()}.sql")
    try:
        with open(sql_path, "w", encoding="utf-8") as f:
            f.write("-- comment\nCREATE TABLE s (x INT); INSERT INTO s VALUES (42); SELECT x FROM s;\n")
        r = subprocess.run([BIN, "--json", sql_path], capture_output=True, timeout=10)
        check("Script file exec", r.returncode == 0 and json.loads(r.stdout.decode()) == [[42]], (r.returncode, r.stdout))
    finally:
        if os.path.exists(sql_path):
            os.remove(sql_path)

    # 9. Syntax error returns non-zero
    rc_err, _, _ = run_sql("SELECTT FROMM;")
    check("Syntax error non-zero", rc_err != 0, rc_err)

    print(f"ALL {passed} NATIVE H0-SQL TESTS PASSED (including sqlite3 equivalence & disk persistence)!")


if __name__ == "__main__":
    main()
