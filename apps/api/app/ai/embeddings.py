"""Text embeddings for job/resume matching.

Two implementations behind one interface:
  - HashingEmbedder: pure-numpy hashing vectorizer. Zero heavy deps, always
    available, runs instantly. Captures keyword/skill overlap (lexical recall).
  - SentenceTransformerEmbedder: true semantic embeddings. Better recall, but
    needs `pip install -r requirements-ml.txt` (pulls torch). Auto-used when
    installed and enabled; otherwise we transparently fall back to hashing.

Both return L2-normalized vectors, so cosine similarity == dot product.
"""
from __future__ import annotations

import hashlib
import math
import re
from functools import lru_cache
from typing import Protocol

import numpy as np

from app.config import get_settings

_TOKEN_RE = re.compile(r"[a-z0-9+#.]+")
_STOP = {
    "the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "with", "at", "by", "is",
    "are", "be", "as", "we", "you", "our", "your", "will", "this", "that", "from", "it", "its",
}


class Embedder(Protocol):
    name: str
    dim: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashingEmbedder:
    name = "hashing-v1"

    def __init__(self, dim: int = 512) -> None:
        self.dim = dim

    def _vec(self, text: str) -> np.ndarray:
        counts: dict[str, int] = {}
        for tok in _TOKEN_RE.findall((text or "").lower()):
            if len(tok) < 2 or tok in _STOP:
                continue
            counts[tok] = counts.get(tok, 0) + 1

        v = np.zeros(self.dim, dtype=np.float32)
        for tok, c in counts.items():
            h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
            idx = h % self.dim
            sign = 1.0 if (h >> 8) & 1 else -1.0
            v[idx] += sign * (1.0 + math.log(c))  # sublinear tf

        norm = float(np.linalg.norm(v))
        if norm > 0:
            v /= norm
        return v

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t).tolist() for t in texts]


class SentenceTransformerEmbedder:
    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer  # lazy: optional dep

        self._model = SentenceTransformer(model_name)
        self.name = f"st:{model_name}"
        self.dim = int(self._model.get_sentence_embedding_dimension())

    def embed(self, texts: list[str]) -> list[list[float]]:
        embs = self._model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [e.tolist() for e in embs]


@lru_cache
def get_embedder() -> Embedder:
    s = get_settings()
    if s.use_sentence_transformers:
        try:
            return SentenceTransformerEmbedder(s.embedding_model_st)
        except Exception:
            # sentence-transformers/torch not installed — fall back silently.
            pass
    return HashingEmbedder()


def cosine_topk(query: list[float], matrix: np.ndarray, k: int) -> list[tuple[int, float]]:
    """Return (row_index, score) for the top-k rows most similar to `query`.

    Assumes both `query` and `matrix` rows are L2-normalized, so cosine == dot.
    """
    if matrix.shape[0] == 0:
        return []
    q = np.asarray(query, dtype=np.float32)
    sims = matrix @ q
    k = min(k, sims.shape[0])
    idx = np.argpartition(-sims, k - 1)[:k]
    idx = idx[np.argsort(-sims[idx])]
    return [(int(i), float(sims[i])) for i in idx]
