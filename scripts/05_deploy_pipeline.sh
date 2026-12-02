#!/usr/bin/env bash
# 05 - Step Functions state machine (ingest -> silver -> gold -> crawlers) and the daily EventBridge schedule.
set -euo pipefail
source "$(dirname "$0")/config.sh"
DEF="$(sed -e "s/__INGEST_LAMBDA__/${INGEST_LAMBDA}/g" -e "s/__JOB_SILVER__/${JOB_SILVER}/g" -e "s/__JOB_GOLD__/${JOB_GOLD}/g" \
           -e "s/__CRAWLER_SILVER__/${CRAWLER_SILVER}/g" -e "s/__CRAWLER_GOLD__/${CRAWLER_GOLD}/g" \
           -e "s/__REGION__/${AWS_REGION}/g" -e "s/__ACCOUNT__/${ACCOUNT_ID}/g" \
           "$PROJECT_DIR/src/orchestration/state_machine.asl.json")"
SM_ARN="arn:aws:states:${AWS_REGION}:${ACCOUNT_ID}:stateMachine:${STATE_MACHINE}"
if aws stepfunctions describe-state-machine --state-machine-arn "$SM_ARN" >/dev/null 2>&1; then
  aws stepfunctions update-state-machine --state-machine-arn "$SM_ARN" --definition "$DEF" >/dev/null
else
  aws stepfunctions create-state-machine --name "$STATE_MACHINE" --definition "$DEF" \
    --role-arn "arn:aws:iam::${ACCOUNT_ID}:role/${SFN_ROLE}" >/dev/null
fi
echo "state machine ready: $STATE_MACHINE"

TARGET="{\"Arn\":\"${SM_ARN}\",\"RoleArn\":\"arn:aws:iam::${ACCOUNT_ID}:role/${SCHEDULER_ROLE}\",\"Input\":\"{}\"}"
if aws scheduler get-schedule --name "$SCHEDULE_NAME" >/dev/null 2>&1; then
  aws scheduler update-schedule --name "$SCHEDULE_NAME" --schedule-expression "$SCHEDULE_EXPR" \
    --schedule-expression-timezone "$SCHEDULE_TZ" --flexible-time-window Mode=OFF --target "$TARGET" >/dev/null
else
  aws scheduler create-schedule --name "$SCHEDULE_NAME" --schedule-expression "$SCHEDULE_EXPR" \
    --schedule-expression-timezone "$SCHEDULE_TZ" --flexible-time-window Mode=OFF --target "$TARGET" >/dev/null
fi
echo "schedule ready: $SCHEDULE_NAME ($SCHEDULE_EXPR $SCHEDULE_TZ)"
