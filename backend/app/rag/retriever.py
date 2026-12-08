"""Hybrid retrieval: BM25 keyword scoring + vector similarity, fused with Reciprocal Rank Fusion.
Repository isolation: an index only ever holds chunks of ONE repo_id.
Embedders are pluggable: SentenceTransformerEmbedder (production) or HashingEmbedder (offline/tests)."""
from __future__ import annotations
import math
import re
from collections import Counter
from typing import Protocol
from app.rag.chunker import Chunk

_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\d+")


def tokenize(text: str) -> list[str]:
    out = []
    for t in _TOKEN.findall(text):
        out.append(t.lower())
        # split snake_case / camelCase so "getUser" matches "get user"
        parts = re.sub(r"([a-z])([A-Z])", r"\1 \2", t).replace("_", " ").lower().split()
        if len(parts) > 1:
            out += parts
    return out


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashingEmbedder:
    """Deterministic bag-of-tokens hashing embedder. Offline fallback; NOT semantically deep."""
    def __init__(self, dim: int = 256):
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        vecs = []
        for t in texts:
            v = [0.0] * self.dim
            for tok in tokenize(t):
                v[_stable_hash(tok) % self.dim] += 1.0
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            vecs.append([x / n for x in v])
        return vecs


def _stable_hash(s: str) -> int:
    h = 2166136261
    for ch in s.encode():
        h = ((h ^ ch) * 16777619) & 0xFFFFFFFF
    return h


class SentenceTransformerEmbedder:
    def __init__(self, model: str = "all-MiniLM-L6-v2"):
        from sentence_transformers import SentenceTransformer  # lazy: heavy import
        self._m = SentenceTransformer(model)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._m.encode(texts, normalize_embeddings=True).tolist()


def _cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


class RepoIndex:
    """In-memory hybrid index for a single repository (ChromaDB adapter: see rag/chroma_store.py)."""

    def __init__(self, repo_id: str, embedder: Embedder | None = None):
        self.repo_id = repo_id
        self.embedder = embedder or HashingEmbedder()
        self.chunks: list[Chunk] = []
        self._tf: list[Counter] = []
        self._df: Counter = Counter()
        self._vecs: list[list[float]] = []

    def add(self, chunks: list[Chunk]) -> None:
        wrong = [c for c in chunks if c.repo_id != self.repo_id]
        if wrong:
            raise ValueError("cross-repository chunk rejected")
        for c in chunks:
            # Index symbol name + path too, so identifiers in the query hit
            toks = tokenize(f"{c.file} {c.symbol} {c.text}")
            tf = Counter(toks)
            self.chunks.append(c)
            self._tf.append(tf)
            self._df.update(tf.keys())
        self._vecs += self.embedder.embed([f"{c.symbol}\n{c.text}" for c in chunks])

    def clear(self) -> None:
        self.__init__(self.repo_id, self.embedder)  # re-index = clear + add

    def _bm25(self, query: str) -> list[float]:
        n, k1, b = len(self.chunks), 1.5, 0.75
        if n == 0:
            return []
        avg = sum(sum(tf.values()) for tf in self._tf) / n or 1.0
        q = tokenize(query)
        scores = []
        for tf in self._tf:
            dl, s = sum(tf.values()), 0.0
            for t in set(q):
                if t in tf:
                    idf = math.log(1 + (n - self._df[t] + 0.5) / (self._df[t] + 0.5))
                    s += idf * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * dl / avg))
            scores.append(s)
        return scores

    def search(self, query: str, k: int = 5, mode: str = "hybrid") -> list[dict]:
        if not self.chunks:
            return []
        kw = self._bm25(query)
        qv = self.embedder.embed([query])[0]
        sem = [_cos(qv, v) for v in self._vecs]
        rk = lambda sc: {i: r for r, i in enumerate(sorted(range(len(sc)), key=lambda i: -sc[i]))}
        r_kw, r_sem = rk(kw), rk(sem)
        fused = []
        for i in range(len(self.chunks)):
            if mode == "keyword":
                s = kw[i]
            elif mode == "semantic":
                s = sem[i]
            else:  # Reciprocal Rank Fusion, k=60
                s = (1 / (60 + r_kw[i]) if kw[i] > 0 else 0) + 1 / (60 + r_sem[i])
            fused.append((s, i))
        fused.sort(reverse=True)
        res = []
        for s, i in fused[:k]:
            if s <= 0:
                continue
            c = self.chunks[i]
            res.append({"file": c.file, "symbol": c.symbol, "start_line": c.start_line,
                        "end_line": c.end_line, "score": round(s, 5), "text": c.text})
        return res
