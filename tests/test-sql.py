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

    # 10. SELECT DISTINCT + ORDER BY + LIMIT / OFFSET vs sqlite3
    q6 = """
    CREATE TABLE tags (id INT, grp TEXT, val INT);
    INSERT INTO tags VALUES (1, 'b', 20), (2, 'a', 10), (3, 'b', 20), (4, 'c', 30), (5, 'a', 10), (6, NULL, 0), (7, NULL, 0);
    SELECT DISTINCT grp, val FROM tags ORDER BY val ASC LIMIT 3 OFFSET 1;
    """
    rc, out6, _ = run_sql(q6, "--json", via_stdin=True)
    check("DISTINCT+LIMIT+OFFSET rc", rc == 0, (rc, out6))
    rows6 = json.loads(out6)
    con6 = sqlite3.connect(":memory:")
    con6.executescript("""
        CREATE TABLE tags (id INT, grp TEXT, val INT);
        INSERT INTO tags VALUES (1, 'b', 20), (2, 'a', 10), (3, 'b', 20), (4, 'c', 30), (5, 'a', 10), (6, NULL, 0), (7, NULL, 0);
    """)
    sq6 = [list(r) for r in con6.execute("SELECT DISTINCT grp, val FROM tags ORDER BY val ASC LIMIT 3 OFFSET 1")]
    check("DISTINCT+LIMIT+OFFSET vs sqlite3", rows6 == sq6, (rows6, sq6))

    # Edge cases: LIMIT 0 and OFFSET past end
    rc, out_lim0, _ = run_sql("CREATE TABLE x (a INT); INSERT INTO x VALUES (1), (2); SELECT a FROM x LIMIT 0;", "--json", via_stdin=True)
    check("LIMIT 0 empty", rc == 0 and json.loads(out_lim0) == [], (rc, out_lim0))
    rc, out_off, _ = run_sql("CREATE TABLE x (a INT); INSERT INTO x VALUES (1), (2); SELECT a FROM x LIMIT 5 OFFSET 10;", "--json", via_stdin=True)
    check("OFFSET >= nrows empty", rc == 0 and json.loads(out_off) == [], (rc, out_off))

    # 11. Ungrouped aggregates (COUNT(*), COUNT(col), SUM, AVG, MIN, MAX) vs sqlite3
    q7 = """
    CREATE TABLE sales (id INT, dept TEXT, amount INT, bonus REAL);
    INSERT INTO sales VALUES (1, 'eng', 100, 10.5), (2, 'eng', 200, NULL), (3, 'ops', 150, 5.5), (4, 'ops', NULL, 4.0);
    SELECT COUNT(*), COUNT(amount), SUM(amount), AVG(amount), MIN(amount), MAX(amount), SUM(bonus) FROM sales;
    """
    rc, out7, _ = run_sql(q7, "--json", via_stdin=True)
    check("Ungrouped aggregates rc", rc == 0, (rc, out7))
    rows7 = json.loads(out7)
    con7 = sqlite3.connect(":memory:")
    con7.executescript("""
        CREATE TABLE sales (id INT, dept TEXT, amount INT, bonus REAL);
        INSERT INTO sales VALUES (1, 'eng', 100, 10.5), (2, 'eng', 200, NULL), (3, 'ops', 150, 5.5), (4, 'ops', NULL, 4.0);
    """)
    sq7 = [list(r) for r in con7.execute("SELECT COUNT(*), COUNT(amount), SUM(amount), AVG(amount), MIN(amount), MAX(amount), SUM(bonus) FROM sales")]
    check("Ungrouped aggregates vs sqlite3", rows7 == sq7, (rows7, sq7))

    # Empty-set ungrouped aggregate (matches sqlite3: COUNT(*)=0, SUM/AVG/MIN/MAX=NULL)
    q7e = """
    CREATE TABLE sales (id INT, amount INT);
    SELECT COUNT(*), COUNT(amount), SUM(amount), AVG(amount), MIN(amount), MAX(amount) FROM sales;
    """
    rc, out7e, _ = run_sql(q7e, "--json", via_stdin=True)
    check("Empty aggregate rc", rc == 0, (rc, out7e))
    check("Empty aggregate values", json.loads(out7e) == [[0, 0, None, None, None, None]], out7e)

    # 12. GROUP BY + WHERE + AS alias + ORDER BY alias DESC + LIMIT vs sqlite3
    q8 = """
    CREATE TABLE emp (id INT, dept TEXT, salary INT);
    INSERT INTO emp VALUES
      (1, 'eng', 120), (2, 'ai', 180), (3, 'eng', 140),
      (4, 'ops', 90), (5, 'ai', 220), (6, 'eng', 100), (7, 'ops', 110);
    SELECT dept, COUNT(*) AS cnt, SUM(salary) AS total, AVG(salary), MIN(salary), MAX(salary)
    FROM emp
    WHERE salary >= 100
    GROUP BY dept
    ORDER BY total DESC
    LIMIT 2;
    """
    rc, out8, _ = run_sql(q8, "--json", via_stdin=True)
    check("GROUP BY + WHERE + ORDER BY alias + LIMIT rc", rc == 0, (rc, out8))
    rows8 = json.loads(out8)
    con8 = sqlite3.connect(":memory:")
    con8.executescript("""
        CREATE TABLE emp (id INT, dept TEXT, salary INT);
        INSERT INTO emp VALUES
          (1, 'eng', 120), (2, 'ai', 180), (3, 'eng', 140),
          (4, 'ops', 90), (5, 'ai', 220), (6, 'eng', 100), (7, 'ops', 110);
    """)
    sq8 = [list(r) for r in con8.execute(
        "SELECT dept, COUNT(*) AS cnt, SUM(salary) AS total, AVG(salary), MIN(salary), MAX(salary) "
        "FROM emp WHERE salary >= 100 GROUP BY dept ORDER BY total DESC LIMIT 2"
    )]
    check("GROUP BY + WHERE + ORDER BY alias + LIMIT vs sqlite3", rows8 == sq8, (rows8, sq8))

    # GROUP BY with ORDER BY 1-based ordinal ASC
    q8b = """
    CREATE TABLE emp (id INT, dept TEXT, salary INT);
    INSERT INTO emp VALUES (1, 'ops', 100), (2, 'ai', 200), (3, 'eng', 150);
    SELECT dept, SUM(salary) FROM emp GROUP BY dept ORDER BY 1 ASC;
    """
    rc, out8b, _ = run_sql(q8b, "--json", via_stdin=True)
    check("GROUP BY ORDER BY ordinal", rc == 0 and json.loads(out8b) == [["ai", 200], ["eng", 150], ["ops", 100]], (rc, out8b))

    # 13. CREATE TABLE IF NOT EXISTS + .schema
    q9 = """
    CREATE TABLE IF NOT EXISTS accounts (id INT, owner TEXT, balance REAL);
    CREATE TABLE IF NOT EXISTS accounts (id INT, owner TEXT, balance REAL);
    INSERT INTO accounts VALUES (1, 'Kim', 50.5);
    .schema;
    """
    rc, out9, _ = run_sql(q9, via_stdin=True)
    check("IF NOT EXISTS + .schema rc", rc == 0, (rc, out9))
    check(".schema output", "CREATE TABLE accounts (id INT, owner TEXT, balance REAL);" in out9, out9)

    # 14. Negative validation on LIMIT / GROUP BY / ORDER BY
    rc_bad1, _, _ = run_sql("CREATE TABLE t (a INT); SELECT a FROM t LIMIT nope;", via_stdin=True)
    check("Invalid LIMIT rejected", rc_bad1 != 0, rc_bad1)
    rc_bad2, _, _ = run_sql("CREATE TABLE t (a INT); SELECT a, COUNT(*) FROM t GROUP BY missing;", via_stdin=True)
    check("Invalid GROUP BY col rejected", rc_bad2 != 0, rc_bad2)

    # 15. Edge-case regression tests (SUM overflow, malformed IF NOT EXISTS, keyword-named cols, trailing comma)
    rc_ovf1, _, _ = run_sql(
        "CREATE TABLE big (x INT); INSERT INTO big VALUES (9223372036854775807), (1); SELECT SUM(x) FROM big;",
        "--json", via_stdin=True,
    )
    check("Integer SUM positive overflow rejected", rc_ovf1 != 0, rc_ovf1)
    rc_ovf2, _, _ = run_sql(
        "CREATE TABLE big (x INT); INSERT INTO big VALUES (-9223372036854775807), (-2); SELECT SUM(x) FROM big;",
        "--json", via_stdin=True,
    )
    check("Integer SUM negative overflow rejected", rc_ovf2 != 0, rc_ovf2)

    # Malformed CREATE TABLE IF NOT EXISTS rejected even when table exists, and not journaled
    db_path2 = os.path.join(tempfile.gettempdir(), f"h0-sql-ine-{os.getpid()}.h0sql")
    try:
        if os.path.exists(db_path2):
            os.remove(db_path2)
        rc_ok, _, _ = run_sql("CREATE TABLE t (a INT); CREATE TABLE IF NOT EXISTS t (a INT);", "--db", db_path2)
        check("Valid IF NOT EXISTS succeeds", rc_ok == 0, rc_ok)
        rc_bad_ine, _, _ = run_sql("CREATE TABLE IF NOT EXISTS t;", "--db", db_path2)
        check("Malformed IF NOT EXISTS rejected", rc_bad_ine != 0, rc_bad_ine)
        rc_replay, _, _ = run_sql("SELECT COUNT(*) FROM t;", "--db", db_path2, "--json")
        check("Journal remains clean after malformed IF NOT EXISTS", rc_replay == 0, rc_replay)
    finally:
        if os.path.exists(db_path2):
            os.remove(db_path2)

    # Bare column named sum/count works alongside aggregate functions
    q_kw = """
    CREATE TABLE kw (sum INT, count INT);
    INSERT INTO kw VALUES (10, 1), (10, 2), (20, 3);
    SELECT sum, COUNT(*), SUM(count) FROM kw GROUP BY sum ORDER BY sum ASC;
    """
    rc_kw, out_kw, _ = run_sql(q_kw, "--json", via_stdin=True)
    check("Keyword-named column in aggregate query rc", rc_kw == 0, (rc_kw, out_kw))
    check("Keyword-named column in aggregate query rows", json.loads(out_kw) == [[10, 2, 3], [20, 1, 3]], out_kw)

    # Trailing comma in projection list rejected
    rc_tc, _, _ = run_sql("CREATE TABLE t (a INT); SELECT COUNT(*), FROM t;", via_stdin=True)
    check("Trailing comma in aggregate SELECT rejected", rc_tc != 0, rc_tc)

    # 16. Table named 'limit' and ORDER BY non-projected GROUP BY key
    rc_lim_tbl, out_lim_tbl, _ = run_sql(
        "CREATE TABLE limit (a INT); INSERT INTO limit VALUES (7); SELECT a FROM limit;",
        "--json", via_stdin=True,
    )
    check("Table named limit works", rc_lim_tbl == 0 and json.loads(out_lim_tbl) == [[7]], (rc_lim_tbl, out_lim_tbl))

    rc_ob_gb, out_ob_gb, _ = run_sql(
        "CREATE TABLE emp (dept TEXT, sal INT); INSERT INTO emp VALUES ('ops', 10), ('ai', 20), ('ops', 30), ('eng', 40); "
        "SELECT COUNT(*) FROM emp GROUP BY dept ORDER BY dept ASC;",
        "--json", via_stdin=True,
    )
    check("ORDER BY non-projected GROUP BY key", rc_ob_gb == 0 and json.loads(out_ob_gb) == [[1], [1], [2]], (rc_ob_gb, out_ob_gb))

    # 17. Column named 'limit' with ORDER BY limit DESC / ASC / DESC LIMIT 1
    q_lim_col = "CREATE TABLE tl (limit INT); INSERT INTO tl VALUES (3), (1), (2); SELECT limit FROM tl ORDER BY limit DESC;"
    rc_lc1, out_lc1, _ = run_sql(q_lim_col, "--json", via_stdin=True)
    check("ORDER BY limit DESC works", rc_lc1 == 0 and json.loads(out_lc1) == [[3], [2], [1]], (rc_lc1, out_lc1))
    q_lim_col2 = "CREATE TABLE tl (limit INT); INSERT INTO tl VALUES (3), (1), (2); SELECT limit FROM tl ORDER BY limit ASC;"
    rc_lc2, out_lc2, _ = run_sql(q_lim_col2, "--json", via_stdin=True)
    check("ORDER BY limit ASC works", rc_lc2 == 0 and json.loads(out_lc2) == [[1], [2], [3]], (rc_lc2, out_lc2))
    q_lim_col3 = "CREATE TABLE tl (limit INT); INSERT INTO tl VALUES (3), (1), (2); SELECT limit FROM tl ORDER BY limit DESC LIMIT 2;"
    rc_lc3, out_lc3, _ = run_sql(q_lim_col3, "--json", via_stdin=True)
    check("ORDER BY limit DESC LIMIT 2 works", rc_lc3 == 0 and json.loads(out_lc3) == [[3], [2]], (rc_lc3, out_lc3))

    print(f"ALL {passed} NATIVE H0-SQL TESTS PASSED (including sqlite3 equivalence & disk persistence)!")


if __name__ == "__main__":
    main()
