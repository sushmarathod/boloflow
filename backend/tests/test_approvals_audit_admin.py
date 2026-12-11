from conftest import ADMIN_HEADERS, order_body


def pending_order(client):
    return client.post("/orders", json=order_body(lines=[{"sku": "P-OATS-1KG", "cartons": 20}],
                                                  discount_pct=5, allow_backorder=True)).json()


def decide(client, approval_id, decision):
    return client.post(f"/approvals/{approval_id}/decision",
                       json={"decision": decision, "comment": "ok", "actor_id": "mgr_ravi",
                             "session_id": "mgr-s"})


def test_list_pending_for_manager(client):
    o = pending_order(client)
    pending = client.get("/approvals", params={"status": "pending", "manager_id": "mgr_ravi"}).json()
    assert [a["approval_id"] for a in pending] == [o["approval_id"]]
    assert client.get("/approvals", params={"status": "pending", "manager_id": "mgr_other"}).json() == []


def test_approve_places_order_and_reduces_stock(client, store, frozen_clock):
    session_start = frozen_clock.t.isoformat()
    o = pending_order(client)
    frozen_clock.advance(30)

    r = decide(client, o["approval_id"], "approved").json()
    assert r == {"approval_id": o["approval_id"], "status": "approved",
                 "target_id": o["order_id"], "target_status": "placed"}
    order = store.get("orders", o["order_id"])
    assert order["status"] == "placed"
    assert order["lines"][0]["confirmed"] == 14 and order["lines"][0]["backordered"] == 6
    assert client.get("/inventory/P-OATS-1KG").json()["available_cartons"] == 0

    updates = client.get("/approvals/updates",
                         params={"requested_by": "rep_arjun", "since": session_start}).json()
    assert len(updates) == 1
    assert updates[0]["status"] == "approved" and updates[0]["target_status"] == "placed"
    # nothing new after the decision time
    later = client.get("/approvals/updates",
                       params={"requested_by": "rep_arjun", "since": frozen_clock.t.isoformat()}).json()
    assert later == []

    assert decide(client, o["approval_id"], "approved").status_code == 409


def test_reject_rejects_order_and_keeps_stock(client, store):
    o = pending_order(client)
    r = decide(client, o["approval_id"], "rejected").json()
    assert r["status"] == "rejected" and r["target_status"] == "rejected"
    assert store.get("orders", o["order_id"])["status"] == "rejected"
    assert client.get("/inventory/P-OATS-1KG").json()["available_cartons"] == 14
    updates = client.get("/approvals/updates", params={"requested_by": "rep_arjun"}).json()
    assert updates[0]["status"] == "rejected"


def test_updates_rejects_bad_since(client):
    r = client.get("/approvals/updates", params={"requested_by": "rep_arjun", "since": "yesterday"})
    assert r.status_code == 422


def test_every_post_is_audited(client):
    client.post("/visits", json={"session_id": "s-audit", "actor_id": "rep_arjun", "retailer_id": "R001"})
    client.post("/orders", json=order_body(session_id="s-audit", lines=[{"sku": "P-OATS-1KG", "cartons": 20}]))
    client.post("/orders", json=order_body(session_id="s-audit", retailer_id="R999"))
    pending_order(client)  # different session: must not appear below
    client.get("/retailers/search", params={"q": "sharma"})  # GETs are not audited

    entries = client.get("/audit", params={"session_id": "s-audit"}).json()
    assert [(e["endpoint"], e["response_status"]) for e in entries] == [
        ("/visits", 200), ("/orders", 200), ("/orders", 404)]
    first = entries[0]
    assert first["actor_id"] == "rep_arjun" and first["session_id"] == "s-audit"
    assert first["request"]["retailer_id"] == "R001"
    assert first["ts"]
    assert all(e["endpoint"] != "/retailers/search" for e in client.get("/audit").json())


def test_reset_requires_key_and_restores_seed(client, store):
    pending_order(client)
    client.post("/orders", json=order_body(lines=[{"sku": "P-OATS-500", "cartons": 5}]))
    assert client.post("/admin/reset").status_code == 401
    assert client.post("/admin/reset", headers={"X-Admin-Key": "wrong"}).status_code == 401
    assert store.list("orders")  # unchanged after failed resets

    assert client.post("/admin/reset", headers=ADMIN_HEADERS).json() == {"status": "reset"}
    assert store.list("orders") == []
    assert client.get("/approvals", params={"status": "pending"}).json() == []
    assert client.get("/inventory/P-OATS-1KG").json()["available_cartons"] == 14
    # ids restart, so demo recordings always show the same numbers
    assert client.post("/orders", json=order_body()).json()["order_id"] == "SO-1001"
