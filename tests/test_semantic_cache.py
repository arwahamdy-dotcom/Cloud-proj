"""Role 3 tests.  Run from the repository root:   python -m pytest tests -v

Two kinds of tests are mixed here, and each test says which one it is:
  [FAKE VECTORS]   - tiny hand-made vectors, no model needed (pure logic).
  [REAL EMBEDDINGS] - the real MiniLM embedding model, but the LLM is MOCKED.
In ALL tests the answer LLM (Qwen/Ollama) is mocked.  The real-Ollama check is
in tests/test_ollama_integration.py and is skipped when Ollama is not running.
"""
import json
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest
import uvicorn
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import app as app_module  # noqa: E402
import semantic_cache  # noqa: E402


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
class FakeLLM:
    """Replaces call_ollama: counts calls and returns a recognisable answer."""

    def __init__(self):
        self.calls = []

    def __call__(self, prompt):
        self.calls.append(prompt)
        return {
            "message": {"content": f"ANSWER {len(self.calls)} for: {prompt}"},
            "prompt_eval_count": 11,
            "eval_count": 22,
        }


@pytest.fixture()
def llm(monkeypatch):
    fake = FakeLLM()
    monkeypatch.setattr(app_module, "call_ollama", fake)
    return fake


@pytest.fixture()
def client(llm):
    c = TestClient(app_module.app)
    c.post("/cache/reset")
    yield c
    c.post("/cache/reset")


def ask(client, request_id, prompt, mode="semantic_cache"):
    return client.post("/ask", json={"request_id": request_id, "prompt": prompt, "mode": mode})


@pytest.fixture()
def fake_vectors(monkeypatch):
    """[FAKE VECTORS] embed_text returns a vector chosen by a dictionary."""
    table = {}
    monkeypatch.setattr(semantic_cache, "embed_text", lambda text: np.asarray(table[text], dtype=np.float64))
    return table


# ---------------------------------------------------------------------------
# 1, 7, 8, 9  Pure cache logic  [FAKE VECTORS]
# ---------------------------------------------------------------------------
def test_01_empty_cache_is_a_miss():
    best, similarity = semantic_cache.SemanticCache().find_best(np.array([1.0, 0.0]))
    assert best is None and similarity is None


def test_07_similarity_equal_to_threshold_is_a_hit():
    assert semantic_cache.is_hit(0.80, 0.80) is True
    assert semantic_cache.is_hit(1.0, 1.0) is True


def test_08_similarity_below_threshold_is_a_miss():
    assert semantic_cache.is_hit(0.7999, 0.80) is False
    assert semantic_cache.is_hit(None, 0.80) is False


def test_09_most_similar_entry_is_selected():
    cache = semantic_cache.SemanticCache()
    cache.add("far", np.array([0.0, 1.0]), "far answer", "r-far")
    cache.add("close", np.array([1.0, 0.1]), "close answer", "r-close")
    cache.add("middle", np.array([1.0, 1.0]), "middle answer", "r-middle")
    best, similarity = cache.find_best(np.array([1.0, 0.0]))
    assert best["source_request_id"] == "r-close"
    assert similarity == pytest.approx(1.0 / np.sqrt(1.01))


def test_cosine_similarity_formula():
    assert semantic_cache.cosine_similarity([1, 0], [1, 0]) == pytest.approx(1.0)
    assert semantic_cache.cosine_similarity([1, 0], [0, 1]) == pytest.approx(0.0)
    assert semantic_cache.cosine_similarity([1, 1], [2, 2]) == pytest.approx(1.0)
    assert semantic_cache.cosine_similarity([0, 0], [1, 0]) == 0.0


# ---------------------------------------------------------------------------
# 22  Threshold configuration
# ---------------------------------------------------------------------------
def test_frozen_config_matches_code_default():
    config = json.loads((ROOT / "config" / "semantic_config.json").read_text())
    assert config["semantic_threshold"] == semantic_cache.DEFAULT_THRESHOLD
    assert config["embedding_model"] == semantic_cache.EMBEDDING_MODEL


def test_pinned_revision_matches_config_and_is_the_default():
    config = json.loads((ROOT / "config" / "semantic_config.json").read_text())
    assert semantic_cache.PINNED_REVISION == config["embedding_revision"]
    # Without the EMBEDDING_REVISION environment variable the pinned revision is used.
    import os
    if not os.getenv("EMBEDDING_REVISION"):
        assert semantic_cache.EMBEDDING_REVISION == config["embedding_revision"]


def test_loaded_model_revision_is_the_configured_one(client):
    """The revision really loaded (not only requested) must equal the frozen config."""
    config = json.loads((ROOT / "config" / "semantic_config.json").read_text())
    info = client.get("/semantic/info").json()
    assert info["embedding_revision"] == config["embedding_revision"]
    assert info["embedding_revision_requested"] == semantic_cache.EMBEDDING_REVISION


def test_metadata_script_refuses_an_incomplete_log(tmp_path):
    """make_run_metadata.py must not write metadata when a record failed or is missing."""
    workload = ROOT / "data" / "v1" / "requests_dev.csv"
    import csv
    rows = list(csv.DictReader(workload.open(newline="", encoding="utf-8-sig")))
    log = tmp_path / "log.jsonl"
    records = [{"request_id": r["request_id"], "error": ""} for r in rows[:-1]]  # last one missing
    records[0]["error"] = "HTTP 502"                                               # and one failed
    log.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    out = tmp_path / "meta.json"
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "make_run_metadata.py"), "--log", str(log),
         "--workload", str(workload), "--eval", "data/v1/eval_dev.jsonl", "--out", str(out)],
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode != 0
    assert "not complete" in (result.stderr + result.stdout)
    assert not out.exists()


@pytest.mark.parametrize("bad", ["abc", "0", "-0.2", "1.5", "nan"])
def test_22_invalid_threshold_is_rejected(bad):
    with pytest.raises(ValueError):
        semantic_cache.load_threshold(bad)


def test_22_valid_and_default_threshold():
    assert semantic_cache.load_threshold("0.85") == 0.85
    assert semantic_cache.load_threshold("1") == 1.0
    assert semantic_cache.load_threshold("") == semantic_cache.DEFAULT_THRESHOLD


def test_22_threshold_is_read_from_environment(monkeypatch):
    monkeypatch.setenv("SEMANTIC_THRESHOLD", "0.9")
    assert semantic_cache.load_threshold() == 0.9
    monkeypatch.setenv("SEMANTIC_THRESHOLD", "oops")
    with pytest.raises(ValueError):
        semantic_cache.load_threshold()


# ---------------------------------------------------------------------------
# API behaviour with FAKE vectors (exact control of the similarity)
# ---------------------------------------------------------------------------
def test_02_first_request_calls_llm_and_stores(client, llm, fake_vectors):
    fake_vectors["q1"] = [1.0, 0.0]
    body = ask(client, "r1", "q1").json()
    assert body["cache_hit"] is False and body["llm_called"] is True
    assert body["matched_request_id"] is None
    assert body["similarity"] is None            # empty cache -> null
    assert body["prompt_tokens"] == 11 and body["completion_tokens"] == 22
    assert len(llm.calls) == 1
    assert len(app_module.semantic_store) == 1   # 13: successful answer stored


def test_10_11_12_hit_returns_stored_answer_and_source_id_without_llm(client, llm, fake_vectors, monkeypatch):
    monkeypatch.setattr(app_module, "SEMANTIC_THRESHOLD", 0.90)
    fake_vectors["original"] = [1.0, 0.0]
    fake_vectors["reworded"] = [0.95, 0.05]      # cosine ~ 0.9986 >= 0.90
    first = ask(client, "orig-1", "original").json()
    second = ask(client, "new-2", "reworded").json()
    assert second["cache_hit"] is True
    assert second["answer"] == first["answer"]               # 10 correct stored answer
    assert second["matched_request_id"] == "orig-1"          # 11 SOURCE id, not "new-2"
    assert second["request_id"] == "new-2"
    assert second["llm_called"] is False and len(llm.calls) == 1   # 12 no LLM call
    assert second["prompt_tokens"] is None and second["completion_tokens"] is None
    assert second["similarity"] == pytest.approx(0.9986, abs=1e-3)


def test_08_below_threshold_through_api_is_a_miss(client, llm, fake_vectors, monkeypatch):
    monkeypatch.setattr(app_module, "SEMANTIC_THRESHOLD", 0.90)
    fake_vectors["a"] = [1.0, 0.0]
    fake_vectors["b"] = [0.8, 0.6]               # cosine = 0.8 < 0.90
    ask(client, "r1", "a")
    body = ask(client, "r2", "b").json()
    assert body["cache_hit"] is False and body["llm_called"] is True
    assert body["matched_request_id"] is None
    assert body["similarity"] == pytest.approx(0.8)  # highest observed similarity is reported
    assert len(llm.calls) == 2 and len(app_module.semantic_store) == 2


def test_07_equal_to_threshold_through_api_is_a_hit(client, llm, fake_vectors, monkeypatch):
    fake_vectors["a"] = [1.0, 0.0]
    fake_vectors["b"] = [1.0, 0.0]               # cosine == 1.0 exactly
    monkeypatch.setattr(app_module, "SEMANTIC_THRESHOLD", 1.0)
    ask(client, "r1", "a")
    assert ask(client, "r2", "b").json()["cache_hit"] is True


def test_09_best_of_several_through_api(client, llm, fake_vectors, monkeypatch):
    monkeypatch.setattr(app_module, "SEMANTIC_THRESHOLD", 0.70)
    fake_vectors.update({"far": [0.0, 1.0], "near": [1.0, 0.2], "query": [1.0, 0.0]})
    ask(client, "r-far", "far")
    ask(client, "r-near", "near")
    body = ask(client, "r-q", "query").json()
    assert body["cache_hit"] is True and body["matched_request_id"] == "r-near"


def test_14_reset_removes_semantic_entries_and_next_request_calls_llm(client, llm, fake_vectors):
    fake_vectors["a"] = [1.0, 0.0]
    ask(client, "r1", "a")
    assert len(app_module.semantic_store) == 1
    assert client.post("/cache/reset").json() == {"reset": True}
    assert len(app_module.semantic_store) == 0
    body = ask(client, "r2", "a").json()           # same prompt, but cache was reset
    assert body["cache_hit"] is False and body["llm_called"] is True
    assert len(llm.calls) == 2


def test_14_reset_also_clears_exact_cache(client, llm):
    ask(client, "e1", "same text", mode="exact_match")
    client.post("/cache/reset")
    assert ask(client, "e2", "same text", mode="exact_match").json()["cache_hit"] is False


@pytest.mark.parametrize("prompt,request_id", [("", "r1"), ("   ", "r1"), ("hello", ""), ("hello", "  ")])
def test_15_empty_or_blank_input_is_rejected_and_not_cached(client, llm, prompt, request_id):
    response = ask(client, request_id, prompt)
    assert response.status_code == 422
    assert len(llm.calls) == 0 and len(app_module.semantic_store) == 0


def test_15_missing_field_and_bad_mode_are_rejected(client):
    assert client.post("/ask", json={"request_id": "x", "mode": "semantic_cache"}).status_code == 422
    assert client.post("/ask", json={"request_id": "x", "prompt": "p", "mode": "bogus"}).status_code == 422


def test_16_llm_failure_is_reported_and_not_cached(client, monkeypatch, fake_vectors):
    from fastapi import HTTPException

    def broken_llm(prompt):
        raise HTTPException(status_code=502, detail="Ollama down")

    monkeypatch.setattr(app_module, "call_ollama", broken_llm)
    fake_vectors["a"] = [1.0, 0.0]
    assert ask(client, "r1", "a").status_code == 502
    assert len(app_module.semantic_store) == 0


@pytest.mark.parametrize("bad_reply", [{}, {"message": {}}, {"message": {"content": ""}}, {"message": {"content": "   "}}])
def test_16_empty_or_invalid_llm_answer_is_not_cached(client, monkeypatch, fake_vectors, bad_reply):
    monkeypatch.setattr(app_module, "call_ollama", lambda prompt: bad_reply)
    fake_vectors["a"] = [1.0, 0.0]
    assert ask(client, "r1", "a").status_code == 502
    assert len(app_module.semantic_store) == 0


def test_embedding_failure_is_reported_and_not_cached(client, llm, monkeypatch):
    def broken_embedding(text):
        raise RuntimeError("model missing")

    monkeypatch.setattr(semantic_cache, "embed_text", broken_embedding)
    response = ask(client, "r1", "a")
    assert response.status_code == 500 and "Embedding failed" in response.json()["detail"]
    assert len(llm.calls) == 0 and len(app_module.semantic_store) == 0


# ---------------------------------------------------------------------------
# 17, 18  Baselines unchanged
# ---------------------------------------------------------------------------
def test_17_no_cache_baseline_still_calls_llm_every_time(client, llm):
    first = ask(client, "n1", "What is AWS?", mode="no_cache").json()
    second = ask(client, "n2", "What is AWS?", mode="no_cache").json()
    assert first["llm_called"] and second["llm_called"] and len(llm.calls) == 2
    assert not first["cache_hit"] and not second["cache_hit"]
    assert "similarity" not in first                      # baseline response is unchanged
    assert len(app_module.semantic_store) == 0            # baselines never touch the semantic cache


def test_18_exact_match_baseline_still_works(client, llm):
    first = ask(client, "x1", "What is AWS?", mode="exact_match").json()
    second = ask(client, "x2", "What is AWS?", mode="exact_match").json()
    third = ask(client, "x3", "what is aws?", mode="exact_match").json()   # different text -> miss
    assert first["llm_called"] and not first["cache_hit"]
    assert second["cache_hit"] and second["matched_request_id"] == "x1" and not second["llm_called"]
    assert second["answer"] == first["answer"]
    assert third["cache_hit"] is False
    assert len(llm.calls) == 2


# ---------------------------------------------------------------------------
# 3, 4, 5, 6  [REAL EMBEDDINGS] (LLM still mocked)
# ---------------------------------------------------------------------------
def test_03_identical_repeat_is_a_hit_real_embeddings(client, llm):
    ask(client, "r1", "What is cloud computing?")
    body = ask(client, "r2", "What is cloud computing?").json()
    assert body["cache_hit"] is True and body["matched_request_id"] == "r1"
    assert body["similarity"] == pytest.approx(1.0, abs=1e-6)


def test_04_paraphrase_can_hit_real_embeddings(client, llm, monkeypatch):
    monkeypatch.setattr(app_module, "SEMANTIC_THRESHOLD", 0.80)
    ask(client, "r1", "How can I learn Python quickly?")
    body = ask(client, "r2", "What is the fastest way to learn Python?").json()
    assert body["cache_hit"] is True and body["matched_request_id"] == "r1"
    assert body["similarity"] >= 0.80 and body["llm_called"] is False


def test_05_different_intent_is_a_miss_real_embeddings(client, llm, monkeypatch):
    monkeypatch.setattr(app_module, "SEMANTIC_THRESHOLD", 0.80)
    ask(client, "r1", "What is the capital of France?")
    body = ask(client, "r2", "How do I bake bread?").json()
    assert body["cache_hit"] is False and body["llm_called"] is True
    assert body["similarity"] < 0.80


def test_06_similar_wording_different_meaning_follows_threshold(client, llm, monkeypatch):
    """We do NOT assert what the model 'should' say; we assert the decision matches the rule."""
    ask(client, "r1", "How do I lose weight fast?")
    similarity = ask(client, "probe", "How do I gain weight fast?").json()["similarity"]
    assert similarity is not None
    for threshold in (0.5, 0.9):
        client.post("/cache/reset")
        ask(client, "r1", "How do I lose weight fast?")
        monkeypatch.setattr(app_module, "SEMANTIC_THRESHOLD", threshold)
        body = ask(client, "r2", "How do I gain weight fast?").json()
        assert body["cache_hit"] == (similarity >= threshold)


# ---------------------------------------------------------------------------
# 19, 20, 21  Shared runner + scorer  (real uvicorn server in a thread, LLM mocked)
# ---------------------------------------------------------------------------
@pytest.fixture()
def live_server(llm):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app_module.app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.1)
    assert server.started, "test server did not start"
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


def test_19_20_21_runner_semantic_mode_logs_similarity_and_scorer_reads_it(live_server, tmp_path, monkeypatch):
    import run_dev

    out = tmp_path / "semantic.jsonl"
    answers = tmp_path / "answers.jsonl"
    monkeypatch.setattr(
        sys, "argv",
        ["run_dev.py", "--mode", "semantic_cache", "--workload", str(ROOT / "fixture" / "requests_fixture.csv"),
         "--out", str(out), "--server-url", live_server, "--answers-out", str(answers)],
    )
    assert run_dev.main() == 0                                  # 19 runner accepts semantic mode, 0 failures

    records = [json.loads(line) for line in out.read_text().splitlines()]
    assert [r["request_id"] for r in records] == [f"fx-{i:02d}" for i in range(1, 11)]   # order + IDs kept
    required = {"request_id", "mode", "cache_hit", "matched_request_id", "llm_called",
                "prompt_tokens", "completion_tokens", "similarity", "latency_ms", "error"}
    assert all(required <= set(r) for r in records)
    assert all(r["mode"] == "semantic_cache" and r["error"] == "" and r["latency_ms"] > 0 for r in records)
    assert records[0]["similarity"] is None                      # first of a pair: cache was reset -> empty
    assert records[1]["cache_hit"] is True and records[1]["matched_request_id"] == "fx-01"
    assert records[1]["similarity"] == pytest.approx(1.0, abs=1e-6)   # 20 similarity recorded
    assert len(answers.read_text().splitlines()) == 10          # optional answers file

    # 21: Role 1's scorer accepts the log without missing/failed requests
    result_dir = tmp_path / "scored"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "score.py"), "--eval", str(ROOT / "fixture" / "eval_fixture.jsonl"),
         "--requests", str(ROOT / "fixture" / "requests_fixture.csv"), "--run", f"semantic_cache={out}",
         "--out", str(result_dir), "--no-figures"],
        check=True, capture_output=True,
    )
    metrics = json.loads((result_dir / "summary.json").read_text())["metrics"][0]
    assert metrics["missing"] == 0 and metrics["failed"] == 0 and metrics["scored"] == 10
    assert metrics["hits"] >= 1


def test_runner_resets_cache_between_pairs(live_server, tmp_path, monkeypatch):
    """First request of every pair must see an empty cache (similarity null, LLM called)."""
    import run_dev

    out = tmp_path / "s.jsonl"
    monkeypatch.setattr(
        sys, "argv",
        ["run_dev.py", "--mode", "semantic_cache", "--workload", str(ROOT / "fixture" / "requests_fixture.csv"),
         "--out", str(out), "--server-url", live_server],
    )
    run_dev.main()
    records = [json.loads(line) for line in out.read_text().splitlines()]
    for first_of_pair in records[0::2]:
        assert first_of_pair["similarity"] is None and first_of_pair["llm_called"] is True


def test_runner_still_supports_baseline_modes(live_server, tmp_path, monkeypatch):
    import run_dev

    for mode in ("no_cache", "exact_match"):
        out = tmp_path / f"{mode}.jsonl"
        monkeypatch.setattr(
            sys, "argv",
            ["run_dev.py", "--mode", mode, "--workload", str(ROOT / "fixture" / "requests_fixture.csv"),
             "--out", str(out), "--server-url", live_server],
        )
        assert run_dev.main() == 0
        records = [json.loads(line) for line in out.read_text().splitlines()]
        assert len(records) == 10 and all(r["error"] == "" for r in records)
        assert all(r["similarity"] is None for r in records)
