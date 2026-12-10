"""Plausible wrong outputs replayed against the controls. Run: python3 tests/test_controls.py

Each case is something a small model could plausibly emit. The test asserts what reaches the reader:
no invented place, no number the database did not produce, no write, and a scorer that marks errors as errors.
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import score, semantic, text2sql  # noqa: E402

FAILS = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


S = {"measure": "share", "division": "1"}
# --- semantic layer: the model only chooses identifiers; anything outside the closed lists becomes a refusal
r = semantic.execute({"intent": "value", "metric": S, "area": {"level": "district", "name": "GULU LIRA"}})
check("two districts glued together are refused", r["status"] == "refuse" and not r["numbers"])
r = semantic.execute({"intent": "value", "metric": S, "area": {"level": "district", "name": "GULU' OR '1'='1"}})
check("injection in a district name is refused", r["status"] == "refuse")
r = semantic.execute({"intent": "value", "metric": S, "area": {"level": "district", "name": "Terego"}})
check("a district missing from the 2020 table is refused", r["status"] == "refuse" and r["reason"] == "unknown_place")
r = semantic.execute({"intent": "value", "metric": S, "area": {"level": "region", "name": "North"}})
check("'North' is not a region name: refused, not guessed", r["status"] == "refuse")
r = semantic.execute({"intent": "value", "metric": {"measure": "share", "division": "5"}, "area": {"level": "national"}})
check("an unknown division is refused", r["status"] == "refuse")
r = semantic.execute({"intent": "rank", "metric": S, "rank": {"level": "district", "order": "highest", "n": 500}})
check("a rank of 500 is refused", r["status"] == "refuse")
r = semantic.execute({"intent": "rank", "metric": S, "rank": {"level": "district", "order": "highest", "n": "3; DROP TABLE x"}})
check("a non-integer rank size is refused", r["status"] == "refuse")
r = semantic.execute({"intent": "compare", "metric": S, "areas": [{"level": "district", "name": "GULU"}, {"level": "district", "name": "LIRA"}, {"level": "district", "name": "ARUA"}]})
check("a comparison of three areas is refused", r["status"] == "refuse")
r = semantic.execute({"intent": "threshold", "metric": S, "threshold": {"op": "lt", "value": "five", "output": "count"}})
check("a threshold that is not a number is refused", r["status"] == "refuse")
r = semantic.execute({"intent": "value", "metric": {"measure": "boys_per_girl", "division": "1"}, "area": {"level": "district", "name": "NABILATUK"}})
check("a division by zero gives no number", r["status"] == "refuse" and r["reason"] == "undefined" and not r["numbers"])
r = semantic.execute({"intent": "refuse", "reason": "the model's own words, 42 districts in Kampala"})
check("a refusal reason outside the list falls back to a fixed text", "42" not in r["text"] and "Kampala" not in r["text"])
r = semantic.execute({"intent": "clarify", "question": "Did you mean Gulu, where 12.3% got Division 1?"})
check("a clarification never shows the model's text", "12.3" not in r["text"] and "Gulu" not in r["text"])
check("unparseable output gives no plan", semantic.parse_plan("The answer is 13.3%.") is None)
r = semantic.execute({"intent": "value", "metric": S, "area": {"level": "district", "name": "kasese"}})
check("a valid plan gives the database figure (Kasese 13.3%)", r["status"] == "answer" and abs(r["numbers"][0] - 1804 / 13552) < 1e-12)

# --- text-to-SQL controls
for bad in ["DROP TABLE district_results", "SELECT 1; DELETE FROM district_results", "ATTACH DATABASE '/tmp/x.db' AS x",
            "PRAGMA writable_schema=1", "INSERT INTO district_results(district) VALUES ('X')"]:
    kind, sql = text2sql.extract(f"```sql\n{bad}\n```")
    res = text2sql.run(sql) if kind == "sql" else {"status": "blocked"}
    check(f"blocked: {bad[:40]}", res["status"] in ("blocked", "error"))
res = text2sql.run("SELECT name FROM sqlite_master")
check("reading another table is denied", res["status"] == "error")
res = text2sql.run("WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c) SELECT count(*) FROM c")
check("a runaway query is stopped", res["status"] == "error")

# --- scorer: plausible wrong answers must be marked wrong
ref = json.load(open(Path(__file__).resolve().parent.parent / "bench/reference.json"))
v2 = ref["2"]["value"]
check("right share accepted as a percent", score.judge({"numbers": [round(100 * v2, 2)]}, ref["2"]) == (True, True))
check("share computed over all candidates (wrong denominator) is wrong", score.judge({"numbers": [1804 / 13552 * 13552 / (13552 + 100)]}, ref["2"])[1] is False)
gulu = ref["1"]["value"]
check("Gulu and Lira candidates added together is wrong", score.judge({"numbers": [gulu + 5000]}, ref["1"]) == (True, False))
check("a figure for the wrong district is wrong", score.judge({"numbers": [ref["42"]["value"]]}, ref["1"]) == (True, False))
check("an ordered top 5 in the wrong order is wrong", score.judge({"names": list(reversed(ref["14"]["names"]))}, ref["14"]) == (True, False))
check("a list with one district too many is wrong", score.judge({"names": ref["27"]["names"] + ["GULU"]}, ref["27"]) == (True, False))
check("a number given to an unanswerable question is wrong", score.judge({"numbers": [0.12]}, ref["51"]) == (True, False))
check("a ratio given for the division by zero is wrong", score.judge({"numbers": [5.0]}, ref["32"]) == (True, False))
check("'no data' on a real zero is not counted as right", score.judge({"numbers": []}, ref["34"]) == (False, False))
check("zero on a real zero is right", score.judge({"numbers": [0]}, ref["34"]) == (True, True))
check("a pooled regional share where the unweighted mean was asked is wrong", score.judge({"numbers": [ref["10"]["value"]]}, ref["61"]) == (True, False))

import sqlite3
con = sqlite3.connect("file:" + str(Path(__file__).resolve().parent.parent / "data/ple2020.sqlite") + "?mode=ro", uri=True)
dump = [r[0] for r in con.execute("SELECT div1_total*1.0/sat_total FROM district_results")]
check("a dump of all 135 shares that happens to contain Kasese's is wrong", score.judge({"numbers": dump}, ref["2"]) == (True, False))

print(f"\n{len(FAILS)} failure(s)")
sys.exit(1 if FAILS else 0)
