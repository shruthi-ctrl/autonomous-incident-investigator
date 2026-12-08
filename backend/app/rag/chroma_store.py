"""ChromaDB persistence for the hybrid index. Chroma stores chunks, vectors and metadata durably (one collection
per repository = isolation); the BM25 side is rebuilt in memory from the stored chunks, so restarts do not re-embed."""
from __future__ import annotations
from collections import Counter
from app.rag.chunker import Chunk
from app.rag.retriever import Embedder, RepoIndex, tokenize


def _client(path: str):
    import chromadb  # lazy: heavy import
    return chromadb.PersistentClient(path=path)


class ChromaRepoIndex(RepoIndex):
    def __init__(self, repo_id: str, embedder: Embedder | None = None, path: str = "./data/chroma", client=None):
        super().__init__(repo_id, embedder)
        self._path, self._client = path, client
        self._name = f"repo_{repo_id}"

    @property
    def client(self):
        if self._client is None:
            self._client = _client(self._path)
        return self._client

    def add(self, chunks: list[Chunk]) -> None:
        start = len(self.chunks)
        super().add(chunks)  # validates repo_id, builds BM25 + vectors
        if not chunks:
            return
        col = self.client.get_or_create_collection(self._name)
        col.upsert(ids=[c.id for c in chunks], documents=[c.text for c in chunks],
                   embeddings=self._vecs[start:], metadatas=[c.metadata() for c in chunks])

    def clear(self) -> None:
        try:
            self.client.delete_collection(self._name)
        except Exception:  # collection may not exist yet
            pass
        client, path = self._client, self._path
        super().clear()
        self._client, self._path = client, path

    def load(self) -> bool:
        """Rebuild the in-memory side from Chroma. Returns False if nothing is stored for this repo."""
        try:
            col = self.client.get_collection(self._name)
        except Exception:
            return False
        data = col.get(include=["documents", "metadatas", "embeddings"])
        if not data["ids"]:
            return False
        for doc, meta, vec in zip(data["documents"], data["metadatas"], data["embeddings"]):
            if meta["repo_id"] != self.repo_id:  # defence in depth
                continue
            c = Chunk(meta["repo_id"], meta["file"], meta["symbol"], meta["kind"], int(meta["start_line"]),
                      int(meta["end_line"]), doc)
            tf = Counter(tokenize(f"{c.file} {c.symbol} {c.text}"))
            self.chunks.append(c)
            self._tf.append(tf)
            self._df.update(tf.keys())
            self._vecs.append(list(vec))
        return True

    def delete(self) -> None:
        self.clear()
