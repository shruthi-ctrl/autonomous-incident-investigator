"""Repository ingestion: clone (GitPython) or unpack ZIP, filter files, build file tree, index chunks."""
from __future__ import annotations
import shutil
import uuid
from pathlib import Path
from app.core.config import Settings
from app.rag.chunker import chunk_source, Chunk
from app.security.paths import (SUPPORTED_SUFFIXES, SecurityError, is_binary, is_ignored,
                                safe_extract_zip, validate_github_url)


def new_repo_id() -> str:
    return uuid.uuid4().hex[:12]


def dir_size_mb(root: Path) -> float:
    return sum(f.stat().st_size for f in root.rglob("*") if f.is_file()) / 1048576


def clone_repo(url: str, workspace: str, settings: Settings) -> tuple[str, Path]:
    """Shallow-clone a public GitHub repo into the workspace. Returns (repo_id, path)."""
    validate_github_url(url)
    import git  # GitPython, imported lazily
    repo_id = new_repo_id()
    dest = Path(workspace) / repo_id
    git.Repo.clone_from(url, dest, depth=200, multi_options=["--no-tags"])
    if dir_size_mb(dest) > settings.max_repo_mb:
        shutil.rmtree(dest, ignore_errors=True)
        raise SecurityError("repository exceeds size limit")
    return repo_id, dest


def unpack_zip(zip_path: str, workspace: str, settings: Settings) -> tuple[str, Path]:
    repo_id = new_repo_id()
    dest = Path(workspace) / repo_id
    try:
        safe_extract_zip(zip_path, dest, settings.max_zip_mb)
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    return repo_id, dest


def iter_source_files(root: Path, settings: Settings):
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if not p.is_file() or p.is_symlink() or is_ignored(rel):
            continue
        if p.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue
        if p.stat().st_size > settings.max_file_kb * 1024 or is_binary(p):
            continue
        yield rel, p


def build_file_tree(root: Path, settings: Settings) -> list[str]:
    return [rel.as_posix() for rel, _ in iter_source_files(root, settings)]


def collect_chunks(repo_id: str, root: Path, settings: Settings) -> list[Chunk]:
    chunks: list[Chunk] = []
    for rel, p in iter_source_files(root, settings):
        chunks += chunk_source(repo_id, rel.as_posix(), p.read_text(encoding="utf-8", errors="replace"))
    return chunks
