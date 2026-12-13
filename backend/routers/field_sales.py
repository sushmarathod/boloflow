"""Field Sales endpoints (plan section 6)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from rapidfuzz import fuzz, process, utils

import clock
from policy import check_order, fmt_inr, fmt_pct
from schemas import (DueDateIn, DueDateOut, Inventory, Ledger, OrderIn, OrderOut, PaymentStatus,
                     ProductAddOut, ProductIn, ProductMatch, RetailerIn, RetailerMatch, RetailerOut, ScheduleIn, ScheduleOut, VisitIn,
                     VisitOut)
from store import Store, get_store

router = APIRouter(tags=["field sales"])

import re

SEARCH_LIMIT = 5

# Reps may add FMCG products only. Simulated price per carton (INR) by category.
PRODUCT_CATEGORIES = {
    "staples": 1500, "dairy": 1800, "bakery": 900, "snacks": 1200, "beverages": 2000,
    "packaged food": 1500, "personal care": 1600, "home care": 1500,
}
NEW_PRODUCT_STOCK = 50
# Whole words that mark a non-FMCG item even if the category looks allowed.
NON_FMCG_WORDS = {
    "jeans", "denim", "shirt", "shirts", "tshirt", "trouser", "trousers", "saree", "sarees", "sari",
    "kurta", "kurti", "dress", "lehenga", "clothes", "clothing", "garment", "garments", "shoe",
    "shoes", "sandal", "sandals", "chappal", "chappals", "slipper", "slippers", "footwear", "phone",
    "phones", "mobile", "smartphone", "laptop", "tv", "television", "charger", "earphone",
    "earphones", "headphone", "headphones", "electronics", "fridge", "refrigerator", "furniture",
    "sofa", "chair", "almirah", "mattress", "jewellery", "jewelry", "watch", "bicycle",
}
SEARCH_SCORE_CUTOFF = 50


def require(store: Store, collection: str, id: str, label: str) -> dict:
    doc = store.get(collection, id)
    if doc is None:
        raise HTTPException(404, f"Unknown {label} {id!r}")
    return doc


def _fuzzy(query: str, choices: dict[str, list[str]]) -> list[tuple[str, float]]:
    """Return [(key, score)] best first; choices map each key to its names (name + aliases).

    Score = token_set_ratio (0-100) against the best of the key's names, after lowercasing and
    stripping punctuation. Unlike WRatio it does not give an unrelated shop a high score just for
    a shared word ("Gupta Stores" vs "Sharma General Stores"), so "no good match" is detectable.
    Ties are broken by WRatio so the closer spelling comes first.
    """
    q = utils.default_process(query)
    scored = []
    for key, names in choices.items():
        texts = [utils.default_process(n) for n in names]
        primary = max(fuzz.token_set_ratio(q, t) for t in texts)
        if primary >= SEARCH_SCORE_CUTOFF:
            scored.append((primary, max(fuzz.WRatio(q, t) for t in texts), key))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [(key, round(primary, 1)) for primary, _, key in scored[:SEARCH_LIMIT]]


def product_label(product: dict) -> str:
    return f"{product['name']} {product['pack_size']}"


# ---------- reads ----------

@router.get("/retailers/search", response_model=list[RetailerMatch])
async def search_retailers(q: str = Query(min_length=1, description="Spoken retailer name")):
    """Fuzzy match a spoken retailer name. Top 5, score 0-100."""
    store = get_store()
    retailers = {r["retailer_id"]: r for r in store.list("retailers")}
    hits = _fuzzy(q, {rid: [r["name"]] for rid, r in retailers.items()})
    return [{"retailer_id": rid, "name": retailers[rid]["name"], "area": retailers[rid]["area"],
             "score": score} for rid, score in hits]


@router.get("/products/search", response_model=list[ProductMatch])
async def search_products(q: str = Query(min_length=1, description="Spoken product name")):
    """Fuzzy match a product name or alias ("haldi", "cheeni"); returns every pack size of each
    matching product, so the agent can ask "500g ya 1kg?"."""
    store = get_store()
    products = store.list("products")
    names: dict[str, list[str]] = {}
    for p in products:
        names.setdefault(p["name"], [p["name"], *p.get("aliases", [])])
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


@router.get("/payments/{retailer_id}", response_model=PaymentStatus)
async def payment_status(retailer_id: str):
    """What the shop owes on its latest order and by when: the latest order's amount and status,
    and the latest due date set with POST /ledger/due-dates (null if none was set)."""
    store = get_store()
    retailer = require(store, "retailers", retailer_id, "retailer")
    ledger = store.get("ledger", retailer_id) or {}
    orders = sorted(store.list("orders", retailer_id=retailer_id), key=lambda o: o["created_at"])
    order = orders[-1] if orders else None
    entries = sorted(store.list("ledger_entries", retailer_id=retailer_id), key=lambda e: e["created_at"])
    if order and any(e.get("order_id") == order["order_id"] for e in entries):
        entries = [e for e in entries if e.get("order_id") == order["order_id"]]
    return {"retailer_id": retailer_id, "retailer_name": retailer["name"],
            "order_id": order["order_id"] if order else None,
            "order_status": order["status"] if order else None,
            "amount": order["net_total"] if order else None,
            "due_date": entries[-1]["due_date"] if entries else None,
            "outstanding": ledger.get("outstanding", 0)}


# ---------- writes ----------

@router.post("/products", response_model=ProductAddOut, response_model_exclude_none=True)
async def add_product(body: ProductIn):
    """Add an FMCG product a rep was asked for (the agent calls this only after the rep confirms).

    Non-FMCG items (clothes, shoes, electronics, furniture...) get `status: "out_of_domain"` and
    nothing is created: the category must be one of PRODUCT_CATEGORIES and no word of the name
    may be in NON_FMCG_WORDS. New products get a simulated price for their category, 50 cartons
    of stock and added_by_rep=true; search_product finds them at once (local_name is an alias).
    409 if the same name and pack size already exist."""
    store = get_store()
    name = " ".join(body.name.split()).title()
    pack = "".join(body.pack_size.split())
    category = " ".join(body.category.lower().replace("_", " ").replace("-", " ").split())
    words = set(re.findall(r"[a-z]+", f"{body.name} {body.local_name} {body.category}".lower()))
    if category not in PRODUCT_CATEGORIES or words & NON_FMCG_WORDS:
        return {"status": "out_of_domain", "name": name,
                "reason": "BoloFlow handles FMCG products only (groceries, dairy, bakery, snacks, "
                          "beverages, packaged food, personal care, home care)."}
    for p in store.list("products"):
        if (utils.default_process(p["name"]) == utils.default_process(name)
                and p["pack_size"].lower() == pack.lower()):
            raise HTTPException(409, f"{p['name']} {p['pack_size']} already exists as {p['sku']}")
    sku = store.new_id("new_products")
    price = PRODUCT_CATEGORIES[category]
    local = " ".join(body.local_name.split())
    store.put("products", sku, {
        "sku": sku, "name": name, "pack_size": pack, "price_per_carton": price,
        "aliases": [local] if local else [], "category": category, "added_by_rep": True,
        "added_by": body.actor_id, "session_id": body.session_id, "created_at": clock.now_iso(),
    })
    store.put("inventory", sku, {"sku": sku, "available_cartons": NEW_PRODUCT_STOCK})
    return {"status": "created", "sku": sku, "name": name, "pack_size": pack, "category": category,
            "price": price, "available_cartons": NEW_PRODUCT_STOCK}


@router.post("/retailers", response_model=RetailerOut, status_code=201)
async def add_retailer(body: RetailerIn):
    """Add a shop the rep met that is not in the list yet (the agent calls this only after the rep
    confirms). New shops start with no dues and the policy's new-retailer credit limit.
    409 if a shop with the same name already exists in that area."""
    store = get_store()
    name, area = " ".join(body.name.split()).title(), " ".join(body.area.split()).title()
    retailers = store.list("retailers")
    for r in retailers:
        if (utils.default_process(r["name"]) == utils.default_process(name)
                and utils.default_process(r["area"]) == utils.default_process(area)):
            raise HTTPException(409, f"{r['name']} ({r['area']}) already exists as {r['retailer_id']}")
    n = max((int(r["retailer_id"][1:]) for r in retailers if r["retailer_id"][1:].isdigit()), default=0)
    retailer_id = f"R{n + 1:03d}"
    credit_limit = store.policies.get("new_retailer_credit_limit", 50000)
    store.put("retailers", retailer_id, {
        "retailer_id": retailer_id, "name": name, "area": area, "owner": "", "city": "Hyderabad",
        "added_by": body.actor_id, "session_id": body.session_id, "created_at": clock.now_iso(),
    })
    store.put("ledger", retailer_id, {"retailer_id": retailer_id, "outstanding": 0,
                                      "credit_limit": credit_limit, "overdue": False})
    return {"retailer_id": retailer_id, "name": name, "area": area, "credit_limit": credit_limit,
            "status": "created"}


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
