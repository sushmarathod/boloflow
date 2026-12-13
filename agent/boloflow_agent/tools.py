"""Field Sales tools for the BoloFlow voice agent.

Each tool calls the BoloFlow backend (plan section 6) with httpx and never raises: on any
failure it returns {"status": "error", "reason": "..."} so the agent can tell the user.

ADK injects `tool_context` (hidden from the model). Tools read actor_id / session_id from
session state, which the agent's before_agent_callback fills in.

Metrics: the first tool call of a task posts `task_start` (so "time per task" covers the
whole conversation, not just the writes); each successful write increments
state["actions_count"]; finish_task posts task_complete / task_failed and resets both.
"""

from __future__ import annotations

import os
from typing import Any

import httpx
from google.adk.tools.tool_context import ToolContext
from pydantic import BaseModel, Field

TIMEOUT_S = 10.0

# Session-state keys
ACTOR_ID = "actor_id"
SESSION_ID = "session_id"
SESSION_START = "session_start"
ACTIONS = "actions_count"
TASK_OPEN = "task_open"
ORDERS = "orders_by_retailer"  # retailer_id -> order_id created in this conversation

LANGUAGES = ("en", "hi", "te", "hi-en", "te-en")


class OrderLine(BaseModel):
    """One order line."""
    sku: str = Field(description="Exact SKU from search_product, e.g. P-OATS-1KG")
    cartons: int = Field(description="TOTAL cartons the user asked for (at least 1), even if less "
                                     "is in stock; never reduce it to the stock amount")


def _backend_url() -> str:
    return os.getenv("BACKEND_URL", "http://localhost:8080").rstrip("/")


def _error_reason(resp: httpx.Response) -> str:
    try:
        detail = resp.json().get("detail")
    except ValueError:
        detail = None
    if isinstance(detail, list):  # FastAPI validation errors
        detail = "; ".join(f"{'.'.join(map(str, d.get('loc', [])[1:]))}: {d.get('msg')}" for d in detail)
    return f"{detail or resp.reason_phrase} (HTTP {resp.status_code})"


async def _call(method: str, path: str, *, params: dict | None = None,
                json: dict | None = None) -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(base_url=_backend_url(), timeout=TIMEOUT_S) as client:
            resp = await client.request(method, path, params=params, json=json)
    except httpx.HTTPError as exc:
        return {"status": "error", "reason": f"Backend not reachable: {type(exc).__name__}"}
    if resp.is_error:
        return {"status": "error", "reason": _error_reason(resp)}
    data = resp.json()
    return data if isinstance(data, dict) else {"status": "ok", "results": data}


def _ids(tool_context: ToolContext) -> dict[str, str]:
    return {"session_id": tool_context.state.get(SESSION_ID, ""),
            "actor_id": tool_context.state.get(ACTOR_ID, "")}


async def _start_task_if_needed(tool_context: ToolContext) -> None:
    if tool_context.state.get(TASK_OPEN):
        return
    tool_context.state[TASK_OPEN] = True
    tool_context.state[ACTIONS] = 0
    await _call("POST", "/metrics/events", json={
        **_ids(tool_context), "event": "task_start", "channel": "voice"})


async def _read(tool_context: ToolContext, path: str, params: dict | None = None) -> dict:
    await _start_task_if_needed(tool_context)
    return await _call("GET", path, params=params)


async def _write(tool_context: ToolContext, path: str, body: dict) -> dict:
    await _start_task_if_needed(tool_context)
    result = await _call("POST", path, json={**_ids(tool_context), **body})
    if result.get("status") not in ("error", "needs_choice", "out_of_domain"):  # these create nothing
        tool_context.state[ACTIONS] = tool_context.state.get(ACTIONS, 0) + 1
    return result


# ---------------- read-only tools ----------------

# Match confidence for search results (backend score 0-100, token-set similarity).
GOOD_MATCH = 85      # at or above: the name really is in the list
TIE_GAP = 8          # another result this close to the best one makes the name ambiguous
CLOSEST_MIN = 65     # weaker hits are only look-alike spellings ("Maggi" vs "Maida"): not offered


def _classify(result: dict, key: str) -> dict:
    """Turn the backend's ranked list into {"match": found|ambiguous|not_found, ...}.

    found: one clear match, `results` holds only it (all pack sizes for a product).
    ambiguous: several equally good matches in `results`; ask the user which one.
    not_found: nothing good; `results` is empty and `closest` has up to 2 near names to offer.
    """
    if result.get("status") == "error":
        return result
    hits = result.get("results", [])
    best: dict[str, float] = {}
    for h in hits:  # one score per name (products repeat per pack size)
        best.setdefault(h[key], h["score"])
    ranked = sorted(best.items(), key=lambda kv: kv[1], reverse=True)
    if not ranked or ranked[0][1] < GOOD_MATCH:
        names = [n for n, sc in ranked if sc >= CLOSEST_MIN][:2]
        return {"status": "ok", "match": "not_found", "results": [],
                "closest": [h for h in hits if h[key] in names]}
    top = ranked[0][1]
    keep = {n for n, sc in ranked if top - sc < TIE_GAP}
    return {"status": "ok", "match": "found" if len(keep) == 1 else "ambiguous",
            "results": [h for h in hits if h[key] in keep]}


async def search_retailer(name: str, tool_context: ToolContext) -> dict:
    """Find a retailer (shop) by its spoken name, tolerant of misspellings.

    Args:
      name: The shop name as the user said it, e.g. "Sharma Traders".

    Returns:
      {"match": "found" | "ambiguous" | "not_found", "results": [{"retailer_id", "name", "area",
      "score"}], "closest": [...]}.
      found: use the one result. ambiguous: ask which of the results (say name and area).
      not_found: the shop is NOT in the list; `closest` has up to 2 similar shops to offer.
    """
    return _classify(await _read(tool_context, "/retailers/search", {"q": name}), "retailer_id")


async def search_product(name: str, tool_context: ToolContext) -> dict:
    """Find a product by its spoken name (English, Hindi or Telugu names such as "haldi" or
    "cheeni" work too). Returns every pack size of each matching product.

    Args:
      name: The product name as the user said it, e.g. "Masala Oats". Leave out the quantity.

    Returns:
      {"match": "found" | "ambiguous" | "not_found", "results": [{"sku", "name", "pack_size",
      "price", "score"}], "closest": [...]}. `price` is INR per carton.
      found: one product; if it has several pack sizes and the user didn't say which, ask
      (e.g. "five hundred gram ya one kg?"). ambiguous: ask which product.
      not_found: the product is NOT in the catalogue; `closest` has up to 2 similar products.
    """
    return _classify(await _read(tool_context, "/products/search", {"q": name}), "name")


async def check_stock(sku: str, tool_context: ToolContext) -> dict:
    """Check how many cartons of a SKU are in stock.

    Args:
      sku: Exact SKU from search_product, e.g. "P-OATS-1KG".

    Returns:
      {"sku", "available_cartons"}.
    """
    return await _read(tool_context, f"/inventory/{sku}")


async def get_retailer_dues(retailer_id: str, tool_context: ToolContext) -> dict:
    """Get a retailer's outstanding dues and credit limit.

    Args:
      retailer_id: Exact id from search_retailer, e.g. "R001".

    Returns:
      {"retailer_id", "outstanding", "credit_limit", "overdue"} (amounts in INR).
    """
    return await _read(tool_context, f"/ledger/{retailer_id}")


async def get_payment_status(retailer_id: str, tool_context: ToolContext) -> dict:
    """What a shop has to pay and by when. Call it for EVERY payment question (amount, due date,
    "kab tak", "kitna"), even if you set the date a moment ago.

    Args:
      retailer_id: Exact id from search_retailer, e.g. "R001".

    Returns:
      {"retailer_name", "order_id", "order_status", "amount", "due_date", "outstanding"}.
      amount = latest order's total in INR (null if no order); due_date = YYYY-MM-DD or null if
      no due date is set; outstanding = older dues from the ledger.
    """
    return await _read(tool_context, f"/payments/{retailer_id}")


async def check_approval_updates(tool_context: ToolContext) -> dict:
    """Check this user's approvals: decisions made since the conversation started, and
    requests still waiting for the manager. Use whenever the user asks about an approval or
    what is still pending / what's next.

    Returns:
      {"status": "ok",
       "decisions": [{"approval_id", "status" ("approved"|"rejected"), "target_id",
                      "target_status", "summary", "comment", "decided_at"}],
       "pending": [{"approval_id", "target_id", "summary", "reason", "created_at"}]}.
      Non-empty "pending" means something is still waiting for the manager.
    """
    actor = tool_context.state.get(ACTOR_ID, "")
    params = {"requested_by": actor}
    if tool_context.state.get(SESSION_START):
        params["since"] = tool_context.state[SESSION_START]
    decided = await _call("GET", "/approvals/updates", params=params)
    if decided.get("status") == "error":
        return decided
    waiting = await _call("GET", "/approvals", params={"requested_by": actor, "status": "pending"})
    if waiting.get("status") == "error":
        return waiting
    return {
        "status": "ok",
        "decisions": decided.get("results", []),
        "pending": [{k: a.get(k) for k in ("approval_id", "target_id", "summary", "reason", "created_at")}
                    for a in waiting.get("results", [])],
    }


# ---------------- write tools: call ONLY after the user confirms the read-back ----------------

async def add_retailer(name: str, area: str, tool_context: ToolContext) -> dict:
    """Add a new shop that is not in the list. Call ONLY after search_retailer said not_found
    and the user said yes to adding this exact name and area.

    Args:
      name: Shop name as the user confirmed it, e.g. "Anand Kirana".
      area: Hyderabad area of the shop, e.g. "Kukatpally". Ask the user if you don't know it.

    Returns:
      {"retailer_id", "name", "area", "credit_limit", "status": "created"}. Use this
      retailer_id for the visit and order.
    """
    return await _write(tool_context, "/retailers", {"name": name, "area": area})


async def add_product(name: str, pack_size: str, category: str, local_name: str,
                      tool_context: ToolContext) -> dict:
    """Add a new FMCG product to the catalogue. Call ONLY after search_product said not_found
    and the user said yes to adding it.

    Args:
      name: Product name in English, e.g. "Curd" (for "dahi"), "Ghee", "Paneer", "Bread".
      pack_size: e.g. "500g", "1kg", "200ml", "1L", "400g". Ask the user if they didn't say it.
      category: One of: staples, dairy, bakery, snacks, beverages, packaged food,
        personal care, home care.
      local_name: The word the user said if it differs from name (e.g. "dahi"), else "".

    Returns:
      {"status": "created", "sku", "name", "pack_size", "price", "available_cartons"} - use
      this sku for the order - or {"status": "out_of_domain"} for non-FMCG items: nothing was
      added and this is not an error.
    """
    return await _write(tool_context, "/products", {"name": name, "pack_size": pack_size,
                                                     "category": category, "local_name": local_name})


async def log_visit(retailer_id: str, notes: str, tool_context: ToolContext) -> dict:
    """Log that the user visited a shop today. Only call after the user confirmed.

    Args:
      retailer_id: Exact id from search_retailer.
      notes: Short note about the visit; empty string if none.

    Returns:
      {"visit_id", "status": "logged"} or {"status": "error", "reason"}.
    """
    return await _write(tool_context, "/visits", {"retailer_id": retailer_id, "notes": notes})


async def create_order(retailer_id: str, lines: list[OrderLine], discount_pct: float,
                       allow_backorder: bool, tool_context: ToolContext) -> dict:
    """Place an order for a shop. Only call after the user confirmed.

    Args:
      retailer_id: Exact id from search_retailer.
      lines: Items to order, each with an exact SKU and a number of cartons.
      discount_pct: Discount in percent requested by the user (0 if none), e.g. 5.
      allow_backorder: False the first time. True only after the user agreed to send what is
        in stock now and backorder the rest.

    Returns:
      {"status", "order_id"?, "lines": [{"sku", "requested", "confirmed", "backordered"}],
       "approval_id"?, "reason"?}. status is one of:
       - "placed": done.
       - "needs_choice": not enough stock, NO order was created. Tell the user `reason` and ask
         whether to send what's available and backorder the rest; if yes, call again with
         allow_backorder=True.
       - "pending_approval": order is held and sent to the manager; tell the user `reason`.
       - "error": tell the user `reason`.
    """
    line_dicts = [l.model_dump() if isinstance(l, BaseModel) else dict(l) for l in lines]
    result = await _write(tool_context, "/orders", {
        "retailer_id": retailer_id, "lines": line_dicts,
        "discount_pct": discount_pct, "allow_backorder": allow_backorder})
    if result.get("order_id"):
        tool_context.state[ORDERS] = {**tool_context.state.get(ORDERS, {}), retailer_id: result["order_id"]}
    return result


async def set_payment_due(retailer_id: str, due_date: str, order_id: str,
                          tool_context: ToolContext) -> dict:
    """Set the date by which the shop will pay. Only call after the user confirmed.

    Args:
      retailer_id: Exact id from search_retailer.
      due_date: Date as YYYY-MM-DD (convert phrases like "15 tareekh" yourself).
      order_id: The order_id create_order returned, or empty string. If it is empty or not an
        order from this conversation, the order created for this shop in this conversation is
        used automatically.

    Returns:
      {"entry_id", "status": "set", "order_id"} or {"status": "error", "reason"}.
    """
    # Live models sometimes invent ids: only accept an order created in this conversation.
    session_orders = tool_context.state.get(ORDERS, {})
    if order_id not in session_orders.values():
        order_id = session_orders.get(retailer_id, "")
    body = {"retailer_id": retailer_id, "due_date": due_date}
    if order_id:
        body["order_id"] = order_id
    result = await _write(tool_context, "/ledger/due-dates", body)
    if result.get("status") != "error":
        result["order_id"] = order_id or None
    return result


async def schedule_visit(retailer_id: str, date: str, tool_context: ToolContext) -> dict:
    """Book the next visit to a shop. Only call after the user confirmed.

    Args:
      retailer_id: Exact id from search_retailer.
      date: Date as YYYY-MM-DD (convert phrases like "Monday" yourself).

    Returns:
      {"visit_id", "date", "status": "scheduled"} or {"status": "error", "reason"}.
    """
    return await _write(tool_context, "/visits/schedule", {"retailer_id": retailer_id, "date": date})


async def finish_task(language: str, success: bool, tool_context: ToolContext) -> dict:
    """Record that the user's instruction is finished. Call once, right after the last write
    tool returns and BEFORE saying the final summary (say the summary only after this returns).

    Args:
      language: Language the user spoke: "en", "hi", "te", "hi-en" (Hinglish) or "te-en".
      success: True if the requested actions were done or sent for approval; False if the
        task was abandoned or failed.

    Returns:
      {"status": "recorded", "actions_count"} or {"status": "no_task"} if nothing was started.
    """
    if not tool_context.state.get(TASK_OPEN):
        return {"status": "no_task"}
    actions = tool_context.state.get(ACTIONS, 0)
    result = await _call("POST", "/metrics/events", json={
        **_ids(tool_context), "event": "task_complete" if success else "task_failed",
        "language": language if language in LANGUAGES else "unknown",
        "actions_count": actions, "channel": "voice"})
    tool_context.state[TASK_OPEN] = False
    tool_context.state[ACTIONS] = 0
    if result.get("status") == "error":
        return result
    return {"status": "recorded", "actions_count": actions}


ALL_TOOLS = [
    search_retailer, search_product, check_stock, get_retailer_dues, get_payment_status,
    check_approval_updates, add_retailer, add_product, log_visit, create_order, set_payment_due,
    schedule_visit, finish_task,
]
