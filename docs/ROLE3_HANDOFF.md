# Role 3 handoff

Status in one line: semantic mode is implemented and tested; the 10-threshold validation sweep ran with a **stub LLM (decisions only)** and the frozen threshold 0.96 was re-run with **real Qwen on all 400 validation requests** (local, not AWS, `results/validation_real/`); the final run on the Azure VM (600 requests) is **not executed** (needs SSH access from Role 4, see `docs/ROLE3_AZURE_RUNBOOK.md`); the threshold 0.96 is agreed according to Role 1's message of 19 Dec.

## For Role 1 (Dataset and Evaluation)
* Validation logs (one per threshold, 400 records each, 0 failed): `logs/validation/val_t070.jsonl ... val_t098.jsonl`, each with `val_tXXX.meta.json` (checksums, versions, times). Thresholds: 0.70, 0.75, 0.80, 0.85, 0.90, 0.92, 0.95, 0.96, 0.97, 0.98.
* Your scorer output: `results/validation/` (unchanged `score.py`); comparison table `threshold_comparison.md/.csv` (missed paraphrases vs missed exact repeats split from your per-request files); graph `fig_threshold_tradeoff.png`.
* **Please review** the selected threshold **0.96** (rule: wrong hits <= 5% of hits, then most correct hits) and confirm or object before the final run: `config/semantic_config.json`.
* Embedding model: `sentence-transformers/all-MiniLM-L6-v2`, revision `c9745ed1d9f207416be6d2e6f8de32d1f16199bf`.
* Examples of wrong hits and missed paraphrases (validation-based): `docs/ROLE3_ERROR_ANALYSIS.md`; full lists `results/validation/wrong_hits_t0.96.csv`, `missed_reuse_t0.96.csv`.
* Final semantic log and metadata: **not yet produced** (will be `logs/semantic_cache.jsonl`, `logs/semantic_cache_metadata.json`).
* Log format: your agreed fields plus `similarity` (null in baseline modes and when the cache was empty). Note: validation logs have `prompt_tokens`/`completion_tokens` null (stub LLM); do not report their latency.
* Final test file: `data/v1/requests_test.csv` (600 requests), as requested in the PR #3 review and as Role 2 already uses; the 400-request file is `requests_val.csv`, which must not be used as the test. Please make sure the report says so (the plan text mentions 400).

## For Role 2 (Backend and Baselines)
* API contract: `POST /ask` now accepts `mode: semantic_cache`; response adds `similarity` (semantic only). Baseline responses and code paths are unchanged. New `GET /semantic/info`.
* `POST /cache/reset` now also clears the semantic cache (same response `{"reset": true}`).
* Runner: `scripts/run_dev.py` accepts `--mode semantic_cache`, adds `similarity` to every record (null for baselines), optional `--answers-out`. Order, IDs, reset-between-pairs, partial-log behaviour unchanged.
* Regression results (stub LLM, local): `tests/` includes no_cache and exact_match tests (pass); 24-request dev workload ran for all three modes with 0 failures (`logs/dev/`, `results/dev/`). Real Qwen was later installed locally: the 24-request dev workload ran for all three modes with real answers (`logs/dev_real/`, 0 failed) and pytest passed 41/41 with real Ollama.
* Please review the PR, and use the **same commit, instance, test CSV and order** for your baselines. Run with one Uvicorn worker.

## For Role 4 (Cloud)
* New dependencies: `sentence-transformers` (pulls `torch`; on a CPU server install the CPU build first to save disk: `pip install torch --index-url https://download.pytorch.org/whl/cpu`), plus `httpx`, `pytest` for tests. Disk: torch is large (several GB for the default build); the model is about 90 MB, downloaded from Hugging Face on first start (EC2 needs outbound internet or a pre-copied cache).
* Env vars: `SEMANTIC_THRESHOLD` (leave unset = frozen 0.96), `EMBEDDING_MODEL`, `EMBEDDING_REVISION`, `HF_HUB_OFFLINE=1` (optional), existing `OLLAMA_URL`, `OLLAMA_MODEL`.
* Start: `python -m uvicorn app:app --host 127.0.0.1 --port 8000` (one worker). Start-up takes about 10-15 s to load the embedding model.
* Verify: `curl -fsS http://127.0.0.1:8000/semantic/info` shows model, revision, threshold, answer model. Then the three-request demo: `python scripts/demo_semantic.py`.
* Resources (dev laptop, 12 CPU threads; **not measured on EC2**): about 0.5 GB RAM for the backend process with the embedding model, about 16 ms per embedding. Qwen needs its own memory.
* Final run: `bash scripts/run_final_semantic.sh azure swedencentral Standard_D2s_v5 https://semanticcachedata2026.blob.core.windows.net/semantic-cache-logs/semantic_cache.jsonl` - run on the Azure VM (step by step: `docs/ROLE3_AZURE_RUNBOOK.md`). Needs: SSH access (user, key, current IP) from Role 4, the Git commit Role 2 used for the baselines, and the VM managed identity for the upload.

## Files to send (checklist)
`config/semantic_config.json`, `logs/validation/`, `results/validation/`, `docs/ROLE3_REPORT.md`, `docs/ROLE3_ERROR_ANALYSIS.md`, `docs/ROLE3_README.md`, the source changes (`app.py`, `semantic_cache.py`, `scripts/*`, `tests/`, `requirements.txt`).
