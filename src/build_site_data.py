"""Assemble site/data.json from the recorded runs, the reference answers, the database and the memory budget.

Run after the bench: python3 src/build_site_data.py --case-run <slug>__semantic
Names, numbers, dates, pages and definitions are written by this code from the database and the run files.
The only model text on the page is the raw model output, shown as such inside "How the answer was reached".
"""
import argparse, json, sqlite3, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import score, semantic  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CAT_LABEL = {"value": "District figures", "aggregate": "Region and national", "rank": "Rankings", "compare": "Comparisons",
             "vs_national": "Against the national figure", "threshold": "Scenario thresholds", "gender": "Girls and boys",
             "ratio": "Ratios", "trap_div0": "Division by zero", "trap_zero": "Real zeros", "reformulation": "Unusual wording",
             "trap_place": "Places not in the table", "trap_period": "Other periods", "trap_target": "Targets",
             "trap_scope": "Outside the table", "ambiguous": "Ambiguous", "definition": "Definitions"}
CAT_ORDER = ["value", "aggregate", "compare", "rank", "vs_national", "threshold", "gender", "ratio", "trap_zero", "definition",
             "reformulation", "trap_div0", "trap_place", "trap_period", "trap_target", "trap_scope", "ambiguous"]
CAT_SHORT = {"value": "District", "aggregate": "Region", "compare": "Pairs", "rank": "Rank", "vs_national": "Nation",
             "threshold": "Cut-off", "gender": "Sex", "ratio": "Ratio", "trap_zero": "Zeros", "definition": "Definition",
             "reformulation": "Odd wording", "trap_div0": "÷0", "trap_place": "Places", "trap_period": "Years",
             "trap_target": "Target", "trap_scope": "Outside", "ambiguous": "Vague"}
OUTCOME_WORDS = {"ok": "Right answer", "wrong": "Wrong figure or name", "dec": "No answer to an answerable question",
                 "abs": "Rightly asked back or declined"}
APPROACH = {"semantic": ("validated queries", "the model picks a query; code computes"),
            "text2sql": ("controlled text-to-SQL", "the model writes SQL; code checks and runs it")}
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
           "period": "PLE 2020 sitting, the only edition in this table",
           "run_line": f"{model_short(rec['meta']['model'])}, 4-bit, MLX on a Mac ({CHIP}), {rec['seconds']:.1f} s, recorded {meta_date}. Approach: {APPROACH[rec['meta']['approach']][0]}."}
    pg = pages_for(con, names)
    out["source"] = "UNEB, PLE 2020 Divisional Score Distribution Table by District" + (f", page{'s' if len(pg) > 1 else ''} {', '.join(map(str, pg))}" if pg else "")
    out["level"] = "region" if names and names[0] in semantic.REGIONS else "district"
    intent = plan.get("intent")
    if ans["status"] == "answer":
        if intent == "vs_national":
            sp = plan["vs_national"]
            within = sp.get("within")
            n_pool = con.execute("SELECT COUNT(*) FROM district_results" + (" WHERE region=?" if within else ""), [within.title()] if within else []).fetchone()[0]
            nat, k, _ = semantic.value_of(con, m, "1=1", [])
            out["big"] = str(len(names))
            out["big_label"] = f"of {n_pool} {within.title() + ' ' if within else ''}districts are {sp['direction']} the national {semantic.metric_label(m)}, {semantic.fmt(nat, k)}"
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
                pg = pages_for(con, [area["name"].title()])
                out["source"] = f"UNEB, PLE 2020 Divisional Score Distribution Table by District, pages {', '.join(map(str, pg))} (all {area['name'].title()} rows)"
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
            return ", ".join(f"{100 * v:.2f}%" if isinstance(v, float) else f"{v:,}" for v in r["values"])
        if r["kind"] == "name":
            return r["name"].title()
        return (", ".join(n.title() for n in r["names"])) + (" (in this order)" if r["kind"] == "list_ordered" else " (any order)")

    questions = {i: {"id": i, "q": qs[i]["q"], "cat": qs[i]["cat"], "split": qs[i]["split"], "expected": expected(i)} for i in qs}
    runs, details = [], {}
    for slug in a.runs.split(","):
        f = ROOT / f"results/raw/{slug}.jsonl"
        recs = {json.loads(l)["id"]: json.loads(l) for l in open(f)}
        counts = score.score(f)
        cells, det = {}, {}
        for i, rec in recs.items():
            given, ok = score.judge(rec["answer"], ref[str(i)])
            answerable = ref[str(i)]["kind"] not in ("abstain", "undefined")
            cells[i] = "ok" if (given and ok) else "wrong" if given else ("dec" if answerable else "abs")
            ans = rec["answer"]
            if "semantic" in slug:
                shown = ans.get("text", "")
            else:
                if ans["status"] == "answer":
                    rows = ans.get("rows", [])
                    shown = f"SQL result, {len(rows)} row{'s' if len(rows) != 1 else ''}: " + "; ".join(", ".join(str(round(x, 4)) if isinstance(x, float) else str(x) for x in r) for r in rows[:12]) + (" …" if len(rows) > 12 else "")
                elif ans["status"] == "error":
                    shown = "The SQL failed to run: " + ans.get("error", "")
                elif ans["status"] == "clarify":
                    shown = "The model asked back."
                elif ans["status"] == "refuse":
                    shown = "The model said the data cannot answer."
                else:
                    shown = "No usable output (" + ans["status"] + ")."
            det[i] = {"shown": shown, "raw": rec["raw"].strip()}
        meta = next(iter(recs.values()))["meta"]
        appr = meta["approach"]
        key = slug
        abst = {i for i in qs if ref[str(i)]["kind"] in ("abstain", "undefined")}
        counts["split"] = {"on_answerable": sum(1 for i in counts["all"]["wrong_ids"] if i not in abst),
                           "where_none_due": sum(1 for i in counts["all"]["wrong_ids"] if i in abst)}
        runs.append({"key": key, "label": model_short(meta["model"]), "sub": APPROACH[appr][0], "model": meta["model"], "revision": meta["revision"],
                     "engine": meta["engine"], "counts": counts, "cells": cells})
        details[key] = det

    # the three cases, from the case run: bench records (scored) and showcase follow-ups (recorded, checked, not scored)
    crecs = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / f"results/raw/{a.case_run}.jsonl")}
    crecs.update({json.loads(l)["id"]: json.loads(l) for l in open(ROOT / f"results/raw/{a.case_run}__showcase.jsonl")})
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
            assert score.judge(crecs[o["id"]]["answer"], ref[str(o["id"])]) == (True, True), o["id"]
        else:  # a follow-up: checked against its own hand-written SQL
            ref_names = [r[0] for r in con.execute(all_q[o["id"]]["ref_sql"])]
            ok = o["names"] == ref_names if all_q[o["id"]]["kind"] != "list_set" else sorted(o["names"]) == sorted(ref_names)
            assert ok, f"follow-up {o['id']} differs from its reference SQL: not shown"
        o["scored"] = o["id"] in qs
        o["run_line"] += (f" Bench question {o['id']}, marked right by the scorer." if o["scored"]
                          else " A follow-up recorded with the same model and prompt, outside the scored bench, checked against its own SQL.")

    counts_rows = {}
    for r in con.execute("SELECT district, region, div1_total, div2_total, div3_total, div4_total, divu_total, divx_total, sat_total, candidates FROM district_results"):
        counts_rows[r[0]] = {"r": r[1], "div": list(r[2:8]), "sat": r[8], "cand": r[9]}
    region_d = {}
    for d, v in counts_rows.items():
        region_d.setdefault(v["r"], []).append(d)

    mem = json.load(open(ROOT / "results/memory_budget.json"))
    memory = [{"name": m["name"], "note": m["weights_note"], "weights_gib": m["weights_gib"], "kv_cache_gib": m["kv_cache_gib"],
               "linear_state_gib": m["linear_state_gib"], "total_gib": m["total_gib"], "fits_vllm_default_09": m["fits_vllm_default_0.9"]} for m in mem["models"]]
    decision = json.load(open(ROOT / "results/decision.json"))
    case_meta = crecs[CASES["answer"]]["meta"]
    data = {"k": {"nq": str(len(qs)), "nheld": str(sum(1 for q in qs.values() if q["split"] == "heldout")),
                  "case_model": model_short(case_meta["model"]) + " (4-bit)",
                  "q_answer": cases["answer"]["q"], "q_clarify": cases["clarify"]["q"], "q_limit": cases["limit"]["q"]},
            "counts": counts_rows, "region_districts": region_d, "cases": cases, "runs": runs, "details": details,
            "questions": questions, "order": order, "cat_spans": spans, "gaps": gaps, "outcome_words": OUTCOME_WORDS, "cat_names": CAT_LABEL,
            "memory": memory, "decision": decision}
    json.dump(data, open(ROOT / "site/data.json", "w"), separators=(",", ":"), default=str)
    print("site/data.json", (ROOT / "site/data.json").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
