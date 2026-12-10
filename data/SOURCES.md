# Sources (downloaded once on 2026-12-10, then used offline)

## 1. UNEB, PLE 2020 Divisional Score Distribution Table by District
- Publisher: Uganda National Examinations Board (UNEB).
- URL: https://uneb.ac.ug/wp-content/uploads/2021/07/PLE2020_SUMMARY_STATISTICS.pdf
- PDF metadata creation date: 2021-07-21. Retrieved: 2026-12-10T14:08Z. 10 pages, 1,345,189 bytes.
- SHA-256: 9ebf8bff17c4d3fb473d9614aac9e0ca529a21397d6cc9e0ffcdb1c002a05951
- Content: one row per district (135), counts of candidates by division (1, 2, 3, 4, U, X), by sex (M, F, TOTAL),
  a row total, and printed percentages. Aggregated counts only: no candidate, school or teacher appears.
- Note printed on the last page: "These figures do not include candidates whose results are withheld".
- Period: the 2020 sitting only. No terms, no targets, no subjects, no schools, no enrolment.
- Derived file in this repository: `data/ple2020_district.csv` (extracted by `src/extract_ple.py`).
  The PDF itself is not redistributed here: `scripts/fetch_sources.sh` downloads it and checks the hash.

### What the extraction checks
- For every division and every row: M + F = TOTAL. The six division totals add up to the row total.
- The sum of the 135 districts equals the NATIONAL TOTAL row, column by column (19 columns).
- All 810 printed percentages are recomputed from the counts. The printed shares for Divisions 1 to U use
  **the row total minus Division X** as denominator; the share of Division X uses the row total.
  Dividing everything by the row total disagrees with 601 of the 810 printed values; with the denominator
  above, 807 of 810 agree to 0.1 point.
- The 3 remaining values are inconsistencies inside the publication: the printed Division 4 percentage of
  BUTAMBALA (10.8%), BUTEBO (19.0%) and BUVUMA (22.0%) does not match the counts printed on the same row
  (11.3%, 19.2%, 22.7%), while those counts pass both sum checks. We use the counts.

## 2. OCHA COD-AB Uganda, administrative boundaries (admin 1 and 2)
- Source: Uganda Bureau of Statistics with support from WHO, contributed by OCHA ROSEA, on the Humanitarian Data Exchange.
- URL: https://data.humdata.org/dataset/cod-ab-uga . Licence: CC BY-IGO.
- Boundaries created 2020-06-11, valid from 2020-08-24, 4 regions and 135 districts (the same 135 as the UNEB table,
  one spelling differs: LUWERO in COD-AB, LUWEERO in UNEB).
- Derived files: `site/map.json` (simplified outlines, Douglas-Peucker, for display only) and `data/district_regions.csv`.
- The `region` column of the database comes from this source, not from UNEB.

## Derived calculations
Every share, gap, ratio, rank and regional figure in this repository is computed by us from the counts above.
None of them is an official UNEB or UBOS statistic unless it matches a printed value, as listed in the checks.
Regional shares are pooled (sum of counts over sum of denominators), not the mean of district shares.
