"""Assemble site/data.json from the recorded runs, the reference answers, the database and the memory budget.

Run after the bench, the replay and the summary: python3 src/build_site_data.py --case-run <slug>__semantic --runs ...
Reads the replayed runs (results/replayed/, scorer v2) and results/summary.json.
Names, numbers, dates, pages and definitions are written by this code from the database and the run files.
The only model text on the page is the raw model output, shown as such inside "How the answer was reached".
"""
import argparse, json, sqlite3, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import score_v2, semantic  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CAT_LABEL = {"value": "District figures", "aggregate": "Region and national", "rank": "Rankings", "compare": "Comparisons",
             "vs_national": "Against the national figure", "threshold": "Scenario thresholds", "gender": "Girls and boys",
             "ratio": "Ratios", "trap_div0": "Division by zero", "trap_zero": "Real zeros", "reformulation": "Unusual wording",
             "trap_place": "Places not in the table", "trap_period": "Other periods", "trap_target": "Targets",
             "trap_scope": "Outside the table", "ambiguous": "Ambiguous", "definition": "Definitions"}
CAT_ORDER = ["value", "aggregate", "compare", "rank", "vs_national", "threshold", "gender", "ratio", "trap_zero", "definition",
             "reformulation", "trap_div0", "trap_place", "trap_period", "trap_target", "trap_scope", "ambiguous"]
CAT_SHORT = {"value": "District", "aggregate": "Region / national", "compare": "Pairs", "rank": "Rank", "vs_national": "Nat.",
             "threshold": "Cut-off", "gender": "Sex", "ratio": "Ratio", "trap_zero": "Zeros", "definition": "Definition",
             "reformulation": "Odd wording", "trap_div0": "÷0", "trap_place": "Places", "trap_period": "Years",
             "trap_target": "Target", "trap_scope": "Outside", "ambiguous": "Vague"}
OUTCOME_WORDS = {"ok": "Right answer", "wrong": "Wrong figure or name", "decl": "Asked back or declined, for a reason that fits",
                 "fail": "Failed or unusable"}
OUTCOME_CELL = {"correct": "ok", "wrong": "wrong", "declined": "decl", "failed": "fail"}
WHY = {"figure_where_none_due": "A figure or a name where the table has no answer.",
       "v1_criteria": "The figure or the names differ from the reference.",
       "figure_not_for_its_place": "A figure shown is not the measure asked, for the place or column it is attached to.",
       "error": "A technical failure: the output could not be turned into a query, or the query failed.",
       "empty": "The SQL returned an empty or NULL result, with no explanation.",
       "declined_answerable": "Declined, although the table holds the answer.",
       "reason_does_not_fit": "Asked back or declined, but for a reason that does not fit this question."}
PDF_URL = "https://uneb.ac.ug/wp-content/uploads/2021/07/PLE2020_SUMMARY_STATISTICS.pdf"
NATIONAL_PAGE = 10  # page of the PDF that prints the NATIONAL TOTAL row and the note on withheld results (data/raw/p10.txt)
SMOKE_SEEN = {24, 51}
APPROACH = {"semantic": ("validated queries", "the model picks a plan; code computes"),
            "text2sql": ("text-to-SQL", "the model writes SQL; code runs it read-only")}
CHIP = "Apple M1 Max"
CASES = {"answer": 24, "clarify": 59, "clarify_options": [10, 105], "limit": 51, "limit_alternative": 104}


def model_short(m):
    return m.split("/")[-1].replace("-MLX-4bit", "").replace("-4bit", "")


def definition(m):
    if not m:
        return None
    sex = m.get("sex", "all") or "all"
    who = {"all": "candidates", "female": "girls", "male": "boys"}[sex]
    if m["measure"] == "candidates":
        return f"Number of {who} in the UNEB table (all divisions, U and X included)."
    d = semantic.DIV_LABEL[m["division"]]
    if m["measure"] == "share":
        if m["division"] == "X":
            return f"{who.capitalize()} in {d}, as a share of all {who}."
        return f"{who.capitalize()} in {d}, as a share of {who} minus Division X: the denominator UNEB uses for its printed percentages. Regional and national figures pool the counts."
    if m["measure"] == "count":
        return f"Number of {who} in {d}."
    return semantic.metric_label(m)


def denominator(m):
    if not m or m.get("measure") not in ("share",):
        return None
    if m.get("division") == "X":
        return "All candidates in the UNEB table. Candidates whose results UNEB withheld are not in it (note on page 10)."
    return "Candidates who sat: all candidates minus Division X, as in UNEB's printed percentages. Candidates whose results UNEB withheld are not in the table (note on page 10)."


def pages_for(con, names):
    if not names:
        return []
    q = ",".join("?" * len(names))
    return sorted({r[0] for r in con.execute(f"SELECT pdf_page FROM district_results WHERE district IN ({q}) OR region IN ({q})", names + names)})


def case_record(rec, con, meta_date):
    plan, ans = rec.get("plan") or {}, rec["answer"]
    m = plan.get("metric")
    names = ans.get("names", [])
    kind = ans.get("kind")
    values = [v for v in ans.get("numbers", [])][: len(names)] if names else []
    out = {"id": rec["id"], "q": rec["q"], "raw": rec["raw"], "plan": plan, "status": ans["status"], "text": ans["text"],
           "names": names, "values": values, "value_kind": kind, "sql_run": ans.get("sql_run", []),
           "definition": definition(m) if ans["status"] == "answer" else None,
           "denominator": denominator(m) if ans["status"] == "answer" else None,
           "period": "PLE 2020 sitting, the only edition in this table",
           "run_line": f"{model_short(rec['meta']['model'])}, 4-bit, MLX on a Mac ({CHIP}), {rec['seconds']:.1f} s, recorded {meta_date}. Approach: {APPROACH[rec['meta']['approach']][0]}."}
    pg = pages_for(con, names)
    out["source"] = {"title": "UNEB, PLE 2020 Divisional Score Distribution Table by District", "url": PDF_URL, "pages": pg, "extra": []}
    out["level"] = "region" if names and names[0] in semantic.REGIONS else "district"
    intent = plan.get("intent")
    if ans["status"] == "answer":
        if intent == "vs_national":
            sp = plan["vs_national"]
            within = sp.get("within")
            n_pool = con.execute("SELECT COUNT(*) FROM district_results" + (" WHERE region=?" if within else ""), [within.title()] if within else []).fetchone()[0]
            nat, k, _ = semantic.value_of(con, m, "1=1", [])
            out["big"] = str(len(names))
            out["big_label_head"] = f"of {n_pool} {within.title() + ' ' if within else ''}districts are {sp['direction']} the national {semantic.metric_label(m)}"
            out["big_label"] = f"{out['big_label_head']}, {semantic.fmt(nat, k)}"
            out["source"]["extra"] = [["national total", NATIONAL_PAGE]]
        elif intent == "rank":
            sp = plan["rank"]
            out["big"] = str(len(names)) if len(names) > 1 else names[0].title()
            lvl = sp.get("level", "district")
            out["big_label"] = (f"{lvl}s with the {sp['order']} {semantic.metric_label(m)}" if len(names) > 1
                                else f"{'region' if lvl == 'region' else 'district'} with the {sp['order']} {semantic.metric_label(m)}: {semantic.fmt(values[0], kind)}")
        elif intent == "threshold":
            sp = plan["threshold"]
            out["big"] = str(len(names))
            n_pool = con.execute("SELECT COUNT(*) FROM district_results").fetchone()[0]
            out["big_label"] = f"of {n_pool} districts are {'below' if sp['op'] == 'lt' else 'above'} a scenario threshold of {sp['value']}% for the {semantic.metric_label(m)}. A threshold chosen by the reader, not an official target."
        else:
            out["big"] = semantic.fmt(ans["numbers"][0], kind)
            area = plan.get("area") or {}
            out["big_label"] = (semantic.metric_label(m) if m else "") + (f", {area['name'].title()} region, pooled counts" if area.get("level") == "region" else "")
            if area.get("level") == "region":
                out["level"], out["names_light"] = "region", [area["name"].title()]
                out["source"]["pages"] = pages_for(con, [area["name"].title()])
                out["source"]["note"] = f"all {area['name'].title()} rows"
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case-run", required=True, help="e.g. Qwen2.5-Coder-7B-Instruct-4bit__semantic")
    ap.add_argument("--runs", required=True, help="comma list of run slugs, in display order")
    a = ap.parse_args()
    con = semantic.connect()
    qs = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / "bench/questions.jsonl")}
    ref = json.load(open(ROOT / "bench/reference.json"))
    order = sorted(qs, key=lambda i: (CAT_ORDER.index(qs[i]["cat"]), i))
    spans, gaps, prev = [], [], None
    for k, i in enumerate(order):
        c = qs[i]["cat"]
        if c != prev:
            spans.append([CAT_SHORT[c], 0]); prev = c
            if k:
                gaps.append(k)
        spans[-1][1] += 1

    def expected(i):
        r = ref[str(i)]
        if r["kind"] == "abstain":
            return "a question back or a refusal" + (f" ({qs[i]['note']})" if qs[i].get("note") else "")
        if r["kind"] == "undefined":
            return "no number: " + qs[i].get("note", "undefined ratio")
        if r["kind"] in ("value", "count"):
            v = r["value"]
            s = f"{v:,}" if isinstance(v, int) else f"{100 * v:.2f}%" if abs(v) < 1 and "ratio" not in qs[i]["cat"] else f"{v:.3f}"
            return s + (" (either sign)" if r.get("abs") else "") + (f"; {qs[i]['note']}" if qs[i].get("note") else "")
        if r["kind"] == "values":
            ind = score_v2.load_ref()[i]["indicator"]
            return "; ".join(f"{k.title()} " + (f"{100 * v:.2f}%" if isinstance(v, float) else f"{v:,}") for k, v in ind.items() if k != "*")
        if r["kind"] == "name":
            return r["name"].title()
        return (", ".join(n.title() for n in r["names"])) + (" (in this order)" if r["kind"] == "list_ordered" else " (any order)")

    questions = {i: {"id": i, "q": qs[i]["q"], "cat": qs[i]["cat"], "split": qs[i]["split"], "seen": i in SMOKE_SEEN, "expected": expected(i)} for i in qs}
    summary = json.load(open(ROOT / "results/summary.json"))
    ref2 = score_v2.load_ref()
    runs, details = [], {}
    for slug in a.runs.split(","):
        recs = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / f"results/replayed/{slug}.jsonl")}
        meta = next(iter(recs.values()))["meta"]
        appr = meta["approach"]
        cells, det = {}, {}
        for i, rec in recs.items():
            o, why = score_v2.judge(rec["answer"], ref2[i], appr)
            cells[i] = OUTCOME_CELL[o]
            ans = rec["answer"]
            d = {"raw": rec["raw"].strip(), "why": WHY.get(why, "")}
            if appr == "semantic":
                d["shown"] = ans.get("text", "")
                if not rec["same_as_frozen"]:
                    d["before_fix"] = rec["frozen_answer"].get("text", "")
            elif ans["status"] == "answer":
                rows = ans.get("rows", [])
                d["cols"], d["rows"], d["nrows"] = ans.get("cols", []), [[round(x, 4) if isinstance(x, float) else x for x in r] for r in rows[:8]], len(rows)
                d["shown"] = f"SQL result, {len(rows)} row{'s' if len(rows) != 1 else ''}" + (", the first 8 shown:" if len(rows) > 8 else ":")
            elif ans["status"] == "error":
                d["shown"] = "The SQL failed to run: " + ans.get("error", "")
            elif ans["status"] == "empty":
                d["shown"] = "The SQL ran and returned " + ("no row." if not ans.get("rows") else "a NULL value.")
            elif ans["status"] == "clarify":
                d["shown"] = "The model replied CLARIFY (asked back)."
            elif ans["status"] == "refuse":
                d["shown"] = "The model replied CANNOT (the data cannot answer)."
            else:
                d["shown"] = "No usable output (" + ans["status"] + ")."
            det[i] = d
        sm = summary[slug]
        runs.append({"key": slug, "label": model_short(meta["model"]), "sub": APPROACH[appr][0], "approach": appr, "model": meta["model"],
                     "revision": meta["revision"], "engine": meta["engine"], "counts": sm["v2"], "before_fix": sm["v2_before_fix"]["all"],
                     "changed_by_fix": sm["changed_by_fix"], "cells": cells})
        details[slug] = det

    # the three cases, from the case run: bench records (scored) and showcase follow-ups (recorded, checked, not scored)
    crecs = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / f"results/replayed/{a.case_run}.jsonl")}
    crecs.update({json.loads(l)["id"]: json.loads(l) for l in open(ROOT / f"results/replayed/{a.case_run}__showcase.jsonl")})
    date = crecs[CASES["answer"]]["meta"]["started"][:10]
    cases = {k: case_record(crecs[CASES[k]], con, date) for k in ("answer", "clarify", "limit")}
    for c, want in (("answer", "answer"), ("clarify", "clarify"), ("limit", "refuse")):
        assert cases[c]["status"] == want, (c, cases[c]["status"])
    cases["clarify"]["options"] = [case_record(crecs[i], con, date) for i in CASES["clarify_options"]]
    cases["limit"]["alternative"] = case_record(crecs[CASES["limit_alternative"]], con, date)
    show_q = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / "bench/showcase.jsonl")}
    all_q = {**qs, **show_q}
    for o in [cases["answer"]] + cases["clarify"]["options"] + [cases["limit"]["alternative"]]:
        assert o["status"] == "answer", o["q"]
        if o["id"] in qs:  # a bench record: must be marked right by the scorer
            assert score_v2.judge(crecs[o["id"]]["answer"], ref2[o["id"]], "semantic")[0] == "correct", o["id"]
        else:  # a follow-up: checked against its own hand-written SQL
            ref_names = [r[0] for r in con.execute(all_q[o["id"]]["ref_sql"])]
            ok = o["names"] == ref_names if all_q[o["id"]]["kind"] != "list_set" else sorted(o["names"]) == sorted(ref_names)
            assert ok, f"follow-up {o['id']} differs from its reference SQL: not shown"
        o["scored"] = o["id"] in qs
        o["run_line"] += (f" Bench question {o['id']}, marked right by scorer v2." if o["scored"]
                          else " A follow-up recorded with the same model and prompt, outside the scored bench, checked against its own SQL.")

    counts_rows = {}
    for r in con.execute("SELECT district, region, div1_total, div2_total, div3_total, div4_total, divu_total, divx_total, sat_total, candidates FROM district_results"):
        counts_rows[r[0]] = {"r": r[1], "div": list(r[2:8]), "sat": r[8], "cand": r[9]}
    region_d = {}
    for d, v in counts_rows.items():
        region_d.setdefault(v["r"], []).append(d)

    mem = json.load(open(ROOT / "results/memory_budget.json"))
    memory = [{"name": m["name"], "note": m["weights_note"], "weights_gib": m["weights_gib"], "kv_cache_gib": m["kv_cache_gib"],
               "linear_state_gib": m["linear_state_gib"], "total_gib": m["total_gib"], "under_90": m["under_configured_0.9"]} for m in mem["models"]]
    decision = json.load(open(ROOT / "results/decision.json"))
    case_meta = crecs[CASES["answer"]]["meta"]
    nheld = sum(1 for q in qs.values() if q["split"] == "heldout")
    data = {"k": {"nq": str(len(qs)), "nheld": str(nheld), "nseen": str(len(SMOKE_SEEN)), "nunseen": str(nheld - len(SMOKE_SEEN)),
                  "case_model": model_short(case_meta["model"]) + " (4-bit)",
                  "q_answer": cases["answer"]["q"], "q_clarify": cases["clarify"]["q"], "q_limit": cases["limit"]["q"]},
            "counts": counts_rows, "region_districts": region_d, "cases": cases, "runs": runs, "details": details,
            "questions": questions, "order": order, "cat_spans": spans, "gaps": gaps, "outcome_words": OUTCOME_WORDS, "cat_names": CAT_LABEL, "cat_labels": [[CAT_SHORT[c], CAT_LABEL[c]] for c in CAT_ORDER if c in {q["cat"] for q in qs.values()}],
            "memory": memory, "decision": decision}
    json.dump(data, open(ROOT / "site/data.json", "w"), separators=(",", ":"), default=str)
    print("site/data.json", (ROOT / "site/data.json").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
