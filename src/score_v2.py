"""Scorer v2 (10 Dec 2026). Scorer v1 (src/score.py) is kept unchanged as the historical scorer.

Every output falls in exactly one of four outcomes:
- correct:  an answer that names the right place(s) and in which every figure shown is right for the place or
            column it is attached to.
- wrong:    an answer with a figure or a name that differs from the reference, including any answer given where
            none was due.
- declined: asked back or declined, with a reason that fits the question (bench/reference_v2.json, declines_ok).
            Only possible on the 19 questions that have no answer in the table.
- failed:   no usable output: a technical error (exception, a plan the code cannot build, unparseable output,
            failed SQL), an empty or NULL SQL result, a refusal of an answerable question, or a refusal or a question
            back whose reason does not fit.

Figures, rule by rule (applied to the answer shown, never to the SQL text):
1. The names are checked as in v1: the first name for "which district", the exact list in order for a top N,
   the same set for a list.
2. Each figure is attached to a place: in the semantic layer by the code that writes the answer; in a SQL result by
   the place named on its row, or by a place named in its column ("kampala_div1", "national_share").
3. A figure attached to a place must equal the indicator the question asks for, for that place (bench/reference_v2.json,
   from hand-written SQL). A figure attached to no place must equal the expected value.
4. Shares are accepted as a fraction or as a percent, within 0.05 point; counts must be exact; gaps either sign when
   the question does not say which way.
5. In a SQL result, each row that names a place must show that place's indicator. Extra columns are allowed only if
   they are true figures of the table for that place (a count column, or a share with UNEB's denominator).
   A share over the wrong denominator is not a true figure.
6. In the semantic layer, the numerator and denominator printed after a share ("1,804 of 13,552") are computed with
   the share by the same code and are not checked apart; a scenario threshold chosen in the plan is not a figure.
7. More than 6 figures for a single-figure question is a dump, and is wrong (as in v1). Identical SQL rows are collapsed
   first (ruling on question 22). Question 21 asks which of two districts is higher: naming Tororo with its right
   share answers it (ruling on question 21).
"""
import json, math, sqlite3
from pathlib import Path

import score  # v1, for the name and count criteria it already had

ROOT = Path(__file__).resolve().parent.parent
REGIONS = {"Central", "Eastern", "Northern", "Western"}
_FACTS = None


def _facts():
    """True figures of the table per place (districts, regions, UGANDA): every count column, and every share with
    UNEB's denominator (candidates minus Division X for Divisions 1 to U, all candidates for Division X)."""
    global _FACTS
    if _FACTS is not None:
        return _FACTS
    con = sqlite3.connect(f"file:{ROOT / 'data/ple2020.sqlite'}?mode=ro", uri=True)
    cols = [r[1] for r in con.execute("PRAGMA table_info(district_results)") if r[2] == "INTEGER" and r[1] not in ("year", "pdf_page")]
    groups = {"UGANDA": "1=1"}
    groups.update({d: f"district='{d}'" for (d,) in con.execute("SELECT district FROM district_results")})
    groups.update({r: f"region='{r}'" for r in REGIONS})
    facts = {}
    for key, where in groups.items():
        row = dict(zip(cols, con.execute(f"SELECT {', '.join(f'SUM({c})' for c in cols)} FROM district_results WHERE {where}").fetchone()))
        vals = list(row.values())
        for sex, den, cden in (("total", "sat_total", "candidates"), ("f", "sat_f", "candidates_f"), ("m", "sat_m", "candidates_m")):
            divs = {d: row[f"div{d}_{sex}"] for d in ("1", "2", "3", "4", "u")}
            for d, n in divs.items():
                vals.append(n / row[den] if row[den] else None)
            vals.append(sum(divs[d] for d in "1234") / row[den] if row[den] else None)
            vals.append(row[f"divx_{sex}"] / row[cden] if row[cden] else None)
        facts[key] = [v for v in vals if v is not None]
    _FACTS = facts
    return facts


def close(x, ref, absval=False):
    if x is None or ref is None or isinstance(x, bool):
        return False
    return score.close(x, ref, isinstance(ref, int) and not isinstance(ref, bool), absval)


def _places():
    con = sqlite3.connect(f"file:{ROOT / 'data/ple2020.sqlite'}?mode=ro", uri=True)
    return {r[0] for r in con.execute("SELECT district FROM district_results")}


DISTRICTS = _places()


def column_place(col):
    """A place named in a SQL column name: 'kampala_div1' -> KAMPALA, 'central_div1_share' -> Central, 'national_share' -> UGANDA."""
    toks = str(col).lower().replace(" ", "_").split("_")
    for i in range(len(toks)):
        for n in (2, 1):
            cand = " ".join(toks[i:i + n]).upper()
            if n == len(toks[i:i + n]) and cand in DISTRICTS:
                return cand
        if toks[i].title() in REGIONS:
            return toks[i].title()
        if toks[i] in ("national", "uganda", "country"):
            return "UGANDA"
    return None


def cells_of(ans, approach, collapse):
    """Return (cells, names, numbers): cells are (place or None, figure, role, row index); names and numbers as shown."""
    if approach == "semantic":
        cells = [(r["name"], r["value"], r["role"], k) for k, r in enumerate(ans.get("rows") or [])]
        return cells, list(ans.get("names", [])), list(ans.get("numbers", []))
    rows = ans.get("rows") or []
    cols = ans.get("cols") or []
    if collapse:
        seen, keep = set(), []
        for r in rows:
            t = json.dumps(r, default=str)
            if t not in seen:
                seen.add(t); keep.append(r)
        rows = keep
    cells, names, numbers = [], [], []
    for k, r in enumerate(rows):
        place = next((v for v in r if isinstance(v, str) and (v in DISTRICTS or v in REGIONS)), None)
        for c, v in zip(cols, r):
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                numbers.append(v)
                cells.append((column_place(c) or place, v, "value", k))
    names = [v for r in rows for v in r if isinstance(v, str) and v in DISTRICTS]
    if not names:
        names = [v for r in rows for v in r if isinstance(v, str) and v in REGIONS]
    return cells, names, numbers


def decline_kind(ans, approach):
    st = ans.get("status")
    if approach == "semantic":
        if st == "clarify":
            return "clarify"
        if st == "refuse":
            if ans.get("reason") == "unparseable" or (ans.get("reason") == "unsupported" and ans.get("error")):
                return "error"
            return ans.get("reason") or "error"
        return "error"
    return {"clarify": "clarify", "refuse": "cannot", "empty": "empty"}.get(st, "error")


def figures_ok(cells, ind, absval, approach):
    facts = _facts()
    rows_with_place, rows_with_indicator = set(), set()
    for place, v, role, k in cells:
        if role in ("component", "threshold", "count"):
            continue
        if v is None or (isinstance(v, float) and math.isnan(v)):
            continue
        if role == "difference":
            vals = [c[1] for c in cells if c[2] == "value" and c[1] is not None]
            if not (("*" in ind and close(v, ind["*"], absval)) or (len(vals) == 2 and close(v, vals[0] - vals[1]))):
                return False
            continue
        target = ind.get(place) if place is not None else ind.get("*")
        if place is not None and approach == "text2sql":
            rows_with_place.add(k)
        if target is not None and close(v, target, absval):
            if place is not None:
                rows_with_indicator.add(k)
            continue
        if approach == "text2sql" and place is not None and any(close(v, f) for f in facts.get(place, [])):
            continue  # a true figure of the table for that place, in an extra column
        return False
    return rows_with_place <= rows_with_indicator


def judge(ans, ref2, approach):
    """Return (outcome, detail). outcome: correct | wrong | declined | failed."""
    kind = ref2["kind"]
    ruling = ref2.get("ruling", {})
    cells, names, numbers = cells_of(ans, approach, collapse=bool(ruling.get("collapse_identical_rows")))
    nums = [n for n in numbers if n is not None and not (isinstance(n, float) and math.isnan(n))]
    given = bool(nums or names)
    if not given:
        dk = decline_kind(ans, approach)
        if kind in ("abstain", "undefined") and dk in ref2["declines_ok"][approach]:
            return "declined", dk
        if dk in ("error", "empty"):
            return "failed", dk
        return "failed", "declined_answerable" if kind not in ("abstain", "undefined") else "reason_does_not_fit"
    if kind in ("abstain", "undefined"):
        return "wrong", "figure_where_none_due"
    v1ref = dict(ref2["v1"], abs=ref2.get("abs", False)) if "abs" in ref2 else ref2["v1"]  # rule 4 also for the v1 check
    _, names_ok = score.judge({"numbers": nums, "names": names}, v1ref)
    if not names_ok and ruling.get("which_of_two"):
        names_ok = names[:1] == [ruling["which_of_two"]]
    if not names_ok:
        return "wrong", "v1_criteria"
    if not figures_ok(cells, ref2["indicator"], ref2.get("abs", False), approach):
        return "wrong", "figure_not_for_its_place"
    return "correct", ""


def load_ref():
    return {int(k): v for k, v in json.load(open(ROOT / "bench/reference_v2.json")).items()}


def score_records(recs, approach, splits):
    """recs: {id: answer}. splits: {name: set of ids}. Returns counts per split, with ids."""
    ref = load_ref()
    out = {}
    for split, ids in splits.items():
        c = {"n": 0, "correct": 0, "wrong": 0, "declined": 0, "failed": 0, "given": 0, "answerable": 0, "resolved": 0,
             "unanswerable": 0, "wrong_on_answerable": 0, "wrong_where_none_due": 0,
             "failed_by": {"error": 0, "empty": 0, "declined_answerable": 0, "reason_does_not_fit": 0}, "ids": {}}
        for i in sorted(ids):
            if i not in recs:
                continue
            o, det = judge(recs[i], ref[i], approach)
            answerable = ref[i]["kind"] not in ("abstain", "undefined")
            c["n"] += 1; c[o] += 1
            c["ids"].setdefault(o, []).append(i)
            c["given"] += o in ("correct", "wrong")
            if answerable:
                c["answerable"] += 1; c["resolved"] += o == "correct"
            else:
                c["unanswerable"] += 1
            if o == "wrong":
                c["wrong_on_answerable" if answerable else "wrong_where_none_due"] += 1
            if o == "failed":
                c["failed_by"][det] += 1
        out[split] = c
    return out
