"""Extract the UNEB PLE 2020 divisional table (one row per district) from the official PDF.

Run: python3 src/extract_ple.py  (needs `pdftotext` from poppler)
Every row is checked: M + F = TOTAL for each division, and the six division totals add up to the row total.
The national row is checked against the sum of the districts.
"""
import csv, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "data/raw/PLE2020_SUMMARY_STATISTICS.pdf"
OUT = ROOT / "data/ple2020_district.csv"
DIVS = ["div1", "div2", "div3", "div4", "divu", "divx"]
# Three printed percentages disagree with the counts printed on the same row, while those counts pass both
# sum checks (M + F = TOTAL, divisions add to the row total). We keep the counts and list the three here.
KNOWN_PRINTED_MISMATCHES = {("BUTAMBALA", "div4"), ("BUTEBO", "div4"), ("BUVUMA", "div4")}


def page_text(p):
    return subprocess.run(["pdftotext", "-layout", "-f", str(p), "-l", str(p), str(PDF), "-"],
                          capture_output=True, text=True, check=True).stdout


def main():
    rows, national, pending, last = [], None, None, None
    pct = {}
    for page in range(1, 11):
        for line in page_text(page).splitlines():
            s = line.strip()
            if not s:
                continue
            toks = s.split()
            if s.startswith("NATIONAL TOTAL"):
                national = [int(t) for t in toks[2:]]
                continue
            if len(toks) == 19 and all(t.isdigit() for t in toks):
                pending = ([int(t) for t in toks], page)
                continue
            if last and re.fullmatch(r"(\d+\.\d%\s*){6}", s):
                pct[last] = [float(x) for x in re.findall(r"(\d+\.\d)%", s)]
                last = None
                continue
            if pending and re.fullmatch(r"[A-Z][A-Z .'\-]+", s) and "UGANDA NATIONAL" not in s and "DIVISIONAL" not in s:
                nums, pg = pending
                rows.append((s, nums, pg))
                pending, last = None, s
    errors = []
    out = []
    for name, n, pg in rows:
        rec = {"district": name, "pdf_page": pg}
        for i, d in enumerate(DIVS):
            m, f, t = n[3 * i: 3 * i + 3]
            if m + f != t:
                errors.append(f"{name} {d}: {m}+{f}!={t}")
            rec[f"{d}_m"], rec[f"{d}_f"], rec[f"{d}_total"] = m, f, t
        rec["candidates"] = n[18]
        if sum(rec[f"{d}_total"] for d in DIVS) != n[18]:
            errors.append(f"{name}: divisions do not add to row total")
        out.append(rec)
    # cross-check: every percentage printed by UNEB under a row equals our recomputed share, rounded to 0.1.
    # This check is how the denominator was found: dividing by the row total disagrees with 601 of 810 printed values.
    checked = 0
    for rec in out:
        printed = pct.get(rec["district"])
        if printed is None:
            errors.append(f"{rec['district']}: printed percentages not found")
            continue
        for d, v in zip(DIVS, printed):
            # UNEB's printed shares: Divisions 1 to U over candidates minus Division X; Division X over the row total
            denom = rec["candidates"] if d == "divx" else rec["candidates"] - rec["divx_total"]
            mine = round(100 * rec[f"{d}_total"] / denom + 1e-9, 1)
            checked += 1
            if abs(mine - v) > 0.051:
                if (rec["district"], d) in KNOWN_PRINTED_MISMATCHES:
                    print(f"   known: {rec['district']} {d} printed {v}% vs {mine}% from the printed counts")
                    continue
                errors.append(f"{rec['district']} {d}: printed {v}% vs recomputed {mine}%")
    print(f"{checked} printed percentages compared with recomputed shares")
    names = [r["district"] for r in out]
    dup = {x for x in names if names.count(x) > 1}
    if dup:
        errors.append(f"duplicates: {dup}")
    if national:
        cols = [k for k in out[0] if k not in ("district", "pdf_page")]
        sums = [sum(r[c] for r in out) for c in cols]
        if sums != national:
            errors.append(f"national row mismatch: {list(zip(cols, sums, national))}")
    print(f"{len(out)} districts extracted; {len(errors)} check failures")
    for e in errors:
        print("  ", e)
    with OUT.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
