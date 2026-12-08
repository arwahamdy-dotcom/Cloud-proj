import json
import os
from typing import Literal
from urllib.error import URLError
from urllib.request import Request, urlopen

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI()

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")


class AskRequest(BaseModel):
    request_id: str
    prompt: str
    mode: Literal["no_cache", "exact_match"]


def call_ollama(prompt: str) -> dict:
    payload = {
        "model": OLLAMA_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
    }
    ollama_request = Request(
        f"{OLLAMA_URL.rstrip('/')}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(ollama_request, timeout=120) as response:
            return json.load(response)
    except (URLError, TimeoutError) as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Could not get a response from Ollama. Check that it is running and {OLLAMA_MODEL} is installed.",
        ) from exc


exact_cache: dict[str, tuple[str, str]] = {}


@app.post("/cache/reset")
def reset_cache():
    exact_cache.clear()
    return {"reset": True}


@app.post("/ask")
def ask(request: AskRequest):
    if not request.request_id.strip() or not request.prompt.strip():
        raise HTTPException(
            status_code=422,
            detail="request_id and prompt must contain text.",
        )

    if request.mode == "exact_match" and request.prompt in exact_cache:
        answer, source_id = exact_cache[request.prompt]
        return {
            "request_id": request.request_id,
            "mode": request.mode,
            "answer": answer,
            "cache_hit": True,
            "matched_request_id": source_id,
            "llm_called": False,
            "prompt_tokens": None,
            "completion_tokens": None,
        }

    result = call_ollama(request.prompt)
    answer = result["message"]["content"]

    if request.mode == "exact_match":
        exact_cache[request.prompt] = (answer, request.request_id)

    return {
        "request_id": request.request_id,
        "mode": request.mode,
        "answer": answer,
        "cache_hit": False,
        "matched_request_id": None,
        "llm_called": True,
        "prompt_tokens": result.get("prompt_eval_count"),
        "completion_tokens": result.get("eval_count"),
    }