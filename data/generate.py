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

# ---- Added 13 Dec for open testing. Generated from a separate random sequence (SEED + 1) so
# every value above, and the Sharma Traders demo, stays exactly the same. ----
MORE_RETAILERS = [
    ("R026", "Sri Lakshmi Ganapathi Stores", "Narasimha Rao"),
    ("R027", "Charminar General Store", "Abdul Rahman"),
    ("R028", "Kaveri Kirana", "Sravani Reddy"),
    ("R029", "Om Sai Super Market", "Prakash Jain"),
    ("R030", "Yadav Provision Store", "Ramesh Yadav"),
    ("R031", "Golconda Traders", "Mohammed Ali"),
    ("R032", "Bhavani Kirana", "Bhavani Shankar"),
    ("R033", "Hanuman General Stores", "Satyanarayana"),
    ("R034", "Green Leaf Mart", "Neha Kapoor"),
    ("R035", "Tirumala Provisions", "Venkata Ramana"),
    ("R036", "Kumar Kirana", "Ashok Kumar"),
    ("R037", "Noor Daily Needs", "Ayesha Begum"),
    ("R038", "Vijaya Super Bazaar", "Vijaya Lakshmi"),
    ("R039", "Shree Ram Traders", "Rajesh Agarwal"),
    ("R040", "Deccan Fresh Mart", "Syed Faizan"),
    ("R041", "Mahalakshmi Stores", "Kavitha Rao"),
    ("R042", "Sai Krishna Kirana", "Krishna Prasad"),
    ("R043", "Rahul General Store", "Rahul Sharma"),
    ("R044", "Banjara Super Store", "Imtiaz Khan"),
    ("R045", "Pooja Provisions", "Pooja Reddy"),
]

# Common Indian grocery items. Generic names only, no brands. INR per carton.
MORE_PRODUCTS = [
    ("P-SOOJI-500", "Sooji Rava", "500g", 1250),
    ("P-SOOJI-1KG", "Sooji Rava", "1kg", 2300),
    ("P-IDLI-1KG", "Idli Rava", "1kg", 2200),
    ("P-POHA-500", "Poha", "500g", 1100),
    ("P-SUGAR-1KG", "Sugar", "1kg", 1150),
    ("P-SUGAR-5KG", "Sugar", "5kg", 2250),
    ("P-CHANA-1KG", "Chana Dal", "1kg", 2400),
    ("P-MOONG-1KG", "Moong Dal", "1kg", 3000),
    ("P-URAD-1KG", "Urad Dal", "1kg", 3300),
    ("P-SONA-10KG", "Sona Masoori Rice", "10kg", 2600),
    ("P-SONA-25KG", "Sona Masoori Rice", "25kg", 3200),
    ("P-GNUT-1L", "Groundnut Oil", "1L", 2700),
    ("P-TURM-100", "Turmeric Powder", "100g", 1400),
    ("P-TURM-200", "Turmeric Powder", "200g", 2600),
    ("P-CHILLI-100", "Red Chilli Powder", "100g", 1500),
    ("P-CHILLI-200", "Red Chilli Powder", "200g", 2800),
    ("P-JAGG-1KG", "Jaggery", "1kg", 1900),
    ("P-BESAN-500", "Besan", "500g", 1200),
    ("P-MAIDA-1KG", "Maida", "1kg", 1000),
    ("P-COCO-500", "Coconut Oil", "500ml", 2900),
    ("P-PASTE-100", "Herbal Toothpaste", "100g", 2000),
]

# A second deliberate shortage (the first is Masala Oats 1kg = 14).
EXTRA_SHORTAGES = {"P-SONA-25KG": 8}

NEW_RETAILER_CREDIT_LIMIT = 50000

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
    # Credit limit for a shop a rep adds during a visit (POST /retailers).
    "new_retailer_credit_limit": NEW_RETAILER_CREDIT_LIMIT,
}


# Spoken / regional names for each product (Hindi, Telugu, common short forms). Search matches
# these too, so "haldi" finds Turmeric Powder. Aliases never add products; they only name
# existing ones. Avoid a one-word alias that is also a word of another product's name.
ALIASES = {
    "Masala Oats": ["oats"],
    "Whole Wheat Atta": ["atta", "wheat atta", "gehun atta", "wheat flour", "godhuma pindi"],
    "Premium Tea Leaves": ["tea", "chai patti", "chai", "tea powder"],
    "Toor Dal": ["arhar dal", "tuvar dal", "kandi pappu"],
    "Basmati Rice": ["basmati"],
    "Sunflower Oil": ["refined oil"],
    "Instant Noodles": ["noodles"],
    "Glucose Biscuits": ["biscuit", "biscuits"],
    "Neem Bath Soap": ["soap", "sabun", "bath soap"],
    "Detergent Powder": ["washing powder", "detergent", "surf"],
    "Iodised Salt": ["salt", "namak", "uppu"],
    "Sooji Rava": ["suji", "sooji", "semolina", "bombay rava", "upma rava"],
    "Idli Rava": ["idly rava"],
    "Poha": ["aval", "atukulu", "flattened rice"],
    "Sugar": ["cheeni", "chini", "shakkar"],
    "Chana Dal": ["senaga pappu"],
    "Moong Dal": ["pesara pappu"],
    "Urad Dal": ["minapa pappu", "urad"],
    "Sona Masoori Rice": ["sona masuri", "sona masoori"],
    "Groundnut Oil": ["moongphali tel", "palli nune", "peanut oil"],
    "Turmeric Powder": ["haldi", "pasupu"],
    "Red Chilli Powder": ["mirchi powder", "lal mirch", "karam", "chilli powder"],
    "Jaggery": ["gud", "bellam"],
    "Besan": ["gram flour", "senaga pindi"],
    "Maida": ["all purpose flour", "refined flour"],
    "Coconut Oil": ["nariyal tel", "kobbari nune"],
    "Herbal Toothpaste": ["toothpaste", "manjan"],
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

    # ---- additions (separate random sequence; earlier values unchanged) ----
    rng2 = random.Random(SEED + 1)
    for rid, name, owner in MORE_RETAILERS:
        retailers.append({"retailer_id": rid, "name": name, "area": rng2.choice(AREAS),
                          "owner": owner, "city": "Hyderabad"})
        credit_limit = rng2.choice([50000, 75000, 100000, 150000, 200000])
        ledger.append({"retailer_id": rid, "outstanding": rng2.randrange(0, int(credit_limit * 0.6), 500),
                       "credit_limit": credit_limit, "overdue": rng2.random() < 0.15})
    for sku, name, pack, price in MORE_PRODUCTS:
        products.append({"sku": sku, "name": name, "pack_size": pack, "price_per_carton": price})
        inventory.append({"sku": sku, "available_cartons": EXTRA_SHORTAGES.get(sku, rng2.randint(60, 240))})

    for p in products:
        p["aliases"] = ALIASES.get(p["name"], [])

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
