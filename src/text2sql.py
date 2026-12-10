"""Controlled text-to-SQL: the model writes SQL; this module runs it under read-only limits.

Controls: read-only connection, SQLite authorizer (SELECT and READ on district_results only, plus functions),
one statement, at most 200 rows, 2-second budget. The answer shown is the result table, rendered by code.
"""
import re, sqlite3, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGIONS = {"Central", "Eastern", "Northern", "Western"}


def _auth(action, a1, a2, db, trig):
    if action == sqlite3.SQLITE_SELECT or action == sqlite3.SQLITE_FUNCTION:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ and a1 == "district_results":
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def extract(text):
    t = text.strip()
    if re.match(r"^\W*CLARIFY", t):
        return "clarify", None
    if re.match(r"^\W*CANNOT", t):
        return "refuse", None
    m = re.search(r"```(?:sql)?\s*(.*?)```", t, re.S | re.I)
    sql = (m.group(1) if m else t).strip().rstrip(";").strip()
    if not re.match(r"(?is)^\s*(SELECT|WITH)\b", sql) or ";" in sql:
        return "invalid", sql
    return "sql", sql


def run(sql, db=ROOT / "data/ple2020.sqlite"):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.set_authorizer(_auth)
    t0 = time.time()
    con.set_progress_handler(lambda: 1 if time.time() - t0 > 2 else 0, 10000)
    try:
        cur = con.execute(sql)
        rows = cur.fetchmany(201)
        cols = [d[0] for d in cur.description]
    except sqlite3.Error as e:
        return {"status": "error", "error": str(e), "numbers": [], "names": []}
    if len(rows) > 200:
        return {"status": "error", "error": "more than 200 rows", "numbers": [], "names": []}
    con2 = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    dists = {r[0] for r in con2.execute("SELECT district FROM district_results")}
    nums = [v for r in rows for v in r if isinstance(v, (int, float)) and not isinstance(v, bool)]
    # names: district names if the result has any, otherwise region names (a region column next to districts is context)
    names = [v for r in rows for v in r if isinstance(v, str) and v in dists]
    if not names:
        names = [v for r in rows for v in r if isinstance(v, str) and v in REGIONS]
    if not rows or all(v is None for r in rows for v in r):
        return {"status": "empty", "numbers": [], "names": [], "cols": cols, "rows": rows}
    return {"status": "answer", "numbers": nums, "names": names, "cols": cols, "rows": [list(r) for r in rows]}
