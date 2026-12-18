#!/usr/bin/env bash
# Dry run of scripts/run_final_semantic.sh with the 24-request DEV workload and a fake LLM.
# It proves the script logic (fail-fast, no metadata/upload after a failure); it is NOT a final run
# and its numbers must never be reported as results.
#
#   bash tests/dry_run_final_script.sh          (run from the repository root, `python` must have the requirements)
set -u
ROOT="$(pwd)"
WORK="$(mktemp -d)"
mkdir -p "$WORK/bin"
# Fake `aws` that only records what it was asked to upload.
cat > "$WORK/bin/aws" <<EOF
#!/usr/bin/env bash
echo "\$@" >> "$WORK/aws_calls.txt"
EOF
chmod +x "$WORK/bin/aws"
export PATH="$WORK/bin:$PATH"

printf 'import sys\nsys.exit(3)\n' > "$WORK/die.py"; printf 'import time\ntime.sleep(60)\n' > "$WORK/sleep.py"
export WORKLOAD=data/v1/requests_dev.csv EVAL=data/v1/eval_dev.jsonl PORT=8300
STUB="python scripts/serve_stub_llm.py --port $PORT"
PASS=0; FAIL=0
check() { if [ "$2" = "yes" ]; then echo "  PASS: $1"; PASS=$((PASS+1)); else echo "  FAIL: $1"; FAIL=$((FAIL+1)); fi; }
exists() { [ -e "$1" ] && echo yes || echo no; }

echo "== A. happy path (fake LLM, fake aws)"
export LOG_DIR="$WORK/a" SERVER_CMD="$STUB"
bash scripts/run_final_semantic.sh eu-west-1 t3.large s3://dry-run-bucket/logs/semantic_cache.jsonl > "$WORK/a.out" 2>&1; CODE=$?
check "exit code 0" "$([ $CODE -eq 0 ] && echo yes || echo no)"
check "log written" "$(exists "$WORK/a/semantic_cache.jsonl")"
check "metadata written" "$(exists "$WORK/a/semantic_cache_metadata.json")"
check "two S3 uploads" "$([ "$(wc -l < "$WORK/aws_calls.txt" 2>/dev/null)" = "2" ] && echo yes || echo no)"
check "log has 24 records" "$([ "$(wc -l < "$WORK/a/semantic_cache.jsonl")" = "24" ] && echo yes || echo no)"

echo "== B. refuses to overwrite an existing log"
rm -f "$WORK/aws_calls.txt"
bash scripts/run_final_semantic.sh eu-west-1 t3.large s3://dry-run-bucket/logs/semantic_cache.jsonl > "$WORK/b.out" 2>&1; CODE=$?
check "exit code not 0" "$([ $CODE -ne 0 ] && echo yes || echo no)"
check "no upload" "$([ -e "$WORK/aws_calls.txt" ] && echo no || echo yes)"

echo "== C. backend stops during start-up"
export LOG_DIR="$WORK/c" SERVER_CMD="python $WORK/die.py"
bash scripts/run_final_semantic.sh eu-west-1 t3.large s3://dry-run-bucket/logs/semantic_cache.jsonl > "$WORK/c.out" 2>&1; CODE=$?
check "exit code not 0" "$([ $CODE -ne 0 ] && echo yes || echo no)"
check "no log, no metadata" "$([ -e "$WORK/c/semantic_cache.jsonl" ] || [ -e "$WORK/c/semantic_cache_metadata.json" ] && echo no || echo yes)"
check "no upload" "$([ -e "$WORK/aws_calls.txt" ] && echo no || echo yes)"

echo "== D. backend alive but never ready"
export LOG_DIR="$WORK/d" SERVER_CMD="python $WORK/sleep.py" READY_TRIES=2
bash scripts/run_final_semantic.sh eu-west-1 t3.large s3://dry-run-bucket/logs/semantic_cache.jsonl > "$WORK/d.out" 2>&1; CODE=$?
unset READY_TRIES
check "exit code not 0" "$([ $CODE -ne 0 ] && echo yes || echo no)"
check "message says not ready" "$(grep -q 'did not become ready' "$WORK/d.out" && echo yes || echo no)"
check "no upload" "$([ -e "$WORK/aws_calls.txt" ] && echo no || echo yes)"

echo "== E. backend uses another threshold than the config"
export LOG_DIR="$WORK/e" SERVER_CMD="env SEMANTIC_THRESHOLD=0.5 $STUB"
# the script unsets SEMANTIC_THRESHOLD, so set it inside the server command line itself
bash scripts/run_final_semantic.sh eu-west-1 t3.large s3://dry-run-bucket/logs/semantic_cache.jsonl > "$WORK/e.out" 2>&1; CODE=$?
check "exit code not 0" "$([ $CODE -ne 0 ] && echo yes || echo no)"
check "message names the config mismatch" "$(grep -q 'differs from config' "$WORK/e.out" && echo yes || echo no)"
check "no log, no metadata" "$([ -e "$WORK/e/semantic_cache.jsonl" ] || [ -e "$WORK/e/semantic_cache_metadata.json" ] && echo no || echo yes)"
check "no upload" "$([ -e "$WORK/aws_calls.txt" ] && echo no || echo yes)"

echo "== F. runner reports failed requests (real app, Ollama NOT running -> HTTP 502)"
if curl -fsS http://127.0.0.1:11434/api/tags > /dev/null 2>&1; then
  echo "  SKIPPED: Ollama is running here, so requests would succeed. Stop Ollama to run this case."
else
  export LOG_DIR="$WORK/f" SERVER_CMD="python -m uvicorn app:app --host 127.0.0.1 --port $PORT"
  bash scripts/run_final_semantic.sh eu-west-1 t3.large s3://dry-run-bucket/logs/semantic_cache.jsonl > "$WORK/f.out" 2>&1; CODE=$?
  check "exit code not 0" "$([ $CODE -ne 0 ] && echo yes || echo no)"
  check "message says failed requests" "$(grep -q 'failed requests' "$WORK/f.out" && echo yes || echo no)"
  check "no metadata" "$([ -e "$WORK/f/semantic_cache_metadata.json" ] && echo no || echo yes)"
  check "no upload" "$([ -e "$WORK/aws_calls.txt" ] && echo no || echo yes)"
fi

echo
echo "Result: $PASS passed, $FAIL failed (temp files in $WORK)"
[ "$FAIL" -eq 0 ]
