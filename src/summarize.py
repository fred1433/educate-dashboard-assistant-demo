"""Write results/summary.json and print a Markdown table of the four counts for every run in results/raw/.
Run: python3 src/summarize.py"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import score  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main():
    out = {}
    print("| Model | Approach | Wrong answers / answers given | Answerable resolved | Answerable declined or failed | Rightly asked back or declined | Median s (Mac) |")
    print("|---|---|---|---|---|---|---|")
    for f in sorted((ROOT / "results/raw").glob("*.jsonl")):
        if "showcase" in f.name or "partial" in f.name or f.name.startswith("MOCK"):
            continue
        recs = [json.loads(l) for l in open(f)]
        c = score.score(f)
        secs = sorted(r["seconds"] for r in recs)
        med = secs[len(secs) // 2]
        meta = recs[0]["meta"]
        out[f.stem] = {"meta": meta, "counts": c, "median_seconds": med}
        a, h = c["all"], c["heldout"]
        print(f"| {meta['model'].split('/')[-1]} | {meta['approach']} | {a['wrong']} / {a['given']} (held out {h['wrong']} / {h['given']}) | "
              f"{a['resolved']} / {a['answerable']} (held out {h['resolved']} / {h['answerable']}) | {a['wrongly_declined'] + a['failed']} / {a['answerable']} | "
              f"{a['abstain_ok']} / {a['abstain_expected']} | {med:.1f} |")
    json.dump(out, open(ROOT / "results/summary.json", "w"), indent=1)


if __name__ == "__main__":
    main()
