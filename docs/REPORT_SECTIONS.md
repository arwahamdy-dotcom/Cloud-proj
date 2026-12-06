# Report Sections (Role 1)

## Dataset

We use the Quora Question Pairs (QQP) corpus, the same dataset used in Phase 1, obtained from the GLUE benchmark (`nyu-mll/glue`, config `qqp`, train and validation splits, because the GLUE test split has no labels). Each record has two questions and a binary label (1 = same meaning, 0 = different). Dataset version `v1`, random seed `42`.

**Cleaning.** We removed (1) pairs with an empty question, (2) pairs without a usable 0/1 label, (3) questions shorter than 3 or longer than 60 words, (4) pairs whose two questions are identical after lowercasing and whitespace/trailing-punctuation normalization, (5) pairs with conflicting labels, (6) repeated pairs regardless of order, and (7) every pair containing a question that appears in any other pair. Step 7 prevents a "different" pair from being secretly related to another pair in the workload. The corpus went from 404,276 raw rows to 155,918 leak-free pairs (`34,870` duplicate/paraphrase, `17,520` hard different, and `103,528` easy different), with counts per step detailed in Table 1 and `manifest.json`.

| Cleaning Step | Remaining Pairs |
| :--- | :---: |
| Raw rows (`train` + `validation`) | 404,276 |
| After removing empty questions | 404,276 |
| After removing unusable labels (not 0/1) | 404,276 |
| After keeping questions of 3–60 words | 403,840 |
| After removing identical pairs after normalization | 403,551 |
| After removing 12 pairs with conflicting labels | 403,527 |
| After removing order-insensitive duplicate pairs | 402,893 |
| After removing pairs with questions appearing in any other pair | 155,918 |

**Workload design.** Each workload is a sequence of request pairs. The first request of a pair is sent to an empty cache; the cache is reset between pairs, so the first question is the only possible source for the second. There are four pair types in equal numbers: *exact repeat* (second request identical to the first), *paraphrase* (QQP label 1), *different, hard* (QQP label 0 with word-overlap Jaccard >= 0.5, i.e. similar wording but a different intent), and *different, easy* (label 0, lower overlap). The evaluation file lists the acceptable prior request IDs for every request: the first request of a pair for exact repeats and paraphrases, and an empty list otherwise.

**Splits.** A development workload (12 pairs, 24 requests; 3 pairs per type), a validation workload (200 pairs, 400 requests; 50 pairs per type) used only to choose the similarity threshold, and a test workload (300 pairs, 600 requests; 75 pairs per type) used for the final runs. No normalized question text appears in more than one split (checked in code; overlap = 0 across `dev&val`, `dev&test`, and `val&test`). Request order and IDs are preserved. Files are versioned in S3 at `[TODO: s3://<bucket>/datasets/v1/]` with SHA-256 checksums in `manifest.json`.

## Evaluation Methods

All three modes (`no_cache`, `exact_match`, `semantic_cache`) replay the same test workload in the same order, with the same model and generation settings, the same Git commit and dataset version, starting from an empty cache. The scoring script joins each result record to the evaluation file by request ID and flags missing or failed requests.

**Metrics.** *Hit rate* = cache hits / scored requests. A hit is *correct* if its matched request ID is in the acceptable list and *wrong* otherwise; we report *wrong hits as a share of hits* (N/A when there are no hits). *Reuse recall* = correct hits / requests for which reuse was acceptable; the complement is the missed paraphrases. We report *median and p95 client-side latency*, the number of *LLM calls*, and *prompt, completion and total tokens* from the API responses. Percentiles use linear interpolation.

**Cost.** Estimated inference cost = prompt tokens x `[TODO: rate]` + completion tokens x `[TODO: rate]` for `[TODO: model name]`, with rates of `$[TODO: X]` and `$[TODO: Y]` per million tokens; this is reported separately from the AWS infrastructure cost (EC2, S3) described in the cloud section.

**Validity notes.** QQP labels judge whether two questions are equivalent, not whether a reused answer is good, so we also reviewed `[TODO: N]` sampled answers manually for quality. Results come from a single run per mode on 600 test requests; the workload pairs are artificially balanced and cache resets between pairs mean the cache never holds more than one entry, so hit rates do not predict hit rates under real traffic.

**Reproducibility.** `python scripts/build_workloads.py --version v1 --seed 42` regenerates the workloads; `python scripts/score.py ...` regenerates every table and figure from the raw logs; `python fixture/test_score.py` checks the scorer on a fixture with known hits, misses and one wrong hit.