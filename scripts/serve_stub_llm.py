"""Start the normal FastAPI app but replace the Qwen/Ollama call with a FAKE answer.

WHY THIS EXISTS
  Whether semantic_cache gives a hit or a miss depends only on the embeddings
  and the threshold, NOT on the text of the LLM answer. So when Ollama/Qwen is
  not installed (for example on the development laptop) we can still run the
  threshold validation and measure correct/wrong hits honestly.

WHAT IT CANNOT GIVE YOU
  Real answers, real token counts and real latency. Logs produced with this
  script are labelled "llm_backend: stub" in their metadata and MUST NOT be
  used for latency/token results or presented as real LLM runs.

Usage (from the repository root):
  python scripts/serve_stub_llm.py --port 8100
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uvicorn  # noqa: E402

import app as app_module  # noqa: E402


def fake_call_ollama(prompt: str) -> dict:
    # Same shape as the real Ollama reply, but token counts are unknown (None).
    return {
        "message": {"content": f"[STUB ANSWER - not from a real LLM] {prompt}"},
        "prompt_eval_count": None,
        "eval_count": None,
    }


app_module.call_ollama = fake_call_ollama

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8100)
    args = parser.parse_args()
    uvicorn.run(app_module.app, host=args.host, port=args.port, log_level="warning")
