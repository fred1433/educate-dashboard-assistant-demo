"""Build the read-only SQLite database used by the bench and by the page.

Inputs: data/ple2020_district.csv (from src/extract_ple.py) and data/district_regions.csv
(district -> region, from OCHA COD-AB Uganda admin 2, built by src/build_map.py).
Output: data/ple2020.sqlite with one table, `district_results`.
"""
import csv, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data/ple2020.sqlite"
DIVS = ["div1", "div2", "div3", "div4", "divu", "divx"]

SCHEMA = """
CREATE TABLE district_results (
  district TEXT PRIMARY KEY,      -- UNEB spelling, upper case
  region TEXT NOT NULL,           -- Central, Eastern, Northern, Western (OCHA COD-AB admin 1)
  year INTEGER NOT NULL,          -- exam year, always 2020 in this edition
  pdf_page INTEGER NOT NULL,      -- page of the UNEB PDF where the row is printed
  {cols},
  candidates INTEGER NOT NULL,    -- row TOTAL in the UNEB table (all divisions incl. U and X)
  candidates_m INTEGER NOT NULL,  -- sum of the M columns
  candidates_f INTEGER NOT NULL,  -- sum of the F columns
  sat_total INTEGER NOT NULL,     -- candidates minus Division X: the denominator of UNEB's printed shares for Divisions 1 to U
  sat_m INTEGER NOT NULL,
  sat_f INTEGER NOT NULL
);
"""


def main():
    regions = {r["district"]: r["region"] for r in csv.DictReader(open(ROOT / "data/district_regions.csv"))}
    cols = ",\n  ".join(f"{d}_{s} INTEGER NOT NULL" for d in DIVS for s in ("m", "f", "total"))
    if DB.exists():
        DB.unlink()
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA.format(cols=cols))
    rows = list(csv.DictReader(open(ROOT / "data/ple2020_district.csv")))
    for r in rows:
        keys = ["district", "region", "year", "pdf_page"] + [f"{d}_{s}" for d in DIVS for s in ("m", "f", "total")] + ["candidates"]
        vals = [r["district"], regions[r["district"]], 2020, int(r["pdf_page"])] + [int(r[k]) for k in keys[4:]]
        cm = sum(int(r[f"{d}_m"]) for d in DIVS); cf = sum(int(r[f"{d}_f"]) for d in DIVS)
        keys += ["candidates_m", "candidates_f", "sat_total", "sat_m", "sat_f"]
        vals += [cm, cf, int(r["candidates"]) - int(r["divx_total"]), cm - int(r["divx_m"]), cf - int(r["divx_f"])]
        con.execute(f"INSERT INTO district_results ({','.join(keys)}) VALUES ({','.join('?' * len(keys))})", vals)
    con.commit()
    print(f"{len(rows)} rows written to {DB.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
