#!/usr/bin/env bash
# Convenience: run 01 -> 07 in order.
set -euo pipefail
cd "$(dirname "$0")"
bash 01_setup.sh && bash 02_build_push.sh && bash 03_deploy_lambda.sh && bash 04_deploy_glue.sh && \
bash 05_deploy_pipeline.sh && bash 06_run_pipeline.sh && bash 07_query_metrics.sh
