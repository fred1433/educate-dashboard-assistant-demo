"""Simplify OCHA COD-AB Uganda admin-2 boundaries into SVG paths for the page, and write district -> region.

Input: data/raw/codab/uga_admin2.geojson (download: see data/SOURCES.md). Output: site/map.json and data/district_regions.csv.
Projection: equirectangular scaled by cos(1.3 deg), which is accurate enough near the equator. Simplification: Douglas-Peucker.
"""
import csv, json, math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data/raw/codab/uga_admin2.geojson"
NAME_FIX = {"LUWERO": "LUWEERO"}  # COD-AB spelling -> UNEB spelling
W = 1000
TOL = 0.9  # pixels


def dp(pts, tol):
    if len(pts) < 3:
        return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    dx, dy = x2 - x1, y2 - y1
    norm = math.hypot(dx, dy) or 1e-9
    best, idx = 0, 0
    for i in range(1, len(pts) - 1):
        x, y = pts[i]
        d = abs(dy * x - dx * y + x2 * y1 - y2 * x1) / norm if (dx or dy) else math.hypot(x - x1, y - y1)
        if d > best:
            best, idx = d, i
    if best > tol:
        return dp(pts[: idx + 1], tol)[:-1] + dp(pts[idx:], tol)
    return [pts[0], pts[-1]]


def main():
    g = json.load(open(SRC))
    polys = []
    for f in g["features"]:
        geom = f["geometry"]
        rings = geom["coordinates"] if geom["type"] == "Polygon" else [r for p in geom["coordinates"] for r in p]
        polys.append((f["properties"], rings if geom["type"] == "Polygon" else [r for p in geom["coordinates"] for r in p[:1]]))
    allpts = [pt for _, rings in polys for ring in rings for pt in ring]
    k = math.cos(math.radians(1.3))
    xs = [p[0] * k for p in allpts]; ys = [p[1] for p in allpts]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    s = W / (maxx - minx)
    H = round((maxy - miny) * s)
    out, regions = [], []
    for props, rings in polys:
        name = props["adm2_name"].upper()
        name = NAME_FIX.get(name, name)
        d = []
        for ring in rings:
            pts = [((x * k - minx) * s, (maxy - y) * s) for x, y in ring]
            sp = dp(pts, TOL)
            if len(sp) < 4:
                continue
            d.append("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in sp) + "Z")
        # label point: centroid of the largest ring's vertices
        big = max(rings, key=len)
        cx = sum((x * k - minx) * s for x, _ in big) / len(big); cy = sum((maxy - y) * s for _, y in big) / len(big)
        out.append({"district": name, "region": props["adm1_name"], "d": "".join(d), "cx": round(cx, 1), "cy": round(cy, 1)})
        regions.append({"district": name, "region": props["adm1_name"]})
    # region outlines (admin 1), same projection, drawn over the districts
    regions_out = []
    for f in json.load(open(SRC.with_name("uga_admin1.geojson")))["features"]:
        geom = f["geometry"]
        rings = geom["coordinates"] if geom["type"] == "Polygon" else [p[0] for p in geom["coordinates"]]
        d = []
        for ring in rings:
            sp = dp([((x * k - minx) * s, (maxy - y) * s) for x, y in ring], TOL * 1.3)
            if len(sp) >= 4:
                d.append("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in sp) + "Z")
        regions_out.append({"region": f["properties"]["adm1_name"], "d": "".join(d)})
    (ROOT / "site").mkdir(exist_ok=True)
    json.dump({"width": W, "height": H, "districts": out, "regions": regions_out}, open(ROOT / "site/map.json", "w"), separators=(",", ":"))
    with open(ROOT / "data/district_regions.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["district", "region"]); w.writeheader(); w.writerows(sorted(regions, key=lambda r: r["district"]))
    print(f"{len(out)} districts, {W}x{H}, map.json {(ROOT / 'site/map.json').stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
