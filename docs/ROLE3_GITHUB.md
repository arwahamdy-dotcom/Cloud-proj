# Role 3 - GitHub workflow (commands and text; nothing was pushed)

`git` is not installed on the development laptop and no repository access was available, so no branch, commit or PR exists yet. Install Git, then run these from the repository root. Never push straight to `main`; each PR needs a teammate review.

```powershell
git checkout main
git pull
git checkout -b role3-semantic-cache
```

## Issues to open (one per deliverable)
1. **Role 3: semantic cache module and API mode** - `semantic_cache.py`, `app.py`, reset integration, `requirements.txt`.
2. **Role 3: runner support and tests** - `scripts/run_dev.py` (`semantic_cache`, `similarity`), `tests/`.
3. **Role 3: threshold validation and frozen threshold** - `scripts/run_validation.py`, `logs/validation/`, `results/validation/`, `config/semantic_config.json` (Role 1 to review).
4. **Role 3: final AWS semantic run** - blocked by EC2 access (final file: `requests_test.csv`, 600 rows).
5. **Role 3: report, demo, error analysis, docs** - `docs/ROLE3_*.md`.

## Commits (suggested, focused)
```powershell
git add semantic_cache.py app.py requirements.txt
git commit -m "Add semantic cache module and semantic_cache mode to /ask"
git add scripts/run_dev.py tests/ scripts/serve_stub_llm.py
git commit -m "Support semantic_cache in the shared runner and add tests"
git add scripts/run_validation.py scripts/make_threshold_table.py scripts/error_analysis.py config/ logs/validation/ results/validation/ logs/dev results/dev
git commit -m "Add threshold validation results and freeze threshold 0.96 (validation only)"
git add scripts/make_run_metadata.py scripts/run_final_semantic.sh scripts/demo_semantic.py docs/ README.md
git commit -m "Add final-run tooling, demo, report section and Role 3 docs"
git push -u origin role3-semantic-cache
```
(If the repository is large, you may leave `logs/` out of Git and send it to Role 1 by S3 instead; discuss with the team.)

## Pull request text
**Title:** Role 3: semantic_cache mode, validation and frozen threshold

**Summary:** Adds `semantic_cache` to `/ask` (MiniLM embeddings, cosine similarity, configurable `SEMANTIC_THRESHOLD`), integrates it with `/cache/reset`, extends `scripts/run_dev.py` (`similarity` field), adds tests, validation logs for 10 thresholds and the frozen threshold 0.96 (validation only). Baseline code paths are unchanged; `scripts/score.py` and `data/v1/` are untouched.

**Test commands and evidence:**
```
python -m pytest tests -v -rs        # 44 passed, 0 skipped (with Ollama + qwen2.5:1.5b running)
python fixture/test_score.py         # fixture test passed
python scripts/run_validation.py --llm stub   # 10 x 400 records, 0 failed
```
Evidence: `logs/pytest_role3_verbose.txt`, `results/validation/threshold_comparison.md`.

**Known limits (please read):** the 10-threshold sweep used a stub LLM (decisions valid) and 0.96 was re-run with real Qwen on all 400 validation requests (local, not AWS); final AWS run not executed; Role 1 must confirm the threshold; final test file is `requests_test.csv` (600 rows).

**Reviewers requested:** Role 1 (threshold and logs), Role 2 (API and runner), Role 4 (dependencies and startup).
