"""LangGraph executor for the investigation Runner. Each agent role is a real node; routing is conditional:
orchestrator -> (code_analysis | log_analysis | git_history) -> orchestrator ... -> rca -> fix_validation -> finalize."""
from __future__ import annotations
from typing import Callable, TypedDict
from app.services.llm import LLMProvider
from app.tools.registry import ToolContext
from app.workflows.investigation import Event, Investigation, Runner, _agent_for


class GraphState(TypedDict, total=False):
    decision: dict
    rca_ok: bool


_TOOL_NODE = {"log_analysis": "log_analysis_agent", "git_history": "git_history_agent"}


def build_graph(r: Runner):
    """Wire the Runner's steps into a LangGraph StateGraph. Imported lazily so the package works without langgraph."""
    from langgraph.graph import StateGraph, END

    g = StateGraph(GraphState)
    g.add_node("orchestrator", lambda s: {"decision": r.decide()})
    for node in ("code_analysis_agent", "log_analysis_agent", "git_history_agent"):
        g.add_node(node, lambda s: (r.execute(s["decision"]), {})[1])
    g.add_node("stop", lambda s: (r.stopped(), {})[1])
    g.add_node("root_cause_agent", lambda s: {"rca_ok": r.analyse()})
    g.add_node("fix_validation_agent", lambda s: (r.fix(), {})[1])
    g.add_node("finalize", lambda s: (r.finalize(), {})[1])

    def after_orchestrator(s: GraphState) -> str:
        d = s["decision"]
        if d["action"] == "stop":
            return "stop"
        if d["action"] == "conclude":
            return "root_cause_agent"
        return _TOOL_NODE.get(_agent_for(d["tool"]), "code_analysis_agent")  # validate_patch etc. -> code node

    def after_rca(s: GraphState) -> str:
        return "fix_validation_agent" if s.get("rca_ok") else "__end__"

    g.set_entry_point("orchestrator")
    g.add_conditional_edges("orchestrator", after_orchestrator,
                            {"stop": "stop", "root_cause_agent": "root_cause_agent",
                             "code_analysis_agent": "code_analysis_agent", "log_analysis_agent": "log_analysis_agent",
                             "git_history_agent": "git_history_agent"})
    for node in ("code_analysis_agent", "log_analysis_agent", "git_history_agent"):
        g.add_edge(node, "orchestrator")
    g.add_edge("stop", END)
    g.add_conditional_edges("root_cause_agent", after_rca, {"fix_validation_agent": "fix_validation_agent", "__end__": END})
    g.add_edge("fix_validation_agent", "finalize")
    g.add_edge("finalize", END)
    return g.compile()


def run_investigation_graph(llm: LLMProvider, ctx: ToolContext, description: str, *, max_iterations: int = 8,
                            token_budget: int = 60000, timeout_s: int = 300, generate_fix: bool = True,
                            on_event: Callable[[Event], None] | None = None,
                            inv: Investigation | None = None) -> Investigation:
    r = Runner(llm, ctx, description, max_iterations=max_iterations, token_budget=token_budget,
               timeout_s=timeout_s, generate_fix=generate_fix, on_event=on_event, inv=inv)
    r.start()
    app = build_graph(r)
    app.invoke(
    {"rca_ok": False},
    {"recursion_limit": max_iterations * 2 + 12}
)
    return r.inv
