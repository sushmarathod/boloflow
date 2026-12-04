# BoloFlow: Tasks for Sathvika (Backend, Data, Policies, Metrics)

**You own:** the mock enterprise backend that both agents call, the synthetic data, the policy engine, approvals, audit log and the metrics dashboard.
**Read first:** `BoloFlow_Implementation_Plan.md`, especially **section 6 (the shared contract)**. Your API must match it exactly, because Pavan builds his agent tools against it in parallel.
**How to report progress:** tick the checkboxes in this file, push it to your branch (`sathvika/…`), and mention blockers in the 10:00 stand-up.

---

## Tech choices (keep to these)

- Python 3.11+, **FastAPI**, **Uvicorn**, **Pydantic** models
- Fuzzy matching: **rapidfuzz**
- Storage: a small `Store` interface with two implementations: `MemoryStore` (Phase 0) and `FirestoreStore` (Phase 1), chosen by env var `STORE=memory|firestore`
- Tests: **pytest** + FastAPI `TestClient`
- Port: `8080` (Cloud Run default)

---

## Phase 0: Local (start now, target done by 4 Dec evening)

### Task S1: Repo setup (30 min)

- [ ] Create `backend/` and `data/` folders as in the plan's repo layout.
- [ ] `backend/requirements.txt`: `fastapi uvicorn[standard] pydantic rapidfuzz google-cloud-firestore pytest httpx`
- [ ] `GET /health` returns `{"status": "ok"}`.
- [ ] Run with `uvicorn main:app --reload --port 8080` and check `http://localhost:8080/docs` opens.

**Done when:** `/health` and `/docs` work locally.

### Task S2: Synthetic data (2 h)

Write `data/generate.py` that writes JSON files into `data/seed/`. **Only made-up names and data, no real companies or people.**

- [ ] `retailers.json`: 25 kirana/general stores in Hyderabad areas, e.g. `{"retailer_id":"R001","name":"Sharma Traders","area":"Ameerpet","owner":"Ramesh Sharma"}`. Include a few similar names (e.g. "Sharma Traders", "Sharma General Stores") to test fuzzy matching.
- [ ] `products.json`: 15 SKUs with generic names (no brand names), several with two pack sizes, e.g. `{"sku":"P-OATS-500","name":"Masala Oats","pack_size":"500g","price_per_carton":1800}` and `"P-OATS-1KG"`.
- [ ] `inventory.json`: available cartons per SKU. **Set `P-OATS-1KG` = 14** (the demo shortage) and keep others above 50.
- [ ] `ledger.json`: per retailer: `outstanding`, `credit_limit`, `overdue` (true/false). Sharma Traders: no overdue, enough credit.
- [ ] `people.json`: rep `rep_arjun` (discount limit 3%, manager `mgr_ravi`), manager `mgr_ravi`, and 5 employees (one is `emp_sushma` for the Workplace demo) with managers.
- [ ] `hr.json`: leave balances (casual/sick/earned), projects (`Project Alpha`, `Project Beta`, `Internal`), expense categories (`cab`, `meals`, `travel`, `software`).
- [ ] `policies.json`: discount limits per rep, expense auto-approve limit ₹5,000, leave auto-approve limit 3 days.

**Done when:** `python data/generate.py` creates all files, and running it twice gives the same data (use a fixed random seed).

### Task S3: Store layer (1.5 h)

- [ ] `backend/store.py` with a `Store` class: `get(collection, id)`, `list(collection, **filters)`, `put(collection, id, doc)`, `update(collection, id, fields)`.
- [ ] `MemoryStore` loads `data/seed/*.json` at startup.
- [ ] `FirestoreStore` (can be written now, tested on Day 1) uses the same methods with `google.cloud.firestore`.
- [ ] `POST /admin/reset` reloads seed data (we use this before every demo recording). Protect it with a header `X-Admin-Key` read from env.

**Done when:** you can reset, change data, and reset again.

### Task S4: Field Sales endpoints (3 h)

Build every Field Sales endpoint in contract section 6, with exactly those paths and field names.

- [ ] `/retailers/search` and `/products/search` use `rapidfuzz.process.extract` on names; return the top 5 with a `score` from 0 to 100. Lowercase and strip spaces first. Also test Hinglish-style spellings, e.g. "sharma tredars".
- [ ] `/products/search` returns **all pack sizes** of a matching product, so the agent can ask "500g or 1kg?".
- [ ] `POST /orders` logic, in this order:
    1. Validate the retailer and SKUs.
    2. For each line: `confirmed = min(requested, available)`. `backordered = requested - confirmed` only if `allow_backorder` is true. Otherwise return status `needs_choice` with the shortage details and **do not create the order**.
    3. Run the policy check (Task S5). If any rule breaks: save the order with status `pending_approval`, create an approval, return `approval_id`.
    4. Otherwise status `placed`, and reduce inventory.
- [ ] Return `requested`, `confirmed` and `backordered` per line, plus a `reason` sentence for `needs_choice` (e.g. "Only 14 cartons of Masala Oats 1kg in stock").
- [ ] Visits, due dates and schedule endpoints save records and return ids.

**Done when:** tests pass for: normal order, shortage without backorder (`needs_choice`), shortage with backorder, discount above limit (`pending_approval`).

### Task S5: Policy engine (1.5 h)

- [ ] `backend/policy.py`: `check_order(order, rep, ledger)`, `check_expense(expense, employee)`, `check_leave(leave, employee)`. Each returns `{"ok": bool, "rule": str, "reason": str, "approver_id": str}`.
- [ ] Rules and limits come from `policies.json`, not hard-coded numbers.
- [ ] The `reason` is a short human sentence, e.g. "5% discount is above Arjun's 3% limit". The agents read it out as is.

**Done when:** unit tests cover each rule passing and failing.

### Task S6: Workplace endpoints (2 h)

- [ ] Leave balance, apply leave (check balance; over 3 days → approval), timesheets (hours between 0.5 and 12), expenses (over ₹5,000 → approval).
- [ ] Dates accept `YYYY-MM-DD`. The agent converts "Friday" to a date, not you.

**Done when:** tests pass for normal and approval cases.

### Task S7: Approvals + audit (2 h)

- [ ] Approval record: `approval_id, type (order|expense|leave), target_id, requested_by, approver_id, rule, reason, summary, status (pending|approved|rejected), created_at, decided_at, comment`.
- [ ] `GET /approvals` with filters, `GET /approvals/{id}`.
- [ ] `POST /approvals/{id}/decision`:
    - **approved** → the held order, expense or leave becomes `placed`, `filed` or `applied` (and inventory is reduced for orders).
    - **rejected** → it becomes `rejected`.
- [ ] `GET /approvals/updates?requested_by=rep_arjun&since=…` so the voice agent can tell the rep the decision.
- [ ] Middleware or helper: **every POST** writes to `audit_log`: `{ts, session_id, actor_id, endpoint, request, response_status}`.
- [ ] `GET /audit?session_id=…`

**Done when:** approve and reject both work, and the audit log shows every write of a test session.

### Task S8: Metrics API (1 h)

- [ ] `POST /metrics/events` stores events (contract section 6).
- [ ] `GET /metrics/summary` returns:
    - `avg_task_seconds` for voice and for form (from `task_start` → `task_complete` pairs per `session_id`)
    - `tasks_completed`, `tasks_failed`, `completion_rate`
    - `avg_actions_per_task`
    - `tasks_by_language`

**Done when:** posting a few fake events gives correct numbers.

### Task S9: Contract check with Pavan (30 min, by 3 Dec evening)

- [ ] Share the running `/docs` link (or exported `openapi.json`) with Pavan.
- [ ] Walk through the order flow together: `needs_choice`, `pending_approval`, `placed`.
- [ ] Fix any field-name mismatches **in the contract section of the plan first**, then in code.

---

## Phase 1: Cloud (shortlist day)

### Task S10: Firestore + Docker (2 h)

- [ ] Finish `FirestoreStore`. Add a one-off seed script that loads `data/seed` into Firestore.
- [ ] `backend/Dockerfile` (python slim, port 8080, `uvicorn main:app --host 0.0.0.0 --port 8080`).
- [ ] Test the container locally: `docker build` + `docker run -p 8080:8080`.
- [ ] Hand over to Sushma for deployment (she runs `deploy/deploy_backend.sh`). After deploy, run the full test suite against the cloud URL.

**Done when:** the cloud URL passes the same tests as local.

---

## Phase 2: Polish (Day 2)

### Task S11: Metrics dashboard (2 h)

- [ ] `backend/static/dashboard.html`: one page, plain HTML + JS, calls `/metrics/summary` every 5 seconds.
- [ ] Show four tiles: avg time voice vs form, completion rate, actions per task, languages. Add one bar chart (voice vs form time).
- [ ] Served at `/dashboard`.
- [ ] Stretch only if time allows: export events to BigQuery and build a Looker Studio report.

### Task S12: Baseline form for timing (1 h)

- [ ] `backend/static/form.html` at `/form`: a plain form for the same field-sales order (retailer, product, pack size, quantity, discount, payment date, next visit).
- [ ] On open it sends `task_start` (channel `form`); on submit it calls the real endpoints and sends `task_complete`.
- [ ] Sushma times 3 form entries vs 3 voice entries. The numbers appear on the dashboard.

### Task S13: Demo readiness (30 min)

- [ ] `POST /admin/reset` restores the exact demo state (Masala Oats 1kg = 14, no pending approvals).
- [ ] Write the reset command in `README.md`.

---

## Questions or blockers

Post in the team chat with: what you tried, the error, and what you need. Contract changes always go through Sushma.
