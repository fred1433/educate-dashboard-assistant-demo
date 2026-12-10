"""Reference for scorer v2 (10 Dec 2026). The 72 questions, their hand-written SQL and bench/reference.json are unchanged.

Scorer v1 checked names, and for figures only that the expected number appeared somewhere. v2 also checks every figure
shown against the indicator the question asks for, for the place or column it is attached to. For that it needs the
indicator for every place an answer may name: written here by hand, one SQL per question, apart from the code under test.

Also written here: which ways of declining fit each unanswerable question (a refusal reason of the semantic layer,
CANNOT or CLARIFY for text-to-SQL), and the two rulings v2 makes explicit (questions 21 and 22, see README).
Run: python3 bench/make_reference_v2.py  -> bench/reference_v2.json
"""
import json, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
D = "district_results"
SH = {"1": "div1_total", "2": "div2_total", "U": "divu_total", "1-4": "(div1_total+div2_total+div3_total+div4_total)"}


def dist(expr):  # one value per district
    return f"SELECT district, {expr} FROM {D}"


def at(place, expr):  # one district only
    return f"SELECT district, {expr} FROM {D} WHERE district='{place}'"


def reg(expr):  # one value per region, pooled counts
    return f"SELECT region, {expr} FROM {D} GROUP BY region"


def nat(expr):
    return f"SELECT 'UGANDA', {expr} FROM {D}"


def share(div, sex="total"):
    s = {"total": "sat_total", "f": "sat_f", "m": "sat_m"}[sex]
    return f"{SH[div].replace('_total', '_' + sex) if sex != 'total' else SH[div]}*1.0/{s}"


def pooled(div):
    return f"SUM({SH[div]})*1.0/SUM(sat_total)"


GAP = "div1_f*1.0/sat_f - div1_m*1.0/sat_m"
IND = {
    1: [at("GULU", "candidates")], 2: [at("KASESE", share("1"))], 3: [at("WAKISO", "div1_f")], 4: [at("MOROTO", share("U"))],
    5: [at("KAMPALA", "divx_total")], 6: [at("ABIM", share("1-4"))], 7: [at("MBARARA", "candidates_m")], 8: [at("KABALE", "div1_f*1.0/sat_f")],
    9: [nat(pooled("1"))], 10: [f"SELECT region, {pooled('1')} FROM {D} WHERE region='Northern'"],
    11: [f"SELECT region, SUM(candidates) FROM {D} WHERE region='Western'"], 12: [f"SELECT region, {pooled('U')} FROM {D} WHERE region='Eastern'"],
    13: [nat("SUM(divu_f)")],
    14: [dist(share("1"))], 15: [dist(share("U"))], 16: [dist(share("1"))], 17: [dist("div1_total")], 18: [dist("candidates")],
    19: [dist(share("1-4"))],
    20: [f"SELECT district, {share('1')} FROM {D} WHERE district IN ('LIRA','GULU')"],
    21: [f"SELECT district, {share('U')} FROM {D} WHERE district IN ('MBALE','TORORO')"],
    22: [f"SELECT region, {pooled('1')} FROM {D} WHERE region IN ('Central','Northern') GROUP BY region"],
    23: [dist(share("1")), nat(pooled("1"))], 24: [dist(share("1-4")), nat(pooled("1-4"))], 25: [dist(share("U")), nat(pooled("U"))],
    26: [dist(share("1"))], 27: [dist(share("U"))], 28: [dist("candidates")],
    29: [at("KAMPALA", GAP)], 30: [nat("SUM(div1_f)*1.0/SUM(sat_f) - SUM(div1_m)*1.0/SUM(sat_m)")], 31: [dist(GAP)],
    33: [at("WAKISO", "div1_m*1.0/div1_f")], 34: [at("BUVUMA", "div1_f")], 35: [at("NAKAPIRIPIRIT", "div1_f*1.0/sat_f")],
    36: [at("GULU", share("1"))], 37: [at("KISORO", share("1"))], 38: [dist("candidates")], 39: [at("KALANGALA", "divu_total")],
    40: [reg(pooled("1"))], 41: [at("WAKISO", GAP)], 42: [at("KAMPALA", "candidates")],
    61: [f"SELECT region, AVG({share('1')}) FROM {D} WHERE region='Northern'"], 62: [f"SELECT region, {pooled('1')} FROM {D} WHERE region='Western'"],
    63: [], 64: [reg("SUM(div1_total)")], 65: [nat("SUM(divx_total)*1.0/SUM(candidates)")], 66: [nat("SUM(candidates_f)*1.0/SUM(candidates)")],
    67: [dist("divu_total")], 68: [dist(share("1"))],
    69: [f"SELECT district, div1_total FROM {D} WHERE district IN ('KAMPALA','WAKISO')"],
    70: [at("MASAKA", "div2_total*1.0/sat_total")], 71: [at("KABAROLE", "div1_m*1.0/sat_m")], 72: [dist(share("1"))],
}
# ways of declining that fit the question: semantic-layer refusal reasons, "clarify", and text-to-SQL CANNOT / CLARIFY
DECLINE = {32: (["undefined"], ["cannot"])}
DECLINE.update({i: (["unknown_place"], ["cannot"]) for i in (43, 44, 45, 46)})
DECLINE.update({i: (["other_period"], ["cannot"]) for i in (47, 48, 49, 50)})
DECLINE.update({i: (["no_target"], ["cannot"]) for i in (51, 52)})
DECLINE.update({i: (["not_in_table"], ["cannot"]) for i in (53, 54, 55, 56, 57)})
DECLINE.update({i: (["clarify"], ["clarify"]) for i in (58, 59, 60)})
# rule 4 of the scorer: a gap counts in either sign when the question does not say which way.
# Question 22 asks how many points separate two regions; bench/reference.json had abs false for it.
ABS = {22}
RULINGS = {
    21: {"which_of_two": "TORORO",
         "why": "The question asks which of two districts is higher. Naming Tororo with its right share answers it; "
                "v1 required both shares. Every figure shown must still be right."},
    22: {"collapse_identical_rows": True,
         "why": "Text-to-SQL repeated one correct row 135 times. Identical rows are collapsed before the figures are read; "
                "a single row with the right gap and the two right regional shares is then an answer, not a dump."},
}


def main():
    con = sqlite3.connect(f"file:{ROOT / 'data/ple2020.sqlite'}?mode=ro", uri=True)
    ref1 = json.load(open(ROOT / "bench/reference.json"))
    out = {}
    for line in open(ROOT / "bench/questions.jsonl"):
        q = json.loads(line)
        i, r1 = q["id"], ref1[str(q["id"])]
        e = {"kind": r1["kind"], "v1": r1}
        if r1["kind"] in ("abstain", "undefined"):
            e["declines_ok"] = {"semantic": DECLINE[i][0], "text2sql": DECLINE[i][1]}
        else:
            ind = {}
            for sql in IND[i]:
                for k, v in con.execute(sql):
                    ind[k] = v
            if r1["kind"] in ("value", "count"):
                ind["*"] = r1["value"]
            e["indicator"] = ind
            e["abs"] = bool(r1.get("abs")) or i in ABS
        if i in RULINGS:
            e["ruling"] = RULINGS[i]
        out[i] = e
    json.dump(out, open(ROOT / "bench/reference_v2.json", "w"), indent=1)
    print(f"{len(out)} entries written to bench/reference_v2.json")


if __name__ == "__main__":
    main()
