#!/usr/bin/env python3
"""python fixture/test_score.py  -> runs the scorer on the fixture and checks known metrics."""
import json, subprocess, sys, tempfile
from pathlib import Path
root = Path(__file__).resolve().parent
subprocess.run([sys.executable, str(root / "make_fixture.py")], check=True)
with tempfile.TemporaryDirectory() as out:
    cmd = [sys.executable, str(root.parent / "scripts" / "score.py"), "--eval", str(root / "eval_fixture.jsonl"),
           "--requests", str(root / "requests_fixture.csv"), "--out", out, "--no-figures",
           "--price-in", "3", "--price-out", "15", "--model-name", "fixture-model"] + \
          [a for k in ("no_cache", "exact_match", "semantic_cache") for a in ("--run", f"{k}={root}/log_{k}.jsonl")]
    subprocess.run(cmd, check=True, capture_output=True)
    m = {x["run"]: x for x in json.loads((Path(out) / "summary.json").read_text())["metrics"]}
    nc, ex, se = m["no_cache"], m["exact_match"], m["semantic_cache"]
    assert nc["hits"] == 0 and nc["wrong_hit_share"] is None and nc["llm_calls"] == 10
    assert nc["total_tokens"] == 3000 and nc["median_latency_ms"] == 1000
    assert ex["hits"] == 1 and ex["wrong_hits"] == 0 and ex["llm_calls"] == 9 and ex["missed_reuse"] == 2
    assert se["hits"] == 3 and se["correct_hits"] == 2 and se["wrong_hits"] == 1
    assert abs(se["wrong_hit_share"] - 1 / 3) < 1e-9 and abs(se["hit_rate"] - 0.3) < 1e-9
    assert se["reusable_requests"] == 3 and se["missed_reuse"] == 1 and abs(se["reuse_recall"] - 2 / 3) < 1e-9
    assert se["llm_calls"] == 7 and se["total_tokens"] == 2100
    assert se["missing"] == 0 and se["failed"] == 0
    assert abs(se["median_latency_ms"] - 1000) < 1e-9
    wrong = (Path(out) / "wrong_hits_semantic_cache.csv").read_text()
    assert "fx-08" in wrong and "fx-07" in wrong
    # Regression: missing and failed reusable requests remain in recall denominator.
    regression_dir = Path(out) / "missing_failed_regression"
    regression_dir.mkdir()

    regression_eval = regression_dir / "eval.jsonl"
    regression_log = regression_dir / "log.jsonl"
    regression_out = regression_dir / "results"
    regression_out.mkdir()

    eval_rows = [
        {"request_id": "base-1", "acceptable_prior_ids": []},
        {"request_id": "missing-2", "acceptable_prior_ids": ["base-1"]},
        {"request_id": "failed-3", "acceptable_prior_ids": ["base-1"]},
    ]
    regression_eval.write_text(
        "\n".join(json.dumps(row) for row in eval_rows) + "\n",
        encoding="utf-8",
    )

    log_rows = [
        {
            "request_id": "base-1",
            "cache_hit": False,
            "llm_called": True,
            "prompt_tokens": 1,
            "completion_tokens": 1,
            "total_tokens": 2,
            "latency_ms": 10,
        },
        {"request_id": "failed-3", "error": "simulated failure"},
    ]
    regression_log.write_text(
        "\n".join(json.dumps(row) for row in log_rows) + "\n",
        encoding="utf-8",
    )

    regression_cmd = [
        sys.executable,
        str(root.parent / "scripts" / "score.py"),
        "--eval", str(regression_eval),
        "--run", f"regression={regression_log}",
        "--out", str(regression_out),
        "--no-figures",
    ]
    subprocess.run(regression_cmd, check=True, capture_output=True, text=True)

    regression_metrics = json.loads(
        (regression_out / "summary.json").read_text(encoding="utf-8")
    )["metrics"][0]

    assert regression_metrics["missing"] == 1
    assert regression_metrics["failed"] == 1
    assert regression_metrics["reusable_requests"] == 2
    assert regression_metrics["reuse_recall"] == 0
print("fixture test passed: all expected metrics match")
