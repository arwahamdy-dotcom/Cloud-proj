"""Role 3 - run a workload once per similarity threshold and save one log each.

For every threshold this script:
  1. starts a FRESH backend (so the cache is empty and the threshold is set),
  2. runs the shared runner scripts/run_dev.py in semantic_cache mode,
  3. checks the log (record count, failed, missing, duplicates),
  4. saves the raw log plus a small metadata JSON,
  5. stops the backend.
At the end it calls Role 1's scripts/score.py on all logs (no new formulas here).

Example (validation, 6 thresholds, real Ollama running):
  python scripts/run_validation.py --llm ollama
Example (no Ollama installed; decisions only, see docs/ROLE3_README.md):
  python scripts/run_validation.py --llm stub
Example (24-request dev workload, one threshold):
  python scripts/run_validation.py --llm stub --workload data/v1/requests_dev.csv \
      --eval data/v1/eval_dev.jsonl --thresholds 0.80 --out-dir logs/dev --prefix dev --results-dir results/dev
"""
import argparse
import csv
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent


def sha256_of(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git_commit():
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=10)
        return out.stdout.strip() if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None  # git not installed or not a git repository


def package_versions():
    versions = {}
    for name in ("fastapi", "uvicorn", "sentence-transformers", "torch", "numpy", "pandas", "transformers"):
        try:
            from importlib.metadata import version
            versions[name] = version(name)
        except Exception:
            versions[name] = None
    return versions


def start_server(args, threshold):
    env = dict(os.environ, SEMANTIC_THRESHOLD=str(threshold))
    if args.llm == "stub":
        cmd = [sys.executable, str(ROOT / "scripts" / "serve_stub_llm.py"), "--port", str(args.port)]
    else:
        cmd = [sys.executable, "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", str(args.port)]
    server = subprocess.Popen(cmd, cwd=ROOT, env=env)
    url = f"http://127.0.0.1:{args.port}"
    for _ in range(240):                      # wait up to ~2 minutes (model loading)
        if server.poll() is not None:
            raise SystemExit("The backend stopped during start-up. Check the messages above.")
        try:
            with urlopen(f"{url}/semantic/info", timeout=2) as response:
                return server, url, json.load(response)
        except OSError:
            time.sleep(0.5)
    server.kill()
    raise SystemExit("The backend did not become ready in time.")


def check_log(log_path, workload_rows):
    """Count records, failed, missing and duplicate request IDs."""
    records = [json.loads(line) for line in Path(log_path).read_text(encoding="utf-8").splitlines() if line.strip()]
    expected_ids = [row["request_id"] for row in workload_rows]
    seen = [r["request_id"] for r in records]
    return {
        "expected_requests": len(expected_ids),
        "records_in_log": len(records),
        "failed_requests": sum(1 for r in records if r.get("error")),
        "successful_requests": sum(1 for r in records if not r.get("error")),
        "missing_request_ids": sorted(set(expected_ids) - set(seen)),
        "duplicate_request_ids": sorted({i for i in seen if seen.count(i) > 1}),
        "same_order_as_workload": seen == expected_ids,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--llm", required=True, choices=("ollama", "stub"),
                        help="ollama = real Qwen (needed for real latency/tokens); stub = fake answers, decisions only")
    parser.add_argument("--workload", default="data/v1/requests_val.csv")
    parser.add_argument("--eval", default="data/v1/eval_val.jsonl")
    parser.add_argument("--thresholds", nargs="+", default=["0.70", "0.75", "0.80", "0.85", "0.90", "0.95"])
    parser.add_argument("--out-dir", default="logs/validation")
    parser.add_argument("--prefix", default="val")
    parser.add_argument("--results-dir", default="results/validation")
    parser.add_argument("--port", type=int, default=8100)
    args = parser.parse_args()

    workload = ROOT / args.workload
    eval_file = ROOT / args.eval
    out_dir = ROOT / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    with workload.open(newline="", encoding="utf-8-sig") as f:
        workload_rows = list(csv.DictReader(f))

    score_runs, problems = [], []
    for threshold in args.thresholds:
        label = f"t{float(threshold):.2f}"
        name = f"{args.prefix}_t{int(round(float(threshold) * 100)):03d}"   # e.g. val_t070
        log_path = out_dir / f"{name}.jsonl"
        print(f"\n=== threshold {threshold}  ->  {log_path.relative_to(ROOT)} ===", flush=True)

        started = datetime.now(timezone.utc)
        server, url, info = start_server(args, threshold)
        try:
            # run_dev.py resets the cache before the first request and between pairs.
            runner = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "run_dev.py"), "--mode", "semantic_cache",
                 "--workload", str(workload), "--out", str(log_path), "--server-url", url,
                 "--answers-out", str(out_dir / f"{name}.answers.jsonl")],
                cwd=ROOT, capture_output=True, text=True)
        finally:
            server.terminate()
            server.wait(timeout=30)
        finished = datetime.now(timezone.utc)
        print(runner.stdout.strip().splitlines()[-1] if runner.stdout.strip() else runner.stderr)

        checks = check_log(log_path, workload_rows)
        metadata = {
            "run_name": name,
            "purpose": "threshold validation" if args.prefix == "val" else args.prefix,
            "threshold": float(threshold),
            "dataset_version": json.loads((ROOT / "data/v1/manifest.json").read_text())["dataset_version"],
            "dataset_file": args.workload,
            "dataset_sha256": sha256_of(workload),
            "eval_file": args.eval,
            "eval_sha256": sha256_of(eval_file),
            "llm_backend": args.llm,
            "llm_backend_note": ("REAL Qwen via Ollama" if args.llm == "ollama" else
                                 "STUB (fake answers). Hit/miss decisions are valid; latency and tokens are NOT."),
            "answer_model": info["answer_model"],
            "embedding_model": info["embedding_model"],
            "embedding_revision": info["embedding_revision"],
            "execution_environment": f"local machine ({platform.platform()}), NOT AWS",
            "cache_reset_strategy": "cache cleared before the first request and whenever pair_id changes; fresh server per threshold",
            "python_version": platform.python_version(),
            "package_versions": package_versions(),
            "git_commit": git_commit(),
            "started_utc": started.isoformat(),
            "finished_utc": finished.isoformat(),
            "log_file": str(log_path.relative_to(ROOT)).replace("\\", "/"),
            "checks": checks,
        }
        (out_dir / f"{name}.meta.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        print(f"records {checks['records_in_log']}/{checks['expected_requests']}, failed {checks['failed_requests']}, "
              f"missing {len(checks['missing_request_ids'])}, duplicates {len(checks['duplicate_request_ids'])}")
        if (checks["records_in_log"] != checks["expected_requests"] or checks["failed_requests"]
                or checks["missing_request_ids"] or checks["duplicate_request_ids"] or not checks["same_order_as_workload"]):
            problems.append(name)
        score_runs += ["--run", f"{label}={log_path}"]

    # Score with Role 1's script (unchanged).
    results_dir = ROOT / args.results_dir
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "score.py"), "--eval", str(eval_file), "--requests", str(workload),
         "--manifest", str(ROOT / "data/v1/manifest.json"), "--out", str(results_dir), *score_runs],
        cwd=ROOT, check=False)
    if problems:
        print(f"\nPROBLEMS in: {', '.join(problems)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
