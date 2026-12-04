# BoloFlow: Readiness Checklist (before shortlist day)

**Goal:** if the shortlist email arrives, we start building within 15 minutes, with no setup, installs or access requests left.
**How to use:** everyone ticks their own section today, then runs their **health check** and posts "✅ ready" (or the error) in the team chat. Sushma confirms the team section at the end.
**Project:** `boloflow-hackathon` (Sushma's personal Google Cloud account, $300 free trial, budget alert ₹5,000)

---

## 1. Sushma (lead)

### Accounts and access

- [ ] Pavan and Sathvika added to `boloflow-hackathon` as **Editor**, and both have accepted.
- [ ] Private GitHub repo `boloflow` created with the folder layout from the plan, and Pavan and Sathvika added.
- [ ] Shared in the repo: `BoloFlow_Implementation_Plan.md`, `Tasks_Pavan.md`, `Tasks_Sathvika.md`, this checklist.
- [ ] Hack2skill support reply checked: how the $100 credits arrive, and whether Gemini Enterprise access is provided.
- [ ] Manager informed that Fri–Sun (4–6 Dec) is hackathon build time if shortlisted.

### Google Cloud setup (do today: enabling APIs and creating these resources costs nothing)

Open **Cloud Shell** (the `>_` icon, top right of the console) and run:

```bash
gcloud config set project boloflow-hackathon

# 1. Turn on the services we need
gcloud services enable aiplatform.googleapis.com run.googleapis.com \
  cloudbuild.googleapis.com artifactregistry.googleapis.com \
  firestore.googleapis.com secretmanager.googleapis.com \
  discoveryengine.googleapis.com logging.googleapis.com iam.googleapis.com

# 2. Firestore database (Native mode) in Mumbai
gcloud firestore databases create --location=asia-south1

# 3. Docker image repository
gcloud artifacts repositories create boloflow \
  --repository-format=docker --location=asia-south1

# 4. Service accounts
gcloud iam service-accounts create backend-sa --display-name="BoloFlow backend"
gcloud iam service-accounts create gateway-sa --display-name="BoloFlow voice gateway"
gcloud iam service-accounts create manager-agent-sa --display-name="BoloFlow manager agent"

PROJECT=boloflow-hackathon
gcloud projects add-iam-policy-binding $PROJECT \
  --member=serviceAccount:backend-sa@$PROJECT.iam.gserviceaccount.com --role=roles/datastore.user
gcloud projects add-iam-policy-binding $PROJECT \
  --member=serviceAccount:gateway-sa@$PROJECT.iam.gserviceaccount.com --role=roles/aiplatform.user
gcloud projects add-iam-policy-binding $PROJECT \
  --member=serviceAccount:manager-agent-sa@$PROJECT.iam.gserviceaccount.com --role=roles/aiplatform.user
```

- [ ] All commands above finished without errors.

### Health check (Sushma)

| # | Check | Command / action | Expected |
|---|---|---|---|
| 1 | Right project | `gcloud config get-value project` | `boloflow-hackathon` |
| 2 | Services on | `gcloud services list --enabled \| grep -E "aiplatform\|run\|firestore"` | 3 lines |
| 3 | Cloud Run works | `gcloud run deploy hello --image=us-docker.pkg.dev/cloudrun/container/hello --region=asia-south1 --allow-unauthenticated` → open the URL → then delete it: `gcloud run services delete hello --region=asia-south1` | "It's running!" page |
| 4 | Gemini on Google Cloud works | In Cloud Shell: `pip install -q google-genai`, then `python3 -c "from google import genai; c=genai.Client(vertexai=True, project='boloflow-hackathon', location='us-central1'); print(c.models.generate_content(model='<current Flash model>', contents='Say hello in Hindi').text)"` (take the model name from the Agent Platform **Model Garden**) | A Hindi greeting |
| 5 | Budget alert | Billing → Budgets & caps | "BoloFlow hackathon budget" listed |

### Gemini Enterprise decision (by tonight)

- [ ] **If** Hack2skill provides Gemini Enterprise access → note the steps here.
- [ ] **Else** keep the Plus 30-day trial request form ready for shortlist day: [Gemini Enterprise trial request](https://cloud.google.com/resources/offers/ai-agents-offer). It may need a business email and can take time, so it isn't guaranteed.
- [ ] **Fallback agreed:** if neither works by Day 2 morning, the manager agent is shown in ADK's web UI, and the video says it is built for Gemini Enterprise registration.

### Demo and submission prep

- [ ] Prototype submission requirements checked on the dashboard: video length and format (YouTube unlisted / Drive link?), code link, deadline time.
- [ ] Screen recorder ready (QuickTime on Mac, or OBS) and a test recording made with voice audible.
- [ ] Headset with a mic for clean audio during recording.
- [ ] 15 test phrases written (10 field sales, 5 workplace; mix of Hindi, Telugu, English, Hinglish) and shared with Pavan.
- [ ] Demo script (plan, section 8) printed or open on a second screen.
- [ ] LinkedIn post #1 saved; post it after the shortlist news (or today, if you'd rather).

---

## 2. Pavan (voice agent and gateway)

### Accounts and access

- [ ] Accepted the Google Cloud invite; `boloflow-hackathon` appears in the console project picker.
- [ ] Accepted the GitHub repo invite and cloned it.
- [ ] Gemini API key created in **Google AI Studio** under `boloflow-hackathon`, saved in `.env` (not committed).

### Laptop setup

- [ ] Python 3.11+ (`python3 --version`)
- [ ] Git (`git --version`)
- [ ] Docker Desktop running (`docker run hello-world`)
- [ ] Google Cloud CLI installed, then:
  ```bash
  gcloud auth login
  gcloud auth application-default login
  gcloud config set project boloflow-hackathon
  ```
- [ ] ADK installed in a virtual environment: `pip install google-adk`
- [ ] Chrome, plus a **headset with a mic** (speakers cause echo with voice agents)
- [ ] Company laptop check: you can install packages, and WebSockets / `localhost` aren't blocked by a VPN or proxy. If they are, use a personal laptop.

### Health check (Pavan)

| # | Check | Expected |
|---|---|---|
| 1 | `gcloud config get-value project` | `boloflow-hackathon` |
| 2 | `adk web` with a hello-world agent (text) | Agent replies |
| 3 | Same agent with the current **Live audio model**, using the mic button in `adk web` | You speak Hindi/Hinglish and the agent answers by voice |
| 4 | Write down which **Live model name** and **location** worked (for Day 1 cloud deploy) | Posted in team chat |

---

## 3. Sathvika (backend and data)

### Accounts and access

- [ ] Accepted the Google Cloud invite; `boloflow-hackathon` appears in the console project picker.
- [ ] Accepted the GitHub repo invite and cloned it.

### Laptop setup

- [ ] Python 3.11+ (`python3 --version`)
- [ ] Git (`git --version`)
- [ ] Docker Desktop running (`docker run hello-world`)
- [ ] Google Cloud CLI installed, then:
  ```bash
  gcloud auth login
  gcloud auth application-default login
  gcloud config set project boloflow-hackathon
  ```
- [ ] Virtual environment with `fastapi uvicorn[standard] pydantic rapidfuzz google-cloud-firestore pytest httpx`
- [ ] Company laptop check: can install packages and run Docker. If not, use a personal laptop.

### Health check (Sathvika)

| # | Check | Expected |
|---|---|---|
| 1 | `gcloud config get-value project` | `boloflow-hackathon` |
| 2 | FastAPI hello app: `uvicorn main:app --port 8080`, open `http://localhost:8080/docs` | Swagger page opens |
| 3 | Firestore access: `python3 -c "from google.cloud import firestore; db=firestore.Client(project='boloflow-hackathon'); db.collection('healthcheck').document('ping').set({'ok': True}); print(db.collection('healthcheck').document('ping').get().to_dict())"` | `{'ok': True}` (works after Sushma creates the database) |
| 4 | Docker build of the hello app: `docker build -t backend-test .` | Build succeeds |

---

## 4. Team (all three, today)

- [ ] Team chat group created (WhatsApp/Slack) for daily updates and blockers.
- [ ] Calendar holds for Fri–Sun: 10:00 stand-up (15 min) and 19:00 integration check (30 min).
- [ ] Everyone has read the **shared contract** (plan, section 6) and agrees on field names.
- [ ] Contract walkthrough done between Pavan and Sathvika (Tasks P7 / S9).
- [ ] Everyone has posted "✅ ready" after their health check.

---

## 5. Shortlist-day trigger (first 30 minutes)

When the shortlist email arrives:

1. **Sushma:** redeem the $100 credits as instructed, request Gemini Enterprise access/trial if still needed, post "🚀 Day 1 started" in the chat.
2. **Sathvika:** switch the backend to Firestore (Task S10) and hand the container to Sushma for deploy.
3. **Pavan:** switch the agent to Google Cloud mode (`GOOGLE_GENAI_USE_VERTEXAI=TRUE`) and test against the deployed backend.
4. **Everyone:** follow Phase 1 in the plan.

If we are **not** shortlisted, we keep the repo and the project. The local prototype can still become an internal demo.
