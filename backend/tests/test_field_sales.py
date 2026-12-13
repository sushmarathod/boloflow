import pytest
from conftest import order_body


def stock(client, sku="P-OATS-1KG"):
    return client.get(f"/inventory/{sku}").json()["available_cartons"]


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_retailer_search_handles_misspelling(client):
    hits = client.get("/retailers/search", params={"q": "sharma tredars"}).json()
    assert hits[0]["retailer_id"] == "R001"
    assert hits[0]["name"] == "Sharma Traders"
    assert {"retailer_id", "name", "area", "score"} <= hits[0].keys()
    assert "R002" in [h["retailer_id"] for h in hits]  # similar name is offered too
    assert len(hits) <= 5


def test_product_search_returns_all_pack_sizes(client):
    hits = client.get("/products/search", params={"q": "masala oats"}).json()
    oats = [h for h in hits if h["name"] == "Masala Oats"]
    assert {h["sku"] for h in oats} == {"P-OATS-500", "P-OATS-1KG"}
    assert {h["pack_size"] for h in oats} == {"500g", "1kg"}
    assert all(h["price"] > 0 for h in oats)


def test_inventory_and_ledger(client):
    assert client.get("/inventory/P-OATS-1KG").json() == {"sku": "P-OATS-1KG", "available_cartons": 14}
    ledger = client.get("/ledger/R001").json()
    assert ledger["retailer_id"] == "R001" and ledger["overdue"] is False
    assert client.get("/inventory/NOPE").status_code == 404


def test_normal_order_is_placed_and_reduces_stock(client):
    r = client.post("/orders", json=order_body()).json()
    assert r["status"] == "placed"
    assert r["order_id"].startswith("SO-")
    assert r["lines"] == [{"sku": "P-OATS-1KG", "requested": 10, "confirmed": 10, "backordered": 0}]
    assert "approval_id" not in r
    assert stock(client) == 4


def test_shortage_without_backorder_needs_choice(client, store):
    r = client.post("/orders", json=order_body(lines=[{"sku": "P-OATS-1KG", "cartons": 20}])).json()
    assert r["status"] == "needs_choice"
    assert "order_id" not in r
    assert r["lines"] == [{"sku": "P-OATS-1KG", "requested": 20, "confirmed": 14, "backordered": 6}]
    assert "Only 14 cartons of Masala Oats 1kg" in r["reason"]
    assert store.list("orders") == []
    assert stock(client) == 14


def test_shortage_with_backorder_is_placed(client):
    r = client.post("/orders", json=order_body(lines=[{"sku": "P-OATS-1KG", "cartons": 20}],
                                               allow_backorder=True)).json()
    assert r["status"] == "placed"
    assert r["lines"] == [{"sku": "P-OATS-1KG", "requested": 20, "confirmed": 14, "backordered": 6}]
    assert stock(client) == 0


def test_discount_above_limit_goes_to_approval(client, store):
    r = client.post("/orders", json=order_body(lines=[{"sku": "P-OATS-1KG", "cartons": 20}],
                                               discount_pct=5, allow_backorder=True)).json()
    assert r["status"] == "pending_approval"
    assert r["approval_id"].startswith("AP-")
    assert r["reason"] == "5% discount is above Arjun's 3% limit."
    assert stock(client) == 14  # held: no stock moves until approved

    approval = client.get(f"/approvals/{r['approval_id']}").json()
    assert approval["approver_id"] == "mgr_ravi"
    assert approval["requested_by"] == "rep_arjun"
    assert approval["rule"] == "discount_limit"
    assert approval["status"] == "pending"
    assert approval["target_id"] == r["order_id"]
    assert approval["context"]["retailer_name"] == "Sharma Traders"
    assert "14 now + 6 backorder" in approval["summary"]
    assert store.get("orders", r["order_id"])["status"] == "pending_approval"


def test_discount_at_limit_is_placed(client):
    assert client.post("/orders", json=order_body(discount_pct=3)).json()["status"] == "placed"


def test_order_validation(client):
    assert client.post("/orders", json=order_body(retailer_id="R999")).status_code == 404
    assert client.post("/orders", json=order_body(lines=[{"sku": "NOPE", "cartons": 1}])).status_code == 404
    assert client.post("/orders", json=order_body(lines=[{"sku": "P-OATS-500", "cartons": 0}])).status_code == 422
    assert client.post("/orders", json=order_body(actor_id="mgr_ravi")).status_code == 422


def test_visit_due_date_and_schedule(client):
    v = client.post("/visits", json={"session_id": "s1", "actor_id": "rep_arjun",
                                     "retailer_id": "R001", "notes": "Shelf looks good"}).json()
    assert v["visit_id"].startswith("V-") and v["status"] == "logged"

    order = client.post("/orders", json=order_body()).json()
    d = client.post("/ledger/due-dates", json={"session_id": "s1", "actor_id": "rep_arjun",
                                               "retailer_id": "R001", "order_id": order["order_id"],
                                               "due_date": "2026-12-15"}).json()
    assert d["entry_id"].startswith("LE-") and d["status"] == "set"

    s = client.post("/visits/schedule", json={"session_id": "s1", "actor_id": "rep_arjun",
                                              "retailer_id": "R001", "date": "2026-12-14"}).json()
    assert s == {"visit_id": s["visit_id"], "date": "2026-12-14", "status": "scheduled"}

    bad = client.post("/ledger/due-dates", json={"retailer_id": "R001", "due_date": "15th"})
    assert bad.status_code == 422


def test_search_scores_unknown_names_low(client):
    def top(path, q):
        hits = client.get(path, params={"q": q}).json()
        return hits[0]["score"] if hits else 0
    for q in ["Gupta Stores", "Anand Kirana", "Venkat Stores", "Raju Kirana"]:
        assert top("/retailers/search", q) < 85, q
    for q in ["Maggi", "shampoo", "ghee", "paneer", "coffee"]:
        assert top("/products/search", q) < 85, q
    assert client.get("/retailers/search", params={"q": "laxmi kirana"}).json()[0]["name"] == "Lakshmi Kirana"


def test_product_search_matches_aliases(client):
    for q, name in [("haldi", "Turmeric Powder"), ("cheeni", "Sugar"), ("suji", "Sooji Rava"),
                    ("arhar dal", "Toor Dal"), ("chai patti", "Premium Tea Leaves"),
                    ("idli rava", "Idli Rava")]:
        hits = client.get("/products/search", params={"q": q}).json()
        assert hits[0]["name"] == name and hits[0]["score"] >= 85, q


def test_add_retailer_creates_shop_and_ledger(client):
    body = {"name": "anand  kirana", "area": "kukatpally", "session_id": "s-new", "actor_id": "rep_arjun"}
    r = client.post("/retailers", json=body)
    assert r.status_code == 201
    new = r.json()
    assert new == {"retailer_id": "R046", "name": "Anand Kirana", "area": "Kukatpally",
                   "credit_limit": 50000, "status": "created"}
    assert client.get("/ledger/R046").json() == {"retailer_id": "R046", "outstanding": 0,
                                                 "credit_limit": 50000, "overdue": False}
    assert client.get("/retailers/search", params={"q": "Anand Kirana"}).json()[0]["retailer_id"] == "R046"
    assert client.post("/retailers", json=body).status_code == 409  # same name and area
    audit = client.get("/audit", params={"session_id": "s-new"}).json()
    assert [(e["endpoint"], e["response_status"]) for e in audit] == [("/retailers", 201), ("/retailers", 409)]


def test_add_fmcg_product_then_search_and_order(client):
    body = {"name": "Curd", "pack_size": "400 g", "category": "Dairy", "local_name": "dahi",
            "session_id": "s-prod", "actor_id": "rep_arjun"}
    new = client.post("/products", json=body).json()
    assert new == {"status": "created", "sku": "P-NEW-1001", "name": "Curd", "pack_size": "400g",
                   "category": "dairy", "price": 1800, "available_cartons": 50}
    for q in ["curd", "dahi"]:  # local name is searchable at once
        hit = client.get("/products/search", params={"q": q}).json()[0]
        assert hit["sku"] == "P-NEW-1001" and hit["score"] >= 85, q
    assert client.get("/inventory/P-NEW-1001").json()["available_cartons"] == 50
    order = client.post("/orders", json={"retailer_id": "R001", "lines": [{"sku": "P-NEW-1001", "cartons": 10}],
                                         "discount_pct": 0, "session_id": "s-prod", "actor_id": "rep_arjun"}).json()
    assert order["status"] == "placed" and order["lines"][0]["confirmed"] == 10
    assert client.post("/products", json=body).status_code == 409
    audit = client.get("/audit", params={"session_id": "s-prod"}).json()
    assert ("/products", 200) in [(e["endpoint"], e["response_status"]) for e in audit]


@pytest.mark.parametrize("name,category", [("Denim Jeans", "staples"), ("denim jeans", "clothing"),
                                           ("Cotton Saree", "personal care"), ("Smartphone", "electronics"),
                                           ("Running Shoes", "footwear")])
def test_add_non_fmcg_product_is_out_of_domain(client, name, category):
    r = client.post("/products", json={"name": name, "pack_size": "1", "category": category,
                                       "session_id": "s-ood", "actor_id": "rep_arjun"})
    assert r.status_code == 200 and r.json()["status"] == "out_of_domain"
    assert client.get("/products/search", params={"q": name}).json() == [] or \
        client.get("/products/search", params={"q": name}).json()[0]["score"] < 85


def test_payment_status_returns_amount_and_due_date(client):
    assert client.get("/payments/R001").json() == {
        "retailer_id": "R001", "retailer_name": "Sharma Traders", "order_id": None, "order_status": None,
        "amount": None, "due_date": None, "outstanding": 18500}
    order = client.post("/orders", json={"retailer_id": "R001", "lines": [{"sku": "P-OATS-500", "cartons": 10}],
                                         "discount_pct": 0, "session_id": "s-pay", "actor_id": "rep_arjun"}).json()
    client.post("/ledger/due-dates", json={"retailer_id": "R001", "order_id": order["order_id"],
                                           "due_date": "2026-12-20", "session_id": "s-pay", "actor_id": "rep_arjun"})
    pay = client.get("/payments/R001").json()
    assert pay["order_id"] == order["order_id"] and pay["order_status"] == "placed"
    assert pay["amount"] == 18000 and pay["due_date"] == "2026-12-20"
