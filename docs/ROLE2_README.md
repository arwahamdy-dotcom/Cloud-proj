# CS489 Phase 2 · Role 2 Backend and Baseline Experiments

Role 2 implements the shared question-answering backend and the two baseline modes for the semantic caching experiment. The local prototype uses FastAPI and Qwen 2.5 1.5B through Ollama. Role 4 owns AWS deployment, Role 3 owns semantic caching, and Role 1 scores the experiment logs.

## What is implemented

| File | Purpose |
| --- | --- |
| `app.py` | FastAPI backend with `POST /ask` and `POST /cache/reset` |
| `scripts/run_dev.py` | Ordered CSV workload runner with configurable mode, input file, output log, and API URL |
| `data/v1/requests_dev.csv` | Role 1's 24-request workload for integration testing |
| `data/v1/requests_test.csv` | Role 1's held-out workload for the final AWS comparison |

- **`no_cache`** calls the model for every request.
- **`exact_match`** uses the full prompt text as the cache key. On a hit, the API returns the stored answer and the request ID that originally produced it. The cache lives in the server process and clears on restart or an explicit reset. Run one Uvicorn worker for this baseline.
- The runner clears the cache before its first request and whenever `pair_id` changes. It preserves CSV order and records client-side latency and request failures. A reset failure stops the run and leaves a partial output file.

## Run locally

Use Python 3.9 or newer and install Ollama. From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install fastapi uvicorn
ollama pull qwen2.5:1.5b
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

The explicit FastAPI and Uvicorn install can be skipped if both are already listed in `requirements.txt`. Keep Ollama running. The backend defaults to `http://127.0.0.1:11434` and model `qwen2.5:1.5b`. Set `OLLAMA_URL` or `OLLAMA_MODEL` before starting Uvicorn to override those defaults.

From a second terminal:

```bash
curl -fsS http://127.0.0.1:8000/ask \
  -H 'Content-Type: application/json' \
  -d '{"request_id":"smoke-001","prompt":"What is cloud computing?","mode":"no_cache"}'

python scripts/run_dev.py --mode no_cache \
  --workload data/v1/requests_dev.csv \
  --out logs/dev_no_cache.jsonl \
  --server-url http://127.0.0.1:8000

python scripts/run_dev.py --mode exact_match \
  --workload data/v1/requests_dev.csv \
  --out logs/dev_exact_match.jsonl \
  --server-url http://127.0.0.1:8000
```

## Evaluation interface

`POST /ask` accepts `request_id`, `prompt`, and `mode`. Its response includes the answer, whether the request hit the cache, the source request ID on a hit, whether the model was called, and token counts when available.

The runner writes one JSONL record per request with `request_id`, `mode`, `cache_hit`, `matched_request_id`, `llm_called`, `prompt_tokens`, `completion_tokens`, `latency_ms`, and `error`. On success, `error` is empty. Cache-hit token counts are null because the request did not call the model. Role 1 scores the logs against the matching evaluation file.

## Local test evidence

| Check | Observed result |
| --- | --- |
| Smoke request | HTTP 200, a real Qwen answer, and `llm_called: true` |
| Same prompt twice in `no_cache` | Both requests called Qwen |
| Same prompt twice in `exact_match` | First request called Qwen. Second reused its answer and returned the first request ID |
| Updated dev runner | Both modes produced 24 records each with zero reported failures |

These checks were run on a Mac. Role 1's scorer results and actual AWS execution are separate checkpoints.

## Final AWS runs and handoff

1. With Role 4, verify a real `POST /ask` request while the backend and model are running on EC2.
2. On the agreed deployment, run the two commands above with `data/v1/requests_test.csv` as the workload and `logs/no_cache.jsonl` and `logs/exact_match.jsonl` as the outputs. Use the deployed API URL. If the runner and backend are on the same EC2 instance, the API can remain on localhost.
3. Use the same reviewed Git commit, dataset version, workload order, model build, and generation settings as the semantic run. Run experiments sequentially so no other run can reset or populate the cache during measurement.
4. Send Role 1 the two raw logs and the run metadata, including Git SHA, dataset version, model tag and build, generation settings, and EC2 setup. Ollama has no per-token API charge for these local model calls. Record AWS infrastructure costs separately.
5. Add the implementation, cloud evidence, results, and limitations to the instructor's official report template. Use the verified AWS setup for the live demo.
