"""Writes one finished investigation into all related collections (investigations, agent_runs, evidence,
patches, validations, reports)."""
from __future__ import annotations
from app.database.store import Store
from app.services.report import build_report
from app.workflows.investigation import Investigation


def persist_investigation(store: Store, inv: Investigation, repo: dict | None, repo_id: str) -> dict:
    report = build_report(inv, repo or {})
    iid = inv.incident_id
    patch = inv.patch or {}
    validation = patch.get("validation")
    store.put("investigations", iid, {
        "id": iid, "repo_id": repo_id, "description": inv.description[:300], "status": inv.status,
        "severity": (inv.rca or {}).get("severity", "unknown"),
        "fix_status": (validation or {}).get("status"), "report": report})
    store.put("agent_runs", iid, {"investigation_id": iid, "events": report["timeline"],
                                  "tool_calls": inv.tool_calls, "tokens": inv.tokens})
    store.put("evidence", iid, {"investigation_id": iid, "items": report["supporting_evidence"]})
    store.put("reports", iid, report)
    if patch:
        store.put("patches", iid, patch)
    if validation:
        store.put("validations", iid, {"investigation_id": iid, **validation})
    return report


def delete_investigation(store: Store, iid: str) -> bool:
    for coll in ("patches", "agent_runs", "evidence", "validations", "reports"):
        store.delete(coll, iid)
    return store.delete("investigations", iid)
