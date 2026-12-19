# Proposed Approach: Semantic Cache (Role 3)

> **Status labels used in this section.**
> **[Implemented and tested]** = code exists and automated tests passed.
> **[Measured on validation]** = real numbers from the 400-request validation workload.
> **[Pending]** = needs the cloud VM (deployed on Azure) or a teammate; no numbers are given for it.
> The 10-threshold sweep used a stub LLM (fake answers), so only hit/miss decisions are reported from it. The frozen threshold 0.96 was then re-run on the same 400 validation requests with **real Qwen** (local CPU-only laptop, not AWS), which gave the same decisions plus real tokens and latency. If the official report template exists, copy these headings into it; no template file was in the repository.

## 1. Introduction to semantic caching

A cache stores the answer to a question so the system does not have to compute it again. An LLM call is slow and costs compute, so reusing answers is attractive. A *semantic cache* reuses an answer when a new question has the same *meaning* as an earlier one, even if the words differ. For example "What is cloud computing?" and "What's cloud computing?" should share one answer.

## 2. Why it is useful for cloud-hosted LLM applications

On a cloud machine every LLM call uses CPU/GPU time (and, for paid APIs, tokens). Many users ask the same thing in different words. Each avoided call saves compute, reduces load and can reduce waiting time. The saving has a price: the cache must compare questions (embedding cost), and a wrong match returns an answer to a different question.

## 3. Limitations of exact-match caching

Exact match reuses an answer only when the text is identical. A different capital letter, a missing word or a different phrasing produces a miss. On our validation workload, exact match can reuse only the 50 exact repeats (50 of 100 reusable requests); every paraphrase causes an LLM call.

## 4. Embedding model

An *embedding* is a list of numbers (a vector) that represents the meaning of a text. Questions with similar meaning get vectors that point in similar directions. We use the pre-trained model **`sentence-transformers/all-MiniLM-L6-v2`** (revision `c9745ed1d9f207416be6d2e6f8de32d1f16199bf`). Reasons: it is small (about 22 M parameters, about 90 MB), runs on CPU, is free, and is trained for English sentence similarity, like the QQP questions. It is loaded once when the server starts and configured with `EMBEDDING_MODEL`. It is **not** the answer model: the answers come from Qwen 2.5 1.5B through Ollama, unchanged from the baselines. The same embedding model is used for validation and the final run. On the development laptop (12 CPU threads) the model needs about 12 s to load, about 16 ms per question (median) and about 0.5 GB of process memory; these figures were not measured on EC2. **[Implemented and tested]**

## 5. Semantic cache structure

The cache is a Python list in server memory. Each entry stores: the original prompt, its embedding vector, the generated answer and the *source request ID* (the request that first produced the answer). A list is enough for a few hundred entries; no vector database is used. Entries live only in the server process. **[Implemented and tested]**

## 6. Cosine similarity

To compare two vectors *a* and *b* we use cosine similarity:

`cos(a, b) = (a · b) / (‖a‖ ‖b‖)`

It is 1 when the vectors point the same way, near 0 when unrelated. Our embeddings are normalised to length 1, so it equals the dot product. We compare the new question with every cached entry and take the highest score.

## 7. Cache-hit and cache-miss logic

1. Embed the new prompt.
2. Find the most similar cached prompt (none if the cache is empty).
3. **Hit** if `similarity >= threshold` (equal counts as a hit): return the stored answer, set `cache_hit=true`, `llm_called=false`, `matched_request_id` = the *source* request ID, and the similarity. Ollama is not called.
4. **Miss** otherwise: call the same `call_ollama` function as the baselines, store prompt + vector + answer + new request ID, return `cache_hit=false`, `llm_called=true`, `matched_request_id=null`, token counts, and the highest similarity seen (null for an empty cache).
Failed or empty LLM answers and embedding errors return an HTTP error and nothing is cached. **[Implemented and tested]**

## 8. Configurable threshold

The threshold is read from `SEMANTIC_THRESHOLD` at start-up. It must be above 0 and at most 1; otherwise the server stops with an error message. If unset, the frozen value from validation is used (section 13). **[Implemented and tested]**

## 9. API integration

`POST /ask` accepts `mode` = `no_cache`, `exact_match` or `semantic_cache`. The response contains `request_id, mode, answer, cache_hit, matched_request_id, llm_called, prompt_tokens, completion_tokens` and, in semantic mode, `similarity`. Cache hits return null token counts (as in exact match). The baseline code paths were not changed. A read-only `GET /semantic/info` reports the model, revision and threshold actually in use for run metadata. **[Implemented and tested]**

## 10. Cache reset

`POST /cache/reset` clears the exact-match cache and the semantic cache. The shared runner calls it before the first request and whenever `pair_id` changes, so the first question of a pair is the only possible source for the second. Each threshold in validation used a fresh server process. Tests show that the first request after a reset calls the LLM and that no entry survives. **[Implemented and tested]**

## 11. Threshold validation method

Only the validation workload (`requests_val.csv`, 400 requests, 200 pairs, dataset v1) was used; the held-out test was not used. For each candidate threshold we started a fresh backend, ran the shared runner (`scripts/run_dev.py`) in semantic mode, saved one raw log, checked that all 400 records were present (0 failed, 0 missing, 0 duplicates, original order), and scored it with Role 1's unchanged `scripts/score.py`. Planned candidates were 0.70, 0.75, 0.80, 0.85, 0.90, 0.95. Because none of them gave a low wrong-hit share, **0.92, 0.96, 0.97 and 0.98 were added after seeing the first results** (still validation only). **[Measured on validation]**

## 12. Validation results

| Threshold | Hits | Correct hits | Wrong hits | Wrong / hits | Hit rate | Missed paraphrases | Missed exact repeats | Reuse recall | LLM calls |
|---|---|---|---|---|---|---|---|---|---|
| 0.70 | 148 | 99 | 49 | 33.1% | 37.0% | 1 | 0 | 99.0% | 252 |
| 0.75 | 134 | 95 | 39 | 29.1% | 33.5% | 5 | 0 | 95.0% | 266 |
| 0.80 | 126 | 90 | 36 | 28.6% | 31.5% | 10 | 0 | 90.0% | 274 |
| 0.85 | 114 | 87 | 27 | 23.7% | 28.5% | 13 | 0 | 87.0% | 286 |
| 0.90 | 95 | 80 | 15 | 15.8% | 23.8% | 20 | 0 | 80.0% | 305 |
| 0.92 | 83 | 75 | 8 | 9.6% | 20.8% | 25 | 0 | 75.0% | 317 |
| 0.95 | 74 | 70 | 4 | 5.4% | 18.5% | 30 | 0 | 70.0% | 326 |
| **0.96** | **69** | **66** | **3** | **4.3%** | **17.2%** | **34** | **0** | **66.0%** | **331** |
| 0.97 | 63 | 61 | 2 | 3.2% | 15.8% | 39 | 0 | 61.0% | 337 |
| 0.98 | 56 | 55 | 1 | 1.8% | 14.0% | 45 | 0 | 55.0% | 344 |

All rows (stub LLM): 400 requests, 400 successful, 0 failed. Full table: `results/validation/threshold_comparison.md`; graph: `results/validation/fig_threshold_tradeoff.png`. Tokens and latency are N/A for this sweep because the stub LLM was used; real values for 0.96 are in the real-Qwen re-run below.
Reference (validation, stub LLM, informational): exact match had 50 hits, 0 wrong hits, 350 LLM calls; no_cache had 400 LLM calls (`results/validation_baselines_stub/`).

**Real-Qwen check on the 24-request dev workload (threshold 0.96, local CPU-only Windows laptop, not AWS)** **[Measured]**. All three modes, real `qwen2.5:1.5b` through Ollama, 24/24 records, 0 failed (`logs/dev_real/`, `results/dev_real/`):

| Mode | Hits | Wrong hits | LLM calls | Total tokens | Median latency | p95 latency |
|---|---|---|---|---|---|---|
| no_cache | 0 | 0 | 24 | 6,175 | 19.5 s | 49.4 s |
| exact_match | 3 | 0 | 21 | 5,241 | 10.5 s | 43.9 s |
| semantic_cache | 4 | 0 | 20 | 4,797 | 8.9 s | 43.4 s |

This is a tiny workload (12 pairs) on one laptop, so it only shows that the pipeline works with the real model; it is not evidence about performance on AWS or on the held-out test. Hit decisions were identical to the stub-LLM dev run, as expected. In the real-Qwen run, the reused answers of the four hits were read by hand: three were exact repeats (similarity 1.0) and one was "What are some of your favorite programming tools?" reusing the answer for "What are your favorite programming tools?" (similarity 0.996), which is appropriate.

**Real-Qwen re-run of the frozen threshold on the full validation workload (0.96, 400 requests, local CPU-only Windows laptop, not AWS)** **[Measured on validation]**. Files: `logs/validation_real/valreal_t096.jsonl` (+ `.meta.json`), `results/validation_real/`. 400/400 records, 0 failed, 0 missing, scored with the unchanged `scripts/score.py`.

| Metric | Value |
|---|---|
| Hits / correct / wrong | 69 / 66 / 3 (wrong = 4.3% of hits) |
| Missed paraphrases | 34 (of 100 reusable requests; recall 66.0%) |
| LLM calls | 331 (no_cache would be 400, exact match 350) |
| Total tokens | 102,142 (prompt 13,862, completion 88,280) |
| Median latency, all requests | 17.4 s (p95 54.1 s) |
| Median latency, cache hits | 29 ms (max 62 ms) |
| Median latency, cache misses | 23.0 s |

The per-request hit/miss decisions, matched request ids and similarity scores are **identical** to the stub run (0 differences in `cache_hit`, `llm_called`, `similarity`; I compared all 400 rows), which confirms that decisions depend only on the embeddings. Latency is for a CPU-only laptop and is **not** comparable with AWS. A real-Qwen no_cache / exact_match run on the 400 validation requests was not done (about 2 h each), so the 331 vs 400 / 350 comparison for LLM calls is by count only; tokens and latency of the baselines on this workload were not measured.

**Live demo with real Qwen** (`docs/evidence/demo_scenarios_REAL_QWEN.txt`, threshold 0.96): "What is cloud computing?" = miss, LLM called; "What's cloud computing?" = hit on demo-001, similarity 0.9847, LLM not called; "What is edge computing?" = miss, similarity 0.6346, LLM called. All three matched the expected result.

**Trade-off.** A *low* threshold reuses more answers (high recall, fewer LLM calls) but also reuses answers for questions with a different intent (up to 33% wrong hits at 0.70). A *high* threshold is safer but misses paraphrases and calls the LLM more often (55% recall at 0.98). Every avoided LLM call saves compute, but a wrong hit gives the user an answer to another question, so we weighted correctness more. The embedding step adds time to every semantic request (about 16 ms median on the dev laptop, small next to an LLM call) and this overhead was not measured on AWS. The main reason for the high thresholds is that the embedding model gives similar scores to hard "different" pairs (mean similarity 0.82 on validation) and to true paraphrases (mean 0.89), so the two groups overlap.

## 13. Final threshold selection

**Selected: 0.96.** Rule (chosen by us when reading the table, so Role 1 should confirm it): keep thresholds whose wrong hits are at most 5% of hits, then take the one with the most correct hits. 0.95 gives 5.4% (just above the limit); 0.96 gives 4.3% with 66 correct hits and 3 wrong hits. Higher thresholds (0.97, 0.98) are safer but lose 5 and 11 more correct reuses. Lower thresholds were rejected for wrong-hit shares of 5.4% to 33%. Compared with exact match on validation, 0.96 adds 16 correct paraphrase reuses (66 vs 50 correct hits) at the cost of 3 wrong hits. This is a modest gain, which is an honest finding about MiniLM on QQP. The configuration (threshold, model, revision, validation file and checksum, results) is frozen in `config/semantic_config.json`. Status: frozen by Role 3 from validation only; Role 1's message of 19 Dec 2026 states that 0.96 is the agreed threshold (relayed to Role 3; no written review in the repository). It must not be changed after seeing held-out results. **[Measured on validation]**

**Is the 5% limit an agreed project criterion? No.** The team plan (`CS489_Phase_2_Team_Plan.pdf`, `CS489_Phase_2_Balanced_Team_Roles.pdf`) only says: compare several thresholds on the validation workload, record correct and incorrect reuse, explain the trade-off and freeze the choice before testing. It gives no numeric limit. The 5% wrong-hit share is the rule Role 3 chose after reading the table (so it is not independent of the data), and the team has not confirmed it. Reasoning: a wrong hit returns an answer to a different question, which is worse for a user than one extra LLM call, so correctness was given more weight than hit rate. How the choice depends on the limit (validation, from the table above):

| If the team prefers wrong hits of at most... | Threshold | Correct hits | Wrong hits |
|---|---|---|---|
| 5% of hits | **0.96** | 66 | 3 |
| 4% of hits | 0.97 | 61 | 2 |
| 2% of hits | 0.98 | 55 | 1 |

The held-out test has not been run, so the threshold can still be changed **before** the final run if the team (Role 1) agrees on a different rule. After the final run starts it must not be changed. If it is changed, update `semantic_cache.DEFAULT_THRESHOLD` and `config/semantic_config.json` together (a test checks that they match) and re-run `scripts/check_semantic_info.py`. The three wrong hits at 0.96 were reviewed by hand with the real Qwen answers: `docs/ROLE3_WRONG_HITS_REVIEW.md`.

## 14. Final experiment on the cloud VM (deployed on Azure)

**[Pending - not executed.]** Plan: on the shared cloud VM (the team deployed on Azure: Ubuntu VM `vm-semantic-cache`, Standard_D2s_v5, Sweden Central; Azure was approved by the instructor), same reviewed commit, instance, Qwen model, generation settings and test CSV as the baselines, empty cache at the start, frozen threshold 0.96, shared runner, one worker. Command: `bash scripts/run_final_semantic.sh azure swedencentral Standard_D2s_v5 <blob-url>` (steps: `docs/ROLE3_AZURE_RUNBOOK.md`). Outputs: `logs/semantic_cache.jsonl` and `logs/semantic_cache_metadata.json`. **Final file: `data/v1/requests_test.csv` (600 requests).** The team plan text says "400-request CSV", but the 400-request file is the validation set that was already used to choose the threshold, Role 2's README already uses `requests_test.csv` for the baselines, and the reviewer of PR #3 also asked for the 600-request test set. The script stops with a non-zero exit code (and writes no metadata and uploads nothing) if the backend does not become ready, if the loaded embedding model/revision or threshold differ from `config/semantic_config.json`, if any request fails, or if the log is not complete (all 600 records, no failed/missing/duplicate ids, workload order). Its failure paths were tested with a fake LLM on the 24-request dev workload (`tests/dry_run_final_script.sh`, output `logs/final_script_dry_run.txt`, 31 checks passed; it also refuses to run if another backend already answers on port 8000 or if tracked files differ from the Git commit); that dry run is **not** a final result. **No measured cloud results exist yet** (the run needs SSH access to the Azure VM from Role 4).

## 15. Error analysis

The held-out error analysis is **[Pending]**. A validation-based analysis (real examples from the real logs) is in `docs/ROLE3_ERROR_ANALYSIS.md`. At 0.96 on validation: 3 wrong hits (all "different_hard" pairs, e.g. "How could Hinduism be reformed?" vs "How would Hinduism be reformed?", similarity 0.962), 34 missed paraphrases (e.g. "What does communism mean? Answer in simple terms with examples." vs "What is communism in simple terms?", similarity 0.878), 97 correct misses. QQP labels say whether two questions mean the same; they do not guarantee that a reused answer is good for the new question, and some QQP labels are debatable. With the real-Qwen validation answers (`logs/validation_real/valreal_t096.answers.jsonl`) I looked at the 3 wrong hits (and the first 160 characters of the reused answers) and at 6 paraphrase hits (prompt pairs only). Wrong hit `val-0190` asks about the cut-off marks *in electrical* but received the generic cut-off answer, so that reuse really misleads; `val-0354` ("would" vs "could" Hinduism be reformed) is nearly the same question and the reused answer is plausible, which suggests that some "wrong" labels are strict. This was a small manual look, not a systematic answer-quality evaluation. The detailed review of the three wrong hits is in `docs/ROLE3_WRONG_HITS_REVIEW.md`.

## 16. Limitations

* The 10-threshold sweep used a stub LLM (a real Qwen call takes 20-30 s on the CPU-only dev laptop), so only decisions are available for the other nine thresholds. Real Qwen was used for the 24-request dev workload and for the single frozen-threshold (0.96) re-run on all 400 validation requests (`results/validation_real/`). Real-Qwen baselines on the 400 validation requests were not run.
* The embedding model separates hard different-intent pairs from paraphrases poorly, so the safe threshold is high and the gain over exact match is small (+16 correct reuses on validation).
* The cache is in memory, single-process and lost on restart; it was only tested with a sequential runner.
* The threshold was chosen on 200 pairs (50 per type); results on other data may differ. The 5% rule is our own choice.
* The extra candidates (0.92, 0.96-0.98) were added after viewing the first results.
* Nothing was measured on the cloud VM (Azure); its memory use and embedding time are unknown.

## 17. Reproducibility

Dataset v1 (`data/v1/`, checksums in `manifest.json`), embedding revision `c9745ed1d9f207416be6d2e6f8de32d1f16199bf`, Python 3.11.9, sentence-transformers 5.5.1, torch 2.12.0, fastapi 0.168.0. Validation: `python scripts/run_validation.py --llm ollama` (real) or `--llm stub` (used here), then `python scripts/make_threshold_table.py --results results/validation`. Each log has a `.meta.json` with the checksums, versions and times. Tests: `python -m pytest tests -v` (44 passed, 0 skipped with Ollama running on the development laptop; log `logs/pytest_role3_after_review_fixes.txt`). Git commit hashes are not recorded in the validation metadata because git was not installed on the development laptop (`git_commit: null`).
