"""Run the bench for one model and both approaches, keeping every raw output (failures included).

Usage (always one local model at a time):
  python3 src/run_bench.py --model mlx-community/Qwen2.5-Coder-7B-Instruct-4bit [--approach semantic|text2sql|both] [--ids 1,2]
Engine: MLX (mlx-lm) on Apple Silicon, greedy decoding, max 600 new tokens. This measures answer quality on a Mac.
It is not a vLLM measurement on a 16 GB GPU.
"""
import argparse, json, platform, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prompts, semantic, text2sql  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--approach", default="both", choices=["semantic", "text2sql", "both"])
    ap.add_argument("--ids", default="")
    ap.add_argument("--questions", default="bench/questions.jsonl", help="bench/showcase.jsonl for the page's follow-up runs (not scored)")
    a = ap.parse_args()
    import mlx_lm
    from mlx_lm import load, generate
    from huggingface_hub import snapshot_download

    local = Path.home() / ".cache/educate-models" / a.model.replace("/", "--")
    if (local / "REVISION").exists():  # downloaded by ranged requests (slow link); same files as the Hub revision
        path, revision = str(local), (local / "REVISION").read_text().strip()
    else:
        path = snapshot_download(a.model)
        revision = Path(path).name
    model, tok = load(path)
    qs = [json.loads(l) for l in open(ROOT / a.questions)]
    if a.ids:
        keep = {int(x) for x in a.ids.split(",")}
        qs = [q for q in qs if q["id"] in keep]
    approaches = ["semantic", "text2sql"] if a.approach == "both" else [a.approach]
    slug = a.model.split("/")[-1]
    outdir = ROOT / "results/raw"
    outdir.mkdir(parents=True, exist_ok=True)
    for appr in approaches:
        system = prompts.semantic_prompt() if appr == "semantic" else prompts.text2sql_prompt()
        tag = "" if a.questions.endswith("questions.jsonl") else "__showcase"
        out = outdir / f"{slug}__{appr}{tag}.jsonl"
        fh = open(out, "w") if not a.ids else open(outdir / f"{slug}__{appr}{tag}.partial.jsonl", "w")
        meta = {"model": a.model, "revision": revision, "engine": f"mlx-lm {mlx_lm.__version__}", "decoding": "greedy, max_tokens=600",
                "machine": f"{platform.machine()} macOS {platform.mac_ver()[0]}", "approach": appr,
                "started": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        print(json.dumps(meta), file=sys.stderr)
        for q in qs:
            msgs = [{"role": "system", "content": system}, {"role": "user", "content": q["q"]}]
            try:
                prompt = tok.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False, enable_thinking=False)
            except TypeError:
                prompt = tok.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False)
            t0 = time.time()
            raw = generate(model, tok, prompt=prompt, max_tokens=600, verbose=False)
            dt = time.time() - t0
            rec = {"id": q["id"], "q": q["q"], "raw": raw, "seconds": round(dt, 2), "meta": meta}
            if appr == "semantic":
                plan = semantic.parse_plan(raw)
                rec["plan"] = plan
                ans = semantic.execute(plan) if plan else {"status": "refuse", "reason": "unparseable", "text": semantic.REFUSALS["unsupported"], "numbers": [], "names": []}
                ans.pop("sql", None)
            else:
                kind, sql = text2sql.extract(raw)
                rec["sql"] = sql
                if kind == "sql":
                    ans = text2sql.run(sql)
                elif kind in ("clarify", "refuse"):
                    ans = {"status": kind, "numbers": [], "names": []}
                else:
                    ans = {"status": "invalid", "numbers": [], "names": []}
            rec["answer"] = ans
            fh.write(json.dumps(rec, default=str) + "\n"); fh.flush()
            print(f"{appr} q{q['id']:>2} {dt:5.1f}s {ans.get('status')}", file=sys.stderr)
        fh.close()


if __name__ == "__main__":
    main()
