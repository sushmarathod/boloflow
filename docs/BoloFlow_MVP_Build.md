# BoloFlow MVP: Build Instructions (for Claude Code in VS Code)

**Deadline:** prototype submission **13 Dec 2026** (confirm the exact time on the Hack2skill dashboard; plan to submit by **8:00 PM IST** on 13 Dec, leaving a buffer).
**Team:** Sushma (lead, builds most of it with Claude Code) and Pavan (optional steps when he has time). Sathvika has left; her backend tasks are now part of this file.
**Repo:** `github.com/sushmarathod/boloflow` · **Google Cloud project:** `boloflow-hackathon` (personal account)
**Decided config:** `asia-south1`, `gemini-3.8-live` (voice), `gemini-3.5-flash` (text), Google Cloud mode (no AI Studio key needed: your Application Default Credentials already work).

> **How to use this file:** do the steps in order. Each step has a **prompt to paste into Claude Code**, a **check** that proves it works, and a **time box**. Tick the box when the check passes. If a step blows its time box, use its fallback and move on. A working simple demo beats an unfinished ambitious one.

---

## The MVP (what we will show)

1. A field rep speaks one Hinglish instruction: *"Sharma Traders visit ho gaya. 20 cartons Masala Oats, 5% discount chahiye. Payment 15 tareekh tak. Next visit Monday ko rakh do."*
2. The agent asks one follow-up ("500g ya 1kg?"), finds only 14 cartons in stock and offers "14 now + 6 backorder", reads back a summary and waits for "haan".
3. It logs the visit, places the order, sets the payment date and books the next visit. The 5% discount is above the 3% limit, so the order goes to the manager for approval.
4. The manager approves on a manager page (or in Gemini Enterprise if we get it working). The rep sees the approval.
5. A small stats view shows tasks completed, actions per instruction and time per task.

**Cut from the MVP** (mention as "next" in the video only): Workplace pack, BigQuery/Looker, Telugu demo, sub-agents, Firestore (we use an in-memory store on a single Cloud Run instance; the demo data resets on purpose).

---

## Timeline and checkpoints

| When | Steps | Checkpoint (must be true before moving on) |
|---|---|---|
| **Fri night** (11 Dec) | M0, M1 | Backend runs locally; all its tests pass |
| **Sat morning** | M2 | Text chat in `adk web` completes the full demo flow |
| **Sat afternoon** | M3, M4 | **Voice demo works in `adk web`** (this is our safe fallback) + manager page approves |
| **Sat evening** | M5 (optional, Sushma) | Custom voice web page works locally. **Cut-off 11 PM:** if not working, drop it and use `adk web` |
| **Sun morning** | M6 | Everything deployed on Cloud Run and working on a phone |
| **Sun midday** | M7 (stretch) | Gemini Enterprise registration. **Time box 90 min**, then skip |
| **Sun afternoon** | M8 | Video recorded, README done, submitted by 8 PM |

**Go / no-go rule:** if the voice demo (M3) does not work by **Saturday 11 PM**, stop and decide whether to submit a text-only demo or withdraw. No more time goes in after that.

---

## M0: Setup (Fri night, 30 min) · Sushma

Do these by hand first:

- [ ] Confirm the deadline date/time and what to submit (video length, video host, repo link, live URL) on the dashboard. Write it at the top of this file.
- [ ] Redeem the **$100 coupon** in your **personal Gmail** Chrome profile, on the billing account linked to `boloflow-hackathon`. Note the expiry.
- [ ] Save this file as `docs/BoloFlow_MVP_Build.md` in the repo (Claude Code does it in the prompt below).

**Prompt for Claude Code:**

```text
We're building the BoloFlow MVP for the hackathon (deadline 13 Dec). Read docs/BoloFlow_Implementation_Plan.md (especially section 6, the API contract) and docs/Tasks_Sathvika.md and docs/Tasks_Pavan.md. From now on follow the MVP scope in the file I'll give you.

1. Copy the newest BoloFlow_MVP_Build.md from ~/Downloads into docs/ and commit it.
2. Update README.md: team is now Sushma (lead) and Pavan; Sathvika's backend work is covered by docs/BoloFlow_MVP_Build.md.
3. Create a Python 3.11+ virtual environment at .venv (git-ignored) and install:
   fastapi "uvicorn[standard]" pydantic rapidfuzz httpx pytest python-dotenv google-adk google-genai
4. Create a local .env (git-ignored) from .env.example with:
   GOOGLE_GENAI_USE_VERTEXAI=TRUE
   GOOGLE_CLOUD_PROJECT=boloflow-hackathon
   GOOGLE_CLOUD_LOCATION=asia-south1
   GEMINI_LIVE_MODEL=gemini-3.8-live
   GEMINI_TEXT_MODEL=gemini-3.5-flash
   BACKEND_URL=http://localhost:8080
   STORE=memory
   ADMIN_KEY=<generate a random string>
5. Confirm `gcloud auth application-default print-access-token` works (ADC is my personal Gmail).
6. Commit and push (never .env). Show me git log --oneline -3.
```

**Check:** `.venv` exists, `.env` exists and is not in git, push succeeded.

---

## M1: Backend (Fri night, time box 2.5 h) · Sushma + Claude Code

**Prompt for Claude Code:**

```text
Build the BoloFlow backend in backend/ and the seed data in data/, following docs/Tasks_Sathvika.md tasks S1–S8 and the API contract in docs/BoloFlow_Implementation_Plan.md section 6, with these MVP simplifications:
- MemoryStore only (no Firestore). Load seed JSON at startup. POST /admin/reset (header X-Admin-Key = ADMIN_KEY) restores the seed.
- Field Sales endpoints, approvals, audit log and metrics only. Skip the Workplace/HR endpoints for now (leave a TODO).
- Seed data (data/generate.py, fixed random seed, made-up names only): 25 Hyderabad retailers incl. "Sharma Traders" (R001) and a similar name "Sharma General Stores"; 15 products with generic names, incl. Masala Oats in 500g (P-OATS-500) and 1kg (P-OATS-1KG); inventory P-OATS-1KG = 14 cartons, everything else 50+; ledger per retailer; rep_arjun (discount limit 3%, manager mgr_ravi); mgr_ravi.
- POST /orders statuses: "placed", "pending_approval", "needs_choice" (shortage and allow_backorder=false: no order created, return requested/confirmed/backordered per line and a "reason" sentence).
- Policy in backend/policy.py: discount above the rep's limit → pending_approval with approver mgr_ravi and a human "reason" like "5% discount is above Arjun's 3% limit". Limits come from seed data, not hard-coded.
- POST /approvals/{id}/decision: approved → order becomes placed and inventory is reduced; rejected → order rejected.
- GET /approvals/updates?requested_by=…&since=… for the rep side.
- Every POST writes an audit_log entry (ts, session_id, actor_id, endpoint, request, response status).
- Metrics: POST /metrics/events and GET /metrics/summary (avg seconds per task, completed, failed, completion rate, avg actions per task, tasks by language).
- Two simple HTML pages served by FastAPI (plain HTML + JS, clean and mobile-friendly):
  * /manager : lists pending approvals for mgr_ravi with who/what/why and Approve / Reject buttons; auto-refreshes every 5 s.
  * /dashboard : four tiles from /metrics/summary, refreshes every 5 s.
- pytest tests for: normal order, needs_choice, backorder, pending_approval, approve, reject, audit entries, metrics summary, reset.
- backend/Dockerfile (python slim, port 8080, uvicorn main:app --host 0.0.0.0 --port 8080) and backend/requirements.txt.
Run the tests and show me the results. Then start the server on port 8080 and give me the URLs for /docs, /manager and /dashboard. Commit with a clear message and push.
```

**Check:**
- [ ] All tests pass.
- [ ] `http://localhost:8080/docs` opens. Create an order with 5% discount for Sharma Traders via `/docs` → it shows up on `/manager` → Approve → status becomes `placed`.

**Fallback if over time:** skip the dashboard page and the metrics tests; keep everything else.

---

## M2: Voice agent: tools + instructions, text first (Sat morning, time box 3 h) · Sushma + Claude Code (Pavan can review)

**Prompt for Claude Code:**

```text
Build the BoloFlow agent in agent/boloflow_agent/ with Google's Agent Development Kit (ADK), following docs/Tasks_Pavan.md tasks P1–P3 and the API contract in plan section 6, with these MVP rules:
- Package layout that `adk web` can discover: agent/boloflow_agent/__init__.py (imports agent) and agent.py exposing root_agent.
- Model: read env BOLOFLOW_MODEL, defaulting to GEMINI_TEXT_MODEL, so I can switch between text testing and the live voice model without code changes. Load .env from the repo root.
- One root agent (no sub-agents) with Field Sales tools only, each a typed Python function with a clear docstring, calling BACKEND_URL with httpx:
  search_retailer, search_product, check_stock, get_retailer_dues, check_approval_updates,
  log_visit, create_order, set_payment_due, schedule_visit, finish_task.
  Tools take tool_context: ToolContext to read session_id/actor_id from state and never raise: on HTTP errors return {"status":"error","reason":...}.
  Write tools increment state["actions_count"]; the first write of a task posts task_start to /metrics/events; finish_task(language, success) posts task_complete/task_failed and resets the counter.
- A before_agent_callback that fills missing state: actor_id=rep_arjun, actor_name=Arjun, role=field sales rep, manager_name=Ravi, current_date=today (Asia/Kolkata), session_start time.
- Instruction (agent/boloflow_agent/prompts.py) with {current_date}, {actor_name} placeholders. Rules: reply in the user's language and style (Hindi, English, Hinglish, Telugu); 1–2 short sentences (voice); resolve names with search tools and ask ONE short question when ambiguous (e.g. pack size); convert relative dates using {current_date}; read back a one-sentence summary and wait for yes/haan before ANY write tool; on needs_choice, read the reason and offer "send what's available and backorder the rest?"; on pending_approval, say it went to the manager and give the backend's reason; never invent ids, stock, prices or limits; call finish_task after the final confirmation.
- A small script agent/tests/run_demo_text.py that runs the demo conversation through the ADK Runner in text mode and prints each turn and tool call (against the local backend).
Make sure the backend is running on :8080, run the script, fix issues, then tell me how to start `adk web` from the agent/ folder. Commit and push.
```

**Check (text, in `adk web`, choose `boloflow_agent`):**
- [ ] Type the Hinglish demo instruction. The agent asks the pack-size question, offers the backorder, reads back, waits for "haan", then reports the order as pending approval with the reason.
- [ ] `/manager` shows the approval; after approving, asking the agent "approval ka kya hua?" reports it approved.
- [ ] `/dashboard` shows one completed task with 4+ actions.

**Fallback if over time:** drop `check_approval_updates` from the voice flow; show the approval only on the manager page.

---

## M3: Voice in `adk web` (Sat afternoon, time box 1.5 h) · Sushma

This is our **safe fallback demo**. Once it works, we always have something to submit.

**Prompt for Claude Code:**

```text
Switch the agent to the live voice model and make voice work in `adk web`:
- Set BOLOFLOW_MODEL=gemini-3.8-live (asia-south1, Google Cloud mode) for this run.
- Check what the current ADK version needs for live audio in adk web (run config / response modalities / speech or voice settings, audio transcription) and configure it. Pick a prebuilt voice that sounds natural in Hindi and English.
- If anything about live mode differs from text mode (e.g. tool calling, callbacks, instruction templating), fix it so the same agent works in both.
- Tell me exactly how to start it and which button to press.
Commit and push.
```

**Check (use a headset):**
- [x] Speak the Hinglish demo instruction. The full flow works by voice.
- [x] Interrupt the agent mid-sentence; it stops and listens.
- [x] Do one run with background noise (fan/TV).
- [x] **Record a backup screen recording of this working** (QuickTime). If everything else fails, this is the demo.

---

## M4: Manager approval polish (Sat afternoon, time box 1 h) · Sushma

**Prompt for Claude Code:**

```text
Polish the manager experience for the demo:
1. /manager page: show each pending approval as a card (retailer, items, discount, rep, rule broken, time), big Approve/Reject buttons, a toast after deciding, and a "Recently decided" list.
2. Create manager_agent/agent.py: a small text ADK agent (model GEMINI_TEXT_MODEL) for the manager with tools list_pending_approvals, get_approval, decide_approval (always confirms before deciding), team_summary_today (visits/orders/approvals today from the backend). It will be registered in Gemini Enterprise later if possible.
3. Test the manager agent in adk web: "Show pending approvals", "Approve the Sharma Traders discount", "Summarise today's visits".
Commit and push.
```

**Check:**
- [x] Both the manager page and the manager agent can approve; the rep side sees the result.

---

## M5: Custom voice web page (Sat evening, optional) · Sushma + Claude Code (only if M0–M4 are done on time)

**Cut-off: 11 PM Saturday.** If it isn't working by then, we use `adk web` (deployed in M6) for the demo. That's fine.

**Prompt for Claude Code:**

```text
Build the rep's mobile voice web app following docs/Tasks_Pavan.md tasks P5–P6, using the existing agent in agent/boloflow_agent with BOLOFLOW_MODEL=gemini-3.8-live:
- gateway/main.py: FastAPI app serving static/index.html and a WebSocket /ws/{session_id} that runs the agent with ADK's live streaming (Runner.run_live + LiveRequestQueue), following the current ADK docs' custom audio streaming (WebSocket) sample. Browser→server: 16 kHz PCM16 mono; server→browser: 24 kHz PCM16 audio, transcripts (user/agent), tool action events, and an "interrupted" event.
- gateway/static/index.html + app.js: mobile-first page: header "BoloFlow" + language chip, big mic button with Listening/Thinking/Speaking status, chat-style transcript, action cards for write-tool results (red card for pending approval), polls /approvals/updates every 10 s and flips the card when approved. AudioWorklet mic capture, Web Audio playback, flush playback on "interrupted".
- gateway/Dockerfile that includes the agent package.
Test locally with the backend on :8080. Commit and push.
```

**Check:** the full demo works by voice on `http://localhost:<port>` in Chrome.

---

## M6: Deploy to Cloud Run (Sun morning, time box 2.5 h) · Sushma

**Prompt for Claude Code:**

```text
Deploy BoloFlow to Google Cloud project boloflow-hackathon, region asia-south1 (gcloud is logged in with my personal Gmail; confirm before running anything):
1. Backend: build with Cloud Build into the Artifact Registry repo "boloflow", deploy as Cloud Run service "boloflow-backend" with service account backend-sa, --allow-unauthenticated, min-instances=1, max-instances=1 (in-memory store must stay on one instance), env STORE=memory and ADMIN_KEY (from Secret Manager if quick, otherwise env var). Smoke test /docs, /manager, /dashboard on the URL.
2. Voice agent:
   a. If the M5 gateway was merged: deploy gateway/ as Cloud Run service "boloflow-voice" with service account gateway-sa, min-instances=1, request timeout 3600, session affinity on, env GOOGLE_GENAI_USE_VERTEXAI=TRUE, GOOGLE_CLOUD_PROJECT, GOOGLE_CLOUD_LOCATION=asia-south1, BOLOFLOW_MODEL=gemini-3.8-live, BACKEND_URL=<backend URL>.
   b. Otherwise: deploy the agent with ADK's built-in web UI to Cloud Run (check `adk deploy cloud_run --help` for the current flags, include the UI option), same service account, region and env vars, service name "boloflow-voice".
3. Write deploy/deploy_backend.sh and deploy/deploy_voice.sh with the exact commands used.
4. Reset the demo data (POST /admin/reset) and give me both URLs.
Commit and push.
```

**Check (on your phone, over HTTPS):**
- [ ] Full voice demo works on the deployed voice URL.
- [ ] Manager page on the backend URL approves; the rep side sees it.
- [ ] Billing → reports shows costs well inside the credits.

**Fallback if over time:** run the demo locally and record it; mention the deploy scripts in the README.

---

## M7: Gemini Enterprise (Sun midday, stretch, time box 90 min) · Sushma

Only if M6 is done and working.

**Prompt for Claude Code:**

```text
Try to make the manager agent available in Gemini Enterprise:
1. Check whether Gemini Enterprise (Standard/Plus or trial) can be set up on project boloflow-hackathon with my personal account. Tell me what the console requires before changing anything.
2. If possible: deploy manager_agent to Agent Runtime (Gemini Enterprise Agent Platform) in a supported region using the current ADK deploy command, with service account manager-agent-sa and BACKEND_URL set; then give me the exact console clicks to register it in the Gemini Enterprise app (Agents → Add agent → Custom agent via Agent Runtime).
3. If it's not possible on a personal account, stop and say so. We'll show the manager agent in adk web and state that it's built for Gemini Enterprise registration.
Write what happened in docs/BoloFlow_MVP_Build.md under M7.
```

**Check:** "Show pending approvals" works inside the Gemini Enterprise app, **or** the fallback is recorded.

---

## M8: Demo video and submission (Sun afternoon) · Sushma (Pavan helps test)

**Prompt for Claude Code:**

```text
Prepare the submission:
1. README.md: what BoloFlow is (3 lines), architecture (text diagram), tech used (Gemini Live API gemini-3.8-live, Gemini gemini-3.5-flash, ADK, Cloud Run, Agent Runtime/Gemini Enterprise if done), how to run locally, how to deploy (deploy/ scripts), live URLs, demo script, synthetic-data note, team.
2. Check the repo for secrets (keys, .env, service-account JSON) and confirm none are tracked.
3. Reset the demo data on the deployed backend.
Commit and push.
```

Then by hand:

- [ ] **Record the video (target 100 s)** with a headset, in a quiet room, following plan section 8 but without the Workplace scene:
  1. 0–10 s: the problem in one line.
  2. 10–50 s: voice demo on the phone or laptop (Hinglish instruction, follow-up, shortage choice, read-back, confirmation).
  3. 50–70 s: manager approves (manager page or Gemini Enterprise); rep sees it.
  4. 70–85 s: dashboard numbers.
  5. 85–100 s: "Next: Workplace pack for leave, timesheets and expenses. Say it once, in your language. BoloFlow does the rest."
- [ ] Upload the video as required (e.g. YouTube unlisted) and check the link opens in a private window.
- [ ] Repo access as required (public at submission time, or share with judges).
- [ ] Submit on the dashboard **by 8 PM IST, 13 Dec**. Screenshot the confirmation.
- [ ] Post LinkedIn update #2 with the video (#BuildwithGemini, tag Google Cloud, YourStory, Hack2skill).

---

## Pavan: what you can pick up (only if you have time)

| Priority | Task | Time |
|---|---|---|
| 1 | Test the voice demo (M3/M6) with 10 test phrases from Sushma, in Hindi/Hinglish; report what failed | 1 h |
| 2 | Be the "second voice" in a test run (different accent and phone) on Sunday morning | 30 min |

Sushma owns every build step; Pavan's help is a bonus, never a dependency.

---

## Rules while building

- Never commit `.env`, keys or service-account files.
- Synthetic data only; no real customer or company data.
- If Claude Code proposes something outside the MVP, say "not in MVP" and move on.
- Before each step: `git pull`. After each step: tests pass → commit → push → tick the box here.
