"""
Glue job 2 of 2: SILVER -> GOLD (analytics-ready star schema + metric tables).

Job parameters
  --LAKE_ROOT   s3://<bucket>  (or a local folder)

Writes (Parquet, one folder per table, catalogued by the Glue crawler as database hm_gold_<suffix>)
  gold/dim_facility                 one row per nursing home (CMS Provider Info + readmission + claims quality)
  gold/fact_facility_day            one row per facility per day (PBJ hours + ratios + flags), partitioned by month
  gold/agg_facility_quarter         facility scorecard for the quarter
  gold/agg_facility_month, agg_state_month, agg_state_quarter, agg_state_ownership, agg_national_day
  gold/profile_state_ownership, profile_occupancy_band, profile_staffing_quintile   (from Provider Info only)
"""
from __future__ import annotations

import sys

from pyspark.sql import SparkSession

import hm_transforms as T
from hm_jobutil import get_args


def read_parquet(spark: SparkSession, path: str):
    try:
        return spark.read.parquet(path)
    except Exception as exc:
        if "PATH_NOT_FOUND" in str(exc) or "Path does not exist" in str(exc) or "UNABLE_TO_INFER_SCHEMA" in str(exc):
            return None
        raise


def run(spark: SparkSession, lake_root: str) -> dict:
    lake = lake_root.rstrip("/")
    provider = read_parquet(spark, f"{lake}/silver/nh_provider_info")
    if provider is None:
        raise RuntimeError("silver/nh_provider_info is missing - run raw_to_silver first")
    vbp = read_parquet(spark, f"{lake}/silver/snf_vbp_facility")
    claims = read_parquet(spark, f"{lake}/silver/nh_quality_claims")
    pbj = read_parquet(spark, f"{lake}/silver/pbj_daily_nurse_staffing")

    counts = {}
    dim = T.gold_dim_facility(provider, vbp, claims).cache()
    dim.write.mode("overwrite").parquet(f"{lake}/gold/dim_facility")
    counts["dim_facility"] = dim.count()

    for name, df in T.gold_facility_profile_metrics(dim).items():
        df.write.mode("overwrite").parquet(f"{lake}/gold/{name}")
        counts[name] = df.count()

    if pbj is not None:
        fact = T.gold_fact_facility_day(pbj, dim).cache()
        fact.write.mode("overwrite").partitionBy("month").parquet(f"{lake}/gold/fact_facility_day")
        counts["fact_facility_day"] = fact.count()
        for name, df in T.gold_marts(fact, dim).items():
            df.write.mode("overwrite").parquet(f"{lake}/gold/{name}")
            counts[name] = df.count()

    print(counts)
    return counts


if __name__ == "__main__":
    args = get_args(sys.argv)
    try:
        from awsglue.context import GlueContext
        from awsglue.job import Job
        from pyspark.context import SparkContext
        glue = GlueContext(SparkContext.getOrCreate())
        job = Job(glue); job.init(args["JOB_NAME"], args)
        run(glue.spark_session, args["LAKE_ROOT"])
        job.commit()
    except ImportError:
        run(SparkSession.builder.appName("hm-silver-to-gold").getOrCreate(), args["LAKE_ROOT"])
