# Role 3 - Semantic Cache and Validation (beginner guide)

This guide shows how to install, run, test, validate and demo the **semantic_cache** mode.
Windows PowerShell commands are for your laptop. Linux commands are for the shared cloud VM. **The team deployed on Azure (Ubuntu VM `vm-semantic-cache`, approved by the instructor); where this guide says AWS / EC2 / S3 / `.pem`, read Azure VM / Azure Blob Storage / SSH key. The step-by-step for the Azure VM is `docs/ROLE3_AZURE_RUNBOOK.md`.**
Every step says **where** to run it, **what** it does, **what success looks like** and **what to check if it fails**.

> **Honest status (read first).**
> * Real Qwen (Ollama, `qwen2.5:1.5b`) was installed on the dev laptop (on drive D:) after the first round. With it: the real-Ollama pytest passed, and the 24-request dev workload ran for all three modes with real answers (`logs/dev_real/`, `results/dev_real/`, 0 failed).
> * The 10-threshold validation sweep (`logs/validation/`) used a **stub LLM** (fake answers) because real Qwen on this CPU-only laptop takes about 20-30 s per call. That is valid for hit/miss decisions (they depend only on embeddings) but **not** for latency, tokens or answer quality. Frozen threshold 0.96 was then re-run with real Qwen on all 400 validation requests (`results/validation_real/`, 400/400, 0 failed, about 2.3 hours): same 69 hits / 66 correct / 3 wrong, with real tokens (102,142) and latency (cache hit median 29 ms, miss median 23 s, local laptop, not AWS).
> * The final held-out run (600 requests, on the Azure VM) has **not** been executed. See `docs/ROLE3_TRACEABILITY.md` for the full status.

---------------------------------------------------------------------------

## 1. Three ideas in simple words

* **Embedding** - a list of numbers (a vector) that represents the meaning of a sentence. Two questions with the same meaning get similar vectors.
* **Cosine similarity** - a score between -1 and 1 that tells how close two vectors point in the same direction. `1.0` = same meaning/text, near `0` = unrelated. Formula: `cos(a,b) = (a . b) / (|a| * |b|)`.
* **Threshold** - the minimum similarity needed to reuse a cached answer. Rule: **similarity >= threshold -> cache hit**, otherwise miss.

Two different models are used and they must not be confused:

| | Embedding model (Role 3) | Answer model (Role 2) |
|---|---|---|
| Name | `sentence-transformers/all-MiniLM-L6-v2` | `qwen2.5:1.5b` via Ollama |
| Job | Turns a question into a vector to measure similarity | Writes the answer text |
| Size | ~22M parameters, ~90 MB | ~1.5B parameters |
| When used | On every `semantic_cache` request | Only on a miss (and in baselines) |

Why MiniLM: it is small and fast on CPU, free (no paid API), trained for English sentence similarity (QQP is English questions), and works with the installed Python/torch. Measured on the dev laptop (12 CPU threads): model load about 12 s, about 16 ms per question (median), about 0.5 GB process memory. **Not yet measured on the cloud VM.**

---------------------------------------------------------------------------

## 2. Repository map

| Path | Owner | Purpose |
|---|---|---|
| `app.py` | Role 2 (+Role 3 edits) | FastAPI: `POST /ask`, `POST /cache/reset`, new `GET /semantic/info` |
| `semantic_cache.py` | **Role 3 (new)** | Embedding model loading, cosine similarity, the cache list, threshold validation |
| `scripts/run_dev.py` | Role 2 (+Role 3 edits) | Shared runner: now supports `semantic_cache`, logs `similarity`, optional `--answers-out` |
| `scripts/score.py` | Role 1 | Scoring (**not modified**) |
| `scripts/run_validation.py` | **Role 3 (new)** | Runs one log per threshold + metadata + scoring |
| `scripts/make_threshold_table.py` | **Role 3 (new)** | Threshold comparison table + trade-off graph (reads Role 1 output) |
| `scripts/error_analysis.py` | **Role 3 (new)** | Writes `docs/ROLE3_ERROR_ANALYSIS.md` from scoring output |
| `scripts/serve_stub_llm.py` | **Role 3 (new)** | Backend with a FAKE LLM (only for decision-only validation/tests) |
| `scripts/make_run_metadata.py` | **Role 3 (new)** | Writes the run metadata JSON |
| `scripts/run_final_semantic.sh` | **Role 3 (new)** | One command for the final run on EC2 |
| `scripts/demo_semantic.py` | **Role 3 (new)** | Live demo (3 scenarios) |
| `tests/` | **Role 3 (new)** | pytest tests (mocked LLM) + a real-Ollama test that skips if Ollama is off |
| `config/semantic_config.json` | **Role 3 (new)** | Frozen threshold + embedding model record |
| `logs/validation/` | **Role 3 (new)** | One raw log + `.meta.json` per threshold |
| `results/validation/` | **Role 3 (new)** | Role 1 scoring output + comparison table + graphs |
| `logs/dev/`, `results/dev/` | **Role 3 (new)** | 24-request dev logs (stub LLM) and scores |
| `docs/ROLE3_*.md` | **Role 3 (new)** | Report, demo guide, handoff, traceability, GitHub, error analysis |

---------------------------------------------------------------------------

## 3. Install (Windows PowerShell, from the repository folder)

**3.1 Virtual environment** - keeps packages for this project separate.
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
Success: the prompt starts with `(.venv)`. If scripts are blocked: `Set-ExecutionPolicy -Scope Process Bypass`.

**3.2 Dependencies**
```powershell
python -m pip install -r requirements.txt
```
Success: ends with "Successfully installed ...". Tested versions: Python 3.11.9, sentence-transformers 5.5.1, torch 2.12.0, transformers 5.9.0, fastapi 0.168.0, uvicorn 0.56.0.
If it fails: "No space left on device" -> free disk space (torch is large); an SSL certificate error is usually a company proxy -> try `python -m pip install --use-feature=truststore ...`.

**3.3 Embedding model** - downloads automatically the first time the server starts (about 90 MB from Hugging Face). To download it now:
```powershell
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"
```
Success: no error. Change the model with `$env:EMBEDDING_MODEL="..."`, pin a revision with `$env:EMBEDDING_REVISION="<commit hash>"`. Tested revision: `c9745ed1d9f207416be6d2e6f8de32d1f16199bf`. **Do not change the model after validation** (validation and final run must use the same one). No internet later? Set `$env:HF_HUB_OFFLINE="1"`.

**3.4 Ollama + Qwen (only needed for real answers)** - install from https://ollama.com/download, then:
```powershell
ollama pull qwen2.5:1.5b
ollama list
```
**Low disk space on C:?** Use the portable build instead (this is what was done here): download `ollama-windows-amd64.zip` (about 1.7 GB) from https://github.com/ollama/ollama/releases, extract it to `D:\ollama\bin`, then:
```powershell
$env:OLLAMA_MODELS = "D:\ollama_models"          # models are stored here instead of C:
Start-Process D:\ollama\bin\ollama.exe -ArgumentList serve -WindowStyle Hidden
D:\ollama\bin\ollama.exe pull qwen2.5:1.5b
```
(Set `OLLAMA_MODELS` again in every new terminal that starts `ollama serve`.)
Success: `qwen2.5:1.5b` is listed (about 986 MB). If the API later says "Could not get a response from Ollama" -> Ollama is not running (open the Ollama app) or the model is not pulled.

---------------------------------------------------------------------------

## 4. Configure the threshold

The threshold comes from the environment variable `SEMANTIC_THRESHOLD`. If it is not set, the frozen default (**0.96**) is used. Valid values: greater than 0 and at most 1; anything else stops the server at start-up with a clear message.
```powershell
$env:SEMANTIC_THRESHOLD = "0.90"     # only for experiments; unset it for the frozen value:
Remove-Item Env:SEMANTIC_THRESHOLD
```
```bash
export SEMANTIC_THRESHOLD=0.90   # Linux;   unset SEMANTIC_THRESHOLD   -> frozen default
```

## 5. Start the API and test it

**Terminal 1 (laptop):**
```powershell
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```
Success: "Application startup complete" (loading the embedding model takes about 10 s). If you see `WARNING: embedding model could not be loaded`, semantic requests will fail with "Embedding failed" - fix the model download (step 3.3).

**Terminal 2:**
```powershell
Invoke-RestMethod http://127.0.0.1:8000/semantic/info
```
Success: shows `embedding_model`, `embedding_revision`, `threshold`, `answer_model`, `semantic_entries`.

```powershell
$body = '{"request_id":"semantic-001","prompt":"What is cloud computing?","mode":"semantic_cache"}'
Invoke-RestMethod -Method Post http://127.0.0.1:8000/ask -ContentType "application/json" -Body $body
```
Success: `cache_hit False`, `llm_called True`, `similarity` empty (cache was empty), a real Qwen answer. Send a paraphrase with a new id (`semantic-002`, `"What's cloud computing?"`) and you should get `cache_hit True`, `matched_request_id semantic-001`, `llm_called False`, a similarity.
On Linux/EC2 use curl:
```bash
curl -fsS http://127.0.0.1:8000/ask -H 'Content-Type: application/json' \
  -d '{"request_id":"semantic-001","prompt":"What is cloud computing?","mode":"semantic_cache"}'
```

**Reset the cache** (clears BOTH exact and semantic caches):
```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8000/cache/reset
```
Success: `reset True`. Then `/semantic/info` shows `semantic_entries 0`.

## 6. Run the 24-request dev workload (needs the server from step 5 running)
```powershell
python scripts/run_dev.py --mode semantic_cache --workload data/v1/requests_dev.csv --out logs/dev/dev_semantic_cache.jsonl --server-url http://127.0.0.1:8000
python scripts/score.py --eval data/v1/eval_dev.jsonl --requests data/v1/requests_dev.csv --run semantic_cache=logs/dev/dev_semantic_cache.jsonl --out results/dev
```
Success: "Wrote 24 records ... (0 failed)" and a table with `Missing / failed 0 / 0`. Add `--answers-out logs/dev/answers.jsonl` to save answer text separately. The runner resets the cache before the first request and whenever `pair_id` changes.

## 7. Run the automated tests (no server needed)
```powershell
python -m pytest tests -v -rs
python fixture/test_score.py
```
Success: `40 passed, 1 skipped` and `fixture test passed` when Ollama is off. The skipped test is the real-Ollama test: it runs only when Ollama is running (then `41 passed`; it takes about 100 s because Qwen loads and answers on CPU). Skipped = **not executed**, not passed. Both situations were observed here: 40 passed + 1 skipped, and the real test alone passed once Ollama was running.

## 8. Threshold validation (400-request validation workload only)

Never use `requests_test.csv` for this. With Ollama running (real answers; slow, 400 requests x thresholds):
```powershell
python scripts/run_validation.py --llm ollama
```
Without Ollama (fake answers; decisions only - what was actually done for the table in the report):
```powershell
python scripts/run_validation.py --llm stub --thresholds 0.70 0.75 0.80 0.85 0.90 0.92 0.95 0.96 0.97 0.98
python scripts/make_threshold_table.py --results results/validation --note "STUB LLM: latency/tokens not meaningful"
```
What it does per threshold: starts a fresh server (empty cache), runs the shared runner, checks record count/failed/missing/duplicates, saves `logs/validation/val_tXXX.jsonl` + `.meta.json`, then calls Role 1's `score.py`. Success: every line says `records 400/400, failed 0, missing 0, duplicates 0`. Results: `results/validation/threshold_comparison.md` (+ `.csv`), `fig_threshold_tradeoff.png`, Role 1's `results_table.md` and `fig_*.png`.
If the server does not start: check that port 8100 is free and the model loads (step 3.3).

## 9. Freeze the threshold

Rule used (documented before freezing): keep thresholds with **wrong hits <= 5% of hits**, then pick the one with the **most correct hits**. Result: **0.96**. It is recorded in `config/semantic_config.json` and as `DEFAULT_THRESHOLD` in `semantic_cache.py` (a test checks they match). Role 1 must confirm. **Do not change it after looking at held-out results.**

## 10. Connect to the shared cloud VM (Linux, needs Role 4; Azure: see ROLE3_AZURE_RUNBOOK.md)

You need from Role 4: the EC2 public IP/DNS, the user name (often `ec2-user` or `ubuntu`), the `.pem` key file, the region, the instance type, the S3 paths. **Never put the `.pem` file or AWS keys in Git.**
```powershell
ssh -i C:\path\to\key.pem ec2-user@<EC2-IP>
```
Success: a Linux prompt. If "permission denied" -> wrong user name or key; if it hangs -> the EC2 security group does not allow SSH from your IP (ask Role 4).

On EC2, in the repository folder (same commit as Role 2's baseline runs - ask Role 4/2 for the commit hash):
```bash
git fetch && git checkout <the-reviewed-commit>
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt          # for a CPU-only server you can first run: pip install torch --index-url https://download.pytorch.org/whl/cpu
ollama list                              # qwen2.5:1.5b must be listed (Role 4 installs it)
```
Verify the API (Linux):
```bash
python -m uvicorn app:app --host 127.0.0.1 --port 8000 &   # wait ~15 s
curl -fsS http://127.0.0.1:8000/semantic/info
```
Success: JSON with `"threshold": 0.96` and the answer model.

## 11. Final semantic run on the cloud VM (Azure; AWS also supported by the script) - NOT executed yet

Prerequisites: the final file is `data/v1/requests_test.csv` (600 requests; decision recorded in `docs/ROLE3_TRACEABILITY.md` section 2), Role 2 uses the same file, same commit, same instance, Ollama/Qwen works. The output files must not exist yet (the script refuses to overwrite old evidence; move them first).
```bash
bash scripts/run_final_semantic.sh azure swedencentral Standard_D2s_v5 https://semanticcachedata2026.blob.core.windows.net/semantic-cache-logs/semantic_cache.jsonl
# (AWS: bash scripts/run_final_semantic.sh aws <region> <instance-type> s3://<bucket>/<path>/semantic_cache.jsonl)
```
(the upload argument is optional; an Azure blob URL uses the VM managed identity through `az`, no keys). Stop the `semantic-cache-api` service first (`sudo systemctl stop semantic-cache-api`): the script refuses to run if another backend already answers on port 8000, and it also refuses if tracked files differ from the Git commit. It starts the backend, runs the shared runner on `data/v1/requests_test.csv`, writes `logs/semantic_cache.jsonl` and `logs/semantic_cache_metadata.json`, and uploads if an S3 path was given. Before the run it checks (through `scripts/check_semantic_info.py`) that the backend really loaded the frozen embedding model, the pinned revision `c9745ed1d9f207416be6d2e6f8de32d1f16199bf` and threshold 0.96; if not, it stops. It also stops with a non-zero exit code, writes no metadata and uploads nothing if the backend is not ready, any request failed, or the log is not complete (600 records, no failed/missing/duplicate ids, workload order). Success: `Wrote 600 records ... (0 failed)` and then `Done.`. If it fails: `logs/uvicorn_semantic.txt` has the server messages; "Could not get a response from Ollama" -> Ollama/Qwen is not running on EC2. To rehearse the script itself without AWS: `bash tests/dry_run_final_script.sh` (24 dev requests, fake LLM, fake `az`/`aws`; its numbers are not results).
Then score and analyse (laptop or EC2):
```bash
python scripts/score.py --eval data/v1/eval_test.jsonl --requests data/v1/requests_test.csv --manifest data/v1/manifest.json --run semantic_cache=logs/semantic_cache.jsonl --out results/final_semantic_only
python scripts/error_analysis.py --per-request results/final_semantic_only/per_request_semantic_cache.csv --threshold 0.96 --dataset-label "HELD-OUT TEST v1" --answers logs/semantic_cache.answers.jsonl --out docs/ROLE3_ERROR_ANALYSIS.md
```
Role 1 produces the official three-way comparison.

## 12. Hand off logs
Send Role 1: `logs/semantic_cache.jsonl`, `logs/semantic_cache_metadata.json`, `logs/validation/*.jsonl`, `results/validation/`, `config/semantic_config.json`, `docs/ROLE3_ERROR_ANALYSIS.md`. See `docs/ROLE3_HANDOFF.md`.

## 13. Live demo
```powershell
python scripts/demo_semantic.py --server-url http://127.0.0.1:8000
```
Details, expected output and the speaking script: `docs/ROLE3_DEMO_GUIDE.md`.

---------------------------------------------------------------------------

## 14. Existing files that were modified (and how)

* `app.py`: `mode` now also accepts `semantic_cache`; new `ask_semantic()`; `/cache/reset` also clears the semantic cache; embedding model loads at start-up; new `GET /semantic/info`. The two baseline code paths are unchanged.
* `scripts/run_dev.py`: `semantic_cache` choice; `similarity` field in every log record (null for baselines); optional `--answers-out`. Order, IDs, reset logic, partial-log behaviour are unchanged.
* `requirements.txt`: added `sentence-transformers`, `httpx`, `pytest`.
* `README.md`: Role 3 row added.
* **Not modified:** `scripts/score.py`, `scripts/build_workloads.py`, everything in `data/v1/`, `fixture/`.
