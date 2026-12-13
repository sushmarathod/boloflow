# BoloFlow: Implementation Plan

**Hackathon:** Build with Google Gemini: Voice AI Hackathon (YourStory × Google Cloud × Hack2skill)
**Problem statement:** PS 02: Voice-Driven Agentic Workflow Automation
**Team:** BoloFlow. Sushma Rathod (lead), Pavan Kuchipudi, Sathvika Reddy Bobbala
**Owner of this document:** Sushma
**Last updated:** 2 Dec 2026

---

## 1. Goal

Build a working prototype where **one spoken instruction (English, Hindi, Telugu or Hinglish) becomes a finished multi-step workflow**, with manager approvals inside the **Gemini Enterprise app**, and record a **1–2 minute demo video**.

**Must show in the demo (definition of done for the whole project):**

1. A field rep speaks one Hinglish instruction. The agent asks one follow-up question, handles a stock shortage, and creates the visit, order, payment due date and next visit.
2. A discount above the rep's limit creates an approval. The manager approves it **inside the Gemini Enterprise app**. The rep is told the outcome.
3. One Workplace pack instruction: leave + timesheet + expense in one sentence.
4. A metrics view: time per task (voice vs form), tasks completed, actions per instruction, language.

Anything not on this list is a stretch goal.

---

## 2. Key dates

| Date | What happens |
|---|---|
| 2 Dec | Idea submitted. **Phase 0 starts** (local build, no cloud needed) |
| 3–4 Dec | Shortlist results expected (24–48 h after submission) |
| Shortlist day (Day 1) | Credits arrive. Cloud project set up. Deploy backend + gateway |
| Day 2 | Gemini Enterprise registration, end-to-end testing, metrics |
| **6 Dec** | **Prototype + demo video due** (confirm the exact deadline on the dashboard once shortlisted) |
| 7–13 Dec | Prototype evaluation |
| 15 Dec | Top teams announced |
| 18–19 Dec | Virtual Demo Day |

If we are not shortlisted, we stop after Phase 0 and keep the code for internal use.

---

## 3. Who owns what

| Person | Owns | Task file |
|---|---|---|
| **Sushma** (lead) | Plan, daily integration, Google Cloud setup, deployment, Gemini Enterprise registration, manager agent, demo script and video, LinkedIn posts | This file, section 9 |
| **Pavan** | Voice agent (ADK + Gemini Live API), tools that call the backend, voice gateway, rep web app | `Tasks_Pavan.md` |
| **Sathvika** | Synthetic data, mock enterprise APIs, policy engine, approvals, audit log, metrics API and dashboard, baseline form | `Tasks_Sathvika.md` |

**Rule:** if something is not in a task file, raise it in the team chat before building it.

---

## 4. Architecture

```
 Rep / Employee (browser, mic)                     Manager
          │  audio (WebSocket)                       │
          ▼                                          ▼
 ┌──────────────────────────┐           ┌───────────────────────────┐
 │ Voice gateway + web app  │           │ Gemini Enterprise app     │
 │ Cloud Run  (Pavan)       │           │ (registered agent)        │
 │  ADK agent, run_live()   │           │ Manager agent on          │
 │  Gemini Live API model   │           │ Agent Runtime  (Sushma)   │
 └────────────┬─────────────┘           └─────────────┬─────────────┘
              │ HTTP (tools)                          │ HTTP (tools)
              ▼                                       ▼
 ┌──────────────────────────────────────────────────────────────────┐
 │ BoloFlow backend API, Cloud Run  (Sathvika)                      │
 │ retailers · products · inventory · visits · orders · ledger ·    │
 │ HR (leave, timesheets, expenses) · policy engine · approvals ·   │
 │ audit log · metrics                                              │
 └────────────────────────────┬─────────────────────────────────────┘
                              ▼
                  Firestore  (local phase: in-memory store)
```

**Key design decisions**

1. **Policies live in the backend, not in the agent.** When an action breaks a rule (discount, credit limit, expense amount, leave days), the backend returns `pending_approval` instead of executing. The agent only relays the result. This is the "policy checks in code" claim in our submission.
2. **The agent never writes without a read-back.** It summarises and waits for a "yes" before calling any write tool.
3. **One backend, two agents.**
   - The **voice agent** (rep or employee) runs in the Cloud Run gateway, because live audio streaming needs a long-lived WebSocket.
   - The **manager agent** (text) runs on Agent Runtime and is registered in Gemini Enterprise.
   - Both call the same backend.
4. **Start with one voice agent that has all tools, grouped by pack.** Try ADK sub-agents (orchestrator → Field Sales / Workplace) only if they work reliably in live mode. Reliability beats elegance for the demo.
5. **Every write is logged** to `audit_log` with `session_id`, the tool name, input and result.

---

## 5. Repository layout

One private GitHub repo: `boloflow` (Sushma creates it and adds Pavan and Sathvika).

```
boloflow/
├── README.md
├── .env.example                # all env vars, no secrets
├── data/                       # Sathvika: synthetic data generator + seed JSON
│   ├── generate.py
│   └── seed/*.json
├── backend/                    # Sathvika: FastAPI mock enterprise APIs
│   ├── main.py
│   ├── store.py                # memory | firestore
│   ├── policy.py
│   ├── routers/…
│   ├── static/dashboard.html, form.html
│   ├── tests/
│   └── Dockerfile
├── agent/                      # Pavan: ADK voice agent + tools
│   ├── boloflow_agent/agent.py, tools.py, prompts.py
│   └── tests/
├── gateway/                    # Pavan: WebSocket voice gateway + rep web app
│   ├── main.py
│   ├── static/index.html, app.js
│   └── Dockerfile
├── agent/manager_agent/        # Sushma: text agent for Gemini Enterprise (moved under agent/ on 12 Dec so adk web lists it)
│   └── agent.py
└── deploy/                     # Sushma: deploy scripts
    ├── deploy_backend.sh
    ├── deploy_gateway.sh
    └── deploy_manager_agent.sh
```

**Git rules:** one branch per person (`pavan/…`, `sathvika/…`), small pull requests, Sushma merges. Never commit API keys; use `.env` (git-ignored).

---

## 6. The shared contract (backend API)

This contract lets Pavan and Sathvika work in parallel. **Do not change a field name without telling the other person and updating this section.**

Base URL: `BACKEND_URL` (local: `http://localhost:8080`). All bodies are JSON. Every write request carries `session_id` (string) and `actor_id` (e.g. `rep_arjun`).

### Field Sales

| Method | Path | Purpose | Key response fields |
|---|---|---|---|
| GET | `/retailers/search?q=sharma` | Fuzzy match a spoken retailer name (token-set score; below 85 = not really in the list) | `[{retailer_id, name, area, score}]` |
| GET | `/products/search?q=masala oats` | Fuzzy match a product name or alias ("haldi", "cheeni"); returns all pack sizes | `[{sku, name, pack_size, price, score}]` |
| POST | `/retailers` | Add a new shop (`name`, `area`) after the rep confirms; starts with no dues and `policies.new_retailer_credit_limit`. 409 if the same name and area exist | `{retailer_id, name, area, credit_limit, status: "created"}` |
| POST | `/products` | Add an FMCG product (`name`, `pack_size`, `category`, `local_name?`) after the rep confirms. Categories: staples, dairy, bakery, snacks, beverages, packaged food, personal care, home care. Simulated price per category, 50 cartons stock, `added_by_rep=true`. Non-FMCG (category or keyword blocklist) creates nothing. 409 if same name and pack exist | `{status: "created", sku, name, pack_size, category, price, available_cartons}` or `{status: "out_of_domain", reason}` |
| GET | `/inventory/{sku}` | Stock available | `{sku, available_cartons}` |
| GET | `/ledger/{retailer_id}` | Outstanding dues, credit limit | `{retailer_id, outstanding, credit_limit, overdue}` |
| GET | `/payments/{retailer_id}` | Payment status: latest order's amount and the latest due date set | `{retailer_id, retailer_name, order_id, order_status, amount, due_date, outstanding}` (`due_date` null if not set) |
| POST | `/visits` | Log a store visit | `{visit_id, status}` |
| POST | `/orders` | Create an order (`lines:[{sku, cartons}]`, `discount_pct`, `allow_backorder`) | `{order_id?, status: "placed" \| "pending_approval" \| "needs_choice", lines:[{sku, requested, confirmed, backordered}], approval_id?, reason?}`. `needs_choice` = stock shortage and `allow_backorder` was false; no order is created |
| POST | `/ledger/due-dates` | Set a payment due date | `{entry_id, status}` |
| POST | `/visits/schedule` | Book the next visit | `{visit_id, date, status}` |

### Workplace

| Method | Path | Purpose | Key response fields |
|---|---|---|---|
| GET | `/hr/leave-balance/{employee_id}` | Leave balance | `{casual, sick, earned}` |
| POST | `/hr/leave` | Apply for leave (`from_date`, `to_date`, `type`, `reason`) | `{leave_id, status: "applied" \| "pending_approval", approval_id?}` |
| POST | `/hr/timesheets` | Log hours (`date`, `project`, `hours`) | `{entry_id, status}` |
| POST | `/hr/expenses` | File an expense (`amount_inr`, `category`, `date`, `note`) | `{expense_id, status: "filed" \| "pending_approval", approval_id?}` |

### Approvals, audit, metrics

| Method | Path | Purpose |
|---|---|---|
| GET | `/approvals?status=pending&manager_id=mgr_ravi` | List approvals for a manager |
| GET | `/approvals/{approval_id}` | One approval, with context (who, what, why, rule broken) |
| GET | `/approvals/updates?requested_by=rep_arjun&since=<ISO time>` | Decisions on a requester's approvals since a time (the voice agent tells the rep) |
| POST | `/approvals/{approval_id}/decision` | `{decision: "approved" \| "rejected", comment}` → executes or cancels the held action |
| GET | `/audit?session_id=…` | Audit trail for a session |
| POST | `/metrics/events` | `{session_id, event: "task_start" \| "task_complete" \| "task_failed", language, actions_count, channel: "voice" \| "form"}` |
| GET | `/metrics/summary` | Aggregates for the dashboard |
| GET | `/reports/team-summary?manager_id=mgr_ravi&date=YYYY-MM-DD` | Per rep for one day (default today, IST): `visits_logged`, `visits_scheduled`, `orders` (with `status`), `approvals_pending`, plus `totals`. Used by the manager agent's `team_summary_today` (added 12 Dec) |
| POST | `/admin/reset` | Reload the demo seed data (header `X-Admin-Key`) |

### Policy rules (implemented in `backend/policy.py`)

| Rule | Value in demo data | Result when broken |
|---|---|---|
| Rep discount limit | 3% (rep_arjun) | Order held → approval to the rep's manager |
| Retailer credit limit | Per retailer in ledger | Order held → approval |
| Expense auto-approve limit | ₹5,000 | Expense held → approval |
| Leave auto-approve limit | 3 days | Leave held → approval |

---

## 7. Phases and checkpoints

### Phase 0: Local build (2–4 Dec, no Google Cloud needed)

- Pavan uses a **free Gemini API key** from Google AI Studio for local testing.
- Sathvika runs the backend locally with the in-memory store.

**Checkpoint 0 (target 4 Dec, evening):** on a laptop, the Hinglish field-sales instruction completes end to end against the local backend, including the shortage and the pending approval.

### Phase 1: Cloud (Shortlist day = Day 1)

1. Sushma: project, billing/credits, APIs, Firestore, service accounts (section 9).
2. Sathvika: backend switched to Firestore, deployed to Cloud Run.
3. Pavan: gateway deployed to Cloud Run, using the Gemini Live model on Google Cloud.

**Checkpoint 1 (end of Day 1):** the deployed web app works on a phone over the internet.

### Phase 2: Enterprise + polish (Day 2)

1. Sushma: manager agent on Agent Runtime, registered in Gemini Enterprise; approve from there.
2. Pavan: finish the Workplace pack (started on Day 1), robustness (interruptions, noise, reconnect), test phrases.
3. Sathvika: metrics dashboard, baseline form timing, demo data reset script.

**Checkpoint 2 (Day 2 midday):** full demo runs twice in a row without errors. Then record the video.

### Daily rhythm

- **10:00 stand-up (15 min):** done yesterday / doing today / blocked.
- **19:00 integration check (30 min):** run the end-to-end script together.
- Each person ticks the checkboxes in their task file and pushes it, so this repo is the progress tracker.

---

## 8. Demo script (target 100 seconds)

| Time | Scene |
|---|---|
| 0–10 s | Problem in one line: "Field teams retype conversations into 5 apps." |
| 10–45 s | Rep speaks the Hinglish instruction on a phone; follow-up "500g ya 1kg?"; shortage choice; confirmation |
| 45–65 s | Manager opens Gemini Enterprise, asks "pending approvals?", approves the 5% discount; rep gets the update |
| 65–80 s | Employee: "Friday leave, 6 hours on Project Alpha, ₹1,200 cab expense": done in one go |
| 80–95 s | Metrics dashboard: voice vs form time, actions per instruction, languages |
| 95–100 s | Close: "Say it once, in your language. BoloFlow does the rest." |

Record with a clean demo dataset (Sathvika's reset script) and a quiet room, plus one take with background noise to show robustness.

---

## 9. Sushma's tasks

### Done

- [x] Google Cloud project created: **`boloflow-hackathon`** (personal account, $300 free trial active until 3 Mar 2027, no automatic charges).
- [x] Budget alert: ₹5,000 at 50%, 90%, 100% (promotional credits excluded so alerts track real usage).
- [x] **Models and location decided (4 Dec):** on Google Cloud use `gemini-3.8-live` (Live audio) + `gemini-3.5-flash` (text) in **`asia-south1`**, the same region as Firestore. Both were tested there (results in `.env.example`). For local Phase 0 with an AI Studio API key, use the closest available equivalents listed in AI Studio.

### Now (Phase 0)

- [ ] Add Pavan and Sathvika to `boloflow-hackathon` as **Editor** (IAM & Admin → IAM → Grant access).

- [ ] Create the `boloflow` GitHub repo with the layout above; add Pavan and Sathvika; share both task files.
- [ ] Book the daily 10:00 and 19:00 slots.
- [ ] Confirm with Samar: new sandbox project + billing ready to switch on, and the plan for Gemini Enterprise Standard/Plus (or Plus 30-day trial) access.
- [ ] Write `manager_agent/agent.py` (text ADK agent) with tools: `list_pending_approvals`, `get_approval`, `decide_approval`, `team_summary_today`. Test locally against Sathvika's backend.
- [ ] Draft the demo script lines and the Hinglish test phrases (10 field-sales, 5 workplace), and share them with Pavan for testing.
- [ ] Post the first LinkedIn update (draft provided separately).

### Shortlist day (Phase 1)

- [ ] Redeem the $100 credits on the project's billing account.
- [ ] Set a budget alert (e.g. ₹5,000) on the project.
- [x] Enable APIs: Agent Platform (formerly Vertex AI), Cloud Run, Firestore, Cloud Build, Artifact Registry, Secret Manager, Discovery Engine (Gemini Enterprise). *(done 4 Dec)*
- [x] Create Firestore (Native mode) in `asia-south1` (Mumbai). *(done 4 Dec; the Live model works in asia-south1, so no region change needed)*
- [x] Service accounts: `backend-sa` (Firestore user), `gateway-sa` (Agent Platform user), `manager-agent-sa`. *(done 4 Dec)*
- [ ] Deploy backend and gateway with the scripts in `deploy/`; share URLs in the team chat.

### Day 2 (Phase 2)

- [ ] Deploy the manager agent to Agent Runtime (ADK deploy command per current ADK docs).
- [ ] Register it in the Gemini Enterprise app: Gemini Enterprise → app → **Agents** → **Add agent** → **Custom agent via Agent Runtime**.
- [ ] Test in Gemini Enterprise: "Show pending approvals", "Approve the Sharma Traders discount", "Summarise today's visits".
- [ ] Run the full demo twice; record the video; upload by the deadline.
- [ ] Post the second LinkedIn update with the demo video.

---

## 10. Risks and fallbacks

| Risk | Fallback |
|---|---|
| Live API model name or region differs from docs | **Resolved 4 Dec:** `gemini-3.8-live` + `gemini-3.5-flash` in `asia-south1` on Google Cloud, both tested. Model names stay in env vars (`GEMINI_LIVE_MODEL`, `GEMINI_TEXT_MODEL`); for local AI Studio use, pick the closest equivalents AI Studio lists. Fallback if asia-south1 has problems: `gemini-3.8-live` also works in `us-central1` |
| Sub-agent transfer is unreliable in live mode | Single voice agent with all tools (already the default) |
| Gemini Enterprise access not ready | Show the manager agent in the ADK web UI, and clearly say Gemini Enterprise registration is the deployment target |
| Credits arrive late | Run backend on Cloud Run free tier with a temporary billing account approved by Samar, or demo locally |
| Hindi/Telugu recognition errors on names | Fuzzy search + read-back; demo data uses distinct names |
| Running out of time | Cut in this order: Telugu demo → BigQuery/Looker (use the HTML dashboard) → Workplace expense → sub-agents |

---

## 11. Data and safety rules

- **Synthetic data only.** No real customer or employee data, no Fission Labs internal data.
- No secrets in the repo. Keys go in `.env` locally and Secret Manager in the cloud.
- The demo dataset can be reset to a known state before every recording.
