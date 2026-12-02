#!/usr/bin/env bash
# 04 - Upload the Spark code to S3, create the two Glue jobs and the two crawlers.
set -euo pipefail
source "$(dirname "$0")/config.sh"
ROLE_ARN="arn:aws:iam::${ACCOUNT_ID}:role/${GLUE_ROLE}"
J="$PROJECT_DIR/src/glue/jobs"
aws s3 cp "$J/raw_to_silver.py"  "s3://${BUCKET}/scripts/raw_to_silver.py"
aws s3 cp "$J/silver_to_gold.py" "s3://${BUCKET}/scripts/silver_to_gold.py"
aws s3 cp "$J/hm_transforms.py"  "s3://${BUCKET}/scripts/lib/hm_transforms.py"
aws s3 cp "$J/hm_jobutil.py"     "s3://${BUCKET}/scripts/lib/hm_jobutil.py"
LIBS="s3://${BUCKET}/scripts/lib/hm_transforms.py,s3://${BUCKET}/scripts/lib/hm_jobutil.py"

upsert_job () {  # name, script
  local spec="{\"Role\":\"${ROLE_ARN}\",\"GlueVersion\":\"${GLUE_VERSION}\",\"WorkerType\":\"G.1X\",\"NumberOfWorkers\":${GLUE_WORKERS},
   \"Timeout\":60,\"MaxRetries\":0,\"ExecutionProperty\":{\"MaxConcurrentRuns\":1},
   \"Command\":{\"Name\":\"glueetl\",\"ScriptLocation\":\"s3://${BUCKET}/scripts/$2\",\"PythonVersion\":\"3\"},
   \"DefaultArguments\":{\"--LAKE_ROOT\":\"s3://${BUCKET}\",\"--DATASETS\":\"all\",\"--extra-py-files\":\"${LIBS}\",
     \"--enable-metrics\":\"true\",\"--enable-continuous-cloudwatch-log\":\"true\",\"--TempDir\":\"s3://${BUCKET}/glue-temp/\"}}"
  if aws glue get-job --job-name "$1" >/dev/null 2>&1; then
    aws glue update-job --job-name "$1" --job-update "$spec" >/dev/null
  else
    aws glue create-job --name "$1" --cli-input-json "$(echo "$spec" | python3 -c 'import json,sys; d=json.load(sys.stdin); d["Name"]="'"$1"'"; print(json.dumps(d))')" >/dev/null
  fi
  echo "job $1 ready"
}
upsert_job "$JOB_SILVER" raw_to_silver.py
upsert_job "$JOB_GOLD"   silver_to_gold.py

upsert_crawler () {  # name, database, s3 prefix
  local targets="{\"S3Targets\":[{\"Path\":\"s3://${BUCKET}/$3/\",\"Exclusions\":[\"pbj_quarantine/**\"]}]}"
  local schema='{"UpdateBehavior":"UPDATE_IN_DATABASE","DeleteBehavior":"DEPRECATE_IN_DATABASE"}'
  local cfg='{"Version":1.0,"Grouping":{"TableLevelConfiguration":3}}'   # one table per folder under silver/ or gold/
  if aws glue get-crawler --name "$1" >/dev/null 2>&1; then
    aws glue update-crawler --name "$1" --role "$ROLE_ARN" --database-name "$2" --targets "$targets" --schema-change-policy "$schema" --configuration "$cfg"
  else
    aws glue create-crawler --name "$1" --role "$ROLE_ARN" --database-name "$2" --targets "$targets" --schema-change-policy "$schema" --configuration "$cfg"
  fi
  echo "crawler $1 ready"
}
upsert_crawler "$CRAWLER_SILVER" "$DB_SILVER" silver
upsert_crawler "$CRAWLER_GOLD"   "$DB_GOLD"   gold
echo "04_deploy_glue done"
