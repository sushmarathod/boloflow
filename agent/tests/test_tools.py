"""Tool tests: every tool runs against the real backend app in-process (no server, no model)."""

import asyncio
import os
import sys
from pathlib import Path

import httpx
import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "agent"))
sys.path.insert(0, str(REPO / "backend"))
os.environ.setdefault("ADMIN_KEY", "test-admin-key")
os.environ["STORE"] = "memory"

from boloflow_agent import tools  # noqa: E402
from main import app as backend_app  # noqa: E402
from store import get_store  # noqa: E402

_RealAsyncClient = httpx.AsyncClient


class FakeToolContext:
    def __init__(self):
        self.state = {"actor_id": "rep_arjun", "session_id": "tool-test",
                      "session_start": "2026-12-12T00:00:00+00:00"}


@pytest.fixture
def ctx(monkeypatch):
    get_store().reset()
    monkeypatch.setattr(tools.httpx, "AsyncClient", lambda **kw: _RealAsyncClient(
        transport=httpx.ASGITransport(app=backend_app), **kw))
    return FakeToolContext()


def run(coro):
    return asyncio.run(coro)


def test_read_tools(ctx):
    r = run(tools.search_retailer("sharma tredars", ctx))
    assert r["results"][0]["retailer_id"] == "R001"
    p = run(tools.search_product("masala oats", ctx))
    assert {x["sku"] for x in p["results"]} >= {"P-OATS-500", "P-OATS-1KG"}
    assert run(tools.check_stock("P-OATS-1KG", ctx)) == {"sku": "P-OATS-1KG", "available_cartons": 14}
    assert run(tools.get_retailer_dues("R001", ctx))["overdue"] is False
    assert run(tools.check_approval_updates(ctx)) == {"status": "ok", "decisions": [], "pending": []}


def test_errors_never_raise(ctx, monkeypatch):
    r = run(tools.check_stock("NOPE", ctx))
    assert r["status"] == "error" and "NOPE" in r["reason"] and "404" in r["reason"]
    bad = run(tools.set_payment_due("R001", "15th", "", ctx))
    assert bad["status"] == "error" and "422" in bad["reason"]

    def unreachable(**kw):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(tools.httpx, "AsyncClient", unreachable)
    down = run(tools.search_retailer("x", ctx))
    assert down["status"] == "error" and "not reachable" in down["reason"]


def test_full_flow_writes_and_metrics(ctx):
    store = get_store()
    run(tools.search_retailer("Sharma Traders", ctx))
    assert ctx.state["task_open"] is True and ctx.state["actions_count"] == 0

    assert run(tools.log_visit("R001", "", ctx))["status"] == "logged"
    line = tools.OrderLine(sku="P-OATS-1KG", cartons=20)
    choice = run(tools.create_order("R001", [line], 5, False, ctx))
    assert choice["status"] == "needs_choice"
    assert ctx.state["actions_count"] == 1  # needs_choice created nothing

    order = run(tools.create_order("R001", [line], 5, True, ctx))
    assert order["status"] == "pending_approval"
    assert order["reason"] == "5% discount is above Arjun's 3% limit."
    assert run(tools.set_payment_due("R001", "2026-12-15", order["order_id"], ctx))["status"] == "set"
    assert run(tools.schedule_visit("R001", "2026-12-14", ctx))["status"] == "scheduled"
    assert ctx.state["actions_count"] == 4

    assert run(tools.finish_task("hi-en", True, ctx)) == {"status": "recorded", "actions_count": 4}
    assert ctx.state["task_open"] is False and ctx.state["actions_count"] == 0
    assert run(tools.finish_task("hi-en", True, ctx)) == {"status": "no_task"}

    events = store.list("metric_events", session_id="tool-test")
    assert [e["event"] for e in events] == ["task_start", "task_complete"]
    assert events[1]["actions_count"] == 4 and events[1]["language"] == "hi-en"
    # every write carried session_id and actor_id
    writes = store.list("audit_log", session_id="tool-test")
    assert writes and all(e["actor_id"] == "rep_arjun" for e in writes)

    pend = run(tools.check_approval_updates(ctx))
    assert pend["decisions"] == [] and [p["approval_id"] for p in pend["pending"]] == [order["approval_id"]]

    # manager approves -> rep-side update
    run(tools._call("POST", f"/approvals/{order['approval_id']}/decision",
                    json={"decision": "approved", "actor_id": "mgr_ravi"}))
    after = run(tools.check_approval_updates(ctx))
    upd = after["decisions"]
    assert upd[0]["status"] == "approved" and upd[0]["target_status"] == "placed"
    assert after["pending"] == []


def test_set_payment_due_ignores_invented_order_id(ctx):
    order = run(tools.create_order("R001", [{"sku": "P-OATS-500", "cartons": 2}], 0, False, ctx))
    r = run(tools.set_payment_due("R001", "2026-12-15", "O-OATS-999", ctx))
    assert r["status"] == "set" and r["order_id"] == order["order_id"]
    entry = get_store().get("ledger_entries", r["entry_id"])
    assert entry["order_id"] == order["order_id"]
    # no order in this conversation for R002 -> due date without an order
    r2 = run(tools.set_payment_due("R002", "2026-12-20", "SO-9999", ctx))
    assert r2["status"] == "set" and r2["order_id"] is None


def test_create_order_accepts_plain_dicts(ctx):
    r = run(tools.create_order("R001", [{"sku": "P-OATS-500", "cartons": 2}], 0, False, ctx))
    assert r["status"] == "placed"


def test_search_classifies_matches(ctx):
    assert run(tools.search_retailer("sharma tredars", ctx))["match"] == "found"
    amb = run(tools.search_retailer("Sharma", ctx))
    assert amb["match"] == "ambiguous" and {h["retailer_id"] for h in amb["results"]} == {"R001", "R002"}
    miss = run(tools.search_retailer("Gupta Stores", ctx))
    assert miss["match"] == "not_found" and miss["results"] == []
    assert [h["name"] for h in miss["closest"]][0] == "Gupta Kirana Store" and len(miss["closest"]) <= 2

    oats = run(tools.search_product("masala oats", ctx))
    assert oats["match"] == "found" and {h["sku"] for h in oats["results"]} == {"P-OATS-500", "P-OATS-1KG"}
    assert run(tools.search_product("dal", ctx))["match"] == "ambiguous"
    for q in ["Maggi", "ghee", "shampoo"]:
        assert run(tools.search_product(q, ctx))["match"] == "not_found", q


def test_add_retailer_tool(ctx):
    r = run(tools.add_retailer("Anand Kirana", "Kukatpally", ctx))
    assert r["status"] == "created" and r["retailer_id"] == "R046"
    assert ctx.state["actions_count"] == 1
    assert run(tools.search_retailer("anand kirana", ctx))["results"][0]["retailer_id"] == "R046"


def test_not_found_offers_no_lookalike_spellings(ctx):
    assert run(tools.search_product("Maggi", ctx))["closest"] == []  # not "Maida"
    venkat = run(tools.search_retailer("Venkat Stores", ctx))
    assert venkat["match"] == "not_found" and venkat["closest"][0]["name"] == "Venkateswara Traders"


def test_add_product_tool_then_order(ctx):
    assert run(tools.search_product("paneer", ctx))["match"] == "not_found"
    added = run(tools.add_product("Paneer", "200g", "dairy", "", ctx))
    assert added["status"] == "created" and ctx.state["actions_count"] == 1
    found = run(tools.search_product("paneer", ctx))
    assert found["match"] == "found" and found["results"][0]["sku"] == added["sku"]
    order = run(tools.create_order("R001", [tools.OrderLine(sku=added["sku"], cartons=5)], 0, False, ctx))
    assert order["status"] == "placed"


def test_add_product_tool_out_of_domain(ctx):
    r = run(tools.add_product("Denim Jeans", "1 piece", "staples", "", ctx))
    assert r["status"] == "out_of_domain" and ctx.state.get("actions_count", 0) == 0


def test_payment_status_tool_returns_due_date(ctx):
    order = run(tools.create_order("R001", [tools.OrderLine(sku="P-OATS-500", cartons=10)], 0, False, ctx))
    run(tools.set_payment_due("R001", "2026-12-20", order["order_id"], ctx))
    pay = run(tools.get_payment_status("R001", ctx))
    assert pay["amount"] == 18000 and pay["due_date"] == "2026-12-20" and pay["order_id"] == order["order_id"]
