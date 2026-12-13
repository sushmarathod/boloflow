import json
import subprocess
import sys
from pathlib import Path

from policy import check_order, fmt_inr

REPO = Path(__file__).resolve().parents[2]

REP = {"person_id": "rep_arjun", "name": "Arjun", "manager_id": "mgr_ravi"}
RETAILER = {"retailer_id": "R001", "name": "Sharma Traders"}
LEDGER = {"credit_limit": 100000, "outstanding": 40000}
POLICIES = {"discount_limit_pct": {"rep_arjun": 3, "default": 2}}


# ---------- policy ----------

def test_policy_passes_within_limits():
    v = check_order({"discount_pct": 3, "net_total": 60000}, REP, LEDGER, RETAILER, POLICIES)
    assert v["ok"] is True


def test_policy_discount_limit_from_data():
    v = check_order({"discount_pct": 5, "net_total": 1000}, REP, LEDGER, RETAILER, POLICIES)
    assert v == {"ok": False, "rule": "discount_limit", "approver_id": "mgr_ravi",
                 "reason": "5% discount is above Arjun's 3% limit."}
    raised = {"discount_limit_pct": {"rep_arjun": 6}}
    assert check_order({"discount_pct": 5, "net_total": 1000}, REP, LEDGER, RETAILER, raised)["ok"]


def test_policy_credit_limit():
    v = check_order({"discount_pct": 0, "net_total": 60001}, REP, LEDGER, RETAILER, POLICIES)
    assert v["ok"] is False and v["rule"] == "credit_limit"
    assert "₹60,001" in v["reason"] and "₹60,000" in v["reason"]


def test_policy_both_rules():
    v = check_order({"discount_pct": 4, "net_total": 90000}, REP, LEDGER, RETAILER, POLICIES)
    assert v["rule"] == "discount_limit+credit_limit"


def test_fmt_inr_indian_grouping():
    assert fmt_inr(250000) == "₹2,50,000"
    assert fmt_inr(60800) == "₹60,800"
    assert fmt_inr(950) == "₹950"


# ---------- metrics ----------

def event(client, session, ev, channel="voice", language="hi-en", actions=0):
    r = client.post("/metrics/events", json={"session_id": session, "event": ev, "channel": channel,
                                              "language": language, "actions_count": actions})
    assert r.status_code == 200


def test_metrics_summary(client, frozen_clock):
    assert client.get("/metrics/summary").json()["completion_rate"] is None

    event(client, "v1", "task_start")
    frozen_clock.advance(40)
    event(client, "v1", "task_complete", actions=4)

    event(client, "v2", "task_start", language="en")
    frozen_clock.advance(20)
    event(client, "v2", "task_complete", language="en", actions=2)

    event(client, "v3", "task_start")
    frozen_clock.advance(5)
    event(client, "v3", "task_failed", actions=1)

    event(client, "f1", "task_start", channel="form", language="en")
    frozen_clock.advance(150)
    event(client, "f1", "task_complete", channel="form", language="en", actions=4)

    s = client.get("/metrics/summary").json()
    assert s["avg_task_seconds"] == {"voice": 30.0, "form": 150.0}
    assert s["tasks_completed"] == 3
    assert s["tasks_failed"] == 1
    assert s["completion_rate"] == 0.75
    assert s["avg_actions_per_task"] == round((4 + 2 + 4) / 3, 1)
    assert s["tasks_by_language"] == {"hi-en": 2, "en": 2}


def test_metrics_rejects_unknown_event(client):
    r = client.post("/metrics/events", json={"session_id": "x", "event": "task_paused"})
    assert r.status_code == 422


# ---------- seed data ----------

def test_seed_generator_is_deterministic_and_matches_committed(tmp_path):
    subprocess.run([sys.executable, str(REPO / "data" / "generate.py"), "--out", str(tmp_path)],
                   check=True, capture_output=True)
    for f in sorted((REPO / "data" / "seed").glob("*.json")):
        assert (tmp_path / f.name).read_text() == f.read_text(), f.name


def test_seed_demo_facts():
    seed = REPO / "data" / "seed"
    retailers = json.loads((seed / "retailers.json").read_text())
    inventory = {i["sku"]: i["available_cartons"] for i in json.loads((seed / "inventory.json").read_text())}
    products = json.loads((seed / "products.json").read_text())
    assert len(retailers) == 45 and len(products) == 36
    assert retailers[0] == {**retailers[0], "retailer_id": "R001", "name": "Sharma Traders"}
    assert any(r["name"] == "Sharma General Stores" for r in retailers)
    assert inventory["P-OATS-1KG"] == 14 and inventory["P-SONA-25KG"] == 8  # deliberate shortages
    assert all(n >= 50 for sku, n in inventory.items() if sku not in ("P-OATS-1KG", "P-SONA-25KG"))
    assert {p["sku"] for p in products} == set(inventory)
    assert all(p["aliases"] for p in products)
