"""Incident report built ONLY from recorded investigation data (events, evidence, RCA, patch)."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from app.services.usage import estimate_cost
from app.workflows.investigation import Investigation


def build_report(inv: Investigation, repo: dict | None = None) -> dict:
    repo = repo or {}
    rca = inv.rca or {}
    log_ev = next((e["result"] for e in inv.evidence if e["tool"] == "analyse_logs"), {})
    patch = inv.patch or {}
    uncertainties = list(rca.get("missing_evidence", []))
    if inv.status != "completed":
        uncertainties.append(f"Investigation ended with status '{inv.status}'")
    if patch and patch.get("validation", {}).get("status") != "passed":
        uncertainties.append("Proposed fix is not verified by passing tests")
    return {
        "incident_id": inv.incident_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": inv.status,
        "repository": {k: repo.get(k) for k in ("id", "name", "source") if k in repo},
        "description": inv.description,
        "error_analysis": {k: log_ev.get(k) for k in ("error_type", "error_message", "category", "failure_location")} if log_ev else {},
        "timeline": [{"seq": e.seq, "agent": e.agent, "kind": e.kind, "summary": e.summary} for e in inv.events],
        "root_cause": rca,
        "supporting_evidence": [{"id": i, "tool": e["tool"], "args": e["args"], "summary": e["summary"]}
                                for i, e in enumerate(inv.evidence)],
        "proposed_solution": {k: patch.get(k) for k in ("file", "diff", "explanation", "side_effects", "approved")} if patch else None,
        "validation": patch.get("validation") if patch else None,
        "preventive_recommendations": patch.get("regression_tests", []) if patch else [],
        "remaining_uncertainties": uncertainties,
        "metrics": {"tool_calls": inv.tool_calls, "tokens": inv.tokens, "input_tokens": inv.input_tokens,
                    "output_tokens": inv.output_tokens,
                    "estimated_cost_usd": estimate_cost(inv.input_tokens, inv.output_tokens)},
    }


def to_markdown(r: dict) -> str:
    rc = r.get("root_cause") or {}
    L = [f"# Incident Report {r['incident_id']}", f"*Generated {r['generated_at']} - status: **{r['status']}***", "",
         "## Description", r["description"], ""]
    if r["error_analysis"]:
        L += ["## Error analysis", "```json", json.dumps(r["error_analysis"], indent=2), "```", ""]
    L += ["## Root cause"]
    if rc.get("sufficient_evidence"):
        L += [f"- **Suspected cause (hypothesis, not confirmed):** {rc.get('suspected_root_cause')}",
              f"- **Location:** `{rc.get('file')}` `{rc.get('function')}` lines {rc.get('lines')}",
              f"- **Severity:** {rc.get('severity')}  |  **Confidence:** {rc.get('confidence')} - {rc.get('confidence_justification')}"]
        L += [f"- Alternative: {a}" for a in rc.get("alternative_hypotheses", [])]
    else:
        L += ["Insufficient evidence to identify a root cause."]
    L += ["", "## Investigation timeline"] + [f"{e['seq']}. [{e['agent']}] {e['summary']}" for e in r["timeline"]]
    L += ["", "## Supporting evidence"] + [f"- #{e['id']} `{e['tool']}`: {e['summary']}" for e in r["supporting_evidence"]]
    if r["proposed_solution"]:
        ps = r["proposed_solution"]
        L += ["", "## Proposed solution (requires approval)", ps.get("explanation") or "", "```diff", ps.get("diff") or "", "```"]
        v = r["validation"] or {}
        L += ["", "## Validation", f"Status: **{v.get('status', 'not run')}** {v.get('details', '')}"]
    if r["preventive_recommendations"]:
        L += ["", "## Recommended regression tests"] + [f"- {t}" for t in r["preventive_recommendations"]]
    L += ["", "## Remaining uncertainties"] + ([f"- {u}" for u in r["remaining_uncertainties"]] or ["- none recorded"])
    return "\n".join(L) + "\n"
