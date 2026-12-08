"""Tool schemas, argument validation, cost accounting, localhost guard, evaluation proxies."""
import json, os
from app.evaluation.runner import run_agent, summarize, _text_match
from app.security.origin import check_request
from app.services.report import build_report
from app.services.usage import estimate_cost
from app.tools.registry import TOOLS, tool_signature, execute_tool
from app.workflows.investigation import ORCH_SYSTEM, run_investigation
from tests.helpers import no_docker
from tests.test_core import _scripted_llm, _ctx, DEMO, ROOT, S


def test_orchestrator_prompt_lists_every_tool_with_arguments():
    for name in TOOLS:
        assert tool_signature(name) in ORCH_SYSTEM
    assert "read_function(path:str, name:str)" in ORCH_SYSTEM


def test_tool_argument_validation():
    c = _ctx()
    bad = [("read_file", {}), ("read_file", {"path": 5}), ("read_file", {"path": "app/stats.py", "evil": 1}),
           ("search_code", {"query": "x", "k": "many"}), ("read_file", {"path": "a.py", "start_line": True}),
           ("run_tests", {"test_command": "rm -rf /"})]
    for name, args in bad:
        r = execute_tool(c, name, args)
        assert r["status"] == "error", (name, args)
    assert execute_tool(c, "read_file", {"path": "app/stats.py"})["status"] == "ok"
    assert execute_tool(c, "analyse_logs", {"log_text": None})["status"] == "ok"   # nullable arg accepted


def test_cost_estimate_is_none_without_prices_and_exact_with_them():
    assert estimate_cost(1000, 500, None) is None or os.getenv("PRICE_INPUT_PER_M")
    assert estimate_cost(2_000_000, 1_000_000, (0.15, 0.60)) == 0.9


def test_report_records_split_token_counts():
    with no_docker():
        inv = run_investigation(_scripted_llm(), _ctx((DEMO / "incident.log").read_text()), "crash", max_iterations=5)
    m = build_report(inv)["metrics"]
    assert m["input_tokens"] > 0 and m["output_tokens"] > 0 and m["tokens"] == m["input_tokens"] + m["output_tokens"]


def test_localhost_guard():
    assert check_request("GET", "localhost:8000", None) is None
    assert check_request("POST", "127.0.0.1:8000", "http://localhost:5173") is None
    assert check_request("GET", "backend:8000", None) is None                       # docker compose
    assert check_request("GET", "evil.example.com", None)                           # DNS rebinding
    assert check_request("GET", None, None)
    assert check_request("POST", "localhost:8000", "https://evil.example.com")      # cross-site POST
    assert check_request("GET", "localhost:8000", "https://evil.example.com") is None  # reads carry no state change


def test_eval_text_match_proxy_and_cost_aggregation():
    incs = json.loads((ROOT / "evaluation-datasets" / "incidents.json").read_text())
    assert all(i["keywords"] for i in incs) and len(incs) == 20
    assert _text_match({"suspected_root_cause": "average() divides by len of an EMPTY list"}, incs[0])
    assert not _text_match({"suspected_root_cause": "network timeout"}, incs[0])
    with no_docker():
        a = run_agent(_scripted_llm(), incs[0], ROOT / "demo-repositories", S)
    assert a["text_match"] and a["input_tokens"] > 0
    s = summarize([a], (1.0, 2.0))
    assert s["estimated_cost_usd"] == round((a["input_tokens"] * 1.0 + a["output_tokens"] * 2.0) / 1e6, 6)
    assert s["root_cause_text_match_proxy"] == 1.0
