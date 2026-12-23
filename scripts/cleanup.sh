#!/usr/bin/env bash
# Tear everything down. Deletes data, code, roles and logs created by scripts 01-08.
set -uo pipefail
source "$(dirname "$0")/config.sh"
say () { echo "== $*"; }

say "dashboard"; bash "$(dirname "$0")/08_deploy_dashboard.sh" stop 2>/dev/null
for td in $(aws ecs list-task-definitions --family-prefix "$DASH_TASK" --query 'taskDefinitionArns[]' --output text); do
  aws ecs deregister-task-definition --task-definition "$td" >/dev/null; aws ecs delete-task-definitions --task-definitions "$td" >/dev/null 2>&1; done
aws ecs delete-cluster --cluster "$DASH_CLUSTER" >/dev/null 2>&1
sleep 20  # let the task's network interface detach before deleting the security group
VPC=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true --query 'Vpcs[0].VpcId' --output text)
SG=$(aws ec2 describe-security-groups --filters Name=group-name,Values="$DASH_SG" Name=vpc-id,Values="$VPC" --query 'SecurityGroups[0].GroupId' --output text)
[ "$SG" != "None" ] && for i in 1 2 3 4 5 6; do aws ec2 delete-security-group --group-id "$SG" 2>/dev/null && break; sleep 15; done

say "schedule + state machine"
aws scheduler delete-schedule --name "$SCHEDULE_NAME" 2>/dev/null
aws stepfunctions delete-state-machine --state-machine-arn "arn:aws:states:${AWS_REGION}:${ACCOUNT_ID}:stateMachine:${STATE_MACHINE}" 2>/dev/null

say "failure alert"
aws events remove-targets --rule "$ALERT_RULE" --ids sns >/dev/null 2>&1; aws events delete-rule --name "$ALERT_RULE" 2>/dev/null
aws sns delete-topic --topic-arn "arn:aws:sns:${AWS_REGION}:${ACCOUNT_ID}:${ALERT_TOPIC}" 2>/dev/null

say "glue jobs, crawlers, databases"
for j in "$JOB_SILVER" "$JOB_GOLD"; do aws glue delete-job --job-name "$j" >/dev/null 2>&1; done
for c in "$CRAWLER_SILVER" "$CRAWLER_GOLD"; do aws glue delete-crawler --name "$c" 2>/dev/null; done
for d in "$DB_SILVER" "$DB_GOLD"; do aws glue delete-database --name "$d" 2>/dev/null; done
aws athena delete-work-group --work-group "$ATHENA_WG" --recursive-delete-option 2>/dev/null

say "lambda, ECR, secret, DynamoDB"
aws lambda delete-function --function-name "$INGEST_LAMBDA" 2>/dev/null
for r in "$INGEST_REPO" "$DASH_REPO"; do aws ecr delete-repository --repository-name "$r" --force >/dev/null 2>&1; done
aws secretsmanager delete-secret --secret-id "$GDRIVE_SECRET_NAME" --force-delete-without-recovery >/dev/null 2>&1
aws dynamodb delete-table --table-name "$MANIFEST_TABLE" >/dev/null 2>&1

say "S3 bucket (all data)"
aws s3 rm "s3://${BUCKET}" --recursive --quiet 2>/dev/null; aws s3api delete-bucket --bucket "$BUCKET" 2>/dev/null

say "IAM roles"
for role in "$INGEST_ROLE" "$GLUE_ROLE" "$SFN_ROLE" "$SCHEDULER_ROLE" "$DASH_TASK_ROLE" "$DASH_EXEC_ROLE"; do
  for p in $(aws iam list-role-policies --role-name "$role" --query 'PolicyNames[]' --output text 2>/dev/null); do aws iam delete-role-policy --role-name "$role" --policy-name "$p"; done
  for a in $(aws iam list-attached-role-policies --role-name "$role" --query 'AttachedPolicies[].PolicyArn' --output text 2>/dev/null); do aws iam detach-role-policy --role-name "$role" --policy-arn "$a"; done
  aws iam delete-role --role-name "$role" 2>/dev/null
done

say "log groups"
for lg in "/aws/lambda/${INGEST_LAMBDA}" "$DASH_LOG_GROUP"; do   # /aws-glue/* groups are shared by every Glue job in the account, so they are left alone
  aws logs delete-log-group --log-group-name "$lg" 2>/dev/null; done

say "checks (each line should say gone)"
aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null && echo "bucket STILL EXISTS" || echo "bucket gone"
aws lambda get-function --function-name "$INGEST_LAMBDA" >/dev/null 2>&1 && echo "lambda STILL EXISTS" || echo "lambda gone"
aws glue get-job --job-name "$JOB_GOLD" >/dev/null 2>&1 && echo "glue job STILL EXISTS" || echo "glue jobs gone"
aws dynamodb describe-table --table-name "$MANIFEST_TABLE" >/dev/null 2>&1 && echo "table STILL EXISTS" || echo "dynamodb table gone"
aws iam get-role --role-name "$GLUE_ROLE" >/dev/null 2>&1 && echo "roles STILL EXIST" || echo "iam roles gone"
echo "cleanup done"
