"""Role 3 - write the run metadata JSON for the final semantic_cache run (Azure VM or AWS EC2).

Only real values are written. Anything that cannot be found is stored as null
(never guessed). Values that only the person running on AWS knows (cloud provider,
region, VM size / instance type, storage path) are passed on the command line.

Usage (on the machine that ran the experiment, with the backend still running):
  python scripts/make_run_metadata.py --log logs/semantic_cache.jsonl \
      --workload data/v1/requests_test.csv --eval data/v1/eval_test.jsonl \
      --started 2026-12-14T10:00:00Z --finished 2026-12-14T10:45:00Z \
      --environment "Azure VM" --cloud-provider azure --region swedencentral --vm-size Standard_D2s_v5 \
      --storage-uri https://<account>.blob.core.windows.net/<container>/semantic_cache.jsonl --server-url http://127.0.0.1:8000 \
      --out logs/semantic_cache_metadata.json
"""
import argparse
import csv
import json
import platform
import sys
from pathlib import Path
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_validation import ROOT, check_log, git_commit, package_versions, sha256_of  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", required=True)
    parser.add_argument("--workload", required=True)
    parser.add_argument("--eval", required=True)
    parser.add_argument("--server-url", default="http://127.0.0.1:8000")
    parser.add_argument("--started", help="UTC ISO time the run started (from your notes)")
    parser.add_argument("--finished", help="UTC ISO time the run finished")
    parser.add_argument("--environment", default=None, help='e.g. "Azure VM", "AWS EC2" or "local laptop"')
    parser.add_argument("--cloud-provider", default=None, help="azure or aws")
    parser.add_argument("--region", default=None, help="e.g. swedencentral")
    parser.add_argument("--vm-size", default=None, help="Azure VM size or EC2 instance type, e.g. Standard_D2s_v5")
    parser.add_argument("--storage-uri", default=None, help="Blob/S3 location of the uploaded log")
    parser.add_argument("--git-commit", default=None, help="Use if git is not installed on this machine")
    parser.add_argument("--generation-settings", default="Ollama defaults (no overrides set in app.py); same as the baselines")
    parser.add_argument("--allow-incomplete", action="store_true",
                        help="Write metadata even if the log has failed/missing records (never use for the final run)")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    workload = (ROOT / args.workload) if not Path(args.workload).is_absolute() else Path(args.workload)
    with workload.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    checks = check_log(args.log, rows)

    # A final run is only valid if every expected request has exactly one successful record,
    # in workload order. If not, no metadata file is written (the shell script then stops).
    problems = []
    if checks["records_in_log"] != checks["expected_requests"]:
        problems.append(f"{checks['records_in_log']} records in the log, {checks['expected_requests']} expected")
    if checks["failed_requests"]:
        problems.append(f"{checks['failed_requests']} failed requests")
    if checks["missing_request_ids"]:
        problems.append(f"{len(checks['missing_request_ids'])} missing request ids")
    if checks["duplicate_request_ids"]:
        problems.append(f"{len(checks['duplicate_request_ids'])} duplicate request ids")
    if not checks["same_order_as_workload"]:
        problems.append("records are not in workload order")
    if problems and not args.allow_incomplete:
        raise SystemExit("Refusing to write metadata, the run is not complete: " + "; ".join(problems))

    # Ask the running backend which configuration it really used.
    try:
        with urlopen(args.server_url.rstrip("/") + "/semantic/info", timeout=10) as response:
            info = json.load(response)
    except OSError:
        info = {}

    manifest = json.loads((ROOT / "data/v1/manifest.json").read_text())
    metadata = {
        "mode": "semantic_cache",
        "git_commit": args.git_commit or git_commit(),
        "dataset_version": manifest["dataset_version"],
        "dataset_file": args.workload,
        "dataset_sha256": sha256_of(workload),
        "eval_file": args.eval,
        "request_count": len(rows),
        "cloud_provider": args.cloud_provider,
        "region": args.region,
        "vm_size": args.vm_size,
        "execution_environment": args.environment,
        "answer_model": info.get("answer_model"),
        "generation_settings": args.generation_settings,
        "embedding_model": info.get("embedding_model"),
        "embedding_revision": info.get("embedding_revision"),
        "similarity_threshold": info.get("threshold"),
        "python_version": platform.python_version(),
        "package_versions": package_versions(),
        "started_utc": args.started,
        "finished_utc": args.finished,
        "cache_reset_strategy": "cache cleared before the first request and whenever pair_id changes (scripts/run_dev.py)",
        "successful_requests": checks["successful_requests"],
        "failed_requests": checks["failed_requests"],
        "missing_request_ids": checks["missing_request_ids"],
        "duplicate_request_ids": checks["duplicate_request_ids"],
        "same_order_as_workload": checks["same_order_as_workload"],
        "raw_log_file": args.log,
        "raw_log_sha256": sha256_of(args.log),
        "storage_uri": args.storage_uri,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps(metadata, indent=2))
    missing = [k for k, v in metadata.items() if v is None]
    if missing:
        print(f"\nNOTE: these fields are null (not available): {', '.join(missing)}", file=sys.stderr)


if __name__ == "__main__":
    main()
