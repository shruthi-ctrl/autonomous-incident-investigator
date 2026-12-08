import json
from pathlib import Path
from app.core.config import Settings
from app.database.store import InMemoryStore
from app.evaluation.runner import run_agent, run_baseline, summarize, same_file
from app.rag.retriever import RepoIndex
from app.services.ingestion import collect_chunks
from app.services.llm import MockProvider
from app.services.qa import answer_question
from app.services.report import build_report, to_markdown
from app.tools.registry import ToolContext, execute_tool, resolve_repo_path
from app.workflows.investigation import run_investigation
from tests.helpers import no_docker
from tests.test_core import _scripted_llm, _ctx, DEMO, ROOT, S

REPOS = ROOT / "demo-repositories"


def test_log_absolute_path_resolves_to_repo_file_but_not_outside():
    js = REPOS / "demo-js-api"
    assert resolve_repo_path(js, "/app/src/user.js") == "src/user.js"
    ix = RepoIndex("js"); ix.add(collect_chunks("js", js, S))
    c = ToolContext("js", js, ix, S)
    assert execute_tool(c, "read_function", {"path": "/app/src/user.js", "name": "getDisplayName"})["status"] == "ok"
    assert execute_tool(c, "read_file", {"path": "/etc/passwd"})["status"] == "error"
    assert execute_tool(c, "read_file", {"path": "src/../../x"})["status"] == "error"


def test_all_demo_repos_have_parseable_sources_and_incident_files():
    incs = json.loads((ROOT / "evaluation-datasets" / "incidents.json").read_text())
    assert len(incs) == 20 and len({i["id"] for i in incs}) == 20
    for i in incs:
        d = REPOS / i["repo"]
        assert (d / i["log_file"]).is_file()
        ix = RepoIndex(i["repo"]); ix.add(collect_chunks(i["repo"], d, S))
        names = {c.symbol for c in ix.chunks}
        assert (REPOS / i["repo"] / i["expected"]["file"]).is_file(), i["id"]
        if i["expected"]["function"]:  # None = module-level code (e.g. a bad import)
            assert i["expected"]["function"] in names, i["id"]


def test_every_log_incident_parses_and_points_into_the_repo():
    from app.parsers.log_parser import analyse_log
    from app.tools.registry import resolve_repo_path
    incs = json.loads((ROOT / "evaluation-datasets" / "incidents.json").read_text())
    parsed = 0
    for i in incs:
        if not i["log_file"].endswith(".log"):
            continue  # description-only incidents have no stack trace
        a = analyse_log((REPOS / i["repo"] / i["log_file"]).read_text())
        assert a.error_type and a.failure_location, i["id"]
        rel = resolve_repo_path(REPOS / i["repo"], a.failure_location.file)
        assert (REPOS / i["repo"] / rel).is_file(), (i["id"], a.failure_location.file)
        parsed += 1
    assert parsed >= 14


def test_report_from_real_investigation_and_markdown():
    with no_docker():
        inv = run_investigation(_scripted_llm(), _ctx((DEMO / "incident.log").read_text()), "crash", max_iterations=5)
    r = build_report(inv, {"id": "demo", "name": "demo-division-by-zero"})
    assert r["incident_id"] == inv.incident_id and r["error_analysis"]["error_type"] == "ZeroDivisionError"
    assert any("not verified" in u for u in r["remaining_uncertainties"])
    md = to_markdown(r)
    assert "hypothesis, not confirmed" in md and "```diff" in md and r["incident_id"] in md
    json.dumps(r)  # must be JSON-serialisable


def test_report_for_insufficient_evidence_makes_no_claims():
    llm = MockProvider(lambda s, u: json.dumps({"action": "conclude"}) if s.startswith("You are the Orch")
                       else json.dumps({"sufficient_evidence": False, "missing_evidence": ["no stack trace"]}))
    inv = run_investigation(llm, _ctx(), "slow", max_iterations=2)
    md = to_markdown(build_report(inv))
    assert "Insufficient evidence" in md and "Proposed solution" not in md and "no stack trace" in md


def test_qa_citations_come_from_retrieval():
    llm = MockProvider(lambda s, u: "average divides by len(values)")
    ix = RepoIndex("demo"); ix.add(collect_chunks("demo", DEMO, S))
    out = answer_question(llm, ix, "how is the average computed?")
    assert out["citations"][0]["file"] == "app/stats.py" and "UNTRUSTED_CODE" in llm.calls[0][1]
    assert answer_question(llm, RepoIndex("empty"), "anything")["citations"] == []


def test_store_roundtrip_filter_delete():
    st = InMemoryStore()
    st.put("investigations", "a", {"severity": "high"}); st.put("investigations", "b", {"severity": "low"})
    assert [d["_id"] for d in st.list("investigations", severity="high")] == ["a"]
    assert st.delete("investigations", "a") and st.get("investigations", "a") is None


def test_eval_harness_metrics_with_mock():
    inc = json.loads((ROOT / "evaluation-datasets" / "incidents.json").read_text())[0]
    with no_docker():
        a = run_agent(_scripted_llm(), inc, REPOS, S)
    assert a["file_correct"] and a["function_correct"] and a["category_correct"] and a["evidence_recall"] == 1.0
    base = run_baseline(MockProvider(lambda s, u: json.dumps({"file": "app/report.py", "function": "build_report", "error_category": "arithmetic"})), inc, REPOS, S)
    assert base["file_correct"] is False and base["tool_calls"] == 0
    s = summarize([a, base])
    assert s["n"] == 2 and s["root_cause_file_accuracy"] == 0.5
    assert same_file("/app/src/user.js", "src/user.js") and not same_file("a.py", "b.py")
