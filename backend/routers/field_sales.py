"""Field Sales endpoints (plan section 6)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from rapidfuzz import fuzz, process, utils

import clock
from policy import check_order, fmt_inr, fmt_pct
from schemas import (DueDateIn, DueDateOut, Inventory, Ledger, OrderIn, OrderOut, ProductMatch,
                     RetailerMatch, ScheduleIn, ScheduleOut, VisitIn, VisitOut)
from store import Store, get_store

router = APIRouter(tags=["field sales"])

SEARCH_LIMIT = 5
SEARCH_SCORE_CUTOFF = 50


def require(store: Store, collection: str, id: str, label: str) -> dict:
    doc = store.get(collection, id)
    if doc is None:
        raise HTTPException(404, f"Unknown {label} {id!r}")
    return doc


def _fuzzy(query: str, choices: dict[str, str]) -> list[tuple[str, float]]:
    """Return [(key, score)] best first. Lowercases and strips punctuation/spaces first."""
    hits = process.extract(query, choices, scorer=fuzz.WRatio, processor=utils.default_process,
                           limit=SEARCH_LIMIT, score_cutoff=SEARCH_SCORE_CUTOFF)
    return [(key, round(score, 1)) for _, score, key in hits]


def product_label(product: dict) -> str:
    return f"{product['name']} {product['pack_size']}"


# ---------- reads ----------

@router.get("/retailers/search", response_model=list[RetailerMatch])
async def search_retailers(q: str = Query(min_length=1, description="Spoken retailer name")):
    """Fuzzy match a spoken retailer name. Top 5, score 0-100."""
    store = get_store()
    retailers = {r["retailer_id"]: r for r in store.list("retailers")}
    hits = _fuzzy(q, {rid: r["name"] for rid, r in retailers.items()})
    return [{"retailer_id": rid, "name": retailers[rid]["name"], "area": retailers[rid]["area"],
             "score": score} for rid, score in hits]


@router.get("/products/search", response_model=list[ProductMatch])
async def search_products(q: str = Query(min_length=1, description="Spoken product name")):
    """Fuzzy match a product name; returns every pack size of each matching product,
    so the agent can ask "500g ya 1kg?"."""
    store = get_store()
    products = store.list("products")
    names = {p["name"]: p["name"] for p in products}
    results = []
    for name, score in _fuzzy(q, names):
        for p in products:
            if p["name"] == name:
                results.append({"sku": p["sku"], "name": p["name"], "pack_size": p["pack_size"],
                                "price": p["price_per_carton"], "score": score})
    return results


@router.get("/inventory/{sku}", response_model=Inventory)
async def get_inventory(sku: str):
    return require(get_store(), "inventory", sku, "SKU")


@router.get("/ledger/{retailer_id}", response_model=Ledger)
async def get_ledger(retailer_id: str):
    return require(get_store(), "ledger", retailer_id, "retailer")


# ---------- writes ----------

@router.post("/visits", response_model=VisitOut)
async def log_visit(body: VisitIn):
    store = get_store()
    retailer = require(store, "retailers", body.retailer_id, "retailer")
    visit_id = store.new_id("visits")
    store.put("visits", visit_id, {
        "visit_id": visit_id, "retailer_id": retailer["retailer_id"], "retailer_name": retailer["name"],
        "actor_id": body.actor_id, "session_id": body.session_id, "notes": body.notes,
        "date": clock.today_ist().isoformat(), "status": "logged", "created_at": clock.now_iso(),
    })
    return {"visit_id": visit_id, "status": "logged"}


@router.post("/visits/schedule", response_model=ScheduleOut)
async def schedule_visit(body: ScheduleIn):
    store = get_store()
    retailer = require(store, "retailers", body.retailer_id, "retailer")
    visit_id = store.new_id("visits")
    store.put("visits", visit_id, {
        "visit_id": visit_id, "retailer_id": retailer["retailer_id"], "retailer_name": retailer["name"],
        "actor_id": body.actor_id, "session_id": body.session_id, "notes": body.notes,
        "date": body.date.isoformat(), "status": "scheduled", "created_at": clock.now_iso(),
    })
    return {"visit_id": visit_id, "date": body.date, "status": "scheduled"}


@router.post("/ledger/due-dates", response_model=DueDateOut)
async def set_due_date(body: DueDateIn):
    store = get_store()
    require(store, "retailers", body.retailer_id, "retailer")
    if body.order_id:
        order = require(store, "orders", body.order_id, "order")
        if order["retailer_id"] != body.retailer_id:
            raise HTTPException(422, f"Order {body.order_id} belongs to {order['retailer_id']}, "
                                     f"not {body.retailer_id}")
    entry_id = store.new_id("ledger_entries")
    store.put("ledger_entries", entry_id, {
        "entry_id": entry_id, "retailer_id": body.retailer_id, "order_id": body.order_id,
        "due_date": body.due_date.isoformat(), "actor_id": body.actor_id,
        "session_id": body.session_id, "status": "set", "created_at": clock.now_iso(),
    })
    return {"entry_id": entry_id, "status": "set"}


@router.post("/orders", response_model=OrderOut, response_model_exclude_none=True)
async def create_order(body: OrderIn):
    """Create an order.

    - `needs_choice`: some line is short of stock and `allow_backorder` is false. No order is
      created. Each line shows what could ship now (`confirmed`) and the shortfall that would be
      backordered (`backordered`); `reason` says what is short.
    - `pending_approval`: a policy rule broke (e.g. discount above the rep's limit). The order is
      held, stock is not reduced, and an approval goes to the rep's manager.
    - `placed`: stock is reduced by `confirmed`; any shortfall is `backordered`.
    """
    store = get_store()
    retailer = require(store, "retailers", body.retailer_id, "retailer")
    rep = store.get("people", body.actor_id) if body.actor_id else None
    if not rep or rep.get("role") != "field_sales_rep":
        raise HTTPException(422, "actor_id must be a field sales rep (e.g. rep_arjun)")

    requested: dict[str, int] = {}
    for line in body.lines:  # merge duplicate SKUs
        requested[line.sku] = requested.get(line.sku, 0) + line.cartons

    products, lines, shortages = {}, [], []
    for sku, qty in requested.items():
        products[sku] = require(store, "products", sku, "SKU")
        available = store.get("inventory", sku)["available_cartons"]
        confirmed = min(qty, available)
        lines.append({"sku": sku, "requested": qty, "confirmed": confirmed, "backordered": qty - confirmed})
        if confirmed < qty:
            shortages.append(f"Only {available} cartons of {product_label(products[sku])} in stock "
                             f"({qty} requested).")

    if shortages and not body.allow_backorder:
        return {"status": "needs_choice", "lines": lines, "reason": " ".join(shortages)}

    gross = sum(line["requested"] * products[line["sku"]]["price_per_carton"] for line in lines)
    net = round(gross * (1 - body.discount_pct / 100), 2)
    order_id = store.new_id("orders")
    order = {
        "order_id": order_id, "retailer_id": retailer["retailer_id"], "retailer_name": retailer["name"],
        "actor_id": rep["person_id"], "session_id": body.session_id, "lines": lines,
        "discount_pct": body.discount_pct, "allow_backorder": body.allow_backorder,
        "gross_total": gross, "net_total": net, "created_at": clock.now_iso(),
    }

    verdict = check_order(order, rep, store.get("ledger", retailer["retailer_id"]), retailer,
                          store.policies)
    if not verdict["ok"]:
        approval_id = store.new_id("approvals")
        order.update(status="pending_approval", approval_id=approval_id)
        store.put("orders", order_id, order)
        store.put("approvals", approval_id, {
            "approval_id": approval_id, "type": "order", "target_id": order_id,
            "requested_by": rep["person_id"], "approver_id": verdict["approver_id"],
            "rule": verdict["rule"], "reason": verdict["reason"],
            "summary": _order_summary(order, rep, products),
            "context": _order_context(order, rep, retailer, products),
            "status": "pending", "created_at": clock.now_iso(), "decided_at": None, "comment": "",
        })
        return {"order_id": order_id, "status": "pending_approval", "lines": lines,
                "approval_id": approval_id, "reason": verdict["reason"]}

    order["status"] = "placed"
    order["lines"] = fulfil(store, lines)
    store.put("orders", order_id, order)
    return {"order_id": order_id, "status": "placed", "lines": order["lines"]}


def fulfil(store: Store, lines: list[dict]) -> list[dict]:
    """Reduce inventory for each line against current stock; any new shortfall is backordered."""
    shipped = []
    for line in lines:
        inv = store.get("inventory", line["sku"])
        ship = min(line["confirmed"], inv["available_cartons"])
        store.update("inventory", line["sku"], {"available_cartons": inv["available_cartons"] - ship})
        shipped.append({**line, "confirmed": ship, "backordered": line["requested"] - ship})
    return shipped


def _order_summary(order: dict, rep: dict, products: dict) -> str:
    items = []
    for line in order["lines"]:
        item = f"{line['requested']} × {product_label(products[line['sku']])}"
        if line["backordered"]:
            item += f" ({line['confirmed']} now + {line['backordered']} backorder)"
        items.append(item)
    discount = f" at {fmt_pct(order['discount_pct'])} discount" if order["discount_pct"] else ""
    return (f"{rep['name']} → {order['retailer_name']}: {', '.join(items)}{discount}, "
            f"{fmt_inr(order['net_total'])}")


def _order_context(order: dict, rep: dict, retailer: dict, products: dict) -> dict:
    return {
        "rep_name": rep["name"], "retailer_id": retailer["retailer_id"],
        "retailer_name": retailer["name"], "area": retailer["area"],
        "lines": [{**line, "name": products[line["sku"]]["name"],
                   "pack_size": products[line["sku"]]["pack_size"]} for line in order["lines"]],
        "discount_pct": order["discount_pct"], "gross_total": order["gross_total"],
        "net_total": order["net_total"],
    }
