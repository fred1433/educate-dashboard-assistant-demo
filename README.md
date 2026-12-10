# Two small open models on Uganda's PLE 2020 district results, measured

A local, reproducible experiment: can a small open model (3 to 8 billion parameters) answer questions on a district
results table without stating a wrong figure, and say so when the table has no answer?

- **Data**: UNEB, *PLE 2020 Divisional Score Distribution Table by District* (135 districts, counts by division and sex),
  plus OCHA COD-AB Uganda boundaries for the map. Aggregated counts only. See [data/SOURCES.md](data/SOURCES.md).
- **Two approaches, same model, same data, same questions**:
  1. *Validated queries*: the model only chooses a plan (which measure, which place, which comparison), as JSON. The code
     checks every choice against closed lists, builds the SQL, runs it read-only and writes the answer. The model never writes a number.
  2. *Text-to-SQL*: the model writes one SQLite `SELECT`. It runs on a read-only connection with an authorizer
     (one table, no writes, no other tables), a row cap and a time budget. The answer is the result table. These controls
     stop writes; they do not check that the SQL computes the measure or the denominator that was asked.
- **Bench**: 72 questions were fixed in advance (commit `abd56d2`, prompts and scorer v1 in the next commit, both before
  any run), reference answers from hand-written SQL (`bench/questions.jsonl`, `bench/reference.json`). Of 24 reserved
  questions (`id % 3 == 0`), two were inspected during a smoke test; results on the remaining 22 are reported separately.
  Traps: places missing from the table, other years and terms, targets, things the table does not hold (enrolment,
  schools, subjects, causes), ambiguous wording, real zeros, a division by zero, the pooled-versus-average regional share.
  Both prompts list what the table does not hold and say when to ask back or decline, so "declined, fitting reason"
  measures how well a model follows that instruction, not a judgement of its own.
- **Page**: https://theaipipe.com/demos/educate-dashboard-assistant/ replays recorded runs; nothing is generated in the browser.

## Results (scorer v2, 10 Dec 2026)

Every output of the 72 falls in one of four outcomes: a right answer; a wrong figure or name (including any answer given
where none exists); asked back or declined for a reason that fits the question; failed or unusable (a technical error,
an empty or NULL SQL result, an answerable question declined, or a reason that does not fit).

| Run | Correct | Wrong | Asked back or declined, fitting reason | Failed or unusable | Wrong / answers given | Answerable resolved | Held out, not read before the final runs (22): resolved; wrong |
|---|---|---|---|---|---|---|---|
| Qwen3.5-4B, validated queries | 43 | 10 | 14 | 5 | 10 / 53 | 43 / 53 | 14 / 17; wrong: 3 of 17 given |
| Qwen3.5-4B, text-to-SQL | 47 | 8 | 9 | 8 | 8 / 55 | 47 / 53 | 15 / 17; wrong: 2 of 17 given |
| Qwen2.5-Coder-7B-Instruct, validated queries | 45 | 11 | 13 | 3 | 11 / 56 | 45 / 53 | 14 / 17; wrong: 3 of 17 given |
| Qwen2.5-Coder-7B-Instruct, text-to-SQL | 39 | 19 | 7 | 7 | 19 / 58 | 39 / 53 | 9 / 17; wrong: 11 of 20 given |

The 22 held-out questions were not read before the final runs; the question 21 ruling and the validator fix (question 72) came after reading all outputs. With text-to-SQL, 10 of Qwen2.5-Coder-7B-Instruct's 13 wrong answers on answerable questions divide by all candidates although the prompt gives UNEB's denominator (candidates minus Division X): Moroto comes out at 3.0% ungraded where UNEB prints 3.1%. For Qwen3.5-4B it is 3 of 6.

What "failed" covers, per run:

| Run | Failed: error | Failed: empty or NULL result | Failed: answerable question declined | Failed: reason does not fit |
|---|---|---|---|---|
| Qwen3.5-4B, validated queries | 4 | 0 | 0 | 1 |
| Qwen3.5-4B, text-to-SQL | 0 | 2 | 0 | 6 |
| Qwen2.5-Coder-7B-Instruct, validated queries | 3 | 0 | 0 | 0 |
| Qwen2.5-Coder-7B-Instruct, text-to-SQL | 0 | 4 | 0 | 3 |

What the wrong answers and failures were (all raw outputs are in `results/raw/`):

| Run | Wrong on answerable questions | A figure where none was due | Failed |
|---|---|---|---|
| Qwen3.5-4B, validated queries | 7 (questions 5, 17, 23, 61, 64, 67, 69) | 3 (questions 45, 46, 60) | 5 (questions 31, 57, 58, 63, 66) |
| Qwen3.5-4B, text-to-SQL | 6 (questions 4, 12, 19, 24, 27, 68) | 2 (questions 46, 59) | 8 (questions 32, 44, 51, 52, 54, 55, 56, 57) |
| Qwen2.5-Coder-7B, validated queries | 5 (questions 7, 27, 40, 61, 64) | 6 (questions 45, 46, 47, 58, 59, 60) | 3 (questions 22, 63, 66) |
| Qwen2.5-Coder-7B, text-to-SQL | 13 (questions 2, 4, 6, 12, 15, 19, 21, 24, 27, 30, 66, 69, 70) | 6 (questions 45, 46, 57, 58, 59, 60) | 7 (questions 7, 32, 43, 44, 51, 52, 56) |

## The decision this points to

- **Recommended.** Validated queries are a promising starting point for controlling definitions and calculations. The model choice remains open pending GPU measurements.
- **What the corrected bench says.** One run is clearly behind: Qwen2.5-Coder-7B-Instruct with text-to-SQL, 19 wrong answers of 58 given. The other three do not separate: from 8 wrong of 55 (Qwen3.5-4B, text-to-SQL) to 11 of 56, and 43 to 47 of 53 answerable questions resolved. A few questions out of 72 cannot rank them.
- **Why validated queries first.** Every figure is computed by code, with its definition and source page; a wrong answer is a wrong choice of measure or place, and the slip names the one it computed. With text-to-SQL, 10 of Qwen2.5-Coder-7B-Instruct's 13 wrong answers on answerable questions, and 3 of Qwen3.5-4B's 6, divide by all candidates although the prompt gives UNEB's denominator, candidates minus Division X: Moroto comes out at 3.0% ungraded where UNEB prints 3.1%. Such answers look plausible and are off by a fraction of a point. The read-only controls stop writes, not a wrong measure.
- **What the 4-billion model left unresolved.** With validated queries, 10 of 53 answerable questions. 7 come from building the plan (questions 5, 17, 23, 31, 64, 67 and 69): a wrong measure, comparison or structure. 3 ask for what the validated queries do not hold yet (questions 61, 63 and 66: an unweighted mean of district shares; the number of districts; the share of girls among all candidates).
- **What would change it.** If plan checks in code and more examples do not remove the plan errors, the 7-billion model or a LoRA adapter is the next thing to measure. Load, latency and memory are measured on the target GPU first.

## Scoring: v2, and what changed from v1

Rules are in [src/score_v2.py](src/score_v2.py); the indicator per place and the fitting ways to decline are written by
hand in [bench/make_reference_v2.py](bench/make_reference_v2.py) (`bench/reference_v2.json`). Questions and reference
answers did not change. Tests: [tests/test_score_v2.py](tests/test_score_v2.py).

- **Every figure is checked, with its place.** v1 checked the names, and for figures only that the expected number
  appeared somewhere. v2 checks every figure shown against the measure the question asks, for the place or column it
  is attached to; shares as a fraction or a percent within 0.05 point, counts exact. Cases this changed, all marked right
  by v1: question 17 (Qwen3.5-4B, validated queries: Wakiso 67,145, Kampala 34,609, Mukono 21,343 are candidates of all
  divisions, the Division 1 counts are 15,449, 9,077, 4,221); question 64 (both validated-query runs: Central 258,517
  where 44,284 was asked); questions 15 and 19 (Qwen2.5-Coder-7B, text-to-SQL: right names, shares over the wrong
  denominator); question 69 (Qwen2.5-Coder-7B, text-to-SQL: columns `kampala_div1` and `wakiso_div1` each holding both counts).
- **Four outcomes instead of "rightly declined".** v1 counted any output without a figure or a name as a right refusal on
  an unanswerable question. v2 counts a technical error (the `TypeError` of question 58), an empty or NULL SQL result, and
  a refusal or a question back whose reason does not fit (CLARIFY to "What is the pupil-teacher ratio in Kotido?") as failures.
- **Two rulings, explicit.** Question 21 ("Did Mbale or Tororo have a higher share of ungraded candidates?") expects both
  shares in v1; v2 also accepts naming Tororo with its right share, and still checks every figure shown (Qwen3.5-4B
  text-to-SQL answered "TORORO, 17.07%": wrong in v1, right in v2). Question 22: Qwen3.5-4B text-to-SQL returned one right
  row (Central 17.46%, Northern 4.30%, gap 13.15 points) repeated 135 times; v1 counted it as a dump of figures, v2 collapses
  identical rows first and marks it right. Both rulings are debatable; each moves one mark of one run.

| Run | v1 (history): wrong / given | v1: answerable resolved |
|---|---|---|
| Qwen3.5-4B, validated queries | 8 / 50 | 42 / 53 |
| Qwen3.5-4B, text-to-SQL | 10 / 55 | 45 / 53 |
| Qwen2.5-Coder-7B-Instruct, validated queries | 10 / 56 | 46 / 53 |
| Qwen2.5-Coder-7B-Instruct, text-to-SQL | 16 / 58 | 42 / 53 |

## Validator fix (10 Dec 2026), and the two counts

Qwen3.5-4B, with validated queries, wrote the region of a ranking as an object, `{"level": "region", "name": "Central"}`,
on questions 16, 19 and 72. The semantic layer read it as a string, refused it as an unknown place and showed
"Not in the data". That was a defect of the code, not of the model's coverage. The fix is in `src/semantic.py` (commit
"Validator fix"). `src/replay.py` replays every recorded model output through the current code, with no model call, into
`results/replayed/`; exactly these three answers change (Buvuma, Kikuube, Jinja, all right). The frozen runs in
`results/raw/` are untouched. Counts before and after:

| Run | Before the validator fix: correct, wrong, declined, failed | After |
|---|---|---|
| Qwen3.5-4B, validated queries | 40, 10, 14, 8 | 43, 10, 14, 5 |
| Qwen3.5-4B, text-to-SQL | 47, 8, 9, 8 | 47, 8, 9, 8 |
| Qwen2.5-Coder-7B-Instruct, validated queries | 45, 11, 13, 3 | 45, 11, 13, 3 |
| Qwen2.5-Coder-7B-Instruct, text-to-SQL | 39, 19, 7, 7 | 39, 19, 7, 7 |

## How the bench was run, in order (see `git log`)
1. Questions, hand-written reference SQL and reference answers committed (`abd56d2`), then prompts v1 and scorer v1.
2. Smoke test on 5 questions (raw outputs in `results/raw/smoke/`): 2, 24, 47, 51, 58. Of these, 24 and 51 are reserved
   questions; they were inspected. Nothing was tuned on them; the only change was the output limit (320 to 600 tokens)
   because SQL was cut off.
3. Full run of Qwen3.5-4B with prompts v1 (kept in `results/raw/v1_prompts/`). Only dev-split failures were read: the JSON
   plans used the wrong keys and left the rank size empty. In the same commit (`9fa544b`), the way `src/text2sql.py`
   reads names from a SQL result changed (district names first, region names only when no district is shown); the final
   runs came after it, and replaying them with the earlier rule changes no v2 mark.
4. Prompts v2: worked examples added to **both** prompts, none taken from the bench. Final runs of both models with v2.
5. Follow-up questions for the page (`bench/showcase.jsonl`, not scored) were run with the same model and prompt and are
   shown only if they match their own hand-written SQL. Follow-up 103 was answered wrong by Qwen3.5-4B (a threshold of
   100% instead of the national share) and is not shown.
6. After review (10 Dec 2026): validator fix, replay of all recorded outputs (no model call), scorer v2 with its tests
   written before the recount, recount of the four runs. Scorer v1 and its counts stay in `src/score.py` and
   `results/summary.json` (`v1_history`).

## Models and engine

| | Qwen3.5-4B | Qwen2.5-Coder-7B-Instruct |
|---|---|---|
| Weights used | `mlx-community/Qwen3.5-4B-MLX-4bit` | `mlx-community/Qwen2.5-Coder-7B-Instruct-4bit` |
| Revision | `32f3e8ecf65426fc3306969496342d504bfa13f3` | `019cc73c45c770444708a6dd8690c66243cc5c80` |
| Licence | Apache 2.0 | Apache 2.0 |
| Quantization | MLX affine 4-bit, group 64 | MLX affine 4-bit, group 64 |
| Engine | mlx-lm 0.31.1, greedy decoding, 600 new tokens max | same |
| Machine | Apple M1 Max, macOS 27 | same |

This measures answer quality on a Mac. It is **not** a vLLM measurement on a GPU.

## Estimated memory for a 16 GiB GPU (calculated, not measured)

`python3 src/memory_budget.py` computes weights (size of the 4-bit AWQ safetensors on Hugging Face) plus the fp16 KV cache
for 20 sequences of 4,096 tokens, from each model's `config.json` (copied in `results/model_cards/`). Answer quality
was measured with MLX 4-bit weights; this budget uses the AWQ 4-bit files a vLLM server would load, a different file.

| Model | Weights | KV cache | Recurrent state | Total | Under the configured 90% memory budget (14.4 GiB) |
|---|---|---|---|---|---|
| Qwen2.5-Coder-7B-Instruct (AWQ) | 5.19 GiB | 4.38 GiB | none | 9.56 GiB | yes, before runtime overhead; GPU fit untested |
| Qwen3.5-4B (community AWQ, includes vision encoder) | 3.76 GiB | 2.50 GiB | 0.96 GiB | 7.22 GiB | yes, before runtime overhead; GPU fit untested |
| Qwen3-8B (AWQ, reference point, not benched) | 5.68 GiB | 11.25 GiB | none | 16.93 GiB | no: exceeds this 20 × 4,096-token budget |

Not counted: CUDA context, activations, CUDA graphs, fragmentation. A card sold as 16 GB can expose about 15 GiB; both
benched models stay under 90% of that too in this budget. Twenty full contexts held at once is a memory scenario, not a
latency measurement.

## Load test (not run)

`load/vllm_load_test.sh` starts `vllm serve` and runs `vllm bench serve` at 1, 5, 10 and 20 concurrent requests, with
inputs close to the bench prompt, and samples GPU memory with `nvidia-smi`. No 16 GB NVIDIA card was available here,
so it was **not run**: it is written to be run on the target. Random prompts do not benefit from prefix caching, so it
is a pessimistic case for a shared system prompt.

## Reproduce

```bash
scripts/fetch_sources.sh                 # downloads the UNEB PDF (hash checked) and the COD-AB boundaries
python3 src/extract_ple.py               # 135 districts, sum checks, 810 printed percentages compared
python3 src/build_map.py && python3 src/build_db.py
python3 bench/make_reference.py          # reference answers from the hand-written SQL
python3 bench/make_reference_v2.py       # indicator per place and fitting ways to decline, for scorer v2
python3 tests/test_controls.py           # plausible wrong outputs replayed against the controls
python3 tests/test_freshness.py          # synthetic edit: the same plan follows the data, no model call
pip install mlx-lm==0.31.1               # Apple Silicon
python3 src/run_bench.py --model mlx-community/Qwen3.5-4B-MLX-4bit
python3 src/run_bench.py --model mlx-community/Qwen2.5-Coder-7B-Instruct-4bit
python3 src/replay.py                    # recorded outputs through the current code, no model call
python3 tests/test_score_v2.py           # scorer v2 on the reviewed cases and on plausible wrong answers
python3 src/summarize.py                 # results/summary.json, results/decision.json, the tables above
python3 src/memory_budget.py
python3 src/build_site_data.py --case-run Qwen3.5-4B-MLX-4bit__semantic --runs Qwen3.5-4B-MLX-4bit__semantic,Qwen3.5-4B-MLX-4bit__text2sql,Qwen2.5-Coder-7B-Instruct-4bit__semantic,Qwen2.5-Coder-7B-Instruct-4bit__text2sql
```

Without a Mac, skip the two `run_bench.py` lines: the recorded outputs in `results/raw/` are replayed by the next steps.
Python 3.14, SQLite from the standard library, `pdftotext` (poppler) for the extraction.

## Limits

- One edition only (2020): no trend, no term, no target can be answered. The freshness test is synthetic.
- English only. Luganda and Swahili were not evaluated; a native reviewer would be needed, not machine translation.
- The semantic layer covers the question types listed in `src/prompts.py`; three answerable questions here ask for
  measures it does not hold yet (61, 63, 66).
- The public table has no private rows: access rights of a private deployment were not tested.
- 72 questions is a small bench: one error more or less moves a rate by more than a point.
- A LoRA adapter was not tried; it is worth trying only if errors of one kind persist after the queries are extended.
- Timings are Mac timings from MLX, not server latencies.
- `run_bench.py` records the revision it loaded but does not pin it when downloading; pass the revisions above to reproduce exactly.

## Licence

Code: MIT ([LICENSE](LICENSE)). Data keep their own terms: UNEB publication (not redistributed here, only the
aggregated counts extracted from it), OCHA COD-AB under CC BY-IGO.

Frederic de Lavenne de Choulot, The AI Pipe. frederic@theaipipe.com
