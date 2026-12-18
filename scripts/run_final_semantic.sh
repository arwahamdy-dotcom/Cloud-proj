#!/usr/bin/env bash
# Role 3 - FINAL semantic_cache run on the shared EC2 machine (Linux).
# Run this ON the EC2 instance, from the repository root, AFTER Role 4 confirmed that
# Ollama + qwen2.5:1.5b work there. The final test file is data/v1/requests_test.csv
# (600 requests): the 400-request validation file was already used to choose the threshold.
#
#   bash scripts/run_final_semantic.sh <aws-region> <instance-type> [s3-uri-for-log]
#
# It does NOT change the threshold: the frozen value 0.96 and the embedding revision are
# the code defaults and are checked against config/semantic_config.json before the run.
# Do not edit them after looking at held-out results.
#
# The script STOPS with a non-zero exit code if: the backend does not become ready, the
# loaded model/threshold differ from the config, the runner reports any failed request,
# or the log is not complete (600 records, no failed/missing/duplicate ids, workload order).
# Metadata is written and the S3 upload happens only after all of that succeeded.
set -euo pipefail

REGION="${1:?aws region, e.g. eu-west-1}"
INSTANCE_TYPE="${2:?instance type, e.g. t3.large}"
S3_URI="${3:-}"

# The next variables (and READY_TRIES) only exist so the script itself can be dry-run with a small
# workload and a fake LLM (see docs/ROLE3_README.md). For the real run leave them unset.
WORKLOAD="${WORKLOAD:-data/v1/requests_test.csv}"   # must be the SAME file Role 2 used for the baselines
EVAL="${EVAL:-data/v1/eval_test.jsonl}"
PORT="${PORT:-8000}"
LOG_DIR="${LOG_DIR:-logs}"
SERVER_CMD="${SERVER_CMD:-python -m uvicorn app:app --host 127.0.0.1 --port $PORT}"

LOG="$LOG_DIR/semantic_cache.jsonl"
ANSWERS="$LOG_DIR/semantic_cache.answers.jsonl"
METADATA="$LOG_DIR/semantic_cache_metadata.json"
UVICORN_LOG="$LOG_DIR/uvicorn_semantic.txt"
SERVER_URL="http://127.0.0.1:$PORT"

fail() { echo "FINAL RUN FAILED: $*" >&2; exit 1; }

[ -f "$WORKLOAD" ] || fail "workload file not found: $WORKLOAD"
[ -f "$EVAL" ] || fail "eval file not found: $EVAL"
[ -f config/semantic_config.json ] || fail "config/semantic_config.json not found (run from the repository root)"

mkdir -p "$LOG_DIR"
# Never mix a new run with old evidence.
for f in "$LOG" "$ANSWERS" "$METADATA"; do
  [ ! -e "$f" ] || fail "$f already exists. Move or rename it first, then run again."
done

# 1. Start the backend (one worker, so one shared cache). SEMANTIC_THRESHOLD and
#    EMBEDDING_REVISION are NOT set on purpose: the frozen code defaults are used.
unset SEMANTIC_THRESHOLD EMBEDDING_REVISION
$SERVER_CMD > "$UVICORN_LOG" 2>&1 &
SERVER_PID=$!
trap 'kill $SERVER_PID 2>/dev/null || true' EXIT

# 2. Wait until it is ready (loading the embedding model takes some seconds). Give up after ~4 minutes.
READY=0
for i in $(seq 1 "${READY_TRIES:-120}"); do
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then
    fail "the backend stopped during start-up, see $UVICORN_LOG"
  fi
  if curl -fsS "$SERVER_URL/semantic/info" > /dev/null 2>&1; then
    READY=1
    break
  fi
  sleep 2
done
[ "$READY" -eq 1 ] || fail "the backend did not become ready, see $UVICORN_LOG"

# 3. The loaded embedding model, REVISION and the threshold must equal the frozen config.
python scripts/check_semantic_info.py --server-url "$SERVER_URL" || fail "backend configuration differs from config/semantic_config.json"

# 4. Run the shared runner (it resets the cache before the first request and between pairs).
#    It exits with 1 if any request failed.
STARTED=$(date -u +%Y-%m-%dT%H:%M:%SZ)
python scripts/run_dev.py --mode semantic_cache --workload "$WORKLOAD" \
  --out "$LOG" --answers-out "$ANSWERS" --server-url "$SERVER_URL" \
  || fail "the runner reported failed requests; no metadata was written and nothing was uploaded"
FINISHED=$(date -u +%Y-%m-%dT%H:%M:%SZ)

# 5. Metadata (real values only). This step also checks that the log is complete:
#    all expected records, no failed/missing/duplicate ids, workload order. It refuses otherwise.
python scripts/make_run_metadata.py --log "$LOG" --workload "$WORKLOAD" --eval "$EVAL" \
  --started "$STARTED" --finished "$FINISHED" --environment "AWS EC2" \
  --aws-region "$REGION" --instance-type "$INSTANCE_TYPE" ${S3_URI:+--s3-uri "$S3_URI"} \
  --server-url "$SERVER_URL" --out "$METADATA" \
  || fail "the log is incomplete or the metadata could not be written; nothing was uploaded"

# 6. Optional upload (needs the EC2 role from Role 4). A failed upload also stops the script.
if [ -n "$S3_URI" ]; then
  command -v aws > /dev/null || fail "aws CLI not found, nothing was uploaded"
  aws s3 cp "$LOG" "$S3_URI" || fail "S3 upload of the log failed"
  aws s3 cp "$METADATA" "${S3_URI%/*}/semantic_cache_metadata.json" || fail "S3 upload of the metadata failed"
fi
echo "Done. Send $LOG and $METADATA to Role 1."
