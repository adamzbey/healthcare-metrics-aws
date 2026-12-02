#!/usr/bin/env bash
# 07 - Run every metric query in src/sql/athena/metrics through Athena and save the answers as CSV.
set -euo pipefail
source "$(dirname "$0")/config.sh"
OUT="$PROJECT_DIR/results"; mkdir -p "$OUT"
for f in "$PROJECT_DIR"/src/sql/athena/dq/*.sql "$PROJECT_DIR"/src/sql/athena/metrics/*.sql; do
  name=$(basename "$f" .sql)
  sql=$(sed -e "s/hm_gold\./${DB_GOLD}./g" -e "s/hm_silver\./${DB_SILVER}./g" "$f" | grep -v '^ *--' | tr '\n' ' ' | sed 's/;.*$//')
  QID=$(aws athena start-query-execution --work-group "$ATHENA_WG" --query-string "$sql" --query QueryExecutionId --output text)
  while :; do
    S=$(aws athena get-query-execution --query-execution-id "$QID" --query QueryExecution.Status.State --output text)
    case "$S" in SUCCEEDED|FAILED|CANCELLED) break;; esac; sleep 1
  done
  if [ "$S" = "SUCCEEDED" ]; then
    aws s3 cp "s3://${BUCKET}/athena-results/${QID}.csv" "$OUT/${name}.csv" --quiet
    MB=$(aws athena get-query-execution --query-execution-id "$QID" --query 'QueryExecution.Statistics.DataScannedInBytes' --output text)
    printf "%-45s OK   %6s rows  %8s bytes scanned\n" "$name" "$(($(wc -l < "$OUT/${name}.csv")-1))" "$MB"
  else
    printf "%-45s %s  %s\n" "$name" "$S" "$(aws athena get-query-execution --query-execution-id "$QID" --query QueryExecution.Status.StateChangeReason --output text)"
  fi
done
echo "results saved in $OUT"
