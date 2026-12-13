#!/usr/bin/env bash
# Deploy the rep's voice agent (agent/boloflow_agent) with ADK's built-in web UI to Cloud Run.
#   ./deploy/deploy_voice.sh            (after deploy_backend.sh)
# Live audio uses a WebSocket: request timeout 3600 s, session affinity on. ADK sessions are in
# memory, so max 1 instance; min 1 avoids cold starts during the demo.
set -euo pipefail

PROJECT=${PROJECT:-boloflow-hackathon}
REGION=${REGION:-asia-south1}
SERVICE=boloflow-voice
SA=gateway-sa@${PROJECT}.iam.gserviceaccount.com
REPO_ROOT=$(cd "$(dirname "$0")/.." && pwd)
ADK=${ADK:-$REPO_ROOT/.venv/bin/adk}

PROJECT_NUMBER=$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')
VOICE_URL=https://${SERVICE}-${PROJECT_NUMBER}.${REGION}.run.app
BACKEND_URL=$(gcloud run services describe boloflow-backend --project "$PROJECT" --region "$REGION" \
  --format='value(status.url)')
[ -n "$BACKEND_URL" ] || { echo "Deploy the backend first (deploy_backend.sh)" >&2; exit 1; }

"$ADK" deploy cloud_run \
  --project "$PROJECT" --region "$REGION" \
  --service_name "$SERVICE" --app_name boloflow_agent \
  --with_ui --python_version 3.12 --allow_origins "$VOICE_URL" \
  --env GOOGLE_GENAI_USE_VERTEXAI=TRUE \
  --env GOOGLE_CLOUD_PROJECT="$PROJECT" \
  --env GOOGLE_CLOUD_LOCATION="$REGION" \
  --env BOLOFLOW_MODEL=gemini-3.8-live \
  --env BACKEND_URL="$BACKEND_URL" \
  "$REPO_ROOT/agent/boloflow_agent" \
  -- --service-account="$SA" --allow-unauthenticated \
     --min-instances=1 --max-instances=1 --timeout=3600 --session-affinity --quiet

echo "Voice: $VOICE_URL  (choose boloflow_agent, then the phone icon \"Call\")"
