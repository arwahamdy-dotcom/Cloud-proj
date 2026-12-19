# Role 3 - Presentation outline and live demo guide

> Prompts below were run against the real API with the frozen model and threshold 0.96 (evidence with real Qwen: `docs/evidence/demo_scenarios_REAL_QWEN.txt`; earlier stub run: `demo_scenarios_STUB_LLM.txt`).
> The real-Qwen run (local laptop) gave the expected result in all three scenarios: miss, hit on demo-001 (similarity 0.9847), miss (similarity 0.6346). Similarity scores and decisions are the same as in the stub run. On AWS, rehearse once more against the EC2 server before presenting.

## A. Presentation outline (about 6-8 slides)

1. **Problem** - LLM calls are slow and expensive; users repeat the same question in different words.
2. **Three modes** - no_cache, exact_match, semantic_cache (what each reuses).
3. **How semantic cache works** - embed the question -> compare with cached questions (cosine similarity) -> hit if score >= threshold -> else call Qwen and store.
4. **Embeddings and cosine similarity** - draw two arrows; small angle = similar meaning; formula `a.b / (|a||b|)`. MiniLM makes the vectors; Qwen only writes answers.
5. **Threshold** - low = more reuse but more wrong answers; high = safer but fewer reuses. Chosen on validation only.
6. **Validation results** (real; decisions from the stub-LLM sweep, 0.96 re-run with real Qwen): table from `results/validation/threshold_comparison.md`; graph `fig_threshold_tradeoff.png`. At 0.96: 69 hits, 66 correct, 3 wrong (4.3%), 34 missed paraphrases; exact match: 50 correct hits.
7. **Live demo** (section B).
8. **Final AWS results** - *fill in only after the real run*; currently pending. **Limitations**: embedding model mixes up similar-wording questions; small gain over exact match; only decisions for the other nine thresholds (stub LLM); in-memory cache.

## B. Live demo

### Start (laptop, two terminals, Ollama running)
```powershell
# Terminal 1
.\.venv\Scripts\Activate.ps1
python -m uvicorn app:app --host 127.0.0.1 --port 8000
# Terminal 2
python scripts/demo_semantic.py --server-url http://127.0.0.1:8000
```
The script resets the cache, prints the configuration, and sends the three requests. It prints exactly what the server returned and only compares it with the expected values (OK / DIFFERENT). Nothing is forced.

| # | Prompt (request id) | What to say | Expected fields (verified with stub and real Qwen) |
|---|---|---|---|
| 1 Initial call | "What is cloud computing?" (`demo-001`) | Cache is empty, so the LLM must answer. | `cache_hit false`, `llm_called true`, `matched_request_id null`, `similarity null`, answer stored |
| 2 Paraphrase hit | "What's cloud computing?" (`demo-002`) | Different words, same meaning. | `cache_hit true`, `llm_called false`, `matched_request_id demo-001` (the ORIGINAL request), `similarity 0.9847` (>= 0.96), same answer as #1, tokens null |
| 3 Different-intent miss | "What is edge computing?" (`demo-003`) | Same topic area but a different question. | `cache_hit false`, `llm_called true`, `similarity 0.6346`, a new answer |

Optional bonus (shows a limitation honestly): "What does cloud computing mean?" scores 0.9468, below 0.96, so it is a *miss* although it is a true paraphrase - this is a "missed paraphrase". Mention that lowering the threshold would catch it but risks wrong hits.

Manual version (PowerShell), if you prefer typing:
```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8000/cache/reset
$u = "http://127.0.0.1:8000/ask"
Invoke-RestMethod -Method Post $u -ContentType "application/json" -Body '{"request_id":"demo-001","prompt":"What is cloud computing?","mode":"semantic_cache"}'
Invoke-RestMethod -Method Post $u -ContentType "application/json" -Body '{"request_id":"demo-002","prompt":"What''s cloud computing?","mode":"semantic_cache"}'
Invoke-RestMethod -Method Post $u -ContentType "application/json" -Body '{"request_id":"demo-003","prompt":"What is edge computing?","mode":"semantic_cache"}'
Invoke-RestMethod http://127.0.0.1:8000/semantic/info    # shows semantic_entries (2 after the demo: #1 and #3)
```
(Hit #2 is not stored again, so the cache holds 2 entries.)

### Showing the cache behaviour
* Run the demo twice without the reset line to show that an old entry changes behaviour, then call `/cache/reset` and show `semantic_entries 0` in `/semantic/info`.
* Show the log of a workload run: `results/dev/` or `logs/validation/val_t096.jsonl` - each record has `similarity`.
* Compare thresholds: `results/validation/threshold_comparison.md`.

### Same flow on the cloud VM (Azure; the steps are the same on AWS)
1. Ask Role 4 for the VM address and whether port 8000 is open to your IP (or use SSH).
2. Through SSH, on the VM: `python scripts/demo_semantic.py --server-url http://127.0.0.1:8000`. From your laptop (only if Role 4 opened port 8000): `--server-url http://<VM-IP>:8000`.
3. Show the same three results plus `/semantic/info` (the `threshold` must be 0.96). Do not claim an AWS run until you actually did it.

## C. Speaking script (simple English, about 2 minutes)

"Our application answers questions with an LLM. LLM calls are slow, so we try to reuse earlier answers. The simplest way is exact match, but it only works when the text is identical. My part is semantic caching, which reuses an answer when the *meaning* is the same.
First, a small model called MiniLM turns each question into a list of numbers called an embedding. Similar questions have similar numbers. We measure the similarity with cosine similarity, a score where 1 means the same direction. If the score is at least our threshold, we return the stored answer. If not, we call Qwen and store the new answer.
The threshold is the key choice. We tested ten values on a separate validation set of 400 requests. A low threshold reuses a lot but often reuses the wrong answer. A high threshold is safer but misses paraphrases. We chose 0.96, where wrong hits are 4.3 percent of hits. We froze this before testing and did not use the test set to choose it.
Now the demo. First question: cache is empty, so Qwen is called. Second question has different wording; the similarity is 0.98, so we return the stored answer and the original request ID, with no LLM call. Third question is about edge computing; the similarity is only 0.63, so Qwen is called again.
Limitations: the embedding model can confuse questions with similar wording but different intent, so the gain over exact match is modest. [Add the final AWS numbers here only after the real run.]"

## D. Likely questions and answers

1. **What is an embedding?** A vector of numbers that represents the meaning of a text.
2. **Why not just use the LLM to compare questions?** That would be another LLM call; it would remove the saving.
3. **Is MiniLM the same as Qwen?** No. MiniLM only measures similarity; Qwen writes the answers.
4. **What does cosine similarity measure?** The angle between two vectors: 1 = same direction, 0 = unrelated.
5. **How did you choose 0.96?** From the validation table with a rule: wrong hits at most 5% of hits, then the most correct hits. 0.95 gave 5.4%, 0.96 gave 4.3%.
6. **Why not a higher threshold?** 0.97 and 0.98 lose 5 and 11 more correct reuses for 1-2 fewer wrong hits.
7. **Did you use the test set to choose it?** No. Only the validation set. The test run is separate and happens after freezing.
8. **Why did you add thresholds 0.92, 0.96, 0.97, 0.98?** After the first six showed no low-risk option; this is stated in the report as a limitation.
9. **What happens on equal similarity?** `similarity >= threshold` is a hit.
10. **What is a wrong hit?** A hit whose matched request is not in the evaluation file's acceptable list (different intent).
11. **What is a missed paraphrase?** Same meaning but similarity below the threshold, so the LLM was called again.
12. **Why did the sweep use a stub LLM?** Real Qwen needs 20-30 s per call on the CPU-only laptop (about 2.3 h per threshold). Hit/miss depends only on embeddings, so decisions are valid; the frozen 0.96 was re-run with real Qwen and gave identical decisions.
13. **Does a QQP "duplicate" label mean the answer is correct?** No, it only says the questions mean the same. Answer quality needs a separate manual review.
14. **What if the server restarts?** The cache is in memory, so it is empty again.
15. **How do you keep the comparison fair?** Same commit, instance, model, settings, test file and order; empty cache at the start and between pairs.
16. **What is the extra cost of semantic mode?** An embedding per request (about 16 ms on the dev laptop; not measured on AWS) and extra memory (about 0.5 GB for the process).
17. **Why 0.96 so high - is that a good embedding model for this task?** It separates hard different-intent pairs poorly (mean similarity 0.82 vs 0.89 for paraphrases). A stronger model might do better; we did not test others.
