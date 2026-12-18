"""REAL integration test: needs Ollama running with the Qwen model installed.

It is automatically SKIPPED when Ollama is not reachable, so a skipped result
means "not executed", NOT "passed".
Run:  python -m pytest tests/test_ollama_integration.py -v -rs
"""
import sys
from pathlib import Path
from urllib.request import urlopen

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app as app_module  # noqa: E402


def ollama_is_running():
    try:
        with urlopen(app_module.OLLAMA_URL.rstrip("/") + "/api/tags", timeout=3):
            return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not ollama_is_running(), reason="Ollama is not running - real LLM test NOT executed")


def test_real_qwen_miss_then_semantic_hit():
    client = TestClient(app_module.app)
    client.post("/cache/reset")
    first = client.post("/ask", json={"request_id": "real-1", "prompt": "What is cloud computing?",
                                      "mode": "semantic_cache"}).json()
    assert first["llm_called"] is True and first["answer"].strip()
    assert first["prompt_tokens"] and first["completion_tokens"]
    second = client.post("/ask", json={"request_id": "real-2", "prompt": "What is cloud computing?",
                                       "mode": "semantic_cache"}).json()
    assert second["cache_hit"] is True and second["matched_request_id"] == "real-1"
    assert second["answer"] == first["answer"] and second["llm_called"] is False
    client.post("/cache/reset")
