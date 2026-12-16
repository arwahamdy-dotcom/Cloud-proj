#!/usr/bin/env bash
# Role 3 - FINAL semantic_cache run on the shared EC2 machine (Linux).
# Run this ON the EC2 instance, from the repository root, AFTER Role 4 confirmed that
# Ollama + qwen2.5:1.5b work there and the team approved the final test CSV.
#
#   bash scripts/run_final_semantic.sh <aws-region> <instance-type> [s3-uri-for-log]
#
# It does NOT change the threshold: the frozen value 0.96 is read from the code default
# (config/semantic_config.json). Do not edit it after looking at held-out results.
set -euo pipefail

REGION="${1:?aws region, e.g. eu-west-1}"
INSTANCE_TYPE="${2:?instance type, e.g. t3.large}"
S3_URI="${3:-}"
WORKLOAD="data/v1/requests_test.csv"   # must be the SAME file Role 2 used for the baselines
EVAL="data/v1/eval_test.jsonl"
PORT=8000
STARTED=$(date -u +%Y-%m-%dT%H:%M:%SZ)

# 1. Start the backend (one worker, so one shared cache). SEMANTIC_THRESHOLD is NOT set on purpose.
unset SEMANTIC_THRESHOLD
python -m uvicorn app:app --host 127.0.0.1 --port "$PORT" > logs_uvicorn_semantic.txt 2>&1 &
SERVER_PID=$!
trap 'kill $SERVER_PID 2>/dev/null || true' EXIT

# 2. Wait until it is ready (loading the embedding model takes some seconds).
for i in $(seq 1 120); do
  curl -fsS "http://127.0.0.1:$PORT/semantic/info" && break || sleep 2
done
echo

# 3. Run the shared runner (it resets the cache before the first request and between pairs).
mkdir -p logs
python scripts/run_dev.py --mode semantic_cache --workload "$WORKLOAD" \
  --out logs/semantic_cache.jsonl --answers-out logs/semantic_cache.answers.jsonl \
  --server-url "http://127.0.0.1:$PORT" || echo "Runner reported failed requests - check the log"
FINISHED=$(date -u +%Y-%m-%dT%H:%M:%SZ)

# 4. Metadata (real values only).
python scripts/make_run_metadata.py --log logs/semantic_cache.jsonl --workload "$WORKLOAD" --eval "$EVAL" \
  --started "$STARTED" --finished "$FINISHED" --environment "AWS EC2" \
  --aws-region "$REGION" --instance-type "$INSTANCE_TYPE" ${S3_URI:+--s3-uri "$S3_URI"} \
  --server-url "http://127.0.0.1:$PORT" --out logs/semantic_cache_metadata.json

# 5. Optional upload (needs the EC2 role from Role 4).
if [ -n "$S3_URI" ]; then
  aws s3 cp logs/semantic_cache.jsonl "$S3_URI"
  aws s3 cp logs/semantic_cache_metadata.json "${S3_URI%/*}/semantic_cache_metadata.json"
fi
echo "Done. Send logs/semantic_cache.jsonl and logs/semantic_cache_metadata.json to Role 1."
