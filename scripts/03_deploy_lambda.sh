#!/usr/bin/env bash
# 03 - Create (or update) the ingestion Lambda from the ECR image.
set -euo pipefail
source "$(dirname "$0")/config.sh"
IMAGE="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/${INGEST_REPO}:latest"
ROLE_ARN="arn:aws:iam::${ACCOUNT_ID}:role/${INGEST_ROLE}"

SECRET_ENV=""
if aws secretsmanager describe-secret --secret-id "$GDRIVE_SECRET_NAME" >/dev/null 2>&1; then
  SECRET_ENV=",GDRIVE_SECRET_ARN=$(aws secretsmanager describe-secret --secret-id "$GDRIVE_SECRET_NAME" --query ARN --output text)"
  echo "Drive API mode (secret found)"
else
  echo "public-link mode (no secret ${GDRIVE_SECRET_NAME})"
fi
ENVVARS="Variables={RAW_BUCKET=${BUCKET},RAW_PREFIX=raw/gdrive,MANIFEST_TABLE=${MANIFEST_TABLE}${SECRET_ENV}}"

if aws lambda get-function --function-name "$INGEST_LAMBDA" >/dev/null 2>&1; then
  aws lambda update-function-code --function-name "$INGEST_LAMBDA" --image-uri "$IMAGE" >/dev/null
  aws lambda wait function-updated --function-name "$INGEST_LAMBDA"
  aws lambda update-function-configuration --function-name "$INGEST_LAMBDA" --environment "$ENVVARS" >/dev/null
else
  for i in 1 2 3 4 5; do   # a brand-new role can take a few seconds before Lambda may assume it
    aws lambda create-function --function-name "$INGEST_LAMBDA" --package-type Image --code ImageUri="$IMAGE" \
      --role "$ROLE_ARN" --architectures x86_64 --memory-size 1024 --timeout 900 \
      --environment "$ENVVARS" >/dev/null && break
    echo "role not ready yet, retrying in 10 s"; sleep 10
  done
fi
aws lambda wait function-active-v2 --function-name "$INGEST_LAMBDA"
aws lambda wait function-updated --function-name "$INGEST_LAMBDA"
echo "03_deploy_lambda done: $INGEST_LAMBDA"
