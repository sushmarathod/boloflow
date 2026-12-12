"""Team summary for a manager: what each rep did on a day (visits, orders, approvals)."""

from __future__ import annotations

from datetime import date as Date

from fastapi import APIRouter, HTTPException

import clock
from store import get_store

router = APIRouter(prefix="/reports", tags=["reports"])


def _ist_date(iso_ts: str) -> Date:
    return clock.parse_ts(iso_ts).astimezone(clock.IST).date()


@router.get("/team-summary")
async def team_summary(manager_id: str | None = None, date: Date | None = None):
    """Visits logged, visits booked, orders and approvals per rep for one day (default: today, IST).

    `manager_id` limits it to that manager's reps. `approvals_pending` counts all pending
    approvals for those reps, whatever day they were raised.
    """
    store = get_store()
    day = date or clock.today_ist()
    reps = [p for p in store.list("people", role="field_sales_rep")
            if manager_id is None or p.get("manager_id") == manager_id]
    if manager_id and not store.get("people", manager_id):
        raise HTTPException(404, f"Unknown manager {manager_id!r}")
    products = {p["sku"]: p for p in store.list("products")}

    rep_rows, totals = [], {
        "visits_logged": 0, "visits_scheduled": 0, "orders": 0, "orders_placed": 0,
        "orders_pending_approval": 0, "orders_rejected": 0, "order_value_inr": 0.0,
        "approvals_pending": 0,
    }
    for rep in reps:
        rid = rep["person_id"]
        visits = store.list("visits", actor_id=rid)
        logged = [{"visit_id": v["visit_id"], "retailer_name": v["retailer_name"], "notes": v["notes"]}
                  for v in visits if v["status"] == "logged" and v["date"] == day.isoformat()]
        booked = [{"visit_id": v["visit_id"], "retailer_name": v["retailer_name"], "date": v["date"]}
                  for v in visits if v["status"] == "scheduled" and _ist_date(v["created_at"]) == day]
        orders = []
        for o in store.list("orders", actor_id=rid):
            if _ist_date(o["created_at"]) != day:
                continue
            items = ", ".join(f"{l['requested']} × {products[l['sku']]['name']} {products[l['sku']]['pack_size']}"
                              for l in o["lines"])
            orders.append({"order_id": o["order_id"], "retailer_name": o["retailer_name"],
                           "items": items, "discount_pct": o["discount_pct"],
                           "net_total": o["net_total"], "status": o["status"]})
        pending = len(store.list("approvals", requested_by=rid, status="pending"))

        rep_rows.append({"rep_id": rid, "name": rep["name"], "visits_logged": logged,
                         "visits_scheduled": booked, "orders": orders, "approvals_pending": pending})
        totals["visits_logged"] += len(logged)
        totals["visits_scheduled"] += len(booked)
        totals["orders"] += len(orders)
        for o in orders:
            key = {"placed": "orders_placed", "pending_approval": "orders_pending_approval",
                   "rejected": "orders_rejected"}.get(o["status"])
            if key:
                totals[key] += 1
            if o["status"] != "rejected":
                totals["order_value_inr"] += o["net_total"]
        totals["approvals_pending"] += pending

    return {"date": day.isoformat(), "manager_id": manager_id, "reps": rep_rows, "totals": totals}
