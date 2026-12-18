import json
import os
from typing import Literal
from urllib.error import URLError
from urllib.request import Request, urlopen

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

import semantic_cache  # Role 3: embedding model + semantic cache

app = FastAPI()

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")

# Role 3: similarity threshold, read once at start-up from SEMANTIC_THRESHOLD.
# An invalid value stops the server immediately with a clear error message.
SEMANTIC_THRESHOLD = semantic_cache.load_threshold()


class AskRequest(BaseModel):
    request_id: str
    prompt: str
    mode: Literal["no_cache", "exact_match", "semantic_cache"]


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
semantic_store = semantic_cache.SemanticCache()


@app.on_event("startup")
def load_embedding_model():
    # Load the embedding model once when the server starts, so the first
    # semantic request is not slowed down by model loading.
    # If loading fails, the baseline modes must keep working, so only warn here;
    # semantic_cache requests will then return a clear "Embedding failed" error.
    try:
        semantic_cache.get_model()
    except Exception as exc:
        print(f"WARNING: embedding model could not be loaded: {exc}", flush=True)


@app.get("/semantic/info")
def semantic_info():
    """Configuration currently used by semantic_cache (handy for run metadata)."""
    return {
        "embedding_model": semantic_cache.EMBEDDING_MODEL,
        "embedding_revision": semantic_cache.model_revision(),  # what was really loaded
        "embedding_revision_requested": semantic_cache.EMBEDDING_REVISION,  # what was asked for
        "threshold": SEMANTIC_THRESHOLD,
        "answer_model": OLLAMA_MODEL,
        "semantic_entries": len(semantic_store),
    }


@app.post("/cache/reset")
def reset_cache():
    exact_cache.clear()
    semantic_store.clear()  # Role 3: reset also empties the semantic cache
    return {"reset": True}


def ask_semantic(request: AskRequest):
    """semantic_cache mode: reuse the answer of the most similar cached prompt."""
    # 1. Embed the new prompt. If this fails nothing is cached.
    try:
        vector = semantic_cache.embed_text(request.prompt)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Embedding failed: {exc}") from exc

    # 2. Find the most similar cached prompt (None when the cache is empty).
    best_entry, best_similarity = semantic_store.find_best(vector)

    # 3. Hit: similarity >= threshold. Return the stored answer and its SOURCE id.
    if best_entry is not None and semantic_cache.is_hit(best_similarity, SEMANTIC_THRESHOLD):
        return {
            "request_id": request.request_id,
            "mode": request.mode,
            "answer": best_entry["answer"],
            "cache_hit": True,
            "matched_request_id": best_entry["source_request_id"],
            "llm_called": False,
            "prompt_tokens": None,
            "completion_tokens": None,
            "similarity": best_similarity,
        }

    # 4. Miss: call the same Qwen model as the baselines.
    result = call_ollama(request.prompt)  # raises HTTP 502 on failure -> nothing cached
    answer = (result.get("message") or {}).get("content")
    if not isinstance(answer, str) or not answer.strip():
        raise HTTPException(status_code=502, detail="The LLM returned an empty or invalid answer.")

    # 5. Only a good answer is stored.
    semantic_store.add(request.prompt, vector, answer, request.request_id)
    return {
        "request_id": request.request_id,
        "mode": request.mode,
        "answer": answer,
        "cache_hit": False,
        "matched_request_id": None,
        "llm_called": True,
        "prompt_tokens": result.get("prompt_eval_count"),
        "completion_tokens": result.get("eval_count"),
        "similarity": best_similarity,  # highest similarity seen, null if cache was empty
    }


@app.post("/ask")
def ask(request: AskRequest):
    if not request.request_id.strip() or not request.prompt.strip():
        raise HTTPException(
            status_code=422,
            detail="request_id and prompt must contain text.",
        )

    if request.mode == "semantic_cache":
        return ask_semantic(request)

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