"""Role 3 - build the threshold comparison table + trade-off graph.

It only READS what Role 1's scripts/score.py already produced (summary.json and
per_request_*.csv). It adds no new metric formulas; the only extra step is
splitting Role 1's "missed reuse" into missed paraphrases vs missed exact repeats
using the pair type already stored in the per-request files.

Usage:
  python scripts/make_threshold_table.py --results results/validation --note "STUB LLM: latency/tokens not meaningful"
"""
import argparse
import json
from pathlib import Path

import pandas as pd

NA = "N/A"


def pct(x):
    return NA if x is None else f"{100 * x:.1f}%"


def num(x, digits=0):
    return NA if x is None else f"{x:,.{digits}f}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default="results/validation")
    parser.add_argument("--note", default="")
    args = parser.parse_args()
    results = Path(args.results)

    metrics = json.loads((results / "summary.json").read_text())["metrics"]
    rows = []
    for m in metrics:
        per_request = pd.read_csv(results / f"per_request_{m['run']}.csv")
        missed = per_request[per_request.verdict == "missed_reuse"]
        rows.append({
            "threshold": m["run"].lstrip("t"),
            "total_requests": m["n_expected"],
            "successful": m["scored"],
            "failed": m["failed"] + m["missing"],
            "cache_hits": m["hits"],
            "cache_misses": m["scored"] - m["hits"],
            "correct_hits": m["correct_hits"],
            "wrong_hits": m["wrong_hits"],
            "wrong_hit_share": m["wrong_hit_share"],
            "hit_rate": m["hit_rate"],
            "missed_reuse": m["missed_reuse"],
            "reuse_recall": m["reuse_recall"],
            "missed_paraphrases": int((missed.type == "paraphrase").sum()),
            "missed_exact_repeats": int((missed.type == "exact").sum()),
            "llm_calls": m["llm_calls"],
            "prompt_tokens": m["prompt_tokens"],
            "completion_tokens": m["completion_tokens"],
            "median_latency_ms": m["median_latency_ms"],
            "p95_latency_ms": m["p95_latency_ms"],
        })
    table = pd.DataFrame(rows)
    table.to_csv(results / "threshold_comparison.csv", index=False)

    header = ["Threshold", "Total", "OK", "Failed", "Hits", "Misses", "Correct hits", "Wrong hits",
              "Wrong / hits", "Hit rate", "Missed reuse", "Reuse recall", "Missed paraphrases",
              "Missed exact", "LLM calls", "Prompt tok", "Completion tok", "Median ms", "p95 ms"]
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for r in rows:
        lines.append("| " + " | ".join([
            r["threshold"], str(r["total_requests"]), str(r["successful"]), str(r["failed"]),
            str(r["cache_hits"]), str(r["cache_misses"]), str(r["correct_hits"]), str(r["wrong_hits"]),
            pct(r["wrong_hit_share"]), pct(r["hit_rate"]), str(r["missed_reuse"]), pct(r["reuse_recall"]),
            str(r["missed_paraphrases"]), str(r["missed_exact_repeats"]), str(r["llm_calls"]),
            num(r["prompt_tokens"]), num(r["completion_tokens"]),
            num(r["median_latency_ms"], 1), num(r["p95_latency_ms"], 1)]) + " |")
    text = "## Threshold comparison (validation workload)\n\n" + "\n".join(lines) + "\n"
    if args.note:
        text += f"\n> {args.note}\n"
    (results / "threshold_comparison.md").write_text(text, encoding="utf-8")
    print(text)

    # Trade-off graph: wrong-hit share goes down and recall goes down as the threshold goes up.
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    x = [float(t) for t in table.threshold]
    fig, ax = plt.subplots(figsize=(7, 4.2))
    ax.plot(x, [100 * v for v in table.reuse_recall.fillna(0)], marker="o", label="reuse recall (correct hits / reusable)")
    ax.plot(x, [100 * v for v in table.wrong_hit_share.fillna(0)], marker="s", label="wrong hits as % of hits")
    ax.axhline(5, color="gray", linestyle="--", linewidth=1, label="5% wrong-hit limit used for selection")
    ax.set_xlabel("similarity threshold")
    ax.set_ylabel("%")
    ax.set_title("Threshold trade-off on the validation workload")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(results / "fig_threshold_tradeoff.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
