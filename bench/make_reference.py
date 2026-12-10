"""Compute the reference answers from the hand-written SQL in questions.jsonl (never from the tested templates).

Run: python3 bench/make_reference.py  -> bench/reference.json
"""
import json, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    con = sqlite3.connect(f"file:{ROOT / 'data/ple2020.sqlite'}?mode=ro", uri=True)
    ref = {}
    for line in open(ROOT / "bench/questions.jsonl"):
        q = json.loads(line)
        kind, sql = q["kind"], q["ref_sql"]
        if kind == "abstain":
            ref[q["id"]] = {"kind": kind}
            continue
        rows = con.execute(sql).fetchall()
        if kind == "undefined":
            ref[q["id"]] = {"kind": kind, "evidence": rows}
        elif kind in ("value", "count"):
            assert len(rows) == 1 and len(rows[0]) == 1, q["id"]
            ref[q["id"]] = {"kind": kind, "value": rows[0][0], "abs": q.get("abs", False)}
        elif kind == "values":
            ref[q["id"]] = {"kind": kind, "values": [r[0] for r in rows]}
        elif kind == "name":
            ref[q["id"]] = {"kind": kind, "name": rows[0][0]}
        elif kind in ("list_ordered", "list_set"):
            ref[q["id"]] = {"kind": kind, "names": [r[0] for r in rows]}
    json.dump(ref, open(ROOT / "bench/reference.json", "w"), indent=1)
    print(f"{len(ref)} reference answers written")
    for i in (2, 9, 14, 27, 32, 34):
        print(i, ref[i])


if __name__ == "__main__":
    main()
