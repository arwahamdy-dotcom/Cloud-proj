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
# Fake `az` and `aws` that only record what they were asked to upload.
for tool in az aws; do
  cat > "$WORK/bin/$tool" <<EOF
#!/usr/bin/env bash
echo "\$@" >> "$WORK/${tool}_calls.txt"
EOF
  chmod +x "$WORK/bin/$tool"
done
export PATH="$WORK/bin:$PATH"
UPLOADS="$WORK/az_calls.txt"
BLOB_URI="https://dryrunaccount.blob.core.windows.net/dry-run-container/semantic_cache.jsonl"

printf 'import sys\nsys.exit(3)\n' > "$WORK/die.py"; printf 'import time\ntime.sleep(60)\n' > "$WORK/sleep.py"
export WORKLOAD=data/v1/requests_dev.csv EVAL=data/v1/eval_dev.jsonl PORT=8300
STUB="python scripts/serve_stub_llm.py --port $PORT"
PASS=0; FAIL=0
check() { if [ "$2" = "yes" ]; then echo "  PASS: $1"; PASS=$((PASS+1)); else echo "  FAIL: $1"; FAIL=$((FAIL+1)); fi; }
exists() { [ -e "$1" ] && echo yes || echo no; }
run() { bash scripts/run_final_semantic.sh azure swedencentral Standard_D2s_v5 "$BLOB_URI" > "$1" 2>&1; }

echo "== A. happy path on Azure (fake LLM, fake az)"
export LOG_DIR="$WORK/a" SERVER_CMD="$STUB"
run "$WORK/a.out"; CODE=$?
check "exit code 0" "$([ $CODE -eq 0 ] && echo yes || echo no)"
check "log written" "$(exists "$WORK/a/semantic_cache.jsonl")"
check "metadata written" "$(exists "$WORK/a/semantic_cache_metadata.json")"
check "log has 24 records" "$([ "$(wc -l < "$WORK/a/semantic_cache.jsonl")" = "24" ] && echo yes || echo no)"
check "two blob uploads" "$([ "$(wc -l < "$UPLOADS" 2>/dev/null)" = "2" ] && echo yes || echo no)"
check "upload uses the managed identity (--auth-mode login), no --overwrite" "$(grep -q -- '--auth-mode login' "$UPLOADS" && ! grep -q -- '--overwrite' "$UPLOADS" && echo yes || echo no)"
check "upload names are right" "$(grep -q -- '--name semantic_cache.jsonl' "$UPLOADS" && grep -q -- '--name semantic_cache_metadata.json' "$UPLOADS" && grep -q -- '--account-name dryrunaccount --container-name dry-run-container' "$UPLOADS" && echo yes || echo no)"
check "metadata says Azure, region, size" "$(grep -q '"cloud_provider": "azure"' "$WORK/a/semantic_cache_metadata.json" && grep -q '"region": "swedencentral"' "$WORK/a/semantic_cache_metadata.json" && grep -q '"vm_size": "Standard_D2s_v5"' "$WORK/a/semantic_cache_metadata.json" && grep -q '"execution_environment": "Azure VM"' "$WORK/a/semantic_cache_metadata.json" && echo yes || echo no)"

echo "== B. refuses to overwrite an existing log"
rm -f "$UPLOADS"
run "$WORK/b.out"; CODE=$?
check "exit code not 0" "$([ $CODE -ne 0 ] && echo yes || echo no)"
check "no upload" "$([ -e "$UPLOADS" ] && echo no || echo yes)"

echo "== C. backend stops during start-up"
export LOG_DIR="$WORK/c" SERVER_CMD="python $WORK/die.py"
run "$WORK/c.out"; CODE=$?
check "exit code not 0" "$([ $CODE -ne 0 ] && echo yes || echo no)"
check "no log, no metadata" "$([ -e "$WORK/c/semantic_cache.jsonl" ] || [ -e "$WORK/c/semantic_cache_metadata.json" ] && echo no || echo yes)"
check "no upload" "$([ -e "$UPLOADS" ] && echo no || echo yes)"

echo "== D. backend alive but never ready"
export LOG_DIR="$WORK/d" SERVER_CMD="python $WORK/sleep.py" READY_TRIES=2
run "$WORK/d.out"; CODE=$?
unset READY_TRIES
check "exit code not 0" "$([ $CODE -ne 0 ] && echo yes || echo no)"
check "message says not ready" "$(grep -q 'did not become ready' "$WORK/d.out" && echo yes || echo no)"
check "no upload" "$([ -e "$UPLOADS" ] && echo no || echo yes)"

echo "== E. backend uses another threshold than the config"
export LOG_DIR="$WORK/e" SERVER_CMD="env SEMANTIC_THRESHOLD=0.5 $STUB"
# the script unsets SEMANTIC_THRESHOLD, so set it inside the server command line itself
run "$WORK/e.out"; CODE=$?
check "exit code not 0" "$([ $CODE -ne 0 ] && echo yes || echo no)"
check "message names the config mismatch" "$(grep -q 'differs from config' "$WORK/e.out" && echo yes || echo no)"
check "no log, no metadata" "$([ -e "$WORK/e/semantic_cache.jsonl" ] || [ -e "$WORK/e/semantic_cache_metadata.json" ] && echo no || echo yes)"
check "no upload" "$([ -e "$UPLOADS" ] && echo no || echo yes)"

echo "== F. runner reports failed requests (real app, Ollama NOT running -> HTTP 502)"
if curl -fsS http://127.0.0.1:11434/api/tags > /dev/null 2>&1; then
  echo "  SKIPPED: Ollama is running here, so requests would succeed. Stop Ollama to run this case."
else
  export LOG_DIR="$WORK/f" SERVER_CMD="python -m uvicorn app:app --host 127.0.0.1 --port $PORT"
  run "$WORK/f.out"; CODE=$?
  check "exit code not 0" "$([ $CODE -ne 0 ] && echo yes || echo no)"
  check "message says failed requests" "$(grep -q 'failed requests' "$WORK/f.out" && echo yes || echo no)"
  check "no metadata" "$([ -e "$WORK/f/semantic_cache_metadata.json" ] && echo no || echo yes)"
  check "no upload" "$([ -e "$UPLOADS" ] && echo no || echo yes)"
fi

echo "== G. another backend already runs on the port (for example the systemd service)"
export LOG_DIR="$WORK/g" SERVER_CMD="$STUB"
python scripts/serve_stub_llm.py --port $PORT > "$WORK/g_other_server.txt" 2>&1 &
OTHER_PID=$!
for i in $(seq 1 60); do curl -fsS "http://127.0.0.1:$PORT/semantic/info" > /dev/null 2>&1 && break; sleep 2; done
run "$WORK/g.out"; CODE=$?
kill $OTHER_PID 2>/dev/null; wait $OTHER_PID 2>/dev/null
check "exit code not 0" "$([ $CODE -ne 0 ] && echo yes || echo no)"
check "message says a backend is already running" "$(grep -q 'already running on port' "$WORK/g.out" && echo yes || echo no)"
check "no log, no upload" "$([ -e "$WORK/g/semantic_cache.jsonl" ] || [ -e "$UPLOADS" ] && echo no || echo yes)"

echo "== H. unknown cloud provider"
export LOG_DIR="$WORK/h" SERVER_CMD="$STUB"
bash scripts/run_final_semantic.sh gcp somewhere small > "$WORK/h.out" 2>&1; CODE=$?
check "exit code not 0" "$([ $CODE -ne 0 ] && echo yes || echo no)"

echo "== I. tracked file changed since the commit (not one Git commit)"
COPY="$WORK/repo_copy"
mkdir -p "$COPY"
tar --exclude=.venv --exclude=__pycache__ --exclude=.git --exclude=.pytest_cache -cf - . | tar -xf - -C "$COPY"
( cd "$COPY" && git init -q && git -c user.name=dry -c user.email=dry@example.com add -A && git -c user.name=dry -c user.email=dry@example.com commit -q -m dry \
  && echo "# local edit" >> app.py ) > /dev/null 2>&1
export LOG_DIR="$WORK/i" SERVER_CMD="$STUB"
( cd "$COPY" && bash scripts/run_final_semantic.sh azure swedencentral Standard_D2s_v5 "$BLOB_URI" ) > "$WORK/i.out" 2>&1; CODE=$?
check "exit code not 0" "$([ $CODE -ne 0 ] && echo yes || echo no)"
check "message says uncommitted changes" "$(grep -q 'uncommitted changes' "$WORK/i.out" && echo yes || echo no)"
check "no log, no upload" "$([ -e "$WORK/i/semantic_cache.jsonl" ] || [ -e "$UPLOADS" ] && echo no || echo yes)"

echo
echo "Result: $PASS passed, $FAIL failed (temp files in $WORK)"
[ "$FAIL" -eq 0 ]
