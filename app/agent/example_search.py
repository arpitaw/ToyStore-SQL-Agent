from functools import lru_cache

import numpy as np
from sentence_transformers import SentenceTransformer

_vector_cache: dict[str, np.ndarray] = {}


@lru_cache(maxsize=1)
def _model() -> SentenceTransformer:
    # Small model that runs on CPU. Loaded once, on first use.
    return SentenceTransformer("all-MiniLM-L6-v2")


def _embed(texts: list[str]) -> np.ndarray:
    """Normalized embeddings for texts; only unseen texts are encoded."""
    missing = [t for t in dict.fromkeys(texts) if t not in _vector_cache]
    if missing:
        for text, vec in zip(missing, _model().encode(missing, normalize_embeddings=True)):
            _vector_cache[text] = vec
    return np.stack([_vector_cache[t] for t in texts])


def similarity_scores(query: str, questions: list[str]) -> np.ndarray:
    """Cosine similarity of `query` to each question (vectors are normalized)."""
    if not questions:
        return np.array([])
    return _embed(questions) @ _embed([query])[0]


def rank_examples(query: str, items: list[dict], top_k: int = 10) -> list[dict]:
    """Return the examples most similar in meaning to `query`, best first."""
    if not items:
        return []
    scores = similarity_scores(query, [e["question"] for e in items])
    best = np.argsort(-scores)[:top_k]
    return [{**items[i], "score": round(float(scores[i]), 3)} for i in best]
