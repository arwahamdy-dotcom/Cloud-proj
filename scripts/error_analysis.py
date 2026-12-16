"""Role 3 - write a Markdown error-analysis file from Role 1's per-request scoring output.

Input is the per_request_<run>.csv that scripts/score.py writes (no new metrics here).
It picks representative examples of four decision types:
  correct hit, wrong hit, missed paraphrase, correct miss
and writes them with the request IDs, prompts, similarity and the threshold.

Usage:
  python scripts/error_analysis.py --per-request results/validation/per_request_t0.96.csv \
      --threshold 0.96 --dataset-label "VALIDATION (v1, 400 requests)" --out docs/ROLE3_ERROR_ANALYSIS.md
Optional: --answers logs/xxx.answers.jsonl  (adds a short answer snippet when real answers exist)
"""
import argparse
import json
from pathlib import Path

import pandas as pd


def spread(frame, count):
    """Pick up to `count` rows spread from the lowest to the highest similarity."""
    frame = frame.sort_values("similarity").reset_index(drop=True)
    if len(frame) <= count:
        return frame
    positions = sorted({round(i * (len(frame) - 1) / (count - 1)) for i in range(count)})
    return frame.iloc[positions]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--per-request", required=True)
    parser.add_argument("--threshold", type=float, required=True)
    parser.add_argument("--dataset-label", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--answers", default=None)
    parser.add_argument("--examples", type=int, default=3)
    args = parser.parse_args()

    df = pd.read_csv(args.per_request).fillna({"matched_request_id": "", "matched_prompt": "", "prompt": "", "acceptable": ""})
    first_prompt = {r.pair_id: r.prompt for r in df.itertuples() if r.role == "first"}
    first_id = {r.pair_id: r.request_id for r in df.itertuples() if r.role == "first"}
    answers = {}
    if args.answers:
        for line in Path(args.answers).read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            answers[record["request_id"]] = record["answer"]

    second = df[df.role == "second"]
    categories = [
        ("Correct hits", "correct_hit", "Different or same wording, same intent: the stored answer was reused correctly."),
        ("Wrong hits", "wrong_hit", "Questions that look similar to the model but have a different intent: an answer was reused when it should not have been."),
        ("Missed paraphrases", "missed_reuse", "Same intent, but the similarity was below the threshold, so the LLM was called again."),
        ("Correct misses", "correct_miss", "Different intent: a new LLM call was correctly made."),
    ]

    lines = [
        "# Role 3 - Error analysis",
        "",
        f"**Data analysed:** {args.dataset_label}  ",
        f"**Frozen threshold used:** {args.threshold} (cache hit when similarity >= threshold)  ",
        f"**Source file:** `{args.per_request}`",
        "",
        ("> **STATUS: validation-based analysis.** The held-out test run on AWS has NOT been executed yet, so this file does not "
         "contain held-out results. After the final run, regenerate it with the command in the docstring of "
         "`scripts/error_analysis.py` using `results/final/per_request_semantic_cache.csv`." if "VALIDATION" in args.dataset_label else ""),
        "",
        "All examples below are copied from the real per-request scoring output. Nothing was written by hand.",
        "QQP labels say whether two questions mean the same thing. They do not prove that a reused answer is a good answer.",
        "",
        "## Counts in this file",
        "",
        "| Decision | Count (second request of each pair) |",
        "|---|---|",
    ]
    for title, verdict, _ in categories:
        count = int((second.verdict == verdict).sum())
        if verdict == "missed_reuse":
            paraphrase_count = int(((second.verdict == verdict) & (second.type == "paraphrase")).sum())
            exact_count = int(((second.verdict == verdict) & (second.type == "exact")).sum())
            lines.append(f"| {title} (missed reuse: {paraphrase_count} paraphrase, {exact_count} exact repeat) | {count} |")
        else:
            lines.append(f"| {title} | {count} |")

    for title, verdict, meaning in categories:
        chosen = second[second.verdict == verdict]
        if verdict == "correct_hit":
            chosen = chosen[chosen.type == "paraphrase"]   # exact repeats are trivial (similarity 1.0)
        lines += ["", f"## {title}", "", meaning, ""]
        if chosen.empty:
            lines.append("No examples in this data (none of the requests fell in this category).")
            continue
        lines.append(f"Showing {min(args.examples, len(chosen))} of {len(chosen)} (spread from lowest to highest similarity).")
        for example in spread(chosen, args.examples).itertuples():
            expected = (f"reuse the answer of `{example.acceptable}`" if example.acceptable
                        else "do NOT reuse (acceptable prior IDs: none) - call the LLM")
            actual = (f"HIT on `{example.matched_request_id}`" if bool(example.cache_hit) else "MISS (LLM called)")
            lines += [
                "",
                f"### `{first_id.get(example.pair_id)}` -> `{example.request_id}`  (pair `{example.pair_id}`, type `{example.type}`)",
                f"- **Original (cached) request:** {first_prompt.get(example.pair_id, '')}",
                f"- **New request:** {example.prompt}",
                f"- **Expected behaviour:** {expected}",
                f"- **Actual behaviour:** {actual}",
                f"- **Similarity score:** {example.similarity:.4f}  |  **Frozen threshold:** {args.threshold}",
            ]
            if verdict in ("correct_hit", "wrong_hit") and example.request_id in answers:
                lines.append(f"- **Reused answer (first 200 chars):** {answers[example.request_id][:200]!r}")
            reason = {
                "correct_hit": "The two questions mean the same thing and the embedding similarity is at or above the threshold.",
                "wrong_hit": "The wording and topic are close, so the embedding similarity reached the threshold, but the intent differs. The embedding model cannot tell this difference well.",
                "missed_reuse": "The meaning is the same, but different wording lowered the similarity below the threshold. A lower threshold would catch it, with more wrong-hit risk.",
                "correct_miss": "The intent differs and the similarity is below the threshold, so a new answer was generated.",
            }[verdict]
            lines.append(f"- **Explanation:** {reason}")

    lines += [
        "",
        "## Answer-quality review",
        "",
        ("Real generated answers were not available for this analysis (the validation logs used a stub LLM), "
         "so no answer-quality review was performed here. For the final held-out run, review a small sample of "
         "reused answers by hand and record whether the reused answer actually fits the new question."
         if not answers else
         "Answer snippets are shown above for hits. Judge by hand whether each reused answer fits the new question."),
        "",
    ]
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
