# Role 3 - Manual review of the 3 wrong hits at threshold 0.96

**Data:** validation workload (`requests_val.csv`), real Qwen answers (local laptop, not AWS, not held-out).
**Sources:** `results/validation_real/per_request_t0.96.csv`, `logs/validation_real/valreal_t096.answers.jsonl`, `results/validation_real/wrong_hits_t0.96.csv`.
**This file is a manual judgement by Role 3 about 3 cases. It is not a systematic answer-quality evaluation.** The three similarity scores and the QQP labels are copied from the scoring output; the "does the reused answer fit" column is my reading of the first lines of the answer.

All three are `different_hard` pairs: QQP says the two questions do **not** mean the same, so reuse counts as a wrong hit (`acceptable_prior_ids` is empty).

| Request | New question | Cached question | Similarity | What differs | Does the reused answer still fit? |
|---|---|---|---|---|---|
| `val-0354` | How **would** Hinduism be reformed? | How **could** Hinduism be reformed? | 0.9620 | one modal verb (would / could) | Yes, practically. The answer discusses reforming Hinduism in general and would answer both. The QQP label is strict here. |
| `val-0190` | What is the minimum gate cut off mark **in electrical** for joining in any of the PSU's in India? | What is the minimum gate cut off mark for joining in any of the PSU's in India? | 0.9715 | the new question asks for one branch (electrical) | Only partly. The reused answer is a generic cut-off answer and says nothing specific to electrical. This is the clearest real harm of the three. |
| `val-0176` | Do you think traditional security methods will still be valid? **Why? Or Why not?** | Do you think traditional security methods will still be valid? | 0.9863 | the new question asks for reasons | Mostly yes. The cached answer already explains why traditional methods may become less effective. |

## What this shows
* The embedding model gives very high scores to questions that differ by one word or one added constraint, so a threshold alone cannot remove these cases. Only the 0.98 threshold would remove two of the three (0.962 and 0.9715), and only a threshold above 0.9863 would remove all three, at the cost of many more missed paraphrases (see the table in `ROLE3_REPORT.md`, section 12).
* By my reading, one of the three wrong hits (`val-0190`) gave the user an answer that misses the question's constraint; the other two would be acceptable to a user. This is a judgement on only three examples.
* The same limitation exists for the correct hits: they are correct by the QQP label, which does not guarantee that the answer is good.
