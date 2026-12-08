"""Syntax-aware chunking: one chunk per function/method/class body, with a fixed-window fallback
for module-level code and unparseable files. Metadata always keeps file, symbol, and line range."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from app.parsers.code_parser import parse_file

MAX_CHUNK_LINES = 80
FALLBACK_WINDOW = 40
FALLBACK_OVERLAP = 5


@dataclass
class Chunk:
    repo_id: str
    file: str
    symbol: str
    kind: str
    start_line: int
    end_line: int
    text: str

    @property
    def id(self) -> str:
        return f"{self.repo_id}:{self.file}:{self.start_line}-{self.end_line}"

    def metadata(self) -> dict:
        d = asdict(self)
        d.pop("text")
        return d


def _window(repo_id, file, lines, start, end, symbol="", kind="module"):
    out, i = [], start
    while i < end:
        j = min(i + FALLBACK_WINDOW, end)
        out.append(Chunk(repo_id, file, symbol, kind, i + 1, j, "\n".join(lines[i:j])))
        if j >= end:
            break
        i = j - FALLBACK_OVERLAP
    return out


def chunk_source(repo_id: str, file: str, source: str) -> list[Chunk]:
    lines = source.splitlines()
    if not lines:
        return []
    pf = parse_file(file, source)
    # Methods are chunked individually; classes are chunked only as a header summary.
    syms = [s for s in pf.symbols if s.kind in ("function", "method")]
    if not syms:
        return _window(repo_id, file, lines, 0, len(lines))
    chunks: list[Chunk] = []
    covered = [False] * len(lines)
    for s in syms:
        name = f"{s.parent}.{s.name}" if s.parent else s.name
        body = lines[s.start_line - 1:s.end_line]
        if len(body) > MAX_CHUNK_LINES:
            chunks += _window(repo_id, file, lines, s.start_line - 1, s.end_line, name, s.kind)
        else:
            chunks.append(Chunk(repo_id, file, name, s.kind, s.start_line, s.end_line, "\n".join(body)))
        for k in range(s.start_line - 1, min(s.end_line, len(lines))):
            covered[k] = True
    # leftover module-level lines (imports, constants, top-level code)
    i = 0
    while i < len(lines):
        if covered[i]:
            i += 1
            continue
        j = i
        while j < len(lines) and not covered[j]:
            j += 1
        if any(l.strip() for l in lines[i:j]):
            chunks += _window(repo_id, file, lines, i, j)
        i = j
    return sorted(chunks, key=lambda c: c.start_line)
