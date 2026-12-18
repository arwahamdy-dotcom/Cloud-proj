import argparse
import csv
import json
from pathlib import Path
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

RESULT_FIELDS = (
    "cache_hit",
    "matched_request_id",
    "llm_called",
    "prompt_tokens",
    "completion_tokens",
    "similarity",  # Role 3: only filled in semantic_cache mode, null otherwise
)


def read_workload(path):
    with path.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        required = {"request_id", "prompt", "pair_id"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("CSV must contain request_id, prompt, and pair_id.")

        rows = list(reader)

    if not rows:
        raise ValueError("The workload is empty.")

    seen_ids = set()
    for line_number, row in enumerate(rows, start=2):
        for field in ("request_id", "prompt", "pair_id"):
            if not (row.get(field) or "").strip():
                raise ValueError(f"CSV line {line_number} has a blank {field}.")

        request_id = row["request_id"]
        if request_id in seen_ids:
            raise ValueError(f"Duplicate request_id on line {line_number}: {request_id}")
        seen_ids.add(request_id)

    return rows


def post_json(url, payload=None, timeout=10):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def reset_cache(server_url, request_id):
    try:
        result = post_json(f"{server_url}/cache/reset")
    except (URLError, TimeoutError, ValueError) as exc:
        raise SystemExit(f"Cache reset failed before {request_id}: {exc}") from exc

    if not isinstance(result, dict) or result.get("reset") is not True:
        raise SystemExit(f"Cache reset was not confirmed before {request_id}.")


def run_request(server_url, row, mode):
    request_id = row["request_id"]
    payload = {"request_id": request_id, "prompt": row["prompt"], "mode": mode}
    answer = None
    record = {
        "request_id": request_id,
        "mode": mode,
        **dict.fromkeys(RESULT_FIELDS),
        "error": "",
    }

    start = perf_counter()
    try:
        result = post_json(f"{server_url}/ask", payload, timeout=130)
        if result["request_id"] != request_id or result["mode"] != mode:
            raise ValueError("Response request_id or mode did not match the request.")
        # "similarity" is optional: baseline responses do not include it.
        record.update({field: result.get(field) if field == "similarity" else result[field] for field in RESULT_FIELDS})
        answer = result.get("answer")
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        record["error"] = f"HTTP {exc.code}: {detail}"
    except (URLError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        record["error"] = str(exc) or type(exc).__name__

    record["latency_ms"] = round((perf_counter() - start) * 1000, 2)
    return record, answer


def main():
    parser = argparse.ArgumentParser(description="Replay a baseline workload in CSV order.")
    parser.add_argument("--mode", required=True, choices=("no_cache", "exact_match", "semantic_cache"))
    parser.add_argument("--workload", required=True, type=Path, help="Input request CSV")
    parser.add_argument("--out", required=True, type=Path, help="Output JSONL log")
    parser.add_argument("--server-url", default="http://127.0.0.1:8000")
    parser.add_argument("--answers-out", type=Path, default=None,
                        help="Optional separate JSONL file with request_id, prompt and answer text (for answer review)")
    args = parser.parse_args()

    if args.out.resolve() == args.workload.resolve():
        parser.error("--out must be different from --workload")

    try:
        rows = read_workload(args.workload)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))

    server_url = args.server_url.rstrip("/")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    partial_path = args.out.with_suffix(args.out.suffix + ".partial")
    previous_pair_id = None
    failures = 0

    answers_file = args.answers_out.open("w", encoding="utf-8") if args.answers_out else None
    with partial_path.open("w", encoding="utf-8") as log:
        for index, row in enumerate(rows, start=1):
            pair_id = row["pair_id"]
            if pair_id != previous_pair_id:
                reset_cache(server_url, row["request_id"])
                previous_pair_id = pair_id

            record, answer = run_request(server_url, row, args.mode)
            log.write(json.dumps(record) + "\n")
            if answers_file:
                answers_file.write(json.dumps({"request_id": row["request_id"], "prompt": row["prompt"], "answer": answer}) + "\n")

            status = "ok"
            if record["error"]:
                failures += 1
                status = "failed"
            print(f"{index}/{len(rows)} {row['request_id']} {status}", flush=True)

    if answers_file:
        answers_file.close()
    partial_path.replace(args.out)
    print(f"Wrote {len(rows)} records to {args.out} ({failures} failed).")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())