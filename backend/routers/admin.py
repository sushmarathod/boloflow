"""Demo reset and audit trail."""

from __future__ import annotations

import os
import secrets

from fastapi import APIRouter, Header, HTTPException

from store import get_store

router = APIRouter(tags=["admin"])


@router.post("/admin/reset")
async def reset(x_admin_key: str | None = Header(None)):
    """Reload the demo seed data (Masala Oats 1kg = 14, no orders or approvals, empty audit and metrics)."""
    expected = os.getenv("ADMIN_KEY", "")
    if not expected:
        raise HTTPException(503, "ADMIN_KEY is not configured on the server")
    if not x_admin_key or not secrets.compare_digest(x_admin_key, expected):
        raise HTTPException(401, "Missing or wrong X-Admin-Key")
    get_store().reset()
    return {"status": "reset"}


@router.get("/audit", tags=["audit"])
async def audit(session_id: str | None = None):
    """Audit trail of every POST, oldest first. Filter by session_id."""
    return get_store().list("audit_log", session_id=session_id)
