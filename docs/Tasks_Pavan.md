# BoloFlow: Tasks for Pavan (Voice Agent, Tools, Gateway, Rep Web App)

**You own:** the voice agent built with Google's Agent Development Kit (ADK) and the Gemini Live API, the tools that call the backend, the WebSocket voice gateway, and the rep's web app.
**Read first:** `BoloFlow_Implementation_Plan.md`, especially **section 4 (architecture)** and **section 6 (the shared contract)**. Sathvika builds the backend against the same contract in parallel.
**How to report progress:** tick the checkboxes in this file, push it to your branch (`pavan/…`), and mention blockers in the 10:00 stand-up.

> **Models and location are decided (4 Dec):** on Google Cloud use **`gemini-3.8-live`** (Live audio) and **`gemini-3.5-flash`** (text) in **`asia-south1`**. Both were tested there (see the comments in `.env.example`). Still never hard-code model names: read them from env vars (`GEMINI_LIVE_MODEL`, `GEMINI_TEXT_MODEL`).

---

## Tech choices (keep to these)

- Python 3.11+, **google-adk** (Agent Development Kit), **httpx** for backend calls
- Gateway: **FastAPI** WebSocket + **Uvicorn**, port 8080
- Web app: plain HTML + JS (no framework), **AudioWorklet** for the microphone
- Audio formats (Live API): **input 16-bit PCM mono 16 kHz**, **output 16-bit PCM 24 kHz**
- Reference docs: ADK docs → *Streaming / Bidi-streaming* (custom audio streaming app with WebSockets), and Gemini Live API docs (capabilities, language and voice settings, session management)

---

## Phase 0: Local (start now, target done by 4 Dec evening)

### Task P1: Setup (45 min)

- [ ] Get a Gemini API key from Google AI Studio for local testing. Once Sushma adds you as Editor, create it under the team project **`boloflow-hackathon`** so usage is covered by the trial credits. Never commit it.
- [ ] `agent/requirements.txt`: `google-adk httpx python-dotenv`
- [ ] `.env` (git-ignored), copied from `.env.example`:
  ```
  GOOGLE_GENAI_USE_VERTEXAI=FALSE
  GOOGLE_API_KEY=<your key>
  GEMINI_LIVE_MODEL=<closest AI Studio equivalent of gemini-3.8-live>
  GEMINI_TEXT_MODEL=<closest AI Studio equivalent of gemini-3.5-flash>
  BACKEND_URL=http://localhost:8080
  ```
  Models are decided: **`gemini-3.8-live` + `gemini-3.5-flash` in `asia-south1` on Google Cloud.** For local Phase 0 with an AI Studio API key, use the closest available equivalents listed in AI Studio (model names there can differ), and note the names you used in the team chat.
- [ ] Create `agent/boloflow_agent/` with `__init__.py` and `agent.py` exposing `root_agent`. Run `adk web` and say hello by text.

**Done when:** `adk web` shows the agent and it replies.

### Task P2: Tools (3 h)

Write `agent/boloflow_agent/tools.py`. Each tool is a Python function with **type hints and a clear docstring** (ADK sends these to the model). Add a `tool_context: ToolContext` parameter to read `actor_id` and `session_id` from session state. ADK injects it and the model never sees it.

Read-only tools:

- [ ] `search_retailer(name: str)` → `GET /retailers/search`
- [ ] `search_product(name: str)` → `GET /products/search` (returns all pack sizes)
- [ ] `check_stock(sku: str)` → `GET /inventory/{sku}`
- [ ] `get_retailer_dues(retailer_id: str)` → `GET /ledger/{retailer_id}`
- [ ] `check_approval_updates()` → `GET /approvals/updates?requested_by=<actor_id>&since=<session start>`

Write tools (each must be called **only after the user confirms**):

- [ ] `log_visit(retailer_id, notes)` → `POST /visits`
- [ ] `create_order(retailer_id, lines: list[dict], discount_pct: float, allow_backorder: bool)` → `POST /orders`. Return the backend's `status` and `reason` unchanged.
- [ ] `set_payment_due(retailer_id, order_id, due_date)` → `POST /ledger/due-dates`
- [ ] `schedule_visit(retailer_id, date)` → `POST /visits/schedule`

Metrics helper:

- [ ] A small wrapper used by every write tool:
  - On the first write of a task, post `task_start` to `/metrics/events`.
  - Increase `actions_count` in `tool_context.state`.
- [ ] `finish_task(language: str, success: bool)`: the agent calls it after the final confirmation. It posts `task_complete` or `task_failed` with `actions_count` and resets the counter. `language` is one of `en`, `hi`, `te`, `hi-en`, `te-en`.

General rules:

- [ ] Every tool sends `session_id` and `actor_id` in the request body (contract rule).
- [ ] On HTTP errors, return `{"status": "error", "reason": "<short text>"}`. Never raise, so the agent can tell the user.

**Done when:** each tool works from a small pytest script against Sathvika's local backend (or a stub until hers is ready).

### Task P3: Agent instructions (2 h)

Write `agent/boloflow_agent/prompts.py` and use it in `agent.py`. Put `{current_date}`, `{actor_name}` and `{role}` placeholders in the instruction; ADK fills them from session state. The instruction must say:

- [ ] Reply in the user's language and style (Hindi, Telugu, English, Hinglish). Keep replies to 1–2 short sentences, because this is voice.
- [ ] Resolve names with the search tools. If more than one match or a pack size is unclear, ask **one** short question (e.g. "500g ya 1kg?").
- [ ] Convert relative dates ("Monday", "15 tareekh") using `{current_date}`.
- [ ] **Before any write tool:** read back a one-sentence summary and wait for "yes / haan / avunu".
- [ ] If `create_order` returns `needs_choice`: read out the `reason` and offer "send what's available and backorder the rest?", then call again with `allow_backorder=true` if the user agrees.
- [ ] If any result is `pending_approval`: say it was sent to the manager, using the backend's `reason`.
- [ ] Never invent ids, prices, stock or policy numbers; only use tool results.
- [ ] After the final confirmation, call `finish_task`.
- [ ] Out of scope (anything that isn't field sales or workplace tasks): politely say what BoloFlow can do.

Agent structure:

- [ ] **Start with one `root_agent`** that has all Field Sales tools.
- [ ] Add the Workplace tools in Task P8.
- [ ] Try sub-agents (orchestrator → `field_sales_agent`, `workplace_agent`) **only after the demo flow works**. Keep them only if transfers work reliably in voice mode.

**Done when:** in `adk web` (text), the demo instruction completes: follow-up → shortage choice → read-back → order with `pending_approval` → `finish_task`.

### Task P4: Voice in the dev UI (1 h)

- [ ] Set the agent's model to `GEMINI_LIVE_MODEL` and use the microphone button in `adk web` to speak the demo instruction.
- [ ] Test interrupting the agent mid-sentence (barge-in) and a noisy background (TV or fan).
- [ ] Note any problems in the **Test log** at the end of this file.

**Done when:** the demo flow works by voice in `adk web`.

### Task P5: Voice gateway (4 h)

Build `gateway/main.py` following the ADK *custom audio streaming app (WebSocket)* pattern:

- [ ] `GET /` serves `static/index.html`. `WS /ws/{session_id}` handles one live session.
- [ ] On connect:
  - Create the ADK session with state `actor_id`, `actor_name`, `role`, `current_date`. The URL query `?user=rep_arjun` or `?user=emp_sushma` picks the demo user.
  - Start `runner.run_live(...)` with a `LiveRequestQueue` and a `RunConfig`:
    - audio responses
    - input and output audio transcription switched on
    - a voice that sounds natural in Hindi and English
- [ ] Browser → server: PCM 16 kHz chunks into the queue as `audio/pcm;rate=16000` blobs.
- [ ] Server → browser, as JSON messages:
  - `{"type":"audio","data":<base64 PCM 24k>}` for audio
  - `{"type":"transcript","role":"user|agent","text":…}` for transcripts
  - `{"type":"action","tool":…,"result":…}` whenever a write tool returns, so the UI can show cards
  - `{"type":"interrupted"}` on barge-in, so the browser stops playback at once
- [ ] Clean shutdown when the socket closes.

**Done when:** the browser page talks to the agent locally with low delay, and interrupting works.

### Task P6: Rep web app (3 h)

`gateway/static/index.html` + `app.js`, mobile-first:

- [ ] Header "BoloFlow" + language chip (from the last transcript's language).
- [ ] Big mic button: tap to start or stop. A status line shows *Listening / Thinking / Speaking*.
- [ ] Chat-style transcript: user on the right, agent on the left.
- [ ] Action cards for `action` messages, e.g. "Order SO-1042 placed: 14 + 6 backorder", "Discount: awaiting Ravi's approval" (red).
- [ ] Poll `GET /approvals/updates` every 10 s. When a decision arrives, flip the card to approved or rejected.
- [ ] Microphone: `getUserMedia` → AudioWorklet → downsample to 16 kHz Int16 → send. Playback: queue 24 kHz Int16 chunks through Web Audio; flush the queue on `interrupted`.

**Done when:** the whole demo flow works on your laptop browser; on a phone it can wait until the HTTPS deploy on Day 1.

### Task P7: Contract check with Sathvika (30 min, by 3 Dec evening)

- [ ] Walk through `create_order` statuses (`placed`, `pending_approval`, `needs_choice`) and approval updates with her.
- [ ] Any field-name change goes into the plan's contract section first.

---

## Phase 1: Cloud (shortlist day)

### Task P8: Workplace pack (2 h, can start in Phase 0 if ahead)

- [ ] Tools: `get_leave_balance()`, `apply_leave(from_date, to_date, leave_type, reason)`, `log_timesheet(date, project, hours)`, `file_expense(amount_inr, category, date, note)`.
- [ ] Instruction: one sentence can hold several tasks. Read back all of them in one summary, then run them in order.
- [ ] Test: "Friday ki leave laga do, aaj Project Alpha pe 6 hours log karo, aur 1200 ka cab expense file kar do."

### Task P9: Deploy the gateway (2 h, with Sushma)

- [ ] Switch to Google Cloud mode in env: `GOOGLE_GENAI_USE_VERTEXAI=TRUE`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION=asia-south1`, `GEMINI_LIVE_MODEL=gemini-3.8-live`, `GEMINI_TEXT_MODEL=gemini-3.5-flash` (decided 4 Dec; both models tested in `asia-south1` on Google Cloud).
- [ ] `gateway/Dockerfile` that includes the `agent/` package.
- [ ] Cloud Run settings for WebSockets: request timeout 3600 s, session affinity on, min instances 1 during the demo (avoids cold starts).
- [ ] Live sessions have time limits. Keep demo sessions short, and reconnect cleanly if the connection drops (session resumption, if time allows).
- [ ] Test on a phone over the deployed HTTPS URL (the microphone needs HTTPS).

**Done when:** the demo flow works on a phone using the cloud URL.

---

## Phase 2: Polish (Day 2)

### Task P10: Robustness pass (2 h)

- [ ] Run Sushma's 15 test phrases (10 field sales, 5 workplace). Fill in the test log.
- [ ] Fix the top 3 failures, usually instruction wording or fuzzy-match thresholds (agree threshold changes with Sathvika).
- [ ] Check that every completed task appears on Sathvika's dashboard with the right language and action count.

### Task P11: Demo support (1 h)

- [ ] Be online during recording. Restart the gateway if needed. Have the backend reset command ready.

---

## Test log

| # | Phrase (short) | Language | Worked? | Problem | Fixed? |
|---|---|---|---|---|---|
| 1 | Sharma Traders, 20 cartons Masala Oats, 5% discount… | hi-en | | | |
| 2 | | | | | |

---

## Questions or blockers

Post in the team chat with: what you tried, the error, and what you need. Contract changes always go through Sushma.
