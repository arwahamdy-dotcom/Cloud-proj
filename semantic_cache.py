"""Role 3 - Semantic cache (simple, in-memory).

Idea in one paragraph
---------------------
An *embedding* turns a question into a list of numbers (a vector). Questions with
the same meaning get vectors that point in almost the same direction. The
*cosine similarity* of two vectors measures that (1.0 = same direction,
0 = unrelated). The cache stores (prompt, vector, answer, source request id).
For a new question we find the most similar stored question; if its similarity
is >= the threshold we reuse the stored answer (cache hit), otherwise the
caller asks the LLM and stores the new answer (cache miss).

Note: the embedding model here (MiniLM) is NOT the answer model (Qwen via
Ollama). MiniLM only measures similarity; Qwen writes the answers.
"""
import math
import os
import threading

import numpy as np

# ---------------------------------------------------------------------------
# Configuration (all through environment variables)
# ---------------------------------------------------------------------------
# Embedding model used for ALL experiments (validation and final test).
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
# The exact Hugging Face revision (commit hash) used for validation and the final run.
# It is the default, so a run can never silently load a different revision.
# A test checks that this value matches config/semantic_config.json.
PINNED_REVISION = "c9745ed1d9f207416be6d2e6f8de32d1f16199bf"
# Set EMBEDDING_REVISION only to deliberately override the pinned value (then
# scripts/run_final_semantic.sh refuses to run because it checks the config).
EMBEDDING_REVISION = os.getenv("EMBEDDING_REVISION", "").strip() or PINNED_REVISION

# Used only when SEMANTIC_THRESHOLD is not set. This is the threshold FROZEN
# after validation (see config/semantic_config.json and docs/ROLE3_README.md).
# A test checks that this number matches the JSON file.
DEFAULT_THRESHOLD = 0.96


def load_threshold(raw_value=None):
    """Read and validate the similarity threshold.

    Accepts a number between 0 (exclusive) and 1 (inclusive).
    Raises ValueError with a clear message if it is invalid.
    """
    if raw_value is None:
        raw_value = os.getenv("SEMANTIC_THRESHOLD")
    if raw_value is None or str(raw_value).strip() == "":
        return DEFAULT_THRESHOLD
    try:
        value = float(raw_value)
    except (TypeError, ValueError):
        raise ValueError(f"SEMANTIC_THRESHOLD must be a number, got {raw_value!r}")
    if math.isnan(value) or not (0.0 < value <= 1.0):
        raise ValueError(f"SEMANTIC_THRESHOLD must be > 0 and <= 1, got {raw_value!r}")
    return value


# ---------------------------------------------------------------------------
# Embedding model (loaded once, on first use or at server start-up)
# ---------------------------------------------------------------------------
_model = None
_model_lock = threading.Lock()


def get_model():
    """Load the embedding model one time and keep it in memory."""
    global _model
    with _model_lock:
        if _model is None:
            # Imported here so that tests/baselines that never use semantic mode
            # do not pay the (slow) import cost.
            from sentence_transformers import SentenceTransformer

            _model = SentenceTransformer(EMBEDDING_MODEL, revision=EMBEDDING_REVISION)
        return _model


def model_revision():
    """Return the Hugging Face commit hash of the loaded model, if known."""
    try:
        return getattr(get_model()[0].auto_model.config, "_commit_hash", None)
    except Exception:
        return None


def embed_text(text):
    """Turn one prompt into a unit-length float64 vector."""
    vector = get_model().encode(text, convert_to_numpy=True, normalize_embeddings=True)
    return np.asarray(vector, dtype=np.float64)


# ---------------------------------------------------------------------------
# Cosine similarity and the hit rule
# ---------------------------------------------------------------------------
def cosine_similarity(a, b):
    """cos(a, b) = (a . b) / (|a| * |b|)."""
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    denominator = np.linalg.norm(a) * np.linalg.norm(b)
    if denominator == 0:
        return 0.0
    return float(np.dot(a, b) / denominator)


def is_hit(similarity, threshold):
    """Documented rule: a similarity EQUAL to the threshold is a hit."""
    return similarity is not None and similarity >= threshold


# ---------------------------------------------------------------------------
# The cache itself: a plain list of entries
# ---------------------------------------------------------------------------
class SemanticCache:
    def __init__(self):
        # Each entry: {"prompt", "vector", "answer", "source_request_id"}
        self.entries = []
        self._lock = threading.Lock()

    def __len__(self):
        return len(self.entries)

    def clear(self):
        with self._lock:
            self.entries.clear()

    def add(self, prompt, vector, answer, source_request_id):
        with self._lock:
            self.entries.append(
                {
                    "prompt": prompt,
                    "vector": np.asarray(vector, dtype=np.float64),
                    "answer": answer,
                    "source_request_id": source_request_id,
                }
            )

    def find_best(self, vector):
        """Return (best_entry, best_similarity) or (None, None) if the cache is empty."""
        with self._lock:
            entries = list(self.entries)
        best_entry, best_similarity = None, None
        for entry in entries:
            similarity = cosine_similarity(vector, entry["vector"])
            if best_similarity is None or similarity > best_similarity:
                best_entry, best_similarity = entry, similarity
        return best_entry, best_similarity
