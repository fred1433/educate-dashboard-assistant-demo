"""The two prompts. Same model, same data, same questions.
v1 was frozen before the first run (kept in git history). v2 adds worked examples to BOTH prompts, after reading
the dev-split failures of v1 only. No example is a bench question."""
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
Output exactly one JSON object and nothing else. The keys are exactly those in the examples below.
"metric" is {{"measure": M, "division": D, "sex": S}} with
  M: "candidates" (number of candidates, no division), "count" (number in a division), "share" (share in a division),
     "gender_gap" (girls' share minus boys' share in a division), "boys_per_girl" (boys count / girls count in a division)
  D: "1", "2", "3", "4", "U", "X" or "1-4"     S: "all", "female" or "male"
A place is {{"level": "national"}}, {{"level": "region", "name": "Western"}} or {{"level": "district", "name": "HOIMA"}}.
"n" is always a whole number (1 if the question asks for one district or region). "within" is a region name or null.
Use "vs_national" when the question compares districts with the national figure, "threshold" when it gives a number.
Use "clarify" when the measure or the level (district or region) is not clear. Use "refuse" when the data cannot answer;
reason is one of "other_period", "no_target", "not_in_table", "unknown_place". A place that is not in the district list
or the four regions is "unknown_place".

Examples:
Q: Share of girls in Division 1 in Lira?
{{"intent": "value", "metric": {{"measure": "share", "division": "1", "sex": "female"}}, "area": {{"level": "district", "name": "LIRA"}}}}
Q: How many candidates did Eastern region have?
{{"intent": "value", "metric": {{"measure": "candidates", "sex": "all"}}, "area": {{"level": "region", "name": "Eastern"}}}}
Q: Compare the Division 2 share of Arua and Hoima.
{{"intent": "compare", "metric": {{"measure": "share", "division": "2", "sex": "all"}}, "areas": [{{"level": "district", "name": "ARUA"}}, {{"level": "district", "name": "HOIMA"}}]}}
Q: Which 3 districts had the fewest candidates?
{{"intent": "rank", "metric": {{"measure": "candidates", "sex": "all"}}, "rank": {{"level": "district", "order": "lowest", "n": 3, "within": null}}}}
Q: Which Western districts had a Division 2 share above the national Division 2 share?
{{"intent": "vs_national", "metric": {{"measure": "share", "division": "2", "sex": "all"}}, "vs_national": {{"direction": "above", "within": "Western", "output": "list"}}}}
Q: How many districts had more than 30% of candidates in Division 3?
{{"intent": "threshold", "metric": {{"measure": "share", "division": "3", "sex": "all"}}, "threshold": {{"op": "gt", "value": 30, "within": null, "output": "count"}}}}
Q: What is the gap between girls and boys in Division 2 share in Hoima?
{{"intent": "value", "metric": {{"measure": "gender_gap", "division": "2", "sex": "all"}}, "area": {{"level": "district", "name": "HOIMA"}}}}
Q: How is Masindi doing?
{{"intent": "clarify"}}
Q: What were Masindi's results in 2017?
{{"intent": "refuse", "reason": "other_period"}}"""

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
Otherwise reply with the SQL only, inside ```sql ... ```.

Examples:
Q: Share of girls in Division 1 in Lira?
```sql
SELECT district, div1_f*1.0/sat_f AS share FROM district_results WHERE district = 'LIRA'
```
Q: Which 3 districts had the fewest candidates?
```sql
SELECT district, candidates FROM district_results ORDER BY candidates ASC LIMIT 3
```
Q: Which Western districts had a Division 2 share above the national Division 2 share?
```sql
SELECT district, div2_total*1.0/sat_total AS share FROM district_results
WHERE region = 'Western' AND div2_total*1.0/sat_total > (SELECT SUM(div2_total)*1.0/SUM(sat_total) FROM district_results)
```
Q: How is Masindi doing?
CLARIFY
Q: What were Masindi's results in 2017?
CANNOT"""


def semantic_prompt():
    return SEMANTIC.format(districts=district_list())


def text2sql_prompt():
    return TEXT2SQL.format(districts=district_list())
