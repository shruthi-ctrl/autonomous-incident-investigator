"""Process-wide singletons for the single-user v1 (no auth; do not expose publicly)."""
from __future__ import annotations
import os
import threading
from pathlib import Path
from app.core.config import load_settings
from app.database.store import InMemoryStore, MongoStore
from app.rag.retriever import RepoIndex, HashingEmbedder
from app.services.ingestion import collect_chunks
from app.services.llm import build_provider
from app.workflows.investigation import Investigation

settings = load_settings()
Path(settings.workspace_dir).mkdir(parents=True, exist_ok=True)


def _make_store():
    if os.getenv("STORE", "mongo") == "memory":
        return InMemoryStore()
    try:
        s = MongoStore(os.getenv("MONGO_URI", "mongodb://localhost:27017"), os.getenv("MONGO_DB", "acii"))
        s._db.command("ping")
        return s
    except Exception:  # fall back so the app still starts; data is lost on restart
        return InMemoryStore()


store = _make_store()
indexes: dict[str, RepoIndex] = {}
live: dict[str, Investigation] = {}
cancel_flags: dict[str, threading.Event] = {}


def get_embedder():
    if os.getenv("EMBEDDER", "hashing") == "sentence-transformers":
        from app.rag.retriever import SentenceTransformerEmbedder
        return SentenceTransformerEmbedder()
    return HashingEmbedder()


def new_index(repo_id: str) -> RepoIndex:
    """VECTOR_STORE=chroma persists vectors in ChromaDB (CHROMA_DIR); default is in-memory."""
    if os.getenv("VECTOR_STORE", "memory") == "chroma":
        from app.rag.chroma_store import ChromaRepoIndex
        return ChromaRepoIndex(repo_id, get_embedder(), os.getenv("CHROMA_DIR", "./data/chroma"))
    return RepoIndex(repo_id, get_embedder())


def get_index(repo_id: str) -> RepoIndex | None:
    if repo_id in indexes:
        return indexes[repo_id]
    repo = store.get("repositories", repo_id)
    if not repo or not Path(repo["path"]).is_dir():
        return None
    ix = new_index(repo_id)
    if not (hasattr(ix, "load") and ix.load()):  # restart: reuse persisted vectors if present
        ix.add(collect_chunks(repo_id, Path(repo["path"]), settings))
    indexes[repo_id] = ix
    return ix


def get_llm():
    if settings.llm_provider not in ("openai", "gemini"):
        raise RuntimeError("Set LLM_PROVIDER=openai or gemini and the matching API key in .env")
    return build_provider(settings.llm_provider, dict(os.environ))
