from conftest import order_body


def test_team_summary_today(client, frozen_clock):
    client.post("/visits", json={"session_id": "s", "actor_id": "rep_arjun", "retailer_id": "R001", "notes": "ok"})
    client.post("/visits/schedule", json={"session_id": "s", "actor_id": "rep_arjun", "retailer_id": "R001",
                                          "date": "2026-12-14"})
    held = client.post("/orders", json=order_body(lines=[{"sku": "P-OATS-1KG", "cartons": 20}],
                                                  discount_pct=5, allow_backorder=True)).json()
    client.post("/orders", json=order_body(lines=[{"sku": "P-OATS-500", "cartons": 2}], discount_pct=0))

    s = client.get("/reports/team-summary", params={"manager_id": "mgr_ravi"}).json()
    assert s["date"] == "2026-12-12"
    arjun = next(r for r in s["reps"] if r["rep_id"] == "rep_arjun")
    assert [v["retailer_name"] for v in arjun["visits_logged"]] == ["Sharma Traders"]
    assert arjun["visits_scheduled"] == [{"visit_id": arjun["visits_scheduled"][0]["visit_id"],
                                          "retailer_name": "Sharma Traders", "date": "2026-12-14"}]
    assert {o["status"] for o in arjun["orders"]} == {"pending_approval", "placed"}
    assert "20 × Masala Oats 1kg" in next(o["items"] for o in arjun["orders"] if o["order_id"] == held["order_id"])
    assert arjun["approvals_pending"] == 1
    t = s["totals"]
    assert (t["visits_logged"], t["visits_scheduled"], t["orders"]) == (1, 1, 2)
    assert (t["orders_placed"], t["orders_pending_approval"], t["approvals_pending"]) == (1, 1, 1)
    assert t["order_value_inr"] == 60800 + 3600

    # another day: nothing
    other = client.get("/reports/team-summary", params={"manager_id": "mgr_ravi", "date": "2026-12-11"}).json()
    assert other["totals"]["orders"] == 0 and other["totals"]["approvals_pending"] == 1
    assert client.get("/reports/team-summary", params={"manager_id": "mgr_nobody"}).status_code == 404
