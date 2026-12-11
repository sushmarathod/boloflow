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
├── agent/                # ADK voice agent + tools
│   ├── boloflow_agent/
│   └── tests/
├── gateway/              # WebSocket voice gateway + rep web app
│   └── static/
├── manager_agent/        # text agent for Gemini Enterprise
└── deploy/               # deploy scripts
```

## Docs

- [Implementation Plan](docs/BoloFlow_Implementation_Plan.md): goals, architecture, and the **shared API contract (section 6)**
- [MVP Build](docs/BoloFlow_MVP_Build.md): **current scope and step-by-step plan for the 13 Dec submission**
- [Tasks: Pavan](docs/Tasks_Pavan.md) (detailed spec: voice agent, gateway)
- [Tasks: Sathvika](docs/Tasks_Sathvika.md) (detailed spec: backend; now built by Sushma per the MVP file)
- [Readiness Checklist](docs/BoloFlow_Readiness_Checklist.md)
- [Idea submission (PDF)](docs/submission/BoloFlow_Idea_Submission.pdf) · [slides](docs/submission/BoloFlow_Idea_Submission.pptx) · [hackathon overview](docs/submission/Build_with_Gemini_Hackathon.pptx)
- [Contributing guide](CONTRIBUTING.md)

## How to run locally

First, copy `.env.example` to `.env` and fill in your own values. Never commit `.env`.

### Backend

_TODO: setup, run command (port 8080), tests, and the demo reset command (`POST /admin/reset`)._

### Agent

_TODO: setup and `adk web` instructions._

### Gateway (optional, M5)

_TODO: setup and run command for the WebSocket gateway and rep web app._

## Rules

- **Synthetic data only.** No real customer or employee data, and no Fission Labs internal data.
- **No secrets in git.** API keys go in `.env` (git-ignored) locally and in Secret Manager in the cloud. Never commit `.env` files, API keys or service-account JSON keys.
