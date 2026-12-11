"""Approvals: list, get, rep-side updates, and the manager's decision."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

import clock
from routers.field_sales import fulfil, require
from schemas import DecisionIn
from store import get_store

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.get("")
async def list_approvals(status: str | None = None, manager_id: str | None = None,
                         requested_by: str | None = None):
    """List approvals, oldest first. `manager_id` filters on the approver."""
    approvals = get_store().list("approvals", status=status, approver_id=manager_id,
                                 requested_by=requested_by)
    return sorted(approvals, key=lambda a: a["created_at"])


@router.get("/updates")
async def approval_updates(requested_by: str = Query(..., description="e.g. rep_arjun"),
                           since: str | None = Query(None, description="ISO time, e.g. session start")):
    """Decisions on a requester's approvals made after `since` (the voice agent tells the rep)."""
    try:
        since_dt = clock.parse_ts(since) if since else None
    except ValueError:
        raise HTTPException(422, f"`since` must be an ISO 8601 time, got {since!r}")
    store = get_store()
    updates = []
    for a in store.list("approvals", requested_by=requested_by):
        if a["status"] == "pending" or (since_dt and clock.parse_ts(a["decided_at"]) <= since_dt):
            continue
        target = store.get("orders", a["target_id"]) if a["type"] == "order" else None
        updates.append({
            "approval_id": a["approval_id"], "type": a["type"], "target_id": a["target_id"],
            "status": a["status"], "target_status": target["status"] if target else None,
            "summary": a["summary"], "reason": a["reason"], "comment": a["comment"],
            "decided_at": a["decided_at"],
        })
    return sorted(updates, key=lambda u: u["decided_at"])


@router.get("/{approval_id}")
async def get_approval(approval_id: str):
    """One approval with context: who, what, why, and the rule broken."""
    return require(get_store(), "approvals", approval_id, "approval")


@router.post("/{approval_id}/decision")
async def decide(approval_id: str, body: DecisionIn):
    """approved → the held order is placed and stock reduced; rejected → order rejected."""
    store = get_store()
    approval = require(store, "approvals", approval_id, "approval")
    if approval["status"] != "pending":
        raise HTTPException(409, f"Approval {approval_id} is already {approval['status']}")

    target_status = None
    if approval["type"] == "order":
        order = require(store, "orders", approval["target_id"], "order")
        if body.decision == "approved":
            store.update("orders", order["order_id"], {"status": "placed", "lines": fulfil(store, order["lines"])})
            target_status = "placed"
        else:
            store.update("orders", order["order_id"], {"status": "rejected"})
            target_status = "rejected"
    # TODO(post-MVP, Workplace pack): expense → filed/rejected, leave → applied/rejected.

    store.update("approvals", approval_id, {
        "status": body.decision, "decided_at": clock.now_iso(), "comment": body.comment,
        "decided_by": body.actor_id,
    })
    return {"approval_id": approval_id, "status": body.decision,
            "target_id": approval["target_id"], "target_status": target_status}
