#!/usr/bin/env python3
"""Writes a tiny hand-made fixture (10 requests) + synthetic logs for the 3 modes.
Known truth: semantic run has 3 hits (2 correct, 1 wrong) and 1 missed paraphrase."""
import csv, json
from pathlib import Path
d = Path(__file__).parent
pairs = [
 ("exact", "How do I learn Python?", "How do I learn Python?", True),
 ("paraphrase", "What is the best way to learn Python quickly?", "How can I learn Python fast?", True),
 ("paraphrase", "Why is the sky blue?", "What makes the sky look blue?", True),
 ("different_hard", "How do I lose weight fast?", "How do I gain weight fast?", False),
 ("different_easy", "What is the capital of France?", "What is the capital of Spain?", False),
]
reqs, evs = [], []
for i, (t, a, b, reuse) in enumerate(pairs, 1):
    pid, ra, rb = f"fx-p{i}", f"fx-{2*i-1:02d}", f"fx-{2*i:02d}"
    reqs += [(ra, a, pid), (rb, b, pid)]
    evs += [dict(request_id=ra, acceptable_prior_ids=[], pair_id=pid, type=t, role="first"),
            dict(request_id=rb, acceptable_prior_ids=[ra] if reuse else [], pair_id=pid, type=t, role="second")]
with open(d / "requests_fixture.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["request_id", "prompt", "pair_id"]); w.writerows(reqs)
(d / "eval_fixture.jsonl").write_text("\n".join(json.dumps(e) for e in evs) + "\n")

def rec(rid, hit, matched=None, sim=None, mode=""):
    llm = not hit
    return dict(request_id=rid, mode=mode, answer="...", cache_hit=hit, matched_request_id=matched,
                llm_called=llm, prompt_tokens=100 if llm else None, completion_tokens=200 if llm else None,
                similarity=sim, latency_ms=50.0 if hit else 1000.0, error=None)
ids = [r[0] for r in reqs]
logs = {
 "no_cache": [rec(i, False, mode="no_cache") for i in ids],
 "exact_match": [rec(i, i == "fx-02", "fx-01" if i == "fx-02" else None, mode="exact_match") for i in ids],
 "semantic_cache": [rec(i, i in ("fx-02", "fx-04", "fx-08"),
                        {"fx-02": "fx-01", "fx-04": "fx-03", "fx-08": "fx-07"}.get(i),
                        {"fx-02": 1.0, "fx-04": 0.91, "fx-08": 0.88}.get(i), mode="semantic_cache") for i in ids],
}
for k, rows in logs.items():
    (d / f"log_{k}.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
