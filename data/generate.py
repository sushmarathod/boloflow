"""Generate BoloFlow's synthetic demo data into data/seed/*.json.

All names are made up. Output is deterministic (fixed random seed), so running
this twice produces identical files.

    python data/generate.py              # writes data/seed/
    python data/generate.py --out /tmp/x # writes somewhere else
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

SEED = 20261211
DEFAULT_OUT = Path(__file__).resolve().parent / "seed"

AREAS = [
    "Ameerpet", "Kukatpally", "Madhapur", "Begumpet", "Secunderabad",
    "Dilsukhnagar", "Kondapur", "Gachibowli", "Banjara Hills", "Mehdipatnam",
    "Tarnaka", "Uppal", "LB Nagar", "Miyapur", "Himayatnagar", "Malakpet",
]

# (retailer_id, name, owner). R001 and R002 are deliberately similar to test fuzzy matching.
RETAILERS = [
    ("R001", "Sharma Traders", "Ramesh Sharma"),
    ("R002", "Sharma General Stores", "Sunita Sharma"),
    ("R003", "Lakshmi Kirana", "Venkat Rao"),
    ("R004", "Sai Ram Provisions", "Srinivas Goud"),
    ("R005", "Reddy Super Bazaar", "Madhavi Reddy"),
    ("R006", "Gupta Kirana Store", "Anil Gupta"),
    ("R007", "Balaji Daily Needs", "Kiran Kumar"),
    ("R008", "Annapurna Stores", "Padma Latha"),
    ("R009", "Hussain General Store", "Imran Hussain"),
    ("R010", "Venkateswara Traders", "Ravi Teja"),
    ("R011", "New Krishna Mart", "Krishna Murthy"),
    ("R012", "Patel Provision Store", "Hitesh Patel"),
    ("R013", "Durga Kirana", "Lalitha Devi"),
    ("R014", "Ganesh Traders", "Ganesh Yadav"),
    ("R015", "Fresh Choice Mini Mart", "Arif Khan"),
    ("R016", "Agarwal Stores", "Pooja Agarwal"),
    ("R017", "Srinivasa Kirana", "Naresh Babu"),
    ("R018", "Mehta Super Store", "Vikram Mehta"),
    ("R019", "Sri Sai Provisions", "Bhaskar Rao"),
    ("R020", "Royal Daily Mart", "Salim Ahmed"),
    ("R021", "Jyothi General Stores", "Jyothi Prasad"),
    ("R022", "Ayyappa Kirana", "Suresh Nair"),
    ("R023", "Verma Traders", "Deepak Verma"),
    ("R024", "Bharat Provision Centre", "Mahesh Chary"),
    ("R025", "Siddiqui Stores", "Farhan Siddiqui"),
]

# (sku, name, pack_size, price_per_carton in INR). Generic names only, no brands.
PRODUCTS = [
    ("P-OATS-500", "Masala Oats", "500g", 1800),
    ("P-OATS-1KG", "Masala Oats", "1kg", 3200),
    ("P-ATTA-5KG", "Whole Wheat Atta", "5kg", 1450),
    ("P-ATTA-10KG", "Whole Wheat Atta", "10kg", 2700),
    ("P-TEA-250", "Premium Tea Leaves", "250g", 2400),
    ("P-TEA-500", "Premium Tea Leaves", "500g", 4500),
    ("P-DAL-1KG", "Toor Dal", "1kg", 3600),
    ("P-RICE-5KG", "Basmati Rice", "5kg", 3900),
    ("P-OIL-1L", "Sunflower Oil", "1L", 2100),
    ("P-OIL-5L", "Sunflower Oil", "5L", 2500),
    ("P-NOOD-70", "Instant Noodles", "70g", 1150),
    ("P-BISC-200", "Glucose Biscuits", "200g", 950),
    ("P-SOAP-100", "Neem Bath Soap", "100g", 1300),
    ("P-DET-1KG", "Detergent Powder", "1kg", 1750),
    ("P-SALT-1KG", "Iodised Salt", "1kg", 600),
]

DEMO_SHORTAGE_SKU = "P-OATS-1KG"
DEMO_SHORTAGE_CARTONS = 14

PEOPLE = [
    {"person_id": "rep_arjun", "name": "Arjun", "role": "field_sales_rep", "manager_id": "mgr_ravi"},
    {"person_id": "rep_priya", "name": "Priya", "role": "field_sales_rep", "manager_id": "mgr_ravi"},
    {"person_id": "mgr_ravi", "name": "Ravi", "role": "sales_manager", "manager_id": None},
]

POLICIES = {
    # Max discount (%) a rep can give without manager approval.
    "discount_limit_pct": {"rep_arjun": 3, "rep_priya": 5, "default": 2},
    # Workplace pack (not in MVP yet; kept so the numbers live in data, not code).
    "expense_auto_approve_inr": 5000,
    "leave_auto_approve_days": 3,
}


def build(rng: random.Random) -> dict[str, object]:
    retailers = []
    for i, (rid, name, owner) in enumerate(RETAILERS):
        area = "Ameerpet" if rid == "R001" else rng.choice(AREAS)
        retailers.append({"retailer_id": rid, "name": name, "area": area, "owner": owner,
                          "city": "Hyderabad"})

    products = [
        {"sku": sku, "name": name, "pack_size": pack, "price_per_carton": price}
        for sku, name, pack, price in PRODUCTS
    ]

    inventory = []
    for sku, *_ in PRODUCTS:
        cartons = DEMO_SHORTAGE_CARTONS if sku == DEMO_SHORTAGE_SKU else rng.randint(60, 240)
        inventory.append({"sku": sku, "available_cartons": cartons})

    ledger = []
    for rid, *_ in RETAILERS:
        if rid == "R001":  # demo retailer: healthy account, plenty of credit
            outstanding, credit_limit, overdue = 18500, 250000, False
        else:
            credit_limit = rng.choice([50000, 75000, 100000, 150000, 200000])
            outstanding = rng.randrange(0, int(credit_limit * 0.8), 500)
            overdue = rng.random() < 0.2
        ledger.append({"retailer_id": rid, "outstanding": outstanding,
                       "credit_limit": credit_limit, "overdue": overdue})

    return {
        "retailers": retailers,
        "products": products,
        "inventory": inventory,
        "ledger": ledger,
        "people": PEOPLE,
        "policies": POLICIES,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    for name, data in build(random.Random(SEED)).items():
        path = args.out / f"{name}.json"
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
