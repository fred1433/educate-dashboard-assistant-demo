# A small open model on Uganda's PLE 2020 district results, measured

A local, reproducible experiment: can a small open model (3 to 8 billion parameters) answer questions on a district
results table without ever stating a wrong figure, and say so when the table has no answer?

- **Data**: UNEB, *PLE 2020 Divisional Score Distribution Table by District* (135 districts, counts by division and sex),
  plus OCHA COD-AB Uganda boundaries for the map. Aggregated counts only. See [data/SOURCES.md](data/SOURCES.md).
- **Two approaches, same model, same data, same questions**:
  1. *Validated queries*: the model returns a JSON plan (which measure, which place, which comparison). Code checks every
     parameter against closed lists, builds the SQL, runs it read-only and writes the answer. The model never writes a number.
  2. *Controlled text-to-SQL*: the model writes one SQLite `SELECT`. It runs on a read-only connection with an authorizer
     (one table, no writes, no other tables), a row cap and a time budget. The answer is the result table.
- **Bench**: 72 questions frozen in git before the first model run (commit `abd56d2`, prompts and scorer in the next
  commit, both before any run), reference answers from hand-written SQL (`bench/questions.jsonl`, `bench/reference.json`),
  24 questions held out of all prompt work (`id % 3 == 0`). Traps: places missing from the table, other years and terms,
  targets, things the table does not hold (enrolment, schools, subjects, causes), ambiguous wording, real zeros,
  a division by zero, the pooled-versus-average regional share.
- **Page**: https://theaipipe.com/demos/educate-dashboard-assistant/ replays recorded runs; nothing is generated in the browser.

## Results

| Model | Approach | Wrong answers / answers given | Answerable resolved | Answerable declined or failed | Rightly asked back or declined | Median s (Mac) |
|---|---|---|---|---|---|---|
| Qwen2.5-Coder-7B-Instruct-4bit | semantic | 10 / 56 (held out 3 / 18) | 46 / 53 (held out 15 / 18) | 3 / 53 | 13 / 19 | 4.8 |
| Qwen2.5-Coder-7B-Instruct-4bit | text2sql | 16 / 58 (held out 10 / 21) | 42 / 53 (held out 11 / 18) | 1 / 53 | 13 / 19 | 3.6 |
| Qwen3.5-4B-MLX-4bit | semantic | 8 / 50 (held out 3 / 17) | 42 / 53 (held out 14 / 18) | 6 / 53 | 16 / 19 | 4.1 |
| Qwen3.5-4B-MLX-4bit | text2sql | 10 / 55 (held out 4 / 18) | 45 / 53 (held out 14 / 18) | 0 / 53 | 17 / 19 | 3.1 |

What the wrong answers were (all raw outputs are in `results/raw/`):

| Run | Wrong on answerable questions | A figure where none was due |
|---|---|---|
| Qwen2.5-Coder-7B-Instruct-4bit, semantic | 4 (questions 7, 27, 40, 61) | 6 (questions 45, 46, 47, 58, 59, 60) |
| Qwen2.5-Coder-7B-Instruct-4bit, text2sql | 10 (questions 2, 4, 6, 12, 21, 24, 27, 30, 66, 70) | 6 (questions 45, 46, 57, 58, 59, 60) |
| Qwen3.5-4B-MLX-4bit, semantic | 5 (questions 5, 23, 61, 67, 69) | 3 (questions 45, 46, 60) |
| Qwen3.5-4B-MLX-4bit, text2sql | 8 (questions 4, 12, 19, 21, 22, 24, 27, 68) | 2 (questions 46, 59) |

Observed patterns, read from the raw outputs:
- Validated queries: the wrong answers come from the plan, not the arithmetic. A place missing from the table
  ("Mbarara City", "Kampala North") is read as the nearest district; an ambiguous question is answered with a measure
  the model chose; a count is confused with the number of candidates. Because the answer text names the measure it
  computed, these mismatches are visible on the slip.
- Text-to-SQL: besides the same place and ambiguity errors, wrong denominators (all candidates instead of candidates
  minus Division X) give figures that look plausible and are off by a fraction of a point.
- With prompts v2, no run reached zero wrong answers. The smallest count was 8 of 50 answers given.

## How the bench was run, in order (see `git log`)
1. Questions, hand-written reference SQL and reference answers committed (`abd56d2`), then prompts v1 and the scorer.
2. Smoke test on 5 questions (raw outputs in `results/raw/smoke/`). Three of them (2, 24, 51) were looked at; 24 and 51
   are held-out questions. Nothing was tuned on them; the only change was the output limit (320 to 600 tokens) because SQL was cut off.
3. Full run of Qwen3.5-4B with prompts v1 (kept in `results/raw/v1_prompts/`). Only dev-split failures were read: the JSON
   plans used the wrong keys and left the rank size empty.
4. Prompts v2: worked examples added to **both** prompts, none taken from the bench. Final runs of both models with v2.
5. Follow-up questions for the page (`bench/showcase.jsonl`, not scored) were run with the same model and prompt and are
   shown only if they match their own hand-written SQL. Follow-up 103 was answered wrong by Qwen3.5-4B (a threshold of
   100% instead of the national share) and is not shown.

One debatable mark, kept as frozen: question 21 ("Did Mbale or Tororo have a higher share of ungraded candidates?")
expects both shares; the text-to-SQL runs of Qwen3.5-4B answered "TORORO" with its share only and are marked wrong.


Scoring rules are in [src/score.py](src/score.py). The final answer is scored, not the SQL text. "Answers given" counts
every answer that shows a figure or a district or region name; a wrong one is any that differs from the reference,
including a figure given where none exists. Raw outputs of every run, failures included, are in `results/raw/`.

## Models and engine

| | Qwen3.5-4B | Qwen2.5-Coder-7B-Instruct |
|---|---|---|
| Weights used | `mlx-community/Qwen3.5-4B-MLX-4bit` | `mlx-community/Qwen2.5-Coder-7B-Instruct-4bit` |
| Revision | `32f3e8ecf65426fc3306969496342d504bfa13f3` | `019cc73c45c770444708a6dd8690c66243cc5c80` |
| Licence | Apache 2.0 | Apache 2.0 |
| Quantization | MLX affine 4-bit, group 64 | MLX affine 4-bit, group 64 |
| Engine | mlx-lm 0.31.1, greedy decoding, 320 new tokens max | same |
| Machine | Apple M1 Max, macOS 27 | same |

This measures answer quality on a Mac. It is **not** a vLLM measurement on a 16 GB GPU.

## Memory on a 16 GB card (calculated, not measured)

`python3 src/memory_budget.py` computes weights (size of the 4-bit AWQ safetensors on Hugging Face) plus the fp16 KV cache
for 20 sequences of 4,096 tokens, from each model's `config.json` (copied in `results/model_cards/`):

| Model | Weights | KV cache | Recurrent state | Total | Under 14.4 GiB (vLLM default 90%) |
|---|---|---|---|---|---|
| Qwen2.5-Coder-7B-Instruct (AWQ) | 5.19 GiB | 4.38 GiB | none | 9.56 GiB | yes |
| Qwen3.5-4B (community AWQ, includes vision encoder) | 3.76 GiB | 2.50 GiB | 0.96 GiB | 7.22 GiB | yes |
| Qwen3-8B (AWQ, reference point, not benched) | 5.68 GiB | 11.25 GiB | none | 16.93 GiB | no |

Not counted: CUDA context, activations, CUDA graphs, fragmentation.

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
python3 tests/test_controls.py           # plausible wrong outputs replayed against the controls
python3 tests/test_freshness.py          # synthetic edit: the same plan follows the data, no model call
pip install mlx-lm==0.31.1               # Apple Silicon
python3 src/run_bench.py --model mlx-community/Qwen3.5-4B-MLX-4bit
python3 src/run_bench.py --model mlx-community/Qwen2.5-Coder-7B-Instruct-4bit
python3 src/summarize.py
python3 src/build_site_data.py --case-run Qwen3.5-4B-MLX-4bit__semantic --runs Qwen3.5-4B-MLX-4bit__semantic,Qwen3.5-4B-MLX-4bit__text2sql,Qwen2.5-Coder-7B-Instruct-4bit__semantic,Qwen2.5-Coder-7B-Instruct-4bit__text2sql
```

Python 3.14, SQLite from the standard library, `pdftotext` (poppler) for the extraction.

## Limits

- One edition only (2020): no trend, no term, no target can be answered. The freshness test is synthetic.
- English only. Luganda and Swahili were not evaluated; a native reviewer would be needed, not machine translation.
- The semantic layer covers the question types listed in `src/prompts.py`; anything else is declined, which counts
  against "answerable resolved".
- The public table has no private rows: access rights of a private deployment were not tested.
- 72 questions is a small bench: one error more or less moves a rate by more than a point.
- A LoRA adapter was not tried; it is worth trying only if errors of one kind persist after the queries are extended.
- Timings are Mac timings from MLX, not server latencies.

## Licence

Code: MIT ([LICENSE](LICENSE)). Data keep their own terms: UNEB publication (not redistributed here, only the
aggregated counts extracted from it), OCHA COD-AB under CC BY-IGO.

Frederic de Lavenne de Choulot, The AI Pipe. frederic@theaipipe.com
