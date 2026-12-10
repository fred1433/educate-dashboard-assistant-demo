"""Semantic layer: a closed set of validated queries over `district_results`.

The model never writes SQL here. It returns a JSON plan (intent + parameters); this module validates every
parameter against closed lists, builds the SQL itself, runs it read-only, and writes the answer text.
Names, numbers, periods and sources in the answer come from this code and the database, never from the model.
"""
import json, re, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data/ple2020.sqlite"
REGIONS = ["Central", "Eastern", "Northern", "Western"]
DIV_COLS = {"1": ["div1"], "2": ["div2"], "3": ["div3"], "4": ["div4"], "U": ["divu"], "X": ["divx"],
            "1-4": ["div1", "div2", "div3", "div4"]}
DIV_LABEL = {"1": "Division 1", "2": "Division 2", "3": "Division 3", "4": "Division 4", "U": "Division U (ungraded)",
             "X": "Division X", "1-4": "Divisions 1 to 4"}
SUF = {"all": "total", "female": "f", "male": "m"}
SEX_LABEL = {"all": "candidates", "female": "girls", "male": "boys"}
SOURCE = "UNEB, PLE 2020 Divisional Score Distribution Table by District"

REFUSALS = {
    "other_period": "Not in the data: this table covers the 2020 sitting only. It has no other year and no term-level results.",
    "no_target": "Not in the data: the table holds results, not targets. No official or district target is recorded.",
    "not_in_table": "Not in the data: the table counts PLE candidates by division and sex per district. It has no enrolment, teachers, schools, subjects or causes.",
    "unknown_place": "Not in the data: that place is not one of the 135 districts of the UNEB 2020 table.",
    "undefined": "No number: the denominator is zero, so the ratio is undefined.",
    "unsupported": "Not answered: this question is outside the validated queries of the semantic layer.",
}
CLARIFY = "Which measure do you mean (for example Division 1 share, ungraded share, number of candidates), and at which level: district or region?"


class Plan(Exception):
    pass


def connect(db=DB):
    return sqlite3.connect(f"file:{db}?mode=ro", uri=True)


def districts(con):
    return [r[0] for r in con.execute("SELECT district FROM district_results ORDER BY district")]


def metric_sql(m):
    """Return (numerator_sql, denominator_sql or None, kind) for SUM-aggregated metrics."""
    measure = m.get("measure")
    sex = m.get("sex", "all") or "all"
    if sex not in SUF:
        raise Plan("bad sex")
    if measure == "candidates":
        col = {"all": "candidates", "female": "candidates_f", "male": "candidates_m"}[sex]
        return f"SUM({col})", None, "count"
    div = m.get("division")
    if div not in DIV_COLS:
        raise Plan("bad division")
    num = "+".join(f"{c}_{SUF[sex]}" for c in DIV_COLS[div])
    if measure == "count":
        return f"SUM({num})", None, "count"
    if measure == "share":
        if div == "X":
            den = {"all": "candidates", "female": "candidates_f", "male": "candidates_m"}[sex]
        else:
            den = {"all": "sat_total", "female": "sat_f", "male": "sat_m"}[sex]
        return f"SUM({num})", f"SUM({den})", "share"
    if measure == "gender_gap":
        f = "+".join(f"{c}_f" for c in DIV_COLS[div]); mm = "+".join(f"{c}_m" for c in DIV_COLS[div])
        return f"SUM({f})*1.0/SUM(sat_f) - SUM({mm})*1.0/SUM(sat_m)", None, "gap"
    if measure == "boys_per_girl":
        f = "+".join(f"{c}_f" for c in DIV_COLS[div]); mm = "+".join(f"{c}_m" for c in DIV_COLS[div])
        return f"SUM({mm})", f"SUM({f})", "ratio"
    raise Plan("bad measure")


def metric_label(m):
    sex = m.get("sex", "all") or "all"
    if m["measure"] == "candidates":
        return f"PLE {SEX_LABEL[sex]}"
    d = DIV_LABEL[m["division"]]
    return {"count": f"{SEX_LABEL[sex]} in {d}", "share": f"share of {SEX_LABEL[sex]} in {d}",
            "gender_gap": f"girls' minus boys' share in {d}", "boys_per_girl": f"boys per girl in {d}"}[m["measure"]]


def area_where(area, names):
    """Return (where, params, place label, key). The key names the place in the database: district, region or UGANDA."""
    lvl = (area or {}).get("level")
    if lvl == "national":
        return "1=1", [], "Uganda", "UGANDA"
    if lvl == "region":
        r = str(area.get("name", "")).strip().title()
        if r not in REGIONS:
            raise Plan("unknown_place")
        return "region=?", [r], f"{r} region", r
    if lvl == "district":
        d = str(area.get("name", "")).strip().upper().replace("-", " ")
        if d not in names:
            raise Plan("unknown_place")
        return "district=?", [d], d.title(), d
    raise Plan("bad area")


def fmt(v, kind):
    if v is None:
        return "undefined"
    if kind == "share":
        return f"{100 * v:.1f}%"
    if kind == "gap":
        return f"{100 * v:+.1f} points"
    if kind == "ratio":
        return f"{v:.2f}"
    return f"{int(v):,}"


def value_of(con, m, where, params):
    num, den, kind = metric_sql(m)
    if den:
        n, d = con.execute(f"SELECT {num}, {den} FROM district_results WHERE {where}", params).fetchone()
        return (None if not d else n * 1.0 / d), kind, (n, d)
    v = con.execute(f"SELECT {num} FROM district_results WHERE {where}", params).fetchone()[0]
    return v, kind, None


def pages(con, where, params):
    return sorted({r[0] for r in con.execute(f"SELECT pdf_page FROM district_results WHERE {where}", params)})


class _Logged:
    """Keeps the SQL statements actually run, with their parameters, for display next to the answer."""
    def __init__(self, con):
        self.con, self.log = con, []

    def execute(self, sql, params=()):
        self.log.append({"sql": sql, "params": list(params)})
        return self.con.execute(sql, params)


def execute(plan, con=None):
    """Run a validated plan. Returns a dict: status (answer|clarify|refuse), text, numbers, names, sql_run, pages."""
    lc = _Logged(con or connect())
    res = _execute(plan, lc)
    res["sql_run"] = [x for x in lc.log if "pdf_page" not in x["sql"] and "ORDER BY district" not in x["sql"]]
    return res


def _execute(plan, con):
    names = districts(con)
    intent = plan.get("intent")
    if intent == "clarify":
        return {"status": "clarify", "text": CLARIFY, "numbers": [], "names": []}
    if intent == "refuse":
        reason = plan.get("reason") if plan.get("reason") in REFUSALS else "not_in_table"
        return {"status": "refuse", "reason": reason, "text": REFUSALS[reason], "numbers": [], "names": []}
    try:
        m = plan.get("metric") or {}
        label = metric_label(m) if m.get("measure") else None
        if intent == "value":
            where, params, place, key = area_where(plan.get("area"), names)
            v, kind, nd = value_of(con, m, where, params)
            if v is None:
                return {"status": "refuse", "reason": "undefined", "text": REFUSALS["undefined"], "numbers": [], "names": []}
            extra = f" ({fmt(nd[0], 'count')} of {fmt(nd[1], 'count')})" if nd and kind == "share" else ""
            rows = [{"name": key, "value": v, "role": "value"}]
            if extra:
                rows += [{"name": key, "value": nd[0], "role": "component"}, {"name": key, "value": nd[1], "role": "component"}]
            return {"status": "answer", "text": f"{place}, PLE 2020: {label} = {fmt(v, kind)}{extra}.",
                    "numbers": [v], "names": [], "sql": metric_sql(m), "pages": pages(con, where, params), "kind": kind, "rows": rows}
        if intent == "compare":
            areas = plan.get("areas") or []
            if len(areas) != 2:
                raise Plan("compare needs two areas")
            out, nums, pg, rows = [], [], set(), []
            for a in areas:
                where, params, place, key = area_where(a, names)
                v, kind, _ = value_of(con, m, where, params)
                out.append(f"{place} {fmt(v, kind)}"); nums.append(v); pg.update(pages(con, where, params))
                rows.append({"name": key, "value": v, "role": "value"})
            diff = None if None in nums else nums[0] - nums[1]
            dtxt = f"; difference {fmt(diff, 'gap' if kind in ('share', 'gap') else kind)}" if diff is not None else ""
            if diff is not None:
                rows.append({"name": None, "value": diff, "role": "difference"})
            return {"status": "answer", "text": f"PLE 2020, {label}: " + " vs ".join(out) + dtxt + ".",
                    "numbers": nums + ([diff] if diff is not None else []), "names": [], "pages": sorted(pg), "kind": kind, "rows": rows}
        if intent in ("rank", "vs_national", "threshold"):
            spec = plan.get(intent) or {}
            within = spec.get("within")
            if isinstance(within, dict):
                # the region given as an object, {"level": "region", "name": "Central"}, as for an area.
                # Before this fix (10 Dec 2026) it was read as a string and refused as an unknown place.
                if within.get("level", "region") != "region":
                    raise Plan("bad scope")
                within = within.get("name")
            if within:
                within = str(within).strip().title()
                if within not in REGIONS:
                    raise Plan("unknown_place")
            num, den, kind = metric_sql(m)
            expr = f"{num}*1.0/{den}" if den else num
            level = spec.get("level", "district") if intent == "rank" else "district"
            if level not in ("district", "region"):
                raise Plan("bad level")
            filt, params = ("WHERE region=?", [within]) if within else ("", [])
            grouped = f"SELECT {level} AS name, {expr} AS v FROM district_results {filt} GROUP BY {level}"
            if intent == "rank":
                order = {"highest": "DESC", "lowest": "ASC"}.get(spec.get("order"))
                n = int(spec.get("n", 1))
                if not order or not 1 <= n <= 20:
                    raise Plan("bad rank")
                rows = con.execute(f"{grouped} ORDER BY v {order} LIMIT {n}", params).fetchall()
                scope = f" in {within} region" if within else ""
                txt = f"PLE 2020, {label}, {spec['order']} {n} {level}{'s' if n > 1 else ''}{scope}: " + ", ".join(
                    f"{r[0].title()} {fmt(r[1], kind)}" for r in rows) + "."
                return {"status": "answer", "text": txt, "names": [r[0] for r in rows], "numbers": [r[1] for r in rows],
                        "pages": [], "kind": kind, "rows": [{"name": r[0], "value": r[1], "role": "value"} for r in rows]}
            if intent == "vs_national":
                nat, _, _ = value_of(con, m, "1=1", [])
                op = {"below": "<", "above": ">"}.get(spec.get("direction"))
                if not op:
                    raise Plan("bad direction")
                rows = con.execute(f"SELECT * FROM ({grouped}) WHERE v {op} ? ORDER BY v", params + [nat]).fetchall()
                ref_txt = f"national {label} ({fmt(nat, kind)})"
                ref_row = [{"name": "UGANDA", "value": nat, "role": "value"}]
            else:
                op = {"lt": "<", "gt": ">"}.get(spec.get("op"))
                val = float(spec.get("value"))
                if not op:
                    raise Plan("bad op")
                cut = val / 100 if kind in ("share", "gap") else val
                rows = con.execute(f"SELECT * FROM ({grouped}) WHERE v {op} ? ORDER BY v", params + [cut]).fetchall()
                ref_txt = f"scenario threshold of {fmt(cut, kind)} ({label})"
                ref_row = [{"name": None, "value": cut, "role": "threshold"}]
            scope = f" in {within} region" if within else ""
            word = "below" if op == "<" else "above"
            if spec.get("output") == "count":
                return {"status": "answer", "text": f"PLE 2020: {len(rows)} districts{scope} are {word} the {ref_txt}.",
                        "numbers": [len(rows)], "names": [], "pages": [], "kind": "count",
                        "rows": [{"name": None, "value": len(rows), "role": "count"}] + ref_row}
            return {"status": "answer",
                    "text": f"PLE 2020: {len(rows)} districts{scope} are {word} the {ref_txt}: " + ", ".join(f"{r[0].title()} {fmt(r[1], kind)}" for r in rows) + ".",
                    "names": [r[0] for r in rows], "numbers": [r[1] for r in rows] + [len(rows)], "pages": [], "kind": kind,
                    "rows": [{"name": r[0], "value": r[1], "role": "value"} for r in rows] + [{"name": None, "value": len(rows), "role": "count"}] + ref_row}
        raise Plan("unknown intent")
    except Plan as e:
        reason = "unknown_place" if str(e) == "unknown_place" else "unsupported"
        return {"status": "refuse", "reason": reason, "text": REFUSALS[reason], "numbers": [], "names": [], "error": str(e)}
    except (TypeError, ValueError, KeyError) as e:
        return {"status": "refuse", "reason": "unsupported", "text": REFUSALS["unsupported"], "numbers": [], "names": [], "error": repr(e)}


def parse_plan(text):
    """Extract the first JSON object from the model output. Unparseable output is a refusal, never a guess."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
