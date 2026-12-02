#!/usr/bin/env bash
# 02 - Build the ingestion Lambda image and the dashboard image, test the Lambda image locally, push both to ECR.
set -euo pipefail
source "$(dirname "$0")/config.sh"
REG="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"

for repo in "$INGEST_REPO" "$DASH_REPO"; do
  aws ecr describe-repositories --repository-names "$repo" >/dev/null 2>&1 || \
    aws ecr create-repository --repository-name "$repo" --image-scanning-configuration scanOnPush=true >/dev/null
done
aws ecr get-login-password | docker login --username AWS --password-stdin "$REG"

echo "== ingestion Lambda image (AWS Lambda Python 3.12 base)"
cp "$PROJECT_DIR/config/datasets.json" "$PROJECT_DIR/src/ingestion/gdrive_incremental_ingest/datasets.json"
DOCKER_BUILDKIT=0 docker build --platform linux/amd64 -t "$INGEST_REPO" "$PROJECT_DIR/src/ingestion/gdrive_incremental_ingest"

echo "== local smoke test with the Lambda runtime emulator (imports + config load, no AWS calls)"
docker run --rm -e AWS_DEFAULT_REGION="$AWS_REGION" --entrypoint python "$INGEST_REPO" -c "import handler, json; c=handler.load_config(); print('config ok:', len(c['public_files']), 'files,', len(c['datasets']), 'datasets')"

docker tag "$INGEST_REPO:latest" "$REG/$INGEST_REPO:latest"
docker push "$REG/$INGEST_REPO:latest"

echo "== dashboard image (Streamlit)"
DOCKER_BUILDKIT=0 docker build --platform linux/amd64 -t "$DASH_REPO" "$PROJECT_DIR/dashboard"
docker tag "$DASH_REPO:latest" "$REG/$DASH_REPO:latest"
docker push "$REG/$DASH_REPO:latest"
docker image prune -f >/dev/null   # CloudShell has ~1 GB of home space; keep it tidy
echo "02_build_push done"
