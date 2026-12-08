"""Structured, read-only agent tools with validated inputs. No shell, no arbitrary filesystem access:
every path goes through safe_join against the repo root."""
from __future__ import annotations
import difflib
import inspect
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from app.core.config import Settings
from app.parsers.code_parser import parse_file
from app.parsers.log_parser import analyse_log
from app.rag.retriever import RepoIndex
from app.security.paths import SecurityError, safe_join, SUPPORTED_SUFFIXES, is_ignored
from app.security.redaction import redact_secrets


class ToolError(Exception):
    pass


@dataclass
class ToolContext:
    repo_id: str
    root: Path
    index: RepoIndex
    settings: Settings
    log_text: str = ""
    llm: object | None = None  # set by the workflow; used by generate_patch


def resolve_repo_path(root: Path, path: str) -> str:
    """Map log paths like /app/src/user.js to the repo-relative path src/user.js by suffix match.
    Anything containing '..' or not matching a real repo file is returned unchanged (and then rejected by safe_join)."""
    parts = [x for x in path.replace("\\", "/").split("/") if x not in ("", ".")]
    if ".." in parts:
        return path
    for i in range(len(parts)):
        cand = "/".join(parts[i:])
        if (Path(root) / cand).is_file():
            return cand
    return path


def _read(ctx: ToolContext, path: str) -> str:
    path = resolve_repo_path(ctx.root, path)
    p = safe_join(ctx.root, path)
    if not p.is_file() or is_ignored(p.relative_to(ctx.root.resolve())):
        raise ToolError(f"file not available: {path}")
    if p.stat().st_size > ctx.settings.max_file_kb * 1024:
        raise ToolError("file too large")
    text, _ = redact_secrets(p.read_text(encoding="utf-8", errors="replace"))
    return text


def list_repository_files(ctx, limit: int = 200) -> dict:
    files = [p.relative_to(ctx.root).as_posix() for p in sorted(ctx.root.rglob("*"))
             if p.is_file() and p.suffix in SUPPORTED_SUFFIXES and not is_ignored(p.relative_to(ctx.root))]
    return {"files": files[:limit], "total": len(files)}


def search_code(ctx, query: str, k: int = 5) -> dict:
    return {"results": ctx.index.search(query, k, mode="keyword")}


def semantic_code_search(ctx, query: str, k: int = 5) -> dict:
    return {"results": ctx.index.search(query, k, mode="hybrid")}


def read_file(ctx, path: str, start_line: int = 1, end_line: int = 200) -> dict:
    lines = _read(ctx, path).splitlines()
    s, e = max(1, start_line), min(len(lines), end_line, start_line + 399)
    return {"path": path, "start_line": s, "end_line": e,
            "content": "\n".join(f"{i}: {lines[i-1]}" for i in range(s, e + 1))}


def read_function(ctx, path: str, name: str) -> dict:
    src = _read(ctx, path)
    pf = parse_file(path, src)
    for s in pf.symbols:
        if s.name == name or f"{s.parent}.{s.name}" == name:
            body = src.splitlines()[s.start_line - 1:s.end_line]
            return {"path": path, "name": name, "start_line": s.start_line, "end_line": s.end_line,
                    "signature": s.signature, "content": "\n".join(body)}
    raise ToolError(f"function {name} not found in {path}")


def analyse_logs(ctx, log_text: str | None = None) -> dict:
    a = analyse_log(log_text or ctx.log_text)
    return a.to_dict()


def find_related_functions(ctx, name: str, k: int = 8) -> dict:
    """Callers/mentions of `name` across the repo (word-boundary match on indexed chunks)."""
    pat = re.compile(rf"\b{re.escape(name)}\b")
    hits = [{"file": c.file, "symbol": c.symbol, "start_line": c.start_line, "end_line": c.end_line}
            for c in ctx.index.chunks if pat.search(c.text) and c.symbol != name]
    return {"name": name, "related": hits[:k]}


def analyse_dependencies(ctx) -> dict:
    deps: dict[str, list[str]] = {}
    for p in ctx.root.rglob("*"):
        rel = p.relative_to(ctx.root)
        if p.is_file() and p.suffix in SUPPORTED_SUFFIXES and not is_ignored(rel):
            deps[rel.as_posix()] = sorted(set(parse_file(rel.as_posix(), p.read_text(errors="replace")).imports))
    manifests = {m: _read(ctx, m)[:2000] for m in ("requirements.txt", "package.json") if (ctx.root / m).is_file()}
    return {"imports": deps, "manifests": manifests}


def get_git_history(ctx, path: str | None = None, limit: int = 10) -> dict:
    try:
        import git
        repo = git.Repo(ctx.root)
    except Exception:
        return {"commits": [], "note": "no git history available (not a git repo, e.g. ZIP upload)"}
    kw = {"paths": path} if path else {}
    return {"commits": [{"sha": c.hexsha[:10], "author": c.author.name, "date": c.committed_datetime.isoformat(),
                         "message": c.message.strip().splitlines()[0]}
                        for c in repo.iter_commits(max_count=min(limit, 30), **kw)],
            "note": "recent commits are correlation, not proof of causation"}


def get_commit_diff(ctx, sha: str, path: str | None = None) -> dict:
    if not re.fullmatch(r"[0-9a-f]{7,40}", sha):
        raise ToolError("invalid commit sha")
    import git
    c = git.Repo(ctx.root).commit(sha)
    diff = c.repo.git.show(sha, "--format=", "--unified=3", *(["--", path] if path else []))
    diff, _ = redact_secrets(diff)
    return {"sha": sha, "diff": diff[:8000]}


def make_unified_diff(path: str, original: str, fixed: str) -> str:
    return "".join(difflib.unified_diff(original.splitlines(True), fixed.splitlines(True),
                                        f"a/{path}", f"b/{path}"))


_ALLOWED_TEST_CMDS = (["python", "-m", "pytest", "-q"], ["python", "-m", "unittest", "-q"], ["npm", "test"])


def detect_test_command(root: Path) -> list[str] | None:
    """Pick an allow-listed test command from the repo layout (never executes anything itself)."""
    root = Path(root)
    if (root / "tests").is_dir() or any(root.glob("test_*.py")):
        return ["python", "-m", "pytest", "-q"]
    if (root / "package.json").is_file() and '"test"' in (root / "package.json").read_text(errors="replace"):
        return ["npm", "test"]
    return None


def validate_patch(ctx, path: str, fixed_source: str, test_command: list[str] | None = None) -> dict:
    """Copy the repo, apply the fix, syntax-check, and (only if Docker is available) run tests
    in a network-less, memory-limited container. Otherwise the result is explicitly 'unverified'."""
    path = resolve_repo_path(ctx.root, path)
    original = _read(ctx, path)
    res = {"path": path, "syntax_ok": False, "tests": None, "status": "unverified", "details": ""}
    if path.endswith(".py"):
        try:
            compile(fixed_source, path, "exec")
            res["syntax_ok"] = True
        except SyntaxError as e:
            res.update(status="failed", details=f"syntax error: {e.msg} line {e.lineno}")
            return res
    else:
        res["details"] = "syntax check only implemented for Python"
    if not test_command:
        res["details"] += " no test command supplied; fix is unverified"
        return res
    if list(test_command) not in [list(c) for c in _ALLOWED_TEST_CMDS]:
        raise ToolError(f"test command not allowed; choose one of {[' '.join(c) for c in _ALLOWED_TEST_CMDS]}")
    with tempfile.TemporaryDirectory() as tmp:
        ignore = shutil.ignore_patterns(".git", "node_modules", "__pycache__")
        before_dir, after_dir = Path(tmp) / "before", Path(tmp) / "after"
        shutil.copytree(ctx.root, before_dir, ignore=ignore)
        shutil.copytree(ctx.root, after_dir, ignore=ignore)
        safe_join(after_dir, path).write_text(fixed_source)
        before = _docker_test(ctx, before_dir, list(test_command))  # baseline: tests on the ORIGINAL code
        after = _docker_test(ctx, after_dir, list(test_command))    # tests on the PATCHED copy
    res.update(after)
    res["before"] = before
    if after["status"] == "unverified":
        res["details"] = after.get("details", "")
    elif after["status"] == "passed":
        res["details"] = f"tests before patch: {before['status']}; after patch: passed"
    return res


def _docker_test(ctx: ToolContext, work: Path, test_command: list[str]) -> dict:
    """Run tests in a locked-down container: no network, memory/CPU/PID limits, read-only mount, no capabilities."""
    s = ctx.settings
    if shutil.which("docker") is None:
        return {"status": "unverified", "details": "Docker unavailable; tests not run; result is unverified"}
    cmd = ["docker", "run", "--rm", "--network", "none", f"--memory={s.sandbox_memory_mb}m", "--cpus=1",
           "--pids-limit=128", "--read-only", "--tmpfs", "/tmp", "--cap-drop=ALL",
           "--security-opt=no-new-privileges", "-v", f"{work}:/work:ro", "-w", "/work", s.sandbox_image,
           *test_command]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=s.sandbox_timeout)
        if r.returncode == 125:  # `docker run` itself failed (e.g. sandbox image missing)
            return {"status": "unverified", "details": f"sandbox failed to start: {(r.stderr or '')[-300:]}"}
        return {"tests": {"returncode": r.returncode, "output": (r.stdout + r.stderr)[-3000:]},
                "status": "passed" if r.returncode == 0 else "failed"}
    except subprocess.TimeoutExpired:
        return {"status": "failed", "details": "test run timed out"}


def run_tests(ctx, test_command: list[str] | None = None) -> dict:
    """Run the repository's own tests on an unmodified copy, only inside the Docker sandbox.
    The command must be one of a small allow-list (no arbitrary commands)."""
    cmd = test_command or ["python", "-m", "pytest", "-q"]
    if cmd not in [list(c) for c in _ALLOWED_TEST_CMDS]:
        raise ToolError(f"test command not allowed; choose one of {[' '.join(c) for c in _ALLOWED_TEST_CMDS]}")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "repo"
        shutil.copytree(ctx.root, work, ignore=shutil.ignore_patterns(".git", "node_modules", "__pycache__"))
        return _docker_test(ctx, work, cmd)


def generate_patch(ctx, path: str, function: str, root_cause: str) -> dict:
    """Ask the LLM for a corrected version of one function. Returns code + diff only; nothing is written to disk."""
    if ctx.llm is None:
        raise ToolError("no LLM configured for patch generation")
    from app.workflows.investigation import FIX_SYSTEM, _json
    from app.security.redaction import wrap_untrusted
    f = read_function(ctx, path, function)
    out = _json(ctx.llm.complete(FIX_SYSTEM, f"Root cause: {root_cause}\n" + wrap_untrusted(f["content"], "code"), True).text)
    if not out or not out.get("fixed_function_source"):
        raise ToolError("LLM returned no usable patch")
    fixed = out["fixed_function_source"]
    return {"path": path, "function": function, "fixed_function_source": fixed,
            "diff": make_unified_diff(path, f["content"] + "\n", fixed.rstrip("\n") + "\n"),
            "explanation": out.get("explanation", ""), "side_effects": out.get("side_effects", []),
            "regression_tests": out.get("regression_tests", [])}


TOOLS: dict[str, Callable] = {
    "list_repository_files": list_repository_files, "search_code": search_code,
    "semantic_code_search": semantic_code_search, "read_file": read_file, "read_function": read_function,
    "analyse_logs": analyse_logs, "find_related_functions": find_related_functions,
    "analyse_dependencies": analyse_dependencies, "get_git_history": get_git_history,
    "get_commit_diff": get_commit_diff, "generate_patch": generate_patch,
    "validate_patch": validate_patch, "run_tests": run_tests,
}


def _params(fn):
    return list(inspect.signature(fn).parameters.values())[1:]  # first parameter is always ctx


def tool_signature(name: str) -> str:
    """Human/LLM-readable signature, e.g. read_function(path:str, name:str)."""
    parts = []
    for p in _params(TOOLS[name]):
        ann = "any" if p.annotation is inspect.Parameter.empty else str(p.annotation)
        parts.append(f"{p.name}:{ann}" + ("" if p.default is inspect.Parameter.empty else f"={p.default!r}"))
    return f"{name}({', '.join(parts)})"


def _type_ok(ann: str, value) -> bool:
    nullable = "None" in ann
    base = ann.replace("| None", "").replace("None |", "").strip()
    if value is None:
        return nullable
    if base == "str":
        return isinstance(value, str) and len(value) <= 100_000
    if base == "int":
        return isinstance(value, int) and not isinstance(value, bool) and -10**9 < value < 10**9
    if base == "list[str]":
        return isinstance(value, list) and len(value) <= 20 and all(isinstance(x, str) and len(x) <= 200 for x in value)
    return True


def validate_args(name: str, args: dict) -> None:
    """Reject unknown, missing or wrongly-typed arguments BEFORE the tool runs (structured input schema)."""
    if not isinstance(args, dict):
        raise ToolError("tool arguments must be an object")
    params = {p.name: p for p in _params(TOOLS[name])}
    unknown = set(args) - set(params)
    if unknown:
        raise ToolError(f"unknown argument(s) for {name}: {sorted(unknown)}")
    for pname, p in params.items():
        if pname not in args:
            if p.default is inspect.Parameter.empty:
                raise ToolError(f"missing required argument '{pname}' for {name}")
            continue
        ann = "any" if p.annotation is inspect.Parameter.empty else str(p.annotation)
        if not _type_ok(ann, args[pname]):
            raise ToolError(f"argument '{pname}' for {name} must be {ann}")


def execute_tool(ctx: ToolContext, name: str, args: dict) -> dict:
    """Single choke point: whitelist lookup, argument filtering, error normalisation."""
    fn = TOOLS.get(name)
    if fn is None:
        return {"status": "error", "error": f"unknown tool: {name}"}
    try:
        validate_args(name, args)
        return {"status": "ok", "result": fn(ctx, **args)}
    except (ToolError, SecurityError, TypeError, FileNotFoundError) as e:
        return {"status": "error", "error": str(e)}
    except Exception as e:  # git/docker/etc: never crash the investigation
        return {"status": "error", "error": f"{type(e).__name__}: {e}"}
