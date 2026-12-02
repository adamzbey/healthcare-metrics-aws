#!/usr/bin/env bash
# 06 - Run the pipeline now and wait for it. Pass  '{"force_full_reload":true}'  to re-copy every file.
set -euo pipefail
source "$(dirname "$0")/config.sh"
INPUT="${1:-}"
[ -z "$INPUT" ] && INPUT="{}"
SM_ARN="arn:aws:states:${AWS_REGION}:${ACCOUNT_ID}:stateMachine:${STATE_MACHINE}"
EXEC=$(aws stepfunctions start-execution --state-machine-arn "$SM_ARN" --input "$INPUT" --query executionArn --output text)
echo "started $EXEC"
while true; do
  STATUS=$(aws stepfunctions describe-execution --execution-arn "$EXEC" --query status --output text)
  printf "%s  %s\n" "$(date +%H:%M:%S)" "$STATUS"
  [ "$STATUS" != "RUNNING" ] && break
  sleep 30
done
aws stepfunctions get-execution-history --execution-arn "$EXEC" --reverse-order --max-items 40 \
  --query 'events[?type==`TaskStateExited` || type==`ExecutionFailed`].[timestamp,type,stateExitedEventDetails.name]' --output table
aws s3 cp "s3://${BUCKET}/dq/run_date=$(date -u +%F)/dq_report.json" - 2>/dev/null || true
[ "$STATUS" = "SUCCEEDED" ]
