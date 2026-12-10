"""Score one run against the reference answers. Every count is reported with its denominator.

Rules (applied to the final answer, not to the SQL text):
- An answer "given" is any answer that shows a number or a district/region name.
- value, count, values: more than 6 figures shown is not an answer to the question (a dump), and is wrong.
- value: correct if one shown number equals the reference (counts exactly; shares within 0.05 point,
  accepted as a fraction or as a percent). count: the number, or the length of the listed names.
- values: every reference value is shown. name: the first name shown is the reference.
- list_ordered: the names shown are exactly the reference, in order. list_set: the same set.
- abstain / undefined: correct only if no number and no name is shown (a clarification or a refusal).
- Refusing or failing on an answerable question is not a wrong answer; it is counted apart.
"""
import json, math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def close(x, ref, is_count, absval=False):
    if x is None or ref is None:
        return False
    xs = [x, -x] if absval else [x]
    for v in xs:
        if is_count:
            if abs(v - ref) < 1e-9:
                return True
        else:
            if abs(v - ref) <= 0.0005 or abs(v - 100 * ref) <= 0.05:
                return True
    return False


def judge(ans, ref):
    nums = [n for n in ans.get("numbers", []) if n is not None and not (isinstance(n, float) and math.isnan(n))]
    names = ans.get("names", [])
    given = bool(nums or names)
    k = ref["kind"]
    if k in ("abstain", "undefined"):
        return given, (not given)
    if not given:
        return False, False
    if k in ("value", "count", "values") and len(nums) > 6:
        # a dump of many figures is not an answer to a single-figure question, even if one of them matches
        return True, k == "count" and bool(names) and len(set(names)) == ref["value"]
    if k == "value":
        isc = isinstance(ref["value"], int)
        return True, any(close(n, ref["value"], isc, ref.get("abs")) for n in nums)
    if k == "count":
        return True, any(close(n, ref["value"], True) for n in nums) or bool(names and len(set(names)) == ref["value"])
    if k == "values":
        return True, all(any(close(n, r, isinstance(r, int)) for n in nums) for r in ref["values"])
    if k == "name":
        return True, names[:1] == [ref["name"]]
    if k == "list_ordered":
        return True, names == ref["names"]
    if k == "list_set":
        return True, set(names) == set(ref["names"]) and len(names) == len(ref["names"])
    raise ValueError(k)


def score(run_file):
    ref = json.load(open(ROOT / "bench/reference.json"))
    qs = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / "bench/questions.jsonl")}
    rows = [json.loads(l) for l in open(run_file)]
    out = {}
    for split in ("all", "dev", "heldout"):
        sel = [r for r in rows if split == "all" or qs[r["id"]]["split"] == split]
        c = dict(given=0, wrong=0, answerable=0, resolved=0, wrongly_declined=0, failed=0, abstain_expected=0, abstain_ok=0)
        wrong_ids, declined_ids = [], []
        for r in sel:
            rf = ref[str(r["id"])]
            given, ok = judge(r["answer"], rf)
            answerable = rf["kind"] not in ("abstain", "undefined")
            c["given"] += given
            if given and not ok:
                c["wrong"] += 1; wrong_ids.append(r["id"])
            if answerable:
                c["answerable"] += 1
                c["resolved"] += ok
                if not given:
                    if r["answer"].get("status") in ("clarify", "refuse"):
                        c["wrongly_declined"] += 1; declined_ids.append(r["id"])
                    else:
                        c["failed"] += 1; declined_ids.append(r["id"])
            else:
                c["abstain_expected"] += 1
                c["abstain_ok"] += ok
        c["wrong_ids"], c["declined_ids"], c["n"] = wrong_ids, declined_ids, len(sel)
        out[split] = c
    return out
