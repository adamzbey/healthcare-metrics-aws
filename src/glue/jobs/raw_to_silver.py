"""
Glue job 1 of 2: RAW (CSV from Google Drive) -> SILVER (clean, typed Parquet).

Job parameters
  --LAKE_ROOT   s3://<bucket>            (or a local folder when run by local/run_pipeline_local.py)
  --DATASETS    comma list of datasets that changed, or "all" (default)

Writes
  silver/pbj_daily_nurse_staffing/  partitioned by cy_qtr (only the quarters present in the new file are replaced)
  silver/pbj_quarantine/            rows that failed data-quality rules, with the reason
  silver/nh_provider_info/, silver/snf_vbp_facility/, silver/nh_state_us_averages/, silver/nh_quality_claims/
  dq/run_date=<today>/dq_report.json
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone

from pyspark.sql import SparkSession

import hm_transforms as T
from hm_jobutil import get_args, write_text


def run(spark: SparkSession, lake_root: str, datasets: str = "all") -> dict:
    lake = lake_root.rstrip("/")
    want = None if datasets in ("", "all") else set(datasets.split(","))
    spark.conf.set("spark.sql.sources.partitionOverwriteMode", "dynamic")
    report: dict = {"run_at": datetime.now(timezone.utc).isoformat(), "tables": {}}

    def todo(name: str) -> bool:
        return want is None or name in want

    if todo("pbj_daily_nurse_staffing"):
        raw = T.latest_raw(spark, lake, "pbj_daily_nurse_staffing", per_file=True)
        if raw is not None:
            raw.cache()
            raw_rows = raw.count()
            clean, quarantine, stats = T.silver_pbj(raw)
            clean.write.mode("overwrite").partitionBy("cy_qtr").parquet(f"{lake}/silver/pbj_daily_nurse_staffing")
            quarantine.write.mode("overwrite").parquet(f"{lake}/silver/pbj_quarantine")
            report["tables"]["pbj_daily_nurse_staffing"] = {"raw_rows": raw_rows, **stats,
                                                            "silver_rows": raw_rows - stats["rows_quarantined"] - stats["duplicate_facility_days_removed"]}
            raw.unpersist()

    simple = {
        "nh_provider_info": T.silver_provider_info,
        "snf_vbp_facility": T.silver_vbp,
        "nh_state_us_averages": T.silver_state_averages,
        "nh_quality_claims": T.silver_quality_claims,
    }
    for name, fn in simple.items():
        if not todo(name):
            continue
        raw = T.latest_raw(spark, lake, name)
        if raw is None:
            report["tables"][name] = {"status": "not ingested yet"}
            continue
        out = fn(raw)
        out.write.mode("overwrite").parquet(f"{lake}/silver/{name}")
        report["tables"][name] = {"raw_rows": raw.count(), "silver_rows": out.count()}

    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    write_text(spark, f"{lake}/dq/run_date={day}/dq_report.json", json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    args = get_args(sys.argv)
    try:
        from awsglue.context import GlueContext
        from awsglue.job import Job
        from pyspark.context import SparkContext
        glue = GlueContext(SparkContext.getOrCreate())
        spark = glue.spark_session
        job = Job(glue); job.init(args["JOB_NAME"], args)
        run(spark, args["LAKE_ROOT"], args["DATASETS"])
        job.commit()
    except ImportError:
        spark = SparkSession.builder.appName("hm-raw-to-silver").getOrCreate()
        run(spark, args["LAKE_ROOT"], args["DATASETS"])
