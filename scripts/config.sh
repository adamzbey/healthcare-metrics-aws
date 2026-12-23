#!/usr/bin/env bash
# Every name used by the project lives here. Source it before any other script:  source ./config.sh
export AWS_REGION="${AWS_REGION:-us-east-1}"
export AWS_DEFAULT_REGION="$AWS_REGION"
export ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
export TAG="hm"                                   # short project tag (healthcare metrics)
export OWNER="adambey"                            # S3 bucket names are global, so they carry your name

# Storage
export BUCKET="healthcare-metrics-${OWNER}-${TAG}"           # one data-lake bucket: raw/ silver/ gold/ dq/ scripts/ athena-results/
export MANIFEST_TABLE="${TAG}-ingest-manifest"               # DynamoDB: which Drive files were already copied

# Ingestion (Lambda from an ECR container image, like Module 6)
export INGEST_REPO="${TAG}-gdrive-ingest"
export INGEST_LAMBDA="${TAG}-gdrive-ingest"
export INGEST_ROLE="${TAG}-ingest-lambda-role"
export GDRIVE_SECRET_NAME="${TAG}-gdrive-credentials"        # optional - only for Drive API mode

# Transformation (AWS Glue, Spark)
export GLUE_ROLE="${TAG}-glue-role"
export JOB_SILVER="${TAG}-raw-to-silver"
export JOB_GOLD="${TAG}-silver-to-gold"
export DB_SILVER="${TAG}_silver"
export DB_GOLD="${TAG}_gold"
export CRAWLER_SILVER="${TAG}-silver-crawler"
export CRAWLER_GOLD="${TAG}-gold-crawler"
export GLUE_VERSION="5.0"
export GLUE_WORKERS=2                                         # G.1X workers (2 is the minimum and plenty for 1.3M rows)

# Orchestration + schedule
export SFN_ROLE="${TAG}-stepfunctions-role"
export STATE_MACHINE="${TAG}-pipeline"
export SCHEDULER_ROLE="${TAG}-scheduler-role"
export SCHEDULE_NAME="${TAG}-daily-ingest"
export SCHEDULE_EXPR="cron(0 6 * * ? *)"                      # 6:00 every day
export SCHEDULE_TZ="America/New_York"

# Failure alerts (EventBridge rule -> SNS -> e-mail)
export ALERT_TOPIC="${TAG}-pipeline-alerts"
export ALERT_RULE="${TAG}-pipeline-failed"
export ALERT_EMAIL="${ALERT_EMAIL:-}"                         # set before running 05: export ALERT_EMAIL=you@example.com

# Query layer
export ATHENA_WG="${TAG}-workgroup"

# Dashboard (Streamlit on ECS Fargate)
export DASH_REPO="${TAG}-dashboard"
export DASH_CLUSTER="${TAG}-cluster"
export DASH_TASK="${TAG}-dashboard"
export DASH_TASK_ROLE="${TAG}-dashboard-task-role"
export DASH_EXEC_ROLE="${TAG}-ecs-execution-role"
export DASH_SG="${TAG}-dashboard-sg"
export DASH_LOG_GROUP="/ecs/${TAG}-dashboard"

export PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
echo "account=${ACCOUNT_ID} region=${AWS_REGION} bucket=${BUCKET}"
