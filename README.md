# Role 1 - Dataset and Evaluation (CS489 Phase 2)

Everything below runs on a laptop; no AWS needed except the S3 upload.

## Files
| Path | Purpose |
|---|---|
| `scripts/build_workloads.py` | QQP cleaning + dev/val/test workloads + `manifest.json` |
| `scripts/score.py` | Joins logs to the eval file, writes tables, audit CSVs, graphs |
| `scripts/upload_to_s3.sh` | Uploads `data/<version>/` to S3 |
| `fixture/` | 10-request fixture + synthetic logs; `python fixture/test_score.py` proves the scorer |
| `docs/REPORT_SECTIONS.md` | Draft "Dataset" and "Evaluation Methods" sections |

## Role 3 (Semantic cache and validation)
`semantic_cache.py`, the `semantic_cache` mode in `app.py` / `scripts/run_dev.py`, `tests/`, `config/semantic_config.json`, and the validation scripts are described in `docs/ROLE3_README.md`. Run `python -m pytest tests -v` for the Role 3 tests.

## Step by step
1. `pip install -r requirements.txt`
2. Build data (downloads GLUE QQP, ~1 min): `python scripts/build_workloads.py --version v1 --seed 42 --out data/v1`
   If the download is blocked, get the QQP TSV from Phase 1 and add `--qqp-path quora_duplicate_questions.tsv`.
   Copy the printed cleaning counts into the report (they are also in `data/v1/manifest.json`).
3. Check: `python fixture/test_score.py` must print "fixture test passed".
4. Commit `scripts/`, `fixture/`, `data/v1/` (small CSVs), `docs/` on a branch `role1-dataset-eval`; open a PR; ask a teammate to review.
5. Upload: `bash scripts/upload_to_s3.sh <bucket> v1`; send the team the S3 path + version `v1`.
6. Send teammates the Interface Agreement below, BEFORE they finish their code.
7. Validation (Role 3 runs, you score): 
   `python scripts/score.py --eval data/v1/eval_val.jsonl --requests data/v1/requests_val.csv --run t0.70=logs/val_t70.jsonl --run t0.80=logs/val_t80.jsonl --run t0.90=logs/val_t90.jsonl --out results/validation`
8. Final (after Roles 2, 3, 4 hand over logs):
   `python scripts/score.py --eval data/v1/eval_test.jsonl --requests data/v1/requests_test.csv --manifest data/v1/manifest.json --run no_cache=logs/no_cache.jsonl --run exact_match=logs/exact_match.jsonl --run semantic_cache=logs/semantic_cache.jsonl --out results/final --model-name <model> --price-in <USD/1M> --price-out <USD/1M>`
9. Fix anything in "Notes / warnings" (missing/failed requests, repeated IDs), paste `results/final/results_table.md` and the `fig_*.png` into the report, fill the placeholders in `docs/REPORT_SECTIONS.md`.

## Interface agreement to send the team
- `requests_*.csv`: `request_id,prompt,pair_id` (ordered; replay top to bottom). The runner resets the cache whenever `pair_id` changes (paired workload) and at the start of each run.
- `eval_*.jsonl`: `request_id, acceptable_prior_ids[], pair_id, type, role`. Empty list = reuse is inappropriate.
- One result record per request (JSONL or CSV) with: `request_id, mode, cache_hit, matched_request_id, llm_called, prompt_tokens, completion_tokens, similarity (semantic only), latency_ms (client-timed), error`. Leave `error` empty on success. Token counts may be null on cache hits. The scorer also accepts common aliases (`hit`, `source_request_id`, `latency_s`, `status_code`...).
- Final runs: same `data/<version>` files, same order, empty cache at start, same Git commit/model settings.

## Metric definitions
- Hit: `cache_hit` true. Correct hit: `matched_request_id` is in `acceptable_prior_ids`. Wrong hit: any other hit.
- Wrong hits as share of hits = wrong / hits (N/A when zero hits).
- Reusable request: acceptable list non-empty. Missed reuse: reusable request with no hit. Reuse recall = correct hits / reusable.
- Latency: client-side, median and p95 (linear interpolation) over successful requests. Missing/failed requests are counted and excluded.
- Inference cost is an estimate from token counts x listed rates, reported apart from AWS infrastructure cost.
