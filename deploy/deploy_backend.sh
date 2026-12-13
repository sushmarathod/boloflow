#!/usr/bin/env bash
# Deploy the BoloFlow backend to Cloud Run.
#   ./deploy/deploy_backend.sh
# In-memory store: max 1 instance so all requests see the same data (min 1 avoids cold resets).
# ADMIN_KEY comes from Secret Manager (secret boloflow-admin-key, created once from the local .env).
set -euo pipefail

PROJECT=${PROJECT:-boloflow-hackathon}
REGION=${REGION:-asia-south1}
SERVICE=boloflow-backend
SA=backend-sa@${PROJECT}.iam.gserviceaccount.com
SECRET=boloflow-admin-key
REPO_ROOT=$(cd "$(dirname "$0")/.." && pwd)
TAG=$(git -C "$REPO_ROOT" rev-parse --short HEAD)
IMAGE=${REGION}-docker.pkg.dev/${PROJECT}/boloflow/backend:${TAG}

# 1. ADMIN_KEY secret (value read from .env, never printed) + read access for the backend SA
if ! gcloud secrets describe "$SECRET" --project "$PROJECT" >/dev/null 2>&1; then
  KEY=$(grep '^ADMIN_KEY=' "$REPO_ROOT/.env" | cut -d= -f2-)
  [ -n "$KEY" ] || { echo "ADMIN_KEY is empty in .env" >&2; exit 1; }
  gcloud secrets create "$SECRET" --project "$PROJECT" --replication-policy=automatic
  printf '%s' "$KEY" | gcloud secrets versions add "$SECRET" --project "$PROJECT" --data-file=-
fi
gcloud secrets add-iam-policy-binding "$SECRET" --project "$PROJECT" \
  --member="serviceAccount:${SA}" --role=roles/secretmanager.secretAccessor --condition=None >/dev/null

# 2. Build the image with Cloud Build into Artifact Registry repo "boloflow"
gcloud builds submit "$REPO_ROOT" --project "$PROJECT" \
  --config "$REPO_ROOT/deploy/cloudbuild_backend.yaml" --substitutions "_IMAGE=${IMAGE}"

# 3. Deploy
gcloud run deploy "$SERVICE" --project "$PROJECT" --region "$REGION" \
  --image "$IMAGE" --service-account "$SA" --port 8080 \
  --allow-unauthenticated --min-instances 1 --max-instances 1 \
  --set-env-vars STORE=memory --set-secrets ADMIN_KEY=${SECRET}:latest --quiet

URL=$(gcloud run services describe "$SERVICE" --project "$PROJECT" --region "$REGION" --format='value(status.url)')
echo "Backend: $URL  (docs: $URL/docs · manager: $URL/manager · dashboard: $URL/dashboard)"
