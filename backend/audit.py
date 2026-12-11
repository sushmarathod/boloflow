"""ASGI middleware that writes one audit_log entry for every POST request.

Entry: {audit_id, ts, session_id, actor_id, endpoint, request, response_status}.
Headers (e.g. X-Admin-Key) are never logged.
"""

from __future__ import annotations

import json

import clock
from store import get_store

MAX_RAW_BODY = 2000


class AuditMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return

        body_chunks: list[bytes] = []
        status = {"code": 500}

        async def receive_and_capture():
            message = await receive()
            if message["type"] == "http.request":
                body_chunks.append(message.get("body", b""))
            return message

        async def send_and_capture(message):
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
            await send(message)

        try:
            await self.app(scope, receive_and_capture, send_and_capture)
        finally:
            _write_entry(scope["path"], b"".join(body_chunks), status["code"])


def _write_entry(path: str, raw: bytes, status_code: int) -> None:
    request: object = None
    if raw:
        try:
            request = json.loads(raw)
        except ValueError:
            request = raw[:MAX_RAW_BODY].decode("utf-8", errors="replace")
    fields = request if isinstance(request, dict) else {}

    store = get_store()
    audit_id = store.new_id("audit_log")
    store.put("audit_log", audit_id, {
        "audit_id": audit_id,
        "ts": clock.now_iso(),
        "session_id": fields.get("session_id"),
        "actor_id": fields.get("actor_id"),
        "endpoint": path,
        "request": request,
        "response_status": status_code,
    })
