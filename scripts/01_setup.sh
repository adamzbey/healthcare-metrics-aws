#!/usr/bin/env bash
# 01 - Storage, catalog and IAM roles. Safe to re-run (each step skips what already exists).
set -euo pipefail
source "$(dirname "$0")/config.sh"

echo "== S3 data lake bucket"
if ! aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  if [ "$AWS_REGION" = "us-east-1" ]; then aws s3api create-bucket --bucket "$BUCKET" >/dev/null
  else aws s3api create-bucket --bucket "$BUCKET" --create-bucket-configuration LocationConstraint="$AWS_REGION" >/dev/null; fi
fi
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-encryption --bucket "$BUCKET" --server-side-encryption-configuration \
  '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
aws s3api put-bucket-lifecycle-configuration --bucket "$BUCKET" --lifecycle-configuration '{"Rules":[
  {"ID":"expire-athena-results","Status":"Enabled","Filter":{"Prefix":"athena-results/"},"Expiration":{"Days":7}},
  {"ID":"abort-incomplete-uploads","Status":"Enabled","Filter":{"Prefix":""},"AbortIncompleteMultipartUpload":{"DaysAfterInitiation":1}}]}'

echo "== DynamoDB ingest manifest"
aws dynamodb describe-table --table-name "$MANIFEST_TABLE" >/dev/null 2>&1 || \
  aws dynamodb create-table --table-name "$MANIFEST_TABLE" --billing-mode PAY_PER_REQUEST \
    --attribute-definitions AttributeName=file_id,AttributeType=S --key-schema AttributeName=file_id,KeyType=HASH >/dev/null

echo "== Glue databases (the warehouse catalog)"
for db in "$DB_SILVER" "$DB_GOLD"; do
  aws glue get-database --name "$db" >/dev/null 2>&1 || aws glue create-database --database-input "{\"Name\":\"$db\"}"
done

echo "== Athena workgroup"
aws athena get-work-group --work-group "$ATHENA_WG" >/dev/null 2>&1 || \
  aws athena create-work-group --name "$ATHENA_WG" --configuration \
    "ResultConfiguration={OutputLocation=s3://${BUCKET}/athena-results/},EnforceWorkGroupConfiguration=true,BytesScannedCutoffPerQuery=10737418240"

# ---------------------------------------------------------------- IAM
make_role () {  # name, service principal
  aws iam get-role --role-name "$1" >/dev/null 2>&1 || aws iam create-role --role-name "$1" \
    --assume-role-policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Principal\":{\"Service\":\"$2\"},\"Action\":\"sts:AssumeRole\"}]}" >/dev/null
}
echo "== IAM roles (each scoped to this project's bucket / table / jobs only)"
make_role "$INGEST_ROLE" lambda.amazonaws.com
aws iam attach-role-policy --role-name "$INGEST_ROLE" --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
aws iam put-role-policy --role-name "$INGEST_ROLE" --policy-name "${TAG}-ingest-access" --policy-document "{
 \"Version\":\"2012-10-17\",\"Statement\":[
  {\"Effect\":\"Allow\",\"Action\":[\"s3:PutObject\",\"s3:DeleteObject\",\"s3:AbortMultipartUpload\"],\"Resource\":\"arn:aws:s3:::${BUCKET}/raw/*\"},
  {\"Effect\":\"Allow\",\"Action\":[\"dynamodb:GetItem\",\"dynamodb:PutItem\",\"dynamodb:UpdateItem\"],\"Resource\":\"arn:aws:dynamodb:${AWS_REGION}:${ACCOUNT_ID}:table/${MANIFEST_TABLE}\"},
  {\"Effect\":\"Allow\",\"Action\":\"secretsmanager:GetSecretValue\",\"Resource\":\"arn:aws:secretsmanager:${AWS_REGION}:${ACCOUNT_ID}:secret:${GDRIVE_SECRET_NAME}*\"}]}"

make_role "$GLUE_ROLE" glue.amazonaws.com
aws iam attach-role-policy --role-name "$GLUE_ROLE" --policy-arn arn:aws:iam::aws:policy/service-role/AWSGlueServiceRole
aws iam put-role-policy --role-name "$GLUE_ROLE" --policy-name "${TAG}-glue-lake-access" --policy-document "{
 \"Version\":\"2012-10-17\",\"Statement\":[
  {\"Effect\":\"Allow\",\"Action\":[\"s3:GetObject\",\"s3:PutObject\",\"s3:DeleteObject\"],\"Resource\":\"arn:aws:s3:::${BUCKET}/*\"},
  {\"Effect\":\"Allow\",\"Action\":\"s3:ListBucket\",\"Resource\":\"arn:aws:s3:::${BUCKET}\"}]}"

make_role "$SFN_ROLE" states.amazonaws.com
aws iam put-role-policy --role-name "$SFN_ROLE" --policy-name "${TAG}-sfn-access" --policy-document "{
 \"Version\":\"2012-10-17\",\"Statement\":[
  {\"Effect\":\"Allow\",\"Action\":\"lambda:InvokeFunction\",\"Resource\":\"arn:aws:lambda:${AWS_REGION}:${ACCOUNT_ID}:function:${INGEST_LAMBDA}*\"},
  {\"Effect\":\"Allow\",\"Action\":[\"glue:StartJobRun\",\"glue:GetJobRun\",\"glue:GetJobRuns\",\"glue:BatchStopJobRun\"],\"Resource\":[\"arn:aws:glue:${AWS_REGION}:${ACCOUNT_ID}:job/${JOB_SILVER}\",\"arn:aws:glue:${AWS_REGION}:${ACCOUNT_ID}:job/${JOB_GOLD}\"]},
  {\"Effect\":\"Allow\",\"Action\":[\"glue:StartCrawler\",\"glue:GetCrawler\"],\"Resource\":[\"arn:aws:glue:${AWS_REGION}:${ACCOUNT_ID}:crawler/${CRAWLER_SILVER}\",\"arn:aws:glue:${AWS_REGION}:${ACCOUNT_ID}:crawler/${CRAWLER_GOLD}\"]}]}"

make_role "$SCHEDULER_ROLE" scheduler.amazonaws.com
aws iam put-role-policy --role-name "$SCHEDULER_ROLE" --policy-name "${TAG}-scheduler-start" --policy-document "{
 \"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Action\":\"states:StartExecution\",\"Resource\":\"arn:aws:states:${AWS_REGION}:${ACCOUNT_ID}:stateMachine:${STATE_MACHINE}\"}]}"

echo "== waiting 10 s for new IAM roles to become usable"; sleep 10
echo "01_setup done"
