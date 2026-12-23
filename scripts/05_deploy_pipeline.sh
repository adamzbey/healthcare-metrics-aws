#!/usr/bin/env bash
# 05 - Step Functions state machine (ingest -> silver -> gold -> crawlers -> mark processed), the daily EventBridge
#      schedule and the failure alert. For e-mail alerts:  export ALERT_EMAIL=you@example.com  before running this.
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

echo "== failure alert: any failed, timed-out or aborted run -> SNS"
TOPIC_ARN=$(aws sns create-topic --name "$ALERT_TOPIC" --query TopicArn --output text)   # returns the existing topic on a re-run
RULE_ARN=$(aws events put-rule --name "$ALERT_RULE" --description "Healthcare Metrics pipeline run did not succeed" \
  --event-pattern "{\"source\":[\"aws.states\"],\"detail-type\":[\"Step Functions Execution Status Change\"],\"detail\":{\"stateMachineArn\":[\"${SM_ARN}\"],\"status\":[\"FAILED\",\"TIMED_OUT\",\"ABORTED\"]}}" \
  --query RuleArn --output text)
aws sns set-topic-attributes --topic-arn "$TOPIC_ARN" --attribute-name Policy --attribute-value "{
 \"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Principal\":{\"Service\":\"events.amazonaws.com\"},\"Action\":\"sns:Publish\",
  \"Resource\":\"${TOPIC_ARN}\",\"Condition\":{\"ArnEquals\":{\"aws:SourceArn\":\"${RULE_ARN}\"}}}]}"
FAILED=$(aws events put-targets --rule "$ALERT_RULE" --targets "[{\"Id\":\"sns\",\"Arn\":\"${TOPIC_ARN}\",\"InputTransformer\":{
  \"InputPathsMap\":{\"status\":\"$.detail.status\",\"run\":\"$.detail.executionArn\",\"time\":\"$.time\"},
  \"InputTemplate\":\"\\\"Healthcare Metrics pipeline <status> at <time>. Run: <run>. The files stay pending, so the next run retries them.\\\"\"}}]" \
  --query FailedEntryCount --output text)
[ "$FAILED" = "0" ] || { echo "could not attach SNS to the alert rule"; exit 1; }
if [ -z "$ALERT_EMAIL" ]; then
  echo "WARNING: ALERT_EMAIL is not set, so no address was added to the alert topic. Fix: export ALERT_EMAIL=you@example.com && bash 05_deploy_pipeline.sh"
elif aws sns list-subscriptions-by-topic --topic-arn "$TOPIC_ARN" --query 'Subscriptions[].Endpoint' --output text | tr '\t' '\n' | grep -qxF "$ALERT_EMAIL"; then
  echo "alerts already go to $ALERT_EMAIL"
else
  aws sns subscribe --topic-arn "$TOPIC_ARN" --protocol email --notification-endpoint "$ALERT_EMAIL" >/dev/null
  echo "alert e-mail added: click the confirmation link AWS just sent to $ALERT_EMAIL"
fi
echo "05_deploy_pipeline done"
