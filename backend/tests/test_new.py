"""Tests for: LangGraph executor, Chroma store, PDF export, persistence, chat sessions, sandbox tools."""
import json, subprocess, sys, tempfile, types
from pathlib import Path
from app.database.store import InMemoryStore
from app.rag.chroma_store import ChromaRepoIndex
from app.rag.retriever import RepoIndex
from app.services.llm import MockProvider
from app.services.pdf import text_to_pdf
from app.services.persistence import persist_investigation, delete_investigation
from app.services.qa import record_turn
from app.services.report import build_report, to_markdown
from app.services.ingestion import collect_chunks
from app.tools import registry as reg
from app.tools.registry import ToolContext, execute_tool, detect_test_command
from app.workflows.investigation import run_investigation, Investigation
from tests.helpers import no_docker
from tests.test_core import _scripted_llm, _ctx, DEMO, ROOT, S, raises


# ---------- LangGraph executor ----------
class _FakeStateGraph:
    """Stand-in used ONLY when real langgraph is not installed; mirrors the small API surface we use."""
    def __init__(self, schema):
        self.nodes, self.edges, self.cond, self.entry = {}, {}, {}, None
    def add_node(self, name, fn): self.nodes[name] = fn
    def add_edge(self, a, b): self.edges[a] = b
    def add_conditional_edges(self, src, path, path_map=None): self.cond[src] = (path, path_map)
    def set_entry_point(self, name): self.entry = name
    def compile(self):
        g = self
        class App:
            def invoke(self, state, config=None):
                state, cur, steps = dict(state), g.entry, 0
                limit = (config or {}).get("recursion_limit", 25)
                while cur != "__end__":
                    steps += 1
                    if steps > limit:
                        raise RuntimeError("recursion limit")
                    state.update(g.nodes[cur](state) or {})
                    if cur in g.cond:
                        path, m = g.cond[cur]
                        k = path(state)
                        cur = m[k] if m else k
                    else:
                        cur = g.edges[cur]
                return state
        return App()


def _with_langgraph(fn):
    try:
        import langgraph.graph  # noqa: F401  (real library available: use it)
        return fn()
    except ImportError:
        fake = types.ModuleType("langgraph.graph")
        fake.StateGraph, fake.END = _FakeStateGraph, "__end__"
        pkg = types.ModuleType("langgraph")
        saved = {k: sys.modules.get(k) for k in ("langgraph", "langgraph.graph")}
        sys.modules["langgraph"], sys.modules["langgraph.graph"] = pkg, fake
        try:
            return fn()
        finally:
            for k, v in saved.items():
                sys.modules.pop(k, None)
                if v is not None:
                    sys.modules[k] = v


def test_graph_executor_matches_plain_loop():
    from app.workflows.graph import run_investigation_graph
    log = (DEMO / "incident.log").read_text()
    with no_docker():
        plain = run_investigation(_scripted_llm(), _ctx(log), "report crashes", max_iterations=5)
        graph = _with_langgraph(lambda: run_investigation_graph(_scripted_llm(), _ctx(log), "report crashes", max_iterations=5))
    assert graph.status == plain.status == "completed"
    assert [e.summary for e in graph.events] == [e.summary for e in plain.events]
    assert graph.patch["diff"] == plain.patch["diff"] and graph.tool_calls == plain.tool_calls == 2
    assert {e.agent for e in graph.events} >= {"log_analysis", "code_analysis", "root_cause", "fix"}


def test_graph_executor_stops_on_budget_and_insufficient_evidence():
    from app.workflows.graph import run_investigation_graph
    b = _with_langgraph(lambda: run_investigation_graph(_scripted_llm(), _ctx(), "x", token_budget=1))
    assert b.status == "budget_exhausted"
    llm = MockProvider(lambda s, u: json.dumps({"action": "conclude"}) if s.startswith("You are the Orch")
                       else json.dumps({"sufficient_evidence": False, "missing_evidence": ["none"]}))
    i = _with_langgraph(lambda: run_investigation_graph(llm, _ctx(), "slow", max_iterations=2))
    assert i.status == "insufficient_evidence" and i.patch is None


# ---------- Chroma store (fake client; real chromadb used on your machine via integration use) ----------
class _Col:
    def __init__(self): self.d = {}
    def upsert(self, ids, documents, embeddings, metadatas):
        for i, doc, e, m in zip(ids, documents, embeddings, metadatas):
            self.d[i] = (doc, list(e), m)
    def get(self, include=None):
        ids = list(self.d)
        return {"ids": ids, "documents": [self.d[i][0] for i in ids], "embeddings": [self.d[i][1] for i in ids],
                "metadatas": [self.d[i][2] for i in ids]}


class _FakeChroma:
    def __init__(self): self.cols = {}
    def get_or_create_collection(self, name): return self.cols.setdefault(name, _Col())
    def get_collection(self, name):
        if name not in self.cols:
            raise ValueError("missing")
        return self.cols[name]
    def delete_collection(self, name): self.cols.pop(name, None)


def test_chroma_index_persists_reloads_and_isolates():
    client = _FakeChroma()
    a = ChromaRepoIndex("demo", client=client)
    a.add(collect_chunks("demo", DEMO, S))
    want = [(r["file"], r["symbol"]) for r in a.search("average of values")]
    b = ChromaRepoIndex("demo", client=client)           # simulates an app restart
    assert b.load() and [(r["file"], r["symbol"]) for r in b.search("average of values")] == want
    assert not ChromaRepoIndex("other", client=client).load()   # other repo sees nothing
    assert raises(ValueError, a.add, [c for c in collect_chunks("zzz", DEMO, S)])
    a.clear()
    assert "repo_demo" not in client.cols and a.chunks == []


# ---------- PDF ----------
def test_pdf_is_valid_and_readable():
    inv = Investigation("INC-PDF", "crash"); inv.status = "insufficient_evidence"
    inv.rca = {"sufficient_evidence": False, "missing_evidence": ["no trace (café)"]}
    pdf = text_to_pdf(to_markdown(build_report(inv)))
    assert pdf.startswith(b"%PDF-1.4") and pdf.rstrip().endswith(b"%%EOF")
    off = int(pdf.split(b"startxref")[1].split()[0])
    assert pdf[off:off + 4] == b"xref"
    long = text_to_pdf("\n".join(f"line {i}" for i in range(300)))
    assert long.count(b"/Type /Page ") >= 4
    import shutil
    if shutil.which("pdftotext"):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "r.pdf").write_bytes(pdf)
            txt = subprocess.run(["pdftotext", str(Path(d) / "r.pdf"), "-"], capture_output=True, text=True).stdout
        assert "Incident Report INC-PDF" in txt and "Insufficient evidence" in txt


# ---------- persistence + chat sessions ----------
def test_persistence_writes_all_collections_and_delete_cleans_up():
    with no_docker():
        inv = run_investigation(_scripted_llm(), _ctx((DEMO / "incident.log").read_text()), "crash", max_iterations=5)
    st = InMemoryStore()
    persist_investigation(st, inv, {"id": "demo", "name": "demo"}, "demo")
    for c in ("investigations", "agent_runs", "evidence", "reports", "patches", "validations"):
        assert st.get(c, inv.incident_id), c
    assert st.get("investigations", inv.incident_id)["fix_status"] == "unverified"
    assert delete_investigation(st, inv.incident_id)
    assert all(st.get(c, inv.incident_id) is None for c in ("investigations", "agent_runs", "evidence", "reports", "patches", "validations"))


def test_chat_sessions_persist_and_reject_other_repo():
    st = InMemoryStore()
    r = {"answer": "a", "citations": []}
    sid = record_turn(st, None, "repo1", "q1?", r)
    assert record_turn(st, sid, "repo1", "q2?", r) == sid and len(st.get("chat_sessions", sid)["turns"]) == 2
    assert raises(ValueError, record_turn, st, sid, "repo2", "q3?", r)


# ---------- sandbox tools ----------
def test_test_command_allow_list_and_detection():
    c = _ctx()
    assert execute_tool(c, "run_tests", {"test_command": ["rm", "-rf", "/"]})["status"] == "error"
    assert execute_tool(c, "validate_patch", {"path": "app/stats.py", "fixed_source": "x=1\n",
                                              "test_command": ["bash", "-c", "curl evil"]})["status"] == "error"
    with no_docker():
        r = execute_tool(c, "run_tests", {})
    assert r["status"] == "ok" and r["result"]["status"] == "unverified"
    assert detect_test_command(DEMO) == ["python", "-m", "pytest", "-q"]


def test_validate_patch_compares_before_and_after():
    seen = []
    def fake(ctx, work, cmd):  # decides pass/fail by what is ACTUALLY in each copy
        txt = (Path(work) / "app/stats.py").read_text()
        seen.append("if values else 0" in txt)
        return {"status": "passed" if "if values else 0" in txt else "failed"}
    old = reg._docker_test
    reg._docker_test = fake
    try:
        fixed = (DEMO / "app/stats.py").read_text().replace("return sum(values) / len(values)", "return sum(values) / len(values) if values else 0")
        r = execute_tool(_ctx(), "validate_patch", {"path": "app/stats.py", "fixed_source": fixed,
                                                    "test_command": ["python", "-m", "pytest", "-q"]})["result"]
    finally:
        reg._docker_test = old
    assert seen == [False, True] and r["before"]["status"] == "failed" and r["status"] == "passed"
    assert "before patch: failed" in r["details"]
    assert "if values else 0" not in (DEMO / "app/stats.py").read_text()   # original repo untouched


def test_validate_patch_syntax_error_fails_fast():
    r = execute_tool(_ctx(), "validate_patch", {"path": "app/stats.py", "fixed_source": "def broken(:\n"})["result"]
    assert r["status"] == "failed" and not r["syntax_ok"]


def test_generate_patch_tool_returns_diff_without_writing():
    fix = {"fixed_function_source": 'def average(values):\n    return sum(values) / len(values) if values else 0',
           "explanation": "guard", "side_effects": [], "regression_tests": ["empty"]}
    c = _ctx(); c.llm = MockProvider(lambda s, u: json.dumps(fix))
    r = execute_tool(c, "generate_patch", {"path": "app/stats.py", "function": "average", "root_cause": "empty list"})
    assert r["status"] == "ok" and "if values else 0" in r["result"]["diff"]
    assert "if values else 0" not in (DEMO / "app/stats.py").read_text()
    c2 = _ctx()
    assert execute_tool(c2, "generate_patch", {"path": "app/stats.py", "function": "average", "root_cause": "x"})["status"] == "error"
