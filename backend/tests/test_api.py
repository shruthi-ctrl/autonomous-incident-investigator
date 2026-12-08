"""End-to-end API tests via FastAPI TestClient with a scripted (mock) LLM and the in-memory store.
They run only where FastAPI is installed (CI / your machine); in a bare environment they are skipped silently.
They have NOT been executed in the build sandbox."""
import io, os, tempfile, time, zipfile
from pathlib import Path

os.environ.setdefault("STORE", "memory")
os.environ.setdefault("WORKSPACE_DIR", tempfile.mkdtemp(prefix="acii_ws_"))
os.environ.setdefault("VECTOR_STORE", "memory")

try:
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core import state
except ImportError:  # FastAPI not installed
    TestClient = None

from tests.helpers import no_docker, skip
from tests.test_core import DEMO, _scripted_llm


def _zip_demo() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for p in DEMO.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts:
                z.write(p, p.relative_to(DEMO).as_posix())
    return buf.getvalue()


def _upload(c):
    r = c.post("/api/repositories/upload", files={"file": ("demo.zip", _zip_demo(), "application/zip")})
    assert r.status_code == 201, r.text
    return r.json()


def test_api_health_and_validation():
    if TestClient is None:
        skip('FastAPI not installed')
    c = TestClient(app)
    assert c.get("/api/health").json()["status"] == "ok"
    assert c.post("/api/repositories/github", json={"url": "https://evil.com/a/b"}).status_code == 400
    assert c.post("/api/repositories/upload", files={"file": ("x.txt", b"hi", "text/plain")}).status_code == 400
    assert c.post("/api/investigations", json={"repo_id": "nope1234", "description": "x"}).status_code == 404


def test_api_full_investigation_flow():
    if TestClient is None:
        skip('FastAPI not installed')
    c = TestClient(app)
    repo = _upload(c)
    assert repo["file_count"] >= 2 and repo["chunk_count"] > 0
    assert "app/stats.py" in c.get(f"/api/repositories/{repo['id']}/files").json()["files"]
    # no LLM configured -> 503 with a clear message
    state.settings = state.settings.__class__(**{**state.settings.__dict__, "llm_provider": "mock"})
    r = c.post("/api/investigations", json={"repo_id": repo["id"], "description": "crash", "log_text": "x"})
    assert r.status_code == 503
    # scripted LLM injected
    state.get_llm = lambda: _scripted_llm()
    log = (DEMO / "incident.log").read_text()
    with no_docker():
        r = c.post("/api/investigations", json={"repo_id": repo["id"], "description": "report crashes", "log_text": log})
        assert r.status_code == 202
        iid = r.json()["incident_id"]
        for _ in range(100):
            g = c.get(f"/api/investigations/{iid}")
            if g.status_code == 200:
                break
            time.sleep(0.1)
    assert g.status_code == 200
    rep = g.json()
    assert rep["status"] == "completed" and rep["root_cause"]["file"] == "app/stats.py"
    with c.stream("GET", f"/api/investigations/{iid}/stream") as s:
        text = "".join(s.iter_text())
    assert "event: done" in text and "analyse_logs" in text
    patch = c.get(f"/api/investigations/{iid}/patch").json()
    assert "if values else 0" in patch["fixed"] and patch["approved"] is False
    assert c.post(f"/api/investigations/{iid}/patch/approve").json()["approved"] is True
    assert "# Incident Report" in c.get(f"/api/investigations/{iid}/report?format=md").text
    pdf = c.get(f"/api/investigations/{iid}/report?format=pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert [i["id"] for i in c.get("/api/investigations?status=completed").json()] == [iid]
    assert c.get("/api/investigations?q=zzzz-no-match").json() == []
    # Q&A with persisted session
    state.get_llm = lambda: __import__("app.services.llm", fromlist=["MockProvider"]).MockProvider(lambda s, u: "answer")
    a1 = c.post("/api/qa", json={"repo_id": repo["id"], "question": "how is average computed?"}).json()
    a2 = c.post("/api/qa", json={"repo_id": repo["id"], "question": "and percentage?", "session_id": a1["session_id"]}).json()
    assert a1["citations"] and a2["session_id"] == a1["session_id"]
    assert len(c.get(f"/api/qa/sessions/{a1['session_id']}").json()["turns"]) == 2
    # cleanup
    assert c.delete(f"/api/investigations/{iid}").status_code == 204
    assert c.get(f"/api/investigations/{iid}").status_code == 404
    assert c.post(f"/api/repositories/{repo['id']}/reindex").status_code == 200
    assert c.delete(f"/api/repositories/{repo['id']}").status_code == 204
