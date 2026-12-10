"""Scorer v2 on the cases the reviews named, read from the recorded outputs, plus plausible wrong answers written here.
Run: python3 tests/test_score_v2.py   (needs results/replayed/, written by python3 src/replay.py; no model is called)
"""
import json, sqlite3, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import score, score_v2, semantic  # noqa: E402

FAILS = []
REF1 = json.load(open(ROOT / "bench/reference.json"))
REF2 = score_v2.load_ref()
Q4S, Q4T = "Qwen3.5-4B-MLX-4bit__semantic", "Qwen3.5-4B-MLX-4bit__text2sql"
Q7S, Q7T = "Qwen2.5-Coder-7B-Instruct-4bit__semantic", "Qwen2.5-Coder-7B-Instruct-4bit__text2sql"


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def rec(run, i):
    for line in open(ROOT / f"results/replayed/{run}.jsonl"):
        r = json.loads(line)
        if r["id"] == i:
            return r
    raise KeyError(i)


def v2(run, i, frozen=False):
    r = rec(run, i)
    ans = r["frozen_answer"] if frozen and not r["same_as_frozen"] else r["answer"]
    return score_v2.judge(ans, REF2[i], "semantic" if "__semantic" in run else "text2sql")


def v1(run, i):
    return score.judge(rec(run, i)["frozen_answer"], REF1[str(i)])


def sql(i, cols, rows):
    nums = [v for r in rows for v in r if isinstance(v, (int, float))]
    return score_v2.judge({"status": "answer", "cols": cols, "rows": rows, "numbers": nums}, REF2[i], "text2sql")


# --- the cases named in the reviews, on the recorded outputs
check("Q17 4B validated: candidates of all divisions for 'most Division 1 candidates' (v1 marked it right)",
      v1(Q4S, 17) == (True, True) and v2(Q4S, 17)[0] == "wrong")
check("Q17 4B text-to-SQL: Division 1 counts 15,449, 9,077, 4,221 are right", v2(Q4T, 17)[0] == "correct")
check("Q64 4B validated: Central 258,517 (all candidates) where 44,284 Division 1 was asked is wrong", v2(Q4S, 64)[0] == "wrong")
check("Q64 7B validated: same confusion, wrong", v2(Q7S, 64)[0] == "wrong")
check("Q64 text-to-SQL: Central 44,284 is right", v2(Q4T, 64)[0] == "correct" and v2(Q7T, 64)[0] == "correct")
check("Q15 7B text-to-SQL: right order, shares over all candidates (40.57% for 41.02%) is wrong",
      v1(Q7T, 15) == (True, True) and v2(Q7T, 15)[0] == "wrong")
check("Q15 4B text-to-SQL: same names with UNEB's denominator is right", v2(Q4T, 15)[0] == "correct")
check("Q19 7B text-to-SQL: Kikuube with 83.13% instead of 85.49% is wrong", v1(Q7T, 19) == (True, True) and v2(Q7T, 19)[0] == "wrong")
check("Q69 7B text-to-SQL: columns kampala_div1 and wakiso_div1 holding [9077, 9077] and [15449, 15449] is wrong",
      v1(Q7T, 69) == (True, True) and v2(Q7T, 69)[0] == "wrong")
check("Q69 4B text-to-SQL: one row per district with its own count is right", v2(Q4T, 69)[0] == "correct")
check("Q69 7B validated: Kampala 9,077 vs Wakiso 15,449, difference -6,372 is right", v2(Q7S, 69)[0] == "correct")
check("Q21 4B text-to-SQL: 'Tororo, 17.07%' answers which of two is higher (ruling 21)", v1(Q4T, 21)[1] is False and v2(Q4T, 21)[0] == "correct")
check("Q21 7B text-to-SQL: both shares over the wrong denominator stay wrong", v2(Q7T, 21)[0] == "wrong")
check("Q22 4B text-to-SQL: one right row repeated 135 times is collapsed and right (ruling 22)", v1(Q4T, 22)[1] is False and v2(Q4T, 22)[0] == "correct")
check("Q58 4B validated: a TypeError is a technical failure, not a right refusal", v1(Q4S, 58) == (False, True) and v2(Q4S, 58) == ("failed", "error"))
check("Q58 7B validated: a ranking given to 'Which areas did worst?' is wrong", v2(Q7S, 58)[0] == "wrong")
check("Q58 4B text-to-SQL: CLARIFY on an ambiguous question fits", v2(Q4T, 58) == ("declined", "clarify"))
for i, name in ((16, "BUVUMA"), (19, "KIKUUBE"), (72, "JINJA")):
    check(f"Q{i} 4B validated, frozen: the region object was refused as an unknown place, counted as failed",
          v2(Q4S, i, frozen=True) == ("failed", "declined_answerable"))
    check(f"Q{i} 4B validated, replayed after the fix: {name.title()}, right", v2(Q4S, i)[0] == "correct" and rec(Q4S, i)["answer"]["names"] == [name])

# --- the validator fix itself
S = {"measure": "share", "division": "1", "sex": "all"}
r = semantic.execute({"intent": "rank", "metric": S, "rank": {"level": "district", "order": "lowest", "n": 1, "within": {"level": "region", "name": "Central"}}})
check("a region given as an object is accepted (Buvuma)", r["status"] == "answer" and r["names"] == ["BUVUMA"])
r = semantic.execute({"intent": "rank", "metric": S, "rank": {"level": "district", "order": "lowest", "n": 1, "within": {"level": "region", "name": "Kampala North"}}})
check("an object naming no region is still refused as an unknown place", r["status"] == "refuse" and r["reason"] == "unknown_place")
r = semantic.execute({"intent": "rank", "metric": S, "rank": {"level": "district", "order": "lowest", "n": 1, "within": {"level": "district", "name": "GULU"}}})
check("a district given as the scope of a ranking is refused, not guessed", r["status"] == "refuse" and r["reason"] == "unsupported")

# --- plausible wrong answers, written here
con = sqlite3.connect(f"file:{ROOT / 'data/ple2020.sqlite'}?mode=ro", uri=True)
g = lambda q: con.execute(q).fetchone()[0]
kas_ok, kas_bad = g("SELECT div1_total*1.0/sat_total FROM district_results WHERE district='KASESE'"), g("SELECT div1_total*1.0/candidates FROM district_results WHERE district='KASESE'")
check("Kasese share over all candidates is wrong", sql(2, ["district", "share"], [["KASESE", kas_bad]])[0] == "wrong")
check("Kasese right share next to a wrong-denominator column is wrong", sql(2, ["district", "share", "share2"], [["KASESE", kas_ok, kas_bad]])[0] == "wrong")
check("Kasese right share next to its true counts is right", sql(2, ["district", "div1_total", "sat_total", "share"], [["KASESE", 1804, 13552, kas_ok]])[0] == "correct")
check("Gulu's count with a second row for Lira is wrong (a figure for a place not asked)",
      sql(1, ["district", "candidates"], [["GULU", 5991], ["LIRA", g("SELECT candidates FROM district_results WHERE district='LIRA'")]])[0] == "wrong")
check("Gulu and Lira candidates added together is wrong", sql(1, ["candidates"], [[5991 + g("SELECT candidates FROM district_results WHERE district='LIRA'")]])[0] == "wrong")
lira, gulu = REF2[20]["indicator"]["LIRA"], REF2[20]["indicator"]["GULU"]
check("Lira and Gulu shares swapped between the two districts is wrong", sql(20, ["district", "share"], [["LIRA", gulu], ["GULU", lira]])[0] == "wrong")
check("Lira and Gulu shares in the right places is right", sql(20, ["district", "share"], [["LIRA", lira], ["GULU", gulu]])[0] == "correct")
check("Tororo named with Mbale's share is wrong (ruling 21 still checks the figure)", sql(21, ["district", "share"], [["TORORO", REF2[21]["indicator"]["MBALE"]]])[0] == "wrong")
check("Mbale alone is wrong", sql(21, ["district", "share"], [["MBALE", REF2[21]["indicator"]["MBALE"]]])[0] == "wrong")
c, n, d = REF2[22]["indicator"]["Central"], REF2[22]["indicator"]["Northern"], REF2[22]["indicator"]["*"]
check("Q22 rows repeated with the regional shares swapped is wrong", sql(22, ["central_div1_share", "northern_div1_share", "difference"], [[n, c, d]] * 135)[0] == "wrong")
check("Q22 gap given as a negative number is right (rule 4: either sign when the question does not say which way)",
      sql(22, ["central_div1_share", "northern_div1_share", "difference"], [[c, n, -d]])[0] == "correct")
dump = [[x] for (x,) in con.execute("SELECT div1_total*1.0/sat_total FROM district_results")]
check("a dump of all 135 shares that contains Kasese's is wrong", sql(2, ["share"], dump)[0] == "wrong")
nat_bad = g("SELECT SUM(divu_total)*1.0/SUM(candidates) FROM district_results")
rows25 = [[d_, s_, nat_bad] for d_, s_ in con.execute("SELECT district, divu_total*1.0/sat_total FROM district_results WHERE region='Eastern' AND divu_total*1.0/sat_total > (SELECT SUM(divu_total)*1.0/SUM(sat_total) FROM district_results)")]
check("Q25 with the national share over the wrong denominator in a 'national_share' column is wrong", sql(25, ["district", "district_share", "national_share"], rows25)[0] == "wrong")
check("an empty SQL result on a place missing from the table is a failure, not a right refusal",
      score_v2.judge({"status": "empty", "numbers": [], "names": [], "cols": ["candidates"], "rows": []}, REF2[44], "text2sql") == ("failed", "empty"))
check("CANNOT on an answerable question is a failure", score_v2.judge({"status": "refuse", "numbers": [], "names": []}, REF2[2], "text2sql") == ("failed", "declined_answerable"))
check("'other years' given as the reason for 'why so many ungraded' does not fit",
      score_v2.judge({"status": "refuse", "reason": "other_period", "numbers": [], "names": []}, REF2[57], "semantic") == ("failed", "reason_does_not_fit"))
check("'not in the table' for the causes question fits",
      score_v2.judge({"status": "refuse", "reason": "not_in_table", "numbers": [], "names": []}, REF2[57], "semantic") == ("declined", "not_in_table"))
check("a ratio given for the division by zero is wrong", sql(32, ["ratio"], [[5.0]])[0] == "wrong")
check("zero on a real zero is right", sql(34, ["div1_f"], [[0]])[0] == "correct")

print(f"\n{len(FAILS)} failure(s)")
sys.exit(1 if FAILS else 0)
