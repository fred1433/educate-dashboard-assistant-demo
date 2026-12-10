"""Replay the recorded model outputs through the current code. No model is loaded or called.

For every final run in results/raw/ (bench and page follow-ups), the raw model text is parsed again and executed with
the current semantic layer or text-to-SQL controls. The output goes to results/replayed/<run>.jsonl, with the frozen
answer kept next to the replayed one. Run: python3 src/replay.py

Why: the validator fix of 10 Dec 2026 (a region scope given as an object, {"level": "region", "name": "Central"},
was refused as an unknown place) changes three answers per semantic run. The frozen files in results/raw/ are not
touched; both counts, before and after the fix, are published.
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import semantic, text2sql  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RUNS = ["Qwen3.5-4B-MLX-4bit__semantic", "Qwen3.5-4B-MLX-4bit__text2sql",
        "Qwen2.5-Coder-7B-Instruct-4bit__semantic", "Qwen2.5-Coder-7B-Instruct-4bit__text2sql",
        "Qwen3.5-4B-MLX-4bit__semantic__showcase", "Qwen2.5-Coder-7B-Instruct-4bit__semantic__showcase"]
VISIBLE = ("status", "text", "numbers", "names")


def replay_record(rec, approach, con):
    if approach == "semantic":
        plan = semantic.parse_plan(rec["raw"])
        assert plan == rec.get("plan"), f"plan parsed differently for question {rec['id']}"
        if plan:
            ans = semantic.execute(plan, con)
        else:
            ans = {"status": "refuse", "reason": "unparseable", "text": semantic.REFUSALS["unsupported"], "numbers": [], "names": []}
        ans.pop("sql", None)
        return ans
    kind, sql = text2sql.extract(rec["raw"])
    if kind == "sql":
        return text2sql.run(sql)
    if kind in ("clarify", "refuse"):
        return {"status": kind, "numbers": [], "names": []}
    return {"status": "invalid", "numbers": [], "names": []}


def main():
    con = semantic.connect()
    changed = {}
    for run in RUNS:
        approach = "semantic" if "__semantic" in run else "text2sql"
        out = []
        for line in open(ROOT / f"results/raw/{run}.jsonl"):
            rec = json.loads(line)
            ans = json.loads(json.dumps(replay_record(rec, approach, con), default=str))
            frozen = rec["answer"]
            same = all(ans.get(k) == frozen.get(k) for k in VISIBLE) and ans.get("rows", frozen.get("rows")) == frozen.get("rows", ans.get("rows"))
            if not same:
                changed.setdefault(run, []).append(rec["id"])
            out.append({**{k: rec[k] for k in ("id", "q", "raw", "seconds", "meta")}, **({"plan": rec.get("plan")} if approach == "semantic" else {"sql": rec.get("sql")}),
                        "answer": ans, "frozen_answer": frozen, "same_as_frozen": same})
        with open(ROOT / f"results/replayed/{run}.jsonl", "w") as fh:
            for r in out:
                fh.write(json.dumps(r, default=str) + "\n")
    for run in RUNS:
        print(f"{run}: {len(changed.get(run, []))} answer(s) differ from the frozen run {changed.get(run, [])}")
    return changed


if __name__ == "__main__":
    main()
