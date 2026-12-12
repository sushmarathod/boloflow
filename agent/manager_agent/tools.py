"""Tools for the manager agent (Ravi). Same rules as the rep agent's tools: call the BoloFlow
backend with httpx and never raise; failures come back as {"status": "error", "reason": ...}."""

from __future__ import annotations

import os
from typing import Any

import httpx
from google.adk.tools.tool_context import ToolContext

TIMEOUT_S = 10.0


def _backend_url() -> str:
    return os.getenv("BACKEND_URL", "http://localhost:8080").rstrip("/")


async def _call(method: str, path: str, *, params: dict | None = None,
                json: dict | None = None) -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(base_url=_backend_url(), timeout=TIMEOUT_S) as client:
            resp = await client.request(method, path, params=params, json=json)
    except httpx.HTTPError as exc:
        return {"status": "error", "reason": f"Backend not reachable: {type(exc).__name__}"}
    if resp.is_error:
        try:
            detail = resp.json().get("detail")
        except ValueError:
            detail = None
        return {"status": "error", "reason": f"{detail or resp.reason_phrase} (HTTP {resp.status_code})"}
    data = resp.json()
    return data if isinstance(data, dict) else {"status": "ok", "results": data}


def _manager(tool_context: ToolContext) -> str:
    return tool_context.state.get("manager_id", "mgr_ravi")


def _brief(a: dict) -> dict:
    c = a.get("context") or {}
    return {
        "approval_id": a["approval_id"], "type": a["type"], "target_id": a["target_id"],
        "rep": c.get("rep_name", a["requested_by"]), "retailer": c.get("retailer_name"),
        "summary": a["summary"], "rule": a["rule"], "reason": a["reason"],
        "discount_pct": c.get("discount_pct"), "net_total_inr": c.get("net_total"),
        "status": a["status"], "created_at": a["created_at"],
    }


async def list_pending_approvals(tool_context: ToolContext) -> dict:
    """List the approvals waiting for this manager, oldest first.

    Returns:
      {"status": "ok", "results": [{"approval_id", "rep", "retailer", "summary", "rule",
       "reason", "discount_pct", "net_total_inr", "created_at", ...}]}. Empty = nothing pending.
    """
    r = await _call("GET", "/approvals", params={"status": "pending", "manager_id": _manager(tool_context)})
    if r.get("status") == "error":
        return r
    return {"status": "ok", "results": [_brief(a) for a in r.get("results", [])]}


async def get_approval(approval_id: str, tool_context: ToolContext) -> dict:
    """Get one approval with full context: who asked, what, why it needs approval, its status.

    Args:
      approval_id: Exact id from list_pending_approvals, e.g. "AP-1001".
    """
    r = await _call("GET", f"/approvals/{approval_id}")
    return r if r.get("status") == "error" or "approval_id" not in r else {"status": "ok", **_brief(r),
                                                                           "lines": (r.get("context") or {}).get("lines")}


async def decide_approval(approval_id: str, decision: str, comment: str, confirmed: bool,
                          tool_context: ToolContext) -> dict:
    """Approve or reject a pending approval. ONLY call after the manager explicitly said yes
    to your read-back of exactly this decision.

    Args:
      approval_id: Exact id from list_pending_approvals.
      decision: "approved" or "rejected".
      comment: Short comment for the rep (may be empty).
      confirmed: True only if the manager's latest message clearly confirmed this decision.

    Returns:
      {"status": "approved"|"rejected", "target_id", "target_status"} (for an order,
      target_status "placed" means it is now placed), or {"status": "needs_confirmation"} /
      {"status": "error", "reason"}.
    """
    if not confirmed:
        return {"status": "needs_confirmation",
                "reason": "Read back the decision and wait for the manager's yes first."}
    if decision not in ("approved", "rejected"):
        return {"status": "error", "reason": 'decision must be "approved" or "rejected"'}
    return await _call("POST", f"/approvals/{approval_id}/decision", json={
        "decision": decision, "comment": comment, "actor_id": _manager(tool_context),
        "session_id": tool_context.state.get("session_id", "")})


async def team_summary_today(tool_context: ToolContext) -> dict:
    """Today's activity of this manager's team (India time): per rep, the visits logged, the
    visits booked, the orders with their status, and pending approvals, plus totals.
    """
    return await _call("GET", "/reports/team-summary", params={"manager_id": _manager(tool_context)})


ALL_TOOLS = [list_pending_approvals, get_approval, decide_approval, team_summary_today]
