"""Write results/summary.json and results/decision.json, and print the Markdown tables of the README.

Scorer v2 (src/score_v2.py) on the replayed runs (results/replayed/, from src/replay.py), with two counts for the
semantic runs: the frozen answers, before the validator fix of 10 Dec 2026, and the replayed answers after it.
Scorer v1 (src/score.py) is kept as history. No model is called. Run: python3 src/replay.py && python3 src/summarize.py
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import score, score_v2  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RUNS = ["Qwen3.5-4B-MLX-4bit__semantic", "Qwen3.5-4B-MLX-4bit__text2sql",
        "Qwen2.5-Coder-7B-Instruct-4bit__semantic", "Qwen2.5-Coder-7B-Instruct-4bit__text2sql"]
SMOKE_SEEN = {24, 51}  # held-out questions read during the smoke test (results/raw/smoke/)
APPROACH = {"semantic": "validated queries", "text2sql": "text-to-SQL"}


def splits():
    qs = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / "bench/questions.jsonl")}
    held = {i for i, q in qs.items() if q["split"] == "heldout"}
    return {"all": set(qs), "dev": set(qs) - held, "heldout": held, "heldout_unseen": held - SMOKE_SEEN}


def model_short(m):
    return m.split("/")[-1].replace("-MLX-4bit", "").replace("-4bit", "")


def load(run):
    recs = [json.loads(l) for l in open(ROOT / f"results/replayed/{run}.jsonl")]
    after = {r["id"]: r["answer"] for r in recs}
    # before the fix: the frozen answer; where it equals the replayed one, the replay adds the place of each figure
    before = {r["id"]: (r["answer"] if r["same_as_frozen"] else r["frozen_answer"]) for r in recs}
    return recs, before, after


def summarize():
    sp = splits()
    out = {}
    for run in RUNS:
        recs, before, after = load(run)
        appr = recs[0]["meta"]["approach"]
        for i, r in enumerate(recs):
            if not r["same_as_frozen"]:
                assert r["frozen_answer"]["status"] != "answer", (run, r["id"])
        secs = sorted(r["seconds"] for r in recs)
        out[run] = {"meta": recs[0]["meta"], "label": model_short(recs[0]["meta"]["model"]), "approach": appr,
                    "median_seconds": secs[len(secs) // 2],
                    "v2": score_v2.score_records(after, appr, sp),
                    "v2_before_fix": score_v2.score_records(before, appr, sp),
                    "changed_by_fix": [r["id"] for r in recs if not r["same_as_frozen"]],
                    "v1_history": score.score(ROOT / f"results/raw/{run}.jsonl")}
    return out


def tables(s):
    lines = ["| Run | Correct | Wrong | Asked back or declined, fitting reason | Failed or unusable | Wrong / answers given | Answerable resolved | Held out, never read (22): correct, wrong |",
             "|---|---|---|---|---|---|---|---|"]
    for run, r in s.items():
        a, h = r["v2"]["all"], r["v2"]["heldout_unseen"]
        lines.append(f"| {r['label']}, {APPROACH[r['approach']]} | {a['correct']} | {a['wrong']} | {a['declined']} | {a['failed']} | "
                     f"{a['wrong']} / {a['given']} | {a['resolved']} / {a['answerable']} | {h['correct']}, {h['wrong']} |")
    lines += ["", "| Run | Failed: error | Failed: empty or NULL result | Failed: answerable question declined | Failed: reason does not fit |", "|---|---|---|---|---|"]
    for run, r in s.items():
        f = r["v2"]["all"]["failed_by"]
        lines.append(f"| {r['label']}, {APPROACH[r['approach']]} | {f['error']} | {f['empty']} | {f['declined_answerable']} | {f['reason_does_not_fit']} |")
    lines += ["", "| Run | Before the validator fix: correct, wrong, declined, failed | After |", "|---|---|---|"]
    for run, r in s.items():
        b, a = r["v2_before_fix"]["all"], r["v2"]["all"]
        lines.append(f"| {r['label']}, {APPROACH[r['approach']]} | {b['correct']}, {b['wrong']}, {b['declined']}, {b['failed']} | "
                     f"{a['correct']}, {a['wrong']}, {a['declined']}, {a['failed']} |")
    lines += ["", "| Run | v1 (history): wrong / given | v1: answerable resolved | v2 before fix: wrong / given | v2 before fix: resolved |", "|---|---|---|---|---|"]
    for run, r in s.items():
        v1, b = r["v1_history"]["all"], r["v2_before_fix"]["all"]
        lines.append(f"| {r['label']}, {APPROACH[r['approach']]} | {v1['wrong']} / {v1['given']} | {v1['resolved']} / {v1['answerable']} | {b['wrong']} / {b['given']} | {b['resolved']} / {b['answerable']} |")
    return "\n".join(lines)


MISSING = {61: "an unweighted mean of district shares", 63: "the number of districts", 66: "the share of girls among all candidates"}


def decision(s):
    """The decision text. Every number and question id comes from the summary; the wording around them is fixed here."""
    ref = score_v2.load_ref()
    sem = s["Qwen3.5-4B-MLX-4bit__semantic"]["v2"]["all"]
    rows = sorted(((r["v2"]["all"]["wrong"], r["v2"]["all"]["given"], r["label"], APPROACH[r["approach"]], r["v2"]["all"]["resolved"]) for r in s.values()),
                  key=lambda x: x[0] / x[1])
    worst, rest = rows[-1], rows[:-1]
    lo, hi = rest[0], rest[-1]
    res = sorted(r[4] for r in rest)
    unresolved = sorted(i for i in sem["ids"].get("wrong", []) + sem["ids"].get("failed", []) if ref[i]["kind"] not in ("abstain", "undefined"))
    missing = [i for i in unresolved if i in MISSING]
    plan_side = [i for i in unresolved if i not in MISSING]
    sep = lambda ids: ", ".join(map(str, ids[:-1])) + f" and {ids[-1]}" if len(ids) > 1 else str(ids[0])
    return [
        ["Recommended", "Validated queries are a promising starting point for controlling definitions and calculations. The model choice remains open pending GPU measurements."],
        ["What the corrected bench says",
         f"One run is clearly behind: {worst[2]} with {worst[3]}, {worst[0]} wrong answers of {worst[1]} given. The other three do not separate: "
         f"from {lo[0]} wrong of {lo[1]} ({lo[2]}, {lo[3]}) to {hi[0]} of {hi[1]}, and {res[0]} to {res[-1]} of 53 answerable questions resolved. "
         "A few questions out of 72 cannot rank them."],
        ["Why validated queries first",
         "Every figure is computed by code, with its definition and source page; a wrong answer is a wrong choice of measure or place, and the slip names the one it computed. "
         "Text-to-SQL wrong answers include shares over the wrong denominator, which look plausible and are off by a fraction of a point. Its read-only controls stop writes, not a wrong measure."],
        ["What the 4-billion model left unresolved",
         f"With validated queries, {len(unresolved)} of {sem['answerable']} answerable questions. {len(plan_side)} come from building the plan "
         f"(questions {sep(plan_side)}): a wrong measure, comparison or structure. {len(missing)} ask for what the validated queries do not hold yet "
         f"(questions {sep(missing)}: " + "; ".join(MISSING[i] for i in missing) + ")."],
        ["What would change it",
         "If plan checks in code and more examples do not remove the plan errors, the 7-billion model or a LoRA adapter is the next thing to measure. Load, latency and memory are measured on the target GPU first."],
    ]


def main():
    s = summarize()
    json.dump(s, open(ROOT / "results/summary.json", "w"), indent=1)
    json.dump(decision(s), open(ROOT / "results/decision.json", "w"), indent=1)
    print(tables(s))
    print()
    for k, v in decision(s):
        print(f"- {k}: {v}")


if __name__ == "__main__":
    main()
