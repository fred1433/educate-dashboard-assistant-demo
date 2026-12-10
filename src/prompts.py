"""The two prompts. Same model, same data, same questions. Frozen before the first bench run (see git log)."""
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def district_list():
    con = sqlite3.connect(f"file:{ROOT / 'data/ple2020.sqlite'}?mode=ro", uri=True)
    return ", ".join(r[0] for r in con.execute("SELECT district FROM district_results ORDER BY district"))


CONTEXT = """Data: Uganda National Examinations Board (UNEB), Primary Leaving Examination (PLE) 2020, divisional results by district.
One row per district (135 districts). Each region is Central, Eastern, Northern or Western.
Divisions: 1, 2, 3, 4 (graded), U (ungraded), X. Counts are given for boys (m), girls (f) and total.
Definitions:
- candidates = all divisions including U and X.
- A share of Divisions 1 to U uses sat = candidates minus Division X as denominator (as UNEB prints it). A share of Division X uses candidates.
- A regional or national share pools counts: sum of the division count divided by sum of the denominator.
- "first grade" means Division 1.
The data has ONLY the 2020 sitting: no other year, no term, no targets, no schools, no subjects, no enrolment, no teachers, no causes.
Districts: {districts}"""

SEMANTIC = CONTEXT + """

You translate a question into a JSON plan for a validated query engine. You never compute numbers.
Output exactly one JSON object and nothing else. Fields:
- "intent": one of "value", "compare", "rank", "vs_national", "threshold", "clarify", "refuse".
- "metric": {{"measure": "candidates" | "count" | "share" | "gender_gap" | "boys_per_girl", "division": "1"|"2"|"3"|"4"|"U"|"X"|"1-4" (omit for candidates), "sex": "all"|"female"|"male"}}
  gender_gap = girls' share minus boys' share for the division. boys_per_girl = boys count divided by girls count for the division.
- value: "area": {{"level": "national"}} or {{"level": "region", "name": "<region>"}} or {{"level": "district", "name": "<DISTRICT>"}}
- compare: "areas": [area, area]
- rank: "rank": {{"level": "district"|"region", "order": "highest"|"lowest", "n": <int>, "within": null | "<region>"}}
- vs_national (districts below or above the national value of the metric): "vs_national": {{"direction": "below"|"above", "within": null|"<region>", "output": "count"|"list"}}
- threshold (districts below or above a number; shares in percent): "threshold": {{"op": "lt"|"gt", "value": <number>, "within": null|"<region>", "output": "count"|"list"}}
- clarify: when the measure or the level (district or region) is unclear. {{"intent": "clarify"}}
- refuse: when the data cannot answer. {{"intent": "refuse", "reason": "other_period"|"no_target"|"not_in_table"|"unknown_place"}}
If a place is not in the district list or the four regions, refuse with "unknown_place".

Example: "Share of girls in Division 1 in Lira?" -> {{"intent": "value", "metric": {{"measure": "share", "division": "1", "sex": "female"}}, "area": {{"level": "district", "name": "LIRA"}}}}"""

TEXT2SQL = CONTEXT + """

Write one SQLite SELECT query that answers the question, using only this table:
CREATE TABLE district_results (
  district TEXT,   -- upper case, e.g. 'GULU'
  region TEXT,     -- 'Central', 'Eastern', 'Northern', 'Western'
  year INTEGER,    -- always 2020
  pdf_page INTEGER,
  div1_m, div1_f, div1_total, div2_m, div2_f, div2_total, div3_m, div3_f, div3_total,
  div4_m, div4_f, div4_total, divu_m, divu_f, divu_total, divx_m, divx_f, divx_total INTEGER,
  candidates, candidates_m, candidates_f INTEGER,
  sat_total, sat_m, sat_f INTEGER  -- candidates minus Division X
);
Return the answer columns only (names and values). Use *1.0 for divisions.
If the question is ambiguous (measure or level unclear), reply exactly: CLARIFY
If the data cannot answer it, reply exactly: CANNOT
Otherwise reply with the SQL only, inside ```sql ... ```."""


def semantic_prompt():
    return SEMANTIC.format(districts=district_list())


def text2sql_prompt():
    return TEXT2SQL.format(districts=district_list())
