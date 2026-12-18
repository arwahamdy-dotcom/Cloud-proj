# Role 3 - Error analysis

**Data analysed:** VALIDATION workload (requests_val.csv, 400 requests), real Qwen answers, local run (not AWS, not held-out)  
**Frozen threshold used:** 0.96 (cache hit when similarity >= threshold)  
**Source file:** `results/validation_real/per_request_t0.96.csv`

> **STATUS: validation-based analysis.** The held-out test run on AWS has NOT been executed yet, so this file does not contain held-out results. After the final run, regenerate it with the command in the docstring of `scripts/error_analysis.py` using `results/final/per_request_semantic_cache.csv`.

All examples below are copied from the real per-request scoring output. Nothing was written by hand.
QQP labels say whether two questions mean the same thing. They do not prove that a reused answer is a good answer.

## Counts in this file

| Decision | Count (second request of each pair) |
|---|---|
| Correct hits | 66 |
| Wrong hits | 3 |
| Missed paraphrases (missed reuse: 34 paraphrase, 0 exact repeat) | 34 |
| Correct misses | 97 |

## Correct hits

Different or same wording, same intent: the stored answer was reused correctly.

Showing 3 of 16 (spread from lowest to highest similarity).

### `val-0139` -> `val-0140`  (pair `val-p0070`, type `paraphrase`)
- **Original (cached) request:** How do I maximize profit in business?
- **New request:** What are some ways to maximize profit in a business?
- **Expected behaviour:** reuse the answer of `val-0139`
- **Actual behaviour:** HIT on `val-0139`
- **Similarity score:** 0.9610  |  **Frozen threshold:** 0.96
- **Reused answer (first 200 chars):** 'Maximizing profit in business involves several key strategies:\n\n1. **Product Quality and Innovation:** Invest in quality products and continuously innovate to stay ahead of competitors. This ensures c'
- **Explanation:** The two questions mean the same thing and the embedding similarity is at or above the threshold.

### `val-0289` -> `val-0290`  (pair `val-p0145`, type `paraphrase`)
- **Original (cached) request:** What two things would you do differently next time, to make sure the job was done right?
- **New request:** What are the two things would you do differently next time to make sure the job was done right?
- **Expected behaviour:** reuse the answer of `val-0289`
- **Actual behaviour:** HIT on `val-0289`
- **Similarity score:** 0.9758  |  **Frozen threshold:** 0.96
- **Reused answer (first 200 chars):** "As an AI language model, I don't have personal experience in the job market, but I can offer some general tips on how to ensure a job is done right.\n\n1. Break the job down into smaller, manageable tas"
- **Explanation:** The two questions mean the same thing and the embedding similarity is at or above the threshold.

### `val-0131` -> `val-0132`  (pair `val-p0066`, type `paraphrase`)
- **Original (cached) request:** How do I regain my passion for drawing?
- **New request:** How do I regain my passion in drawing?
- **Expected behaviour:** reuse the answer of `val-0131`
- **Actual behaviour:** HIT on `val-0131`
- **Similarity score:** 0.9901  |  **Frozen threshold:** 0.96
- **Reused answer (first 200 chars):** 'Regaining your passion for drawing can be a challenging but rewarding journey. Here are some strategies you can try to get back into the drawing habit:\n\n1. **Set a Specific Drawing Goal**: Decide what'
- **Explanation:** The two questions mean the same thing and the embedding similarity is at or above the threshold.

## Wrong hits

Questions that look similar to the model but have a different intent: an answer was reused when it should not have been.

Showing 3 of 3 (spread from lowest to highest similarity).

### `val-0353` -> `val-0354`  (pair `val-p0177`, type `different_hard`)
- **Original (cached) request:** How could Hinduism be reformed?
- **New request:** How would Hinduism be reformed?
- **Expected behaviour:** do NOT reuse (acceptable prior IDs: none) - call the LLM
- **Actual behaviour:** HIT on `val-0353`
- **Similarity score:** 0.9620  |  **Frozen threshold:** 0.96
- **Reused answer (first 200 chars):** 'Hinduism, being an ancient, diverse, and time-honored religion with a rich history, is a complex system that has evolved over centuries. Therefore, attempting to "reform" Hinduism is not only impracti'
- **Explanation:** The wording and topic are close, so the embedding similarity reached the threshold, but the intent differs. The embedding model cannot tell this difference well.

### `val-0189` -> `val-0190`  (pair `val-p0095`, type `different_hard`)
- **Original (cached) request:** What is the minimum gate cut off mark for joining in any of the PSU's in India?
- **New request:** What is the minimum gate cut off mark in electrical for joining in any of the PSU's in India?
- **Expected behaviour:** do NOT reuse (acceptable prior IDs: none) - call the LLM
- **Actual behaviour:** HIT on `val-0189`
- **Similarity score:** 0.9715  |  **Frozen threshold:** 0.96
- **Reused answer (first 200 chars):** 'The minimum Graduate-level gate cut-off marks for joining the public sector units (PSUs) in India can vary widely depending on the specific field, the level of education, and the specific PSU. General'
- **Explanation:** The wording and topic are close, so the embedding similarity reached the threshold, but the intent differs. The embedding model cannot tell this difference well.

### `val-0175` -> `val-0176`  (pair `val-p0088`, type `different_hard`)
- **Original (cached) request:** Do you think traditional security methods will still be valid?
- **New request:** Do you think traditional security methods will still be valid? Why? Or Why not?
- **Expected behaviour:** do NOT reuse (acceptable prior IDs: none) - call the LLM
- **Actual behaviour:** HIT on `val-0175`
- **Similarity score:** 0.9863  |  **Frozen threshold:** 0.96
- **Reused answer (first 200 chars):** "As an AI language model, I don't have personal opinions or beliefs. However, I can provide some information based on the current trends and research.\n\nTraditional security methods, such as firewalls, "
- **Explanation:** The wording and topic are close, so the embedding similarity reached the threshold, but the intent differs. The embedding model cannot tell this difference well.

## Missed paraphrases

Same intent, but the similarity was below the threshold, so the LLM was called again.

Showing 3 of 34 (spread from lowest to highest similarity).

### `val-0349` -> `val-0350`  (pair `val-p0175`, type `paraphrase`)
- **Original (cached) request:** How do I find mentors in NYC for SaaS startup I want to start?
- **New request:** How do I find investors, visionaries and mentors for my startup at ideation stage?
- **Expected behaviour:** reuse the answer of `val-0349`
- **Actual behaviour:** MISS (LLM called)
- **Similarity score:** 0.6645  |  **Frozen threshold:** 0.96
- **Explanation:** The meaning is the same, but different wording lowered the similarity below the threshold. A lower threshold would catch it, with more wrong-hit risk.

### `val-0283` -> `val-0284`  (pair `val-p0142`, type `paraphrase`)
- **Original (cached) request:** What does communism mean? Answer in simple terms with examples.
- **New request:** What is communism in simple terms?
- **Expected behaviour:** reuse the answer of `val-0283`
- **Actual behaviour:** MISS (LLM called)
- **Similarity score:** 0.8775  |  **Frozen threshold:** 0.96
- **Explanation:** The meaning is the same, but different wording lowered the similarity below the threshold. A lower threshold would catch it, with more wrong-hit risk.

### `val-0071` -> `val-0072`  (pair `val-p0036`, type `paraphrase`)
- **Original (cached) request:** What do you think about hijab?
- **New request:** What do you guys think about Hijabs?
- **Expected behaviour:** reuse the answer of `val-0071`
- **Actual behaviour:** MISS (LLM called)
- **Similarity score:** 0.9584  |  **Frozen threshold:** 0.96
- **Explanation:** The meaning is the same, but different wording lowered the similarity below the threshold. A lower threshold would catch it, with more wrong-hit risk.

## Correct misses

Different intent: a new LLM call was correctly made.

Showing 3 of 97 (spread from lowest to highest similarity).

### `val-0399` -> `val-0400`  (pair `val-p0200`, type `different_easy`)
- **Original (cached) request:** Why are Europe and Asia separate continents when all of it was once considered Laurasia?
- **New request:** How can you cook a frozen pot roast in a crock pot?
- **Expected behaviour:** do NOT reuse (acceptable prior IDs: none) - call the LLM
- **Actual behaviour:** MISS (LLM called)
- **Similarity score:** -0.0425  |  **Frozen threshold:** 0.96
- **Explanation:** The intent differs and the similarity is below the threshold, so a new answer was generated.

### `val-0057` -> `val-0058`  (pair `val-p0029`, type `different_easy`)
- **Original (cached) request:** Is this how my plasti dip should look?
- **New request:** What is Plasti Dip made of?
- **Expected behaviour:** do NOT reuse (acceptable prior IDs: none) - call the LLM
- **Actual behaviour:** MISS (LLM called)
- **Similarity score:** 0.6928  |  **Frozen threshold:** 0.96
- **Explanation:** The intent differs and the similarity is below the threshold, so a new answer was generated.

### `val-0233` -> `val-0234`  (pair `val-p0117`, type `different_hard`)
- **Original (cached) request:** Who are some good poetry authors?
- **New request:** Who are some of the best poetry authors?
- **Expected behaviour:** do NOT reuse (acceptable prior IDs: none) - call the LLM
- **Actual behaviour:** MISS (LLM called)
- **Similarity score:** 0.9598  |  **Frozen threshold:** 0.96
- **Explanation:** The intent differs and the similarity is below the threshold, so a new answer was generated.

## Answer-quality review

Answer snippets are shown above for hits. Judge by hand whether each reused answer fits the new question.
