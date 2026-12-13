<p align="center"><img src="docs/assets/BoloFlow_logo.png" alt="BoloFlow logo" width="160"></p>

# BoloFlow

BoloFlow is a voice-first agent for field sales and workplace teams. One spoken instruction in English, Hindi, Telugu or Hinglish becomes a finished multi-step workflow. For example, one sentence can log a store visit, place an order (handling stock shortages), set a payment due date and book the next visit, or it can apply for leave, log a timesheet and file an expense. Policy checks run in the backend. When a request breaks a rule (such as a discount above the rep's limit), the backend sends it for approval instead of running it, and the manager approves or rejects it inside the **Gemini Enterprise** app. Built for the *Build with Google Gemini: Voice AI Hackathon* (YourStory × Google Cloud × Hack2skill), problem statement PS 02: Voice-Driven Agentic Workflow Automation.

## Team and ownership

| Person | Owns | Task file |
|---|---|---|
| **Sushma Rathod** (lead) | Plan, all MVP build steps (backend, voice agent, manager page/agent, deployment), Gemini Enterprise registration, demo script and video, LinkedIn posts | [MVP Build](docs/BoloFlow_MVP_Build.md) |
| **Pavan Kuchipudi** | Voice demo testing in Hindi/Hinglish, second test voice (optional, when he has time) | [MVP Build: Pavan](docs/BoloFlow_MVP_Build.md#pavan-what-you-can-pick-up-only-if-you-have-time) |

The backend work previously assigned to Sathvika (data, mock APIs, policy engine, approvals, audit log, metrics) is now covered by [docs/BoloFlow_MVP_Build.md](docs/BoloFlow_MVP_Build.md). [Tasks_Sathvika.md](docs/Tasks_Sathvika.md) and [Tasks_Pavan.md](docs/Tasks_Pavan.md) remain as detailed specs that the MVP steps refer to.

If something isn't in the MVP build file, it's out of scope for the 13 Dec submission.

## Folder layout

```
boloflow/
├── README.md
├── CONTRIBUTING.md
├── .env.example          # all env vars, placeholders only
├── docs/                 # plan, task files, checklist, submission, assets
├── data/                 # synthetic data generator + seed JSON
│   └── seed/
├── backend/              # FastAPI mock enterprise APIs, policy, approvals, metrics
│   ├── routers/
│   ├── static/           # dashboard.html, form.html
│   └── tests/
├── agent/                # ADK agents (run `adk web` from here; both appear in the dropdown)
│   ├── boloflow_agent/   # rep's field-sales voice agent + tools
│   ├── manager_agent/    # manager's text agent (approvals, team summary), for Gemini Enterprise
│   └── tests/
├── gateway/              # WebSocket voice gateway + rep web app
│   └── static/
└── deploy/               # deploy scripts
```

## Docs

- [Prototype Deck (PDF)](docs/BoloFlow_Prototype_Deck.pdf): **prototype submission deck: what works, architecture, results, how to test**
- [Implementation Plan](docs/BoloFlow_Implementation_Plan.md): goals, architecture, and the **shared API contract (section 6)**
- [MVP Build](docs/BoloFlow_MVP_Build.md): **current scope and step-by-step plan for the 13 Dec submission**
- [Tasks: Pavan](docs/Tasks_Pavan.md) (detailed spec: voice agent, gateway)
- [Tasks: Sathvika](docs/Tasks_Sathvika.md) (detailed spec: backend; now built by Sushma per the MVP file)
- [Readiness Checklist](docs/BoloFlow_Readiness_Checklist.md)
- [Idea submission (PDF)](docs/submission/BoloFlow_Idea_Submission.pdf) · [slides](docs/submission/BoloFlow_Idea_Submission.pptx) · [hackathon overview](docs/submission/Build_with_Gemini_Hackathon.pptx)
- [Contributing guide](CONTRIBUTING.md)

## Live demo

Deployed on Google Cloud Run (project `boloflow-hackathon`, region `asia-south1`).

| What | URL |
|---|---|
| Rep voice agent (ADK web UI, Gemini Live `gemini-3.8-live`) | https://boloflow-voice-572919571199.asia-south1.run.app |
| Backend API docs | https://boloflow-backend-572919571199.asia-south1.run.app/docs |
| Manager approvals page | https://boloflow-backend-572919571199.asia-south1.run.app/manager |
| Metrics dashboard | https://boloflow-backend-572919571199.asia-south1.run.app/dashboard |

**Try it by voice (phone or laptop, Chrome):** open the voice URL, choose **boloflow_agent** in the agent dropdown (top left), tap the **phone icon ("Call")** next to the message box, allow the microphone, and say: *"Sharma Traders visit ho gaya. 20 cartons Masala Oats, 5% discount chahiye. Payment 15 tareekh tak. Next visit Monday ko rakh do."* Approve the discount on the manager page, then ask the agent *"approval ka kya hua?"*. Tap the hang-up icon to end the call.

**Reset the demo data** before a demo (the admin key is the `ADMIN_KEY` in your `.env`, also stored in Secret Manager as `boloflow-admin-key`):

```bash
curl -X POST https://boloflow-backend-572919571199.asia-south1.run.app/admin/reset \
  -H "X-Admin-Key: $(grep '^ADMIN_KEY=' .env | cut -d= -f2-)"
```

**Redeploy** after code changes: `./deploy/deploy_backend.sh`, then `./deploy/deploy_voice.sh` (the voice agent reads the backend URL from the deployed backend).

### Cost control

Both services keep one instance always running (`min-instances=1`) so the demo has no cold starts. After the demo, scale them to 0 so they cost nothing while idle:

```bash
gcloud run services update boloflow-backend --project boloflow-hackathon --region asia-south1 --min-instances 0
gcloud run services update boloflow-voice   --project boloflow-hackathon --region asia-south1 --min-instances 0
```

Back to always-on before the next demo:

```bash
gcloud run services update boloflow-backend --project boloflow-hackathon --region asia-south1 --min-instances 1
gcloud run services update boloflow-voice   --project boloflow-hackathon --region asia-south1 --min-instances 1
```

With 0 instances the first request after an idle period takes a few seconds (cold start), and the backend's in-memory demo data starts fresh from the seed. `max-instances` stays 1 in both cases: the in-memory store and ADK sessions must live on a single instance. Both URLs are public; anyone with the voice URL can use the agent on this project's Gemini quota.

## How to run locally

First, copy `.env.example` to `.env` and fill in your own values. Never commit `.env`.

### Backend

FastAPI mock enterprise APIs on port 8080, with an in-memory store loaded from `data/seed/`. The API contract is in [plan section 6](docs/BoloFlow_Implementation_Plan.md).

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-dev.txt

python data/generate.py                          # regenerate seed data (deterministic; already committed)
pytest backend/tests                             # run the tests
cd backend && uvicorn main:app --reload --port 8080
```

- API docs: http://localhost:8080/docs
- Manager approvals page: http://localhost:8080/manager
- Metrics dashboard: http://localhost:8080/dashboard

**Reset the demo data** before every recording (Masala Oats 1kg back to 14 cartons, no orders or approvals; the server reads `ADMIN_KEY` from `.env`):

```bash
curl -X POST http://localhost:8080/admin/reset -H "X-Admin-Key: $(grep '^ADMIN_KEY=' .env | cut -d= -f2-)"
```

Docker (build from the repo root, because the image includes `data/seed`): `docker build -f backend/Dockerfile -t boloflow-backend .`

### Agent

ADK field-sales agent in `agent/boloflow_agent/`. It uses Google Cloud mode with your Application Default Credentials (`gcloud auth application-default login`) and the settings in `.env`. The model is `BOLOFLOW_MODEL`, which defaults to `GEMINI_TEXT_MODEL`. The backend must be running on `BACKEND_URL`.

```bash
pip install -r agent/requirements.txt
pytest agent/tests                                     # tool tests (no server or model needed)
python agent/tests/run_demo_text.py --reset --approve  # full demo conversation in text, against the local backend
cd agent && adk web                                    # dev UI at http://localhost:8000, choose boloflow_agent
```

Demo instruction: *"Sharma Traders visit ho gaya. 20 cartons Masala Oats, 5% discount chahiye. Payment 15 tareekh tak. Next visit Monday ko rakh do."*

**Voice (Gemini Live, `gemini-3.8-live` in asia-south1).** Use a headset so the agent doesn't hear itself.

```bash
cd agent
BOLOFLOW_MODEL=gemini-3.8-live ../.venv/bin/adk web   # then choose boloflow_agent
```

In the dev UI, click the **phone icon ("Call")** next to the message box, allow the microphone and speak. The hang-up icon ends the call. Transcripts of both sides appear in the chat. In this mode, use the Call button rather than typing: the Live model is for audio. Restart `adk web` without `BOLOFLOW_MODEL` to go back to text. The voice is `BOLOFLOW_VOICE` (default Puck).

**Manager agent (`manager_agent`, text).** Pick `manager_agent` in the same `adk web` dropdown and try: *"Show pending approvals"*, *"Approve the Sharma Traders discount"* (it asks you to confirm, then decides only after "yes"), *"Summarise today's visits"*. Model `MANAGER_MODEL` (default `gemini-3.5-flash`), location `MANAGER_LOCATION` (default `GOOGLE_CLOUD_LOCATION`). Scripted check with timings: `python agent/manager_agent/tests/run_demo_manager.py`.

Automated voice check (synthesised speech through the same live path, prints transcripts, tool calls and latency):

```bash
python agent/tests/run_demo_live.py --reset --trace
```

### Gateway (optional, M5)

_TODO: setup and run command for the WebSocket gateway and rep web app._

## Rules

- **Synthetic data only.** No real customer or employee data, and no Fission Labs internal data.
- **No secrets in git.** API keys go in `.env` (git-ignored) locally and in Secret Manager in the cloud. Never commit `.env` files, API keys or service-account JSON keys.
