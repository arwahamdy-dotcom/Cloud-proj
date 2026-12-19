# Role 3 - gap analysis, traceability and open items

## 1. Gap analysis (what the repository contained before Role 3)

| Area | Found in the supplied repository |
|---|---|
| Role 1 | Done and verified here: `scripts/build_workloads.py`, `scripts/score.py` (aliases include `similarity`), `data/v1/` (dev 24 / val 400 / test 600 rows; CSV and eval line counts match the manifest), `fixture/` (`python fixture/test_score.py` passes), report sections with TODO placeholders (S3 path, cost rates). |
| Role 2 | `app.py` with `no_cache`, `exact_match`, `POST /ask`, `POST /cache/reset`; `scripts/run_dev.py` (ordered, reset on `pair_id` change, partial log, failures recorded). **Not present:** `semantic_cache` mode, `similarity` in the runner, tests, a pinned dependency list (`fastapi`, `uvicorn` were listed but not installed locally). |
| Role 4 | Nothing in the repository (no deployment guide, no EC2/S3 details, no first-real-request evidence). |
| Missing for Role 3 | Semantic cache module, API mode, reset integration, runner support, tests, threshold validation, frozen config, final AWS run, metadata, error analysis, report, demo, docs. |
| Files modified | `app.py`, `scripts/run_dev.py`, `requirements.txt`, `README.md`. |
| Files created | `semantic_cache.py`, `tests/*`, `config/semantic_config.json`, `scripts/{run_validation,make_threshold_table,error_analysis,serve_stub_llm,make_run_metadata,demo_semantic,check_semantic_info}.py`, `tests/dry_run_final_script.sh`, `scripts/run_final_semantic.sh`, `docs/ROLE3_*.md`, logs/results (below). |
| External dependencies / handoffs missing | EC2 access, region, instance type, S3 paths, reviewed commit, first real `/ask` evidence (Role 4/2); approved final test file; Role 1 review of the threshold; git and AWS CLI (not installed on the dev laptop). |

## 2. Dataset size discrepancy (resolved for Role 3 by the PR #3 review; Role 2 must run the same file)

The Team Plan says "the same 400-request CSV" for the final run. Verified in the repository: `requests_dev.csv` 24 rows, `requests_val.csv` **400** rows, `requests_test.csv` **600** rows (eval files and manifest agree). The 400-request file is the validation set, which is used for threshold selection and cannot be the held-out test. No newer dataset exists in the repo. Nothing was truncated or regenerated. **Decision:** the reviewer of PR #3 asked for the 600-request `requests_test.csv` for the final run because the 400-request validation set was used to choose the threshold, and Role 2's README already runs the baselines on `requests_test.csv`. `run_final_semantic.sh` uses that file. (The plan text "400-request CSV" is therefore not followed literally; Roles 1 and 2 should note this in the report.)

## 3. Traceability table

Statuses: Completed and verified / Implemented but not verified / Blocked by external dependency / Not completed.

| # | Requirement (Role 3 PDF) | Implementation file | Verification | Actual evidence | Status |
|---|---|---|---|---|---|
| 1 | Choose one pre-trained embedding model | `semantic_cache.py`, `config/semantic_config.json` | Loaded and used in tests and runs | revision `c9745ed...` loaded offline; `/semantic/info` | Completed and verified |
| 2 | Store prompt, vector, answer, source request ID | `semantic_cache.SemanticCache` | `test_09`, `test_10_11_12` | `logs/pytest_role3_verbose.txt` | Completed and verified |
| 3 | Cosine similarity, best match, configurable threshold | `semantic_cache.py`, `app.ask_semantic` | `test_cosine_similarity_formula`, `test_22_*`, `test_07/08` | pytest 44 passed | Completed and verified |
| 4 | Hit returns stored answer + source ID, no LLM | `app.ask_semantic` | `test_10_11_12` | pytest | Completed and verified (mocked LLM) |
| 5 | Miss calls the same LLM and caches the answer | `app.ask_semantic` (uses `call_ollama`) | `test_02`, `test_16_*` (mocked); real Ollama test | mocked pass; real Ollama test passed (`logs/pytest_role3_real_ollama.txt`); real-Qwen validation run 400/400 and demo | Completed and verified (local, not AWS) |
| 6 | Report similarity score | `app.py`, `run_dev.py` | `test_19_20_21`, dev/val logs | `similarity` in `logs/validation/*.jsonl` | Completed and verified |
| 7 | Integrate into shared API with the same reset behaviour | `app.py` | `test_14_*`, `test_17/18` | pytest | Completed and verified |
| 8 | Shared runner supports semantic mode | `scripts/run_dev.py` | `test_19_20_21`, 24-request dev run | `logs/dev/`, `results/dev/` (stub), `logs/dev_real/`, `results/dev_real/` (real Qwen), `logs/validation_real/` (400 records), 0 failed | Completed and verified |
| 9 | Scorable by Role 1's script | (none changed) | `test_19_20_21`, `fixture/test_score.py`, `score.py` on all logs | `logs/fixture_test_role1.txt`, `results/` | Completed and verified |
| 10 | Compare several thresholds on validation, record correct/incorrect reuse | `scripts/run_validation.py`, `make_threshold_table.py` | 10 runs x 400 records, 0 failed/missing/dup | `results/validation/threshold_comparison.md` | Completed and verified: 10-threshold sweep for decisions (stub LLM); frozen 0.96 re-run with real Qwen on all 400 requests (`results/validation_real/`, identical decisions, real tokens/latency, local not AWS) |
| 11 | Explain the trade-off | `docs/ROLE3_REPORT.md` section 12 | Review | report | Completed and verified |
| 12 | Freeze threshold before testing | `config/semantic_config.json`, `semantic_cache.DEFAULT_THRESHOLD` | `test_frozen_config_matches_code_default` | 0.96 | Completed and verified (threshold 0.96 is agreed according to Role 1's message of 19 Dec relayed by the Role 3 owner; there is no written review in the repository) |
| 13 | Run final semantic mode on the cloud VM (deployed on Azure), hand log + metadata to evaluation | `scripts/run_final_semantic.sh`, `make_run_metadata.py` | Dry run of the whole script with a fake LLM on the 24-request dev workload, incl. 8 failure paths (31 checks passed, `logs/final_script_dry_run.txt`); metadata script refuses incomplete logs (pytest) | no cloud log yet | Blocked by external dependency (SSH access to the Azure VM from Role 4; Role 2's commit hash) |
| 14 | Review wrong hits and missed paraphrases, document examples | `scripts/error_analysis.py`, `docs/ROLE3_ERROR_ANALYSIS.md` | Generated from real scoring output | validation-based examples only | Blocked by external dependency (held-out run); validation-based version completed |
| 15 | Proposed Approach section | `docs/ROLE3_REPORT.md` | Review | file | Completed and verified (pending sections labelled) |
| 16 | Demo: initial call, paraphrase hit, different-intent miss | `scripts/demo_semantic.py`, `docs/ROLE3_DEMO_GUIDE.md` | Run against live API | `docs/evidence/demo_scenarios_REAL_QWEN.txt` (real Qwen, local), `demo_scenarios_STUB_LLM.txt` | Completed and verified locally with real Qwen; not run on AWS |
| 17 | Held-out run measures decision correctness | - | - | - | Blocked by external dependency |
| 18 | Automated tests (22 scenarios) | `tests/test_semantic_cache.py` | `python -m pytest tests -v` | 44 passed, 0 skipped (Ollama running; `logs/pytest_role3_after_review_fixes.txt`) | Completed and verified |
| 19 | Beginner README, handoff, GitHub info | `docs/ROLE3_README.md`, `ROLE3_HANDOFF.md`, `ROLE3_GITHUB.md` | Review | files | Completed and verified |
| 20 | Git issues/branches/PRs | `docs/ROLE3_GITHUB.md` | - | commands and text only; git not installed, no repo access | Not completed (needs your GitHub access) |
| 21 | Upload log to cloud storage (Azure Blob / S3) | `run_final_semantic.sh` | Fake `az`/`aws` in the dry run; the real `az storage blob upload` was not run against Azure | no Azure access | Blocked by external dependency |
| 22 | Updated project ZIP | `Cloud-proj-role3.zip` (next to the original zip) | file listing | see final answer | Completed and verified |

## 4. Audit checks performed
Broken imports: tests import `app`, `semantic_cache`, `run_dev`; all pass. Dependencies: `requirements.txt` updated; venv created from it. Paths: scripts resolve the repository root themselves. Unscorable logs: all dev and validation logs scored with 0 missing/failed. Dataset: row counts verified. Cache behaviour: reset tests. Real Qwen was verified locally (pytest, 24-request dev run, 400-request validation at 0.96, live demo). Not verified: AWS, git workflow, Role 1 review.

## 5. PR #3 review points (handled)
| Review point | Result |
|---|---|
| Final script ignored a runner failure (an `echo` after `or`) and did not stop if the API never became ready | **Fixed.** `scripts/run_final_semantic.sh` now stops with a non-zero exit code if the backend stops or is not ready, if the runner fails, or if the log is incomplete. Metadata and S3 upload happen only after success. Tested with a fake LLM (`tests/dry_run_final_script.sh`, 21 checks). **Not run on AWS.** |
| Embedding revision from config was not enforced | **Fixed.** `semantic_cache.PINNED_REVISION` (= config revision) is the default, a test keeps it equal to the config, and the script runs `scripts/check_semantic_info.py` (model, loaded revision, threshold vs. config) before the experiment. `/semantic/info` reports both the requested and the loaded revision. |
| Is the 5% wrong-hit limit an agreed criterion? | **No, it is not in the team plan.** It was chosen by Role 3 and is documented as such, with the alternatives (0.97 / 0.98) in `ROLE3_REPORT.md` section 13. **Needs Role 1 confirmation before the final run.** |
| Review the 3 wrong hits, error analysis | Done: `docs/ROLE3_WRONG_HITS_REVIEW.md`; `docs/ROLE3_ERROR_ANALYSIS.md` regenerated from the real-Qwen validation answers. Held-out error analysis is still pending the final run. |
| Run tests; modes coexist; reset clears both caches; log format | 44 passed, 0 skipped. A dry-run log was scored by Role 1's unchanged `score.py` (fields: request_id, mode, cache_hit, matched_request_id, llm_called, prompt_tokens, completion_tokens, similarity, error, latency_ms). |
| Run the final experiment on the 600-request test set | **Not done: needs EC2 (Blocked by external dependency).** The script is set to `requests_test.csv` (600). No local or stub run is reported as a result. |

## 6. Update of 19 Dec 2026: the deployment is on Azure
* Role 1's message says the final experiments run on the **deployed Azure environment**, that Role 3 runs the 600-request semantic-cache experiment with the **agreed threshold 0.96**, and that Role 4 provides the connection details. Role 4's material (`Role4_Azure_to_AWS_Reference.pdf`, screenshots) describes the VM `vm-semantic-cache` (Ubuntu 24.04, Standard_D2s_v5, Sweden Central), Blob container `semantic-cache-logs` in account `semanticcachedata2026`, and the services `ollama` and `semantic-cache-api`. These facts were not independently checked.
* Wherever older rows or documents say AWS / EC2 / S3, read Azure VM / Azure Blob Storage. The final script and metadata now take `azure|aws`, region and VM size, and upload to an Azure blob with the VM managed identity (`az`, no keys) or to S3.
* Added to the script: it refuses to run if another backend already answers on port 8000 (the systemd service would otherwise hold a non-empty cache) and if tracked files differ from the Git commit. Step-by-step for the VM: `docs/ROLE3_AZURE_RUNBOOK.md`.
* **Still not done: the final run itself.** Role 3 has no SSH access to the VM (no user name, key or current IP from Role 4) and Role 2's baseline commit hash is not known. No Azure result exists.
* Role 1's scorer was updated on `main` (PR #9, reuse-recall denominator). Re-scoring `logs/validation_real/valreal_t096.jsonl` with it gives the same numbers (69 hits, 66 correct, 3 wrong, 100 reusable, 66.0% recall).