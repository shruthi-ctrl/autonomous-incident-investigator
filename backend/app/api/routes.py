"""REST + SSE endpoints. NOTE: written but not executed in the build sandbox (FastAPI was unavailable)."""
from __future__ import annotations
import asyncio
import json
import shutil
import tempfile
import threading
from pathlib import Path
from fastapi import APIRouter, HTTPException, UploadFile, File, Query
from fastapi.responses import PlainTextResponse, Response, StreamingResponse
from app.core import state
from app.models.schemas import GithubRepoIn, InvestigationIn, QuestionIn
from app.rag.retriever import RepoIndex
from app.security.paths import SecurityError
from app.services import ingestion
from app.services.pdf import text_to_pdf
from app.services.persistence import delete_investigation as _delete_inv, persist_investigation
from app.services.qa import answer_question, record_turn
from app.services.report import build_report, to_markdown
from app.tools.registry import ToolContext
from app.workflows.investigation import Investigation
from app.workflows.graph import run_investigation_graph

router = APIRouter(prefix="/api")


@router.get("/health", tags=["system"])
def health():
    return {"status": "ok", "llm_provider": state.settings.llm_provider, "store": type(state.store).__name__}


def _register_repo(repo_id: str, path: Path, name: str, source: str) -> dict:
    ix = state.new_index(repo_id)
    ix.clear()  # re-index = rebuild from scratch (no stale chunks)
    chunks = ingestion.collect_chunks(repo_id, path, state.settings)
    ix.add(chunks)
    state.indexes[repo_id] = ix
    doc = {"id": repo_id, "name": name, "source": source, "path": str(path), "status": "indexed",
           "file_count": len(ingestion.build_file_tree(path, state.settings)), "chunk_count": len(chunks)}
    state.store.put("repositories", repo_id, doc)
    return doc


@router.post("/repositories/github", status_code=201, tags=["repositories"])
def add_github(body: GithubRepoIn):
    try:
        repo_id, path = ingestion.clone_repo(body.url, state.settings.workspace_dir, state.settings)
    except SecurityError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"clone failed: {type(e).__name__}")
    return _register_repo(repo_id, path, body.url.rstrip("/").split("/")[-1], body.url)


@router.post("/repositories/upload", status_code=201, tags=["repositories"])
async def upload_zip(file: UploadFile = File(...)):
    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(400, "only .zip files are accepted")
    limit = state.settings.max_zip_mb * 1024 * 1024
    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
        size = 0
        while chunk := await file.read(65536):
            size += len(chunk)
            if size > limit:
                Path(tmp.name).unlink(missing_ok=True)
                raise HTTPException(413, "zip exceeds size limit")
            tmp.write(chunk)
    try:
        repo_id, path = ingestion.unpack_zip(tmp.name, state.settings.workspace_dir, state.settings)
    except SecurityError as e:
        raise HTTPException(400, str(e))
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return _register_repo(repo_id, path, Path(file.filename).stem, "zip")


@router.get("/repositories", tags=["repositories"])
def list_repos():
    return state.store.list("repositories")


@router.get("/repositories/{repo_id}/files", tags=["repositories"])
def repo_files(repo_id: str):
    repo = state.store.get("repositories", repo_id) or _404("repository")
    return {"files": ingestion.build_file_tree(Path(repo["path"]), state.settings)}


@router.post("/repositories/{repo_id}/reindex", tags=["repositories"])
def reindex(repo_id: str):
    repo = state.store.get("repositories", repo_id) or _404("repository")
    state.indexes.pop(repo_id, None)
    return _register_repo(repo_id, Path(repo["path"]), repo["name"], repo["source"])


@router.delete("/repositories/{repo_id}", status_code=204, tags=["repositories"])
def delete_repo(repo_id: str):
    repo = state.store.get("repositories", repo_id) or _404("repository")
    shutil.rmtree(repo["path"], ignore_errors=True)
    ix = state.indexes.pop(repo_id, None)
    if ix is not None:
        ix.clear()  # also drops the persisted Chroma collection when VECTOR_STORE=chroma
    state.store.delete("repositories", repo_id)


def _404(what: str):
    raise HTTPException(404, f"{what} not found")


def _run_in_background(inv: Investigation, ctx: ToolContext, llm, generate_fix: bool = True):
    s = state.settings

    def work():
        try:
            run_investigation_graph(llm, ctx, inv.description, max_iterations=s.max_iterations, token_budget=s.token_budget,
                              timeout_s=s.investigation_timeout, generate_fix=generate_fix, inv=inv)
        except Exception as e:
            inv.status = "error"
            from app.workflows.investigation import Event
            inv.events.append(Event(len(inv.events) + 1, "orchestrator", "terminate", f"Internal error: {type(e).__name__}"))
        finally:
            _persist(inv, ctx.repo_id)
    threading.Thread(target=work, daemon=True).start()


def _persist(inv: Investigation, repo_id: str):
    persist_investigation(state.store, inv, state.store.get("repositories", repo_id), repo_id)


@router.post("/investigations", status_code=202, tags=["investigations"])
def start_investigation(body: InvestigationIn):
    repo = state.store.get("repositories", body.repo_id) or _404("repository")
    index = state.get_index(body.repo_id) or _404("repository index")
    if not body.description.strip() and not body.log_text.strip():
        raise HTTPException(422, "provide an incident description or log text")
    try:
        llm = state.get_llm()
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    ctx = ToolContext(body.repo_id, Path(repo["path"]), index, state.settings, body.log_text)
    inv = Investigation(f"INC-{__import__('uuid').uuid4().hex[:8].upper()}", body.description or "See log")
    state.live[inv.incident_id] = inv
    _run_in_background(inv, ctx, llm)
    return {"incident_id": inv.incident_id, "status": "running"}


@router.get("/investigations/{iid}/stream", tags=["investigations"])
async def stream(iid: str):
    inv = state.live.get(iid) or _404("live investigation")

    async def gen():
        sent = 0
        while True:
            while sent < len(inv.events):
                e = inv.events[sent]; sent += 1
                yield f"data: {json.dumps({'seq': e.seq, 'agent': e.agent, 'kind': e.kind, 'summary': e.summary})}\n\n"
            if inv.status != "running" and sent >= len(inv.events):
                yield f"event: done\ndata: {json.dumps({'status': inv.status})}\n\n"
                return
            await asyncio.sleep(0.4)
    return StreamingResponse(gen(), media_type="text/event-stream")


@router.post("/investigations/{iid}/cancel", tags=["investigations"])
def cancel(iid: str):
    inv = state.live.get(iid) or _404("live investigation")
    inv.cancelled = True
    return {"status": "cancelling"}


@router.get("/investigations", tags=["investigations"])
def list_investigations(status: str | None = None, severity: str | None = None, q: str | None = None):
    docs = state.store.list("investigations")
    out = [{**{k: d[k] for k in ("id", "repo_id", "description", "status", "severity")}, "fix_status": d.get("fix_status")} for d in docs
           if (not status or d["status"] == status) and (not severity or d["severity"] == severity)
           and (not q or q.lower() in d["description"].lower())]
    return out


@router.get("/investigations/{iid}", tags=["investigations"])
def get_investigation(iid: str):
    return (state.store.get("investigations", iid) or _404("investigation"))["report"]


@router.get("/investigations/{iid}/patch", tags=["patches"])
def get_patch(iid: str):
    return state.store.get("patches", iid) or _404("patch")


@router.get("/investigations/{iid}/report", tags=["reports"])
def get_report(iid: str, format: str = Query("json", pattern="^(json|md|pdf)$")):
    rep = (state.store.get("investigations", iid) or _404("investigation"))["report"]
    if format == "md":
        return PlainTextResponse(to_markdown(rep), media_type="text/markdown")
    if format == "pdf":
        return Response(text_to_pdf(to_markdown(rep)), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{iid}.pdf"'})
    return rep


@router.post("/investigations/{iid}/patch/approve", tags=["patches"])
def approve_patch(iid: str):
    """Records explicit human approval. ACII never pushes to GitHub or edits your repo; apply the diff yourself."""
    p = state.store.get("patches", iid) or _404("patch")
    p["approved"] = True
    state.store.put("patches", iid, p)
    return {"approved": True, "diff": p["diff"]}


@router.delete("/investigations/{iid}", status_code=204, tags=["investigations"])
def delete_investigation(iid: str):
    state.live.pop(iid, None)
    if not _delete_inv(state.store, iid):
        _404("investigation")


@router.post("/qa", tags=["qa"])
def ask(body: QuestionIn):
    index = state.get_index(body.repo_id) or _404("repository")
    try:
        result = answer_question(state.get_llm(), index, body.question)
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    try:
        result["session_id"] = record_turn(state.store, body.session_id, body.repo_id, body.question, result)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return result


@router.get("/qa/sessions/{session_id}", tags=["qa"])
def get_session(session_id: str):
    return state.store.get("chat_sessions", session_id) or _404("chat session")
