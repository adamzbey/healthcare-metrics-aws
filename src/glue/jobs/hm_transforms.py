"""
Shared transformation logic for the Healthcare Metrics pipeline.

Every function here takes and returns Spark DataFrames, so the exact same code runs
inside AWS Glue (Spark 3.5) and on a laptop (local/run_pipeline_local.py).

Layers
  raw    : files exactly as they came from Google Drive (CSV)
  silver : cleaned, typed, de-duplicated, snake_case columns, Parquet
  gold   : analytics-ready star schema + metric tables, Parquet
"""
from __future__ import annotations

from functools import reduce

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

# CMS minimum staffing standard (April 2024 final rule): 3.48 total nurse HPRD, of which 0.55 RN and 2.45 nurse aide.
FED_MIN_TOTAL_HPRD = 3.48
FED_MIN_RN_HPRD = 0.55
FED_MIN_AIDE_HPRD = 2.45

PBJ_HOUR_COLS = [
    "Hrs_RNDON", "Hrs_RNDON_emp", "Hrs_RNDON_ctr",
    "Hrs_RNadmin", "Hrs_RNadmin_emp", "Hrs_RNadmin_ctr",
    "Hrs_RN", "Hrs_RN_emp", "Hrs_RN_ctr",
    "Hrs_LPNadmin", "Hrs_LPNadmin_emp", "Hrs_LPNadmin_ctr",
    "Hrs_LPN", "Hrs_LPN_emp", "Hrs_LPN_ctr",
    "Hrs_CNA", "Hrs_CNA_emp", "Hrs_CNA_ctr",
    "Hrs_NAtrn", "Hrs_NAtrn_emp", "Hrs_NAtrn_ctr",
    "Hrs_MedAide", "Hrs_MedAide_emp", "Hrs_MedAide_ctr",
]
PBJ_REQUIRED = ["PROVNUM", "PROVNAME", "CITY", "STATE", "COUNTY_NAME", "COUNTY_FIPS", "CY_Qtr", "WorkDate", "MDScensus"] + PBJ_HOUR_COLS


# ============================================================================ helpers
def latest_raw(spark: SparkSession, lake_root: str, dataset: str, per_file: bool = False) -> DataFrame | None:
    """Read the newest copy of a dataset from the raw zone.

    raw/gdrive/<dataset>/ingest_date=YYYY-MM-DD/<file>.csv
    per_file=False -> keep only the newest ingest_date (snapshot files: a new copy replaces the old one)
    per_file=True  -> keep the newest copy of EACH file name (PBJ: one file per quarter, they accumulate)
    """
    path = f"{lake_root.rstrip('/')}/raw/gdrive/{dataset}/"
    try:
        df = read_csv(spark, path + "*/*.csv")
    except Exception as exc:  # dataset not ingested yet
        if "PATH_NOT_FOUND" in str(exc) or "Path does not exist" in str(exc):
            return None
        raise
    df = (df.withColumn("_src", F.input_file_name())
            .withColumn("_ingest_date", F.regexp_extract("_src", r"ingest_date=([0-9-]+)", 1))
            .withColumn("_file", F.regexp_extract("_src", r"/([^/]+)$", 1)))
    if per_file:
        latest = df.groupBy("_file").agg(F.max("_ingest_date").alias("_ingest_date"))
        df = df.join(latest, ["_file", "_ingest_date"])
    else:
        mx = df.agg(F.max("_ingest_date")).first()[0]
        df = df.where(F.col("_ingest_date") == mx)
    return df.drop("_src", "_ingest_date", "_file")


def read_csv(spark: SparkSession, path: str) -> DataFrame:
    """Read raw CSV with every column as string (types are applied deliberately in silver)."""
    return (
        spark.read.option("header", True)
        .option("encoding", "ISO-8859-1")   # CMS files contain Latin-1 characters in names
        .option("multiLine", True)          # quoted fields such as addresses can contain line breaks
        .option("escape", '"')
        .option("inferSchema", False)
        .csv(path)
    )


def ccn(col: str) -> F.Column:
    """CMS Certification Number: always a 6-character string (leading zeros matter: '015009')."""
    return F.lpad(F.trim(F.col(col)), 6, "0")


def num(col: str) -> F.Column:
    # try_cast: anything that is not a number ("", "NA", ".") becomes NULL instead of failing the job
    return F.expr(f"try_cast(regexp_replace(trim(`{col}`), '[,$%]', '') AS DOUBLE)")


def safe_div(a: F.Column, b: F.Column) -> F.Column:
    return F.when((b.isNull()) | (b == 0), None).otherwise(a / b)


def sum_cols(cols: list[str]) -> F.Column:
    return reduce(lambda x, y: x + y, [F.coalesce(F.col(c), F.lit(0.0)) for c in cols])


def ownership_group(col: str) -> F.Column:
    c = F.lower(F.col(col))
    return (F.when(c.startswith("for profit"), "For profit")
             .when(c.startswith("non profit"), "Non profit")
             .when(c.startswith("government"), "Government")
             .otherwise("Unknown"))


# ============================================================================ SILVER
def silver_pbj(raw: DataFrame) -> tuple[DataFrame, DataFrame, dict]:
    """Clean the PBJ daily staffing file. Returns (clean, quarantine, dq_stats)."""
    missing = [c for c in PBJ_REQUIRED if c not in raw.columns]
    if missing:
        raise ValueError(f"PBJ file is missing expected columns: {missing}")

    df = raw.select(
        ccn("PROVNUM").alias("ccn"),
        F.trim("PROVNAME").alias("provider_name"),
        F.initcap(F.trim("CITY")).alias("city"),
        F.upper(F.trim("STATE")).alias("state"),
        F.trim("COUNTY_NAME").alias("county_name"),
        F.lpad(F.trim("COUNTY_FIPS"), 3, "0").alias("county_fips"),
        F.trim("CY_Qtr").alias("cy_qtr"),
        F.expr("to_date(try_to_timestamp(trim(WorkDate), 'yyyyMMdd'))").alias("work_date"),
        num("MDScensus").alias("mds_census"),
        *[num(c).alias(c.lower()) for c in PBJ_HOUR_COLS],
    )

    # Cut the query plan here: without this, Spark inlines the 24 typed hour expressions into every
    # derived column below and the optimiser runs out of memory just planning the job.
    df = df.localCheckpoint(eager=True)

    hour_cols = [c.lower() for c in PBJ_HOUR_COLS]
    neg_hours = reduce(lambda a, b: a | b, [F.coalesce(F.col(c), F.lit(0.0)) < 0 for c in hour_cols])
    df = df.withColumn(
        "dq_reason",
        F.when(F.col("ccn").isNull() | (F.length("ccn") != 6), "bad_ccn")
         .when(F.col("work_date").isNull(), "bad_work_date")
         .when(F.col("mds_census").isNull(), "missing_census")
         .when(F.col("mds_census") < 0, "negative_census")
         .when(neg_hours, "negative_hours"),
    )
    quarantine = df.where(F.col("dq_reason").isNotNull())
    good = df.where(F.col("dq_reason").isNull()).drop("dq_reason")

    # exact duplicate facility-days: keep the row with the most reported hours
    w = Window.partitionBy("ccn", "work_date").orderBy(F.desc(sum_cols(hour_cols)))
    ranked = good.withColumn("_rn", F.row_number().over(w))
    dupes = ranked.where("_rn > 1").count()
    good = ranked.where("_rn = 1").drop("_rn")

    # Role totals use the CMS Care Compare definitions:
    #   RN  = RN director of nursing + RN admin + RN;  LPN = LPN admin + LPN;  Aide = CNA + NA in training + med aide
    def role(prefix_cols: list[str], suffix: str = "") -> F.Column:
        return sum_cols([f"{c}{suffix}" for c in prefix_cols])

    rn = ["hrs_rndon", "hrs_rnadmin", "hrs_rn"]
    lpn = ["hrs_lpnadmin", "hrs_lpn"]
    aide = ["hrs_cna", "hrs_natrn", "hrs_medaide"]
    good = (
        good.withColumn("rn_hrs", role(rn)).withColumn("lpn_hrs", role(lpn)).withColumn("aide_hrs", role(aide))
        .withColumn("rn_emp_hrs", role(rn, "_emp")).withColumn("rn_ctr_hrs", role(rn, "_ctr"))
        .withColumn("lpn_emp_hrs", role(lpn, "_emp")).withColumn("lpn_ctr_hrs", role(lpn, "_ctr"))
        .withColumn("aide_emp_hrs", role(aide, "_emp")).withColumn("aide_ctr_hrs", role(aide, "_ctr"))
        .withColumn("direct_care_rn_hrs", F.coalesce(F.col("hrs_rn"), F.lit(0.0)))
        .withColumn("total_nurse_hrs", F.col("rn_hrs") + F.col("lpn_hrs") + F.col("aide_hrs"))
        .withColumn("total_emp_hrs", F.col("rn_emp_hrs") + F.col("lpn_emp_hrs") + F.col("aide_emp_hrs"))
        .withColumn("total_ctr_hrs", F.col("rn_ctr_hrs") + F.col("lpn_ctr_hrs") + F.col("aide_ctr_hrs"))
        .withColumn("month", F.date_format("work_date", "yyyy-MM"))
        .withColumn("day_of_week", F.date_format("work_date", "EEE"))
        .withColumn("is_weekend", F.dayofweek("work_date").isin(1, 7))
        # outlier flags are kept (not deleted) so analysts can decide; metrics exclude flagged rows
        .withColumn("flag_zero_census", F.col("mds_census") == 0)
        .withColumn("flag_hprd_outlier", safe_div(F.col("total_nurse_hrs"), F.col("mds_census")) > 24)
        .withColumn("flag_no_staff_hours", F.col("total_nurse_hrs") == 0)
        .withColumn("flag_emp_ctr_mismatch", F.abs(F.col("total_emp_hrs") + F.col("total_ctr_hrs") - F.col("total_nurse_hrs")) > 1)
    )
    stats = {"rows_quarantined": quarantine.count(), "duplicate_facility_days_removed": dupes}
    return good, quarantine, stats


PROVIDER_COLS = {
    "CMS Certification Number (CCN)": "ccn",
    "Provider Name": "provider_name",
    "City/Town": "city",
    "State": "state",
    "County/Parish": "county_name",
    "ZIP Code": "zip_code",
    "Ownership Type": "ownership_type",
    "Provider Type": "provider_type",
    "Provider Resides in Hospital": "resides_in_hospital",
    "Continuing Care Retirement Community": "is_ccrc",
    "Special Focus Status": "special_focus_status",
    "Abuse Icon": "abuse_icon",
    "Provider Changed Ownership in Last 12 Months": "changed_ownership_12m",
    "Affiliated Entity Name": "affiliated_entity",
    "Latitude": "latitude",
    "Longitude": "longitude",
    "Processing Date": "processing_date",
}
PROVIDER_NUMERIC = {
    "Number of Certified Beds": "certified_beds",
    "Average Number of Residents per Day": "avg_residents_per_day",
    "Overall Rating": "overall_rating",
    "Health Inspection Rating": "health_inspection_rating",
    "QM Rating": "qm_rating",
    "Staffing Rating": "staffing_rating",
    "Reported Nurse Aide Staffing Hours per Resident per Day": "reported_aide_hprd",
    "Reported LPN Staffing Hours per Resident per Day": "reported_lpn_hprd",
    "Reported RN Staffing Hours per Resident per Day": "reported_rn_hprd",
    "Reported Total Nurse Staffing Hours per Resident per Day": "reported_total_hprd",
    "Total number of nurse staff hours per resident per day on the weekend": "reported_weekend_total_hprd",
    "Registered Nurse hours per resident per day on the weekend": "reported_weekend_rn_hprd",
    "Total nursing staff turnover": "nursing_turnover_pct",
    "Registered Nurse turnover": "rn_turnover_pct",
    "Number of administrators who have left the nursing home": "administrators_left",
    "Nursing Case-Mix Index": "nursing_case_mix_index",
    "Case-Mix Total Nurse Staffing Hours per Resident per Day": "case_mix_expected_total_hprd",
    "Adjusted Total Nurse Staffing Hours per Resident per Day": "adjusted_total_hprd",
    "Number of Substantiated Complaints": "substantiated_complaints",
    "Number of Facility Reported Incidents": "facility_reported_incidents",
    "Number of Fines": "number_of_fines",
    "Total Amount of Fines in Dollars": "fines_total_usd",
    "Total Number of Penalties": "total_penalties",
}


def silver_provider_info(raw: DataFrame) -> DataFrame:
    sel = []
    for src, dst in PROVIDER_COLS.items():
        if src in raw.columns:
            sel.append((ccn(src) if dst == "ccn" else F.trim(F.col(f"`{src}`"))).alias(dst))
    for src, dst in PROVIDER_NUMERIC.items():
        if src in raw.columns:
            sel.append(num(src).alias(dst))
    df = raw.select(*sel).dropDuplicates(["ccn"])
    return (df.withColumn("ownership_group", ownership_group("ownership_type"))
              .withColumn("latitude", F.col("latitude").cast("double"))
              .withColumn("longitude", F.col("longitude").cast("double"))
              .withColumn("occupancy_rate", safe_div(F.col("avg_residents_per_day"), F.col("certified_beds"))))


def silver_vbp(raw: DataFrame) -> DataFrame:
    cols = {
        "SNF VBP Program Ranking": "vbp_rank",
        "Baseline Period: FY 2019 Risk-Standardized Readmission Rate": "readmit_rate_fy2019",
        "Performance Period: FY 2022 Risk-Standardized Readmission Rate": "readmit_rate_fy2022",
        "Achievement Score": "vbp_achievement_score",
        "Improvement Score": "vbp_improvement_score",
        "Performance Score": "vbp_performance_score",
        "Incentive Payment Multiplier": "vbp_incentive_multiplier",
    }
    return raw.select(ccn("CMS Certification Number (CCN)").alias("ccn"),
                      *[num(s).alias(d) for s, d in cols.items() if s in raw.columns]).dropDuplicates(["ccn"])


def silver_state_averages(raw: DataFrame) -> DataFrame:
    cols = {
        "Average Number of Residents per Day": "avg_residents_per_day",
        "Reported RN Staffing Hours per Resident per Day": "reported_rn_hprd",
        "Reported Total Nurse Staffing Hours per Resident per Day": "reported_total_hprd",
        "Total number of nurse staff hours per resident per day on the weekend": "reported_weekend_total_hprd",
        "Total nursing staff turnover": "nursing_turnover_pct",
        "Registered Nurse turnover": "rn_turnover_pct",
        "Percentage of short stay residents who were rehospitalized after a nursing home admission": "short_stay_rehospitalized_pct",
        "Percentage of short stay residents who had an outpatient emergency department visit": "short_stay_ed_visit_pct",
        "Number of hospitalizations per 1000 long-stay resident days": "long_stay_hosp_per_1000_days",
    }
    return raw.select(F.upper(F.trim(F.col("`State or Nation`"))).alias("state"),
                      *[num(s).alias(d) for s, d in cols.items() if s in raw.columns])


def silver_quality_claims(raw: DataFrame) -> DataFrame:
    """Long-format claims-based quality measures (521 rehospitalisation, 522 ED visit, 551/552 long-stay)."""
    return raw.select(
        ccn("CMS Certification Number (CCN)").alias("ccn"),
        F.trim(F.col("`Measure Code`")).alias("measure_code"),
        F.trim(F.col("`Measure Description`")).alias("measure_description"),
        F.trim(F.col("`Resident type`")).alias("resident_type"),
        num("Adjusted Score").alias("adjusted_score"),
        num("Observed Score").alias("observed_score"),
        num("Expected Score").alias("expected_score"),
        F.trim(F.col("`Measure Period`")).alias("measure_period"),
    )


# ============================================================================ GOLD
def gold_dim_facility(provider: DataFrame, vbp: DataFrame | None, claims: DataFrame | None) -> DataFrame:
    dim = provider
    if vbp is not None:
        dim = dim.join(vbp, "ccn", "left")
    if claims is not None:
        piv = (claims.where(F.col("measure_code").isin("521", "522", "551", "552"))
               .groupBy("ccn").pivot("measure_code", ["521", "522", "551", "552"]).agg(F.first("adjusted_score"))
               .withColumnRenamed("521", "short_stay_rehospitalized_pct")
               .withColumnRenamed("522", "short_stay_ed_visit_pct")
               .withColumnRenamed("551", "long_stay_hosp_per_1000_days")
               .withColumnRenamed("552", "long_stay_ed_per_1000_days"))
        dim = dim.join(piv, "ccn", "left")
    return dim.withColumn(
        "facility_size",
        F.when(F.col("certified_beds") < 50, "Small (<50 beds)")
         .when(F.col("certified_beds") < 100, "Medium (50-99)")
         .when(F.col("certified_beds") < 200, "Large (100-199)")
         .otherwise("Very large (200+)"),
    ).withColumn(
        "occupancy_band",
        F.when(F.col("occupancy_rate") < 0.6, "<60%")
         .when(F.col("occupancy_rate") < 0.7, "60-70%")
         .when(F.col("occupancy_rate") < 0.8, "70-80%")
         .when(F.col("occupancy_rate") < 0.9, "80-90%")
         .otherwise("90%+"),
    )


def gold_fact_facility_day(pbj: DataFrame, dim: DataFrame) -> DataFrame:
    beds = dim.select("ccn", "certified_beds", "ownership_group", "ownership_type")
    f = pbj.join(beds, "ccn", "left")
    return (
        f.withColumn("total_hprd", safe_div(F.col("total_nurse_hrs"), F.col("mds_census")))
         .withColumn("rn_hprd", safe_div(F.col("rn_hrs"), F.col("mds_census")))
         .withColumn("lpn_hprd", safe_div(F.col("lpn_hrs"), F.col("mds_census")))
         .withColumn("aide_hprd", safe_div(F.col("aide_hrs"), F.col("mds_census")))
         # "nurse-to-patient ratio": residents per nursing staff member on duty at an average moment
         # (hours / 24 = average number of staff on the floor at any time)
         .withColumn("residents_per_nurse_on_duty", safe_div(F.col("mds_census") * 24, F.col("total_nurse_hrs")))
         .withColumn("residents_per_licensed_nurse", safe_div(F.col("mds_census") * 24, F.col("rn_hrs") + F.col("lpn_hrs")))
         .withColumn("contract_hrs_pct", safe_div(F.col("total_ctr_hrs"), F.col("total_nurse_hrs")))
         .withColumn("occupancy_rate", safe_div(F.col("mds_census"), F.col("certified_beds")))
         .withColumn("below_fed_min_total", F.col("total_hprd") < FED_MIN_TOTAL_HPRD)
         .withColumn("below_fed_min_rn", F.col("rn_hprd") < FED_MIN_RN_HPRD)
         .withColumn("zero_rn_day", F.col("rn_hrs") == 0)
         .withColumn("is_valid_for_metrics", ~(F.col("flag_zero_census") | F.col("flag_hprd_outlier")))
    )


def _weighted(df: DataFrame, keys: list[str]) -> DataFrame:
    """Ratios are computed as SUM(hours)/SUM(census) - never an average of daily ratios."""
    v = df.where("is_valid_for_metrics")
    return v.groupBy(*keys).agg(
        F.countDistinct("ccn").alias("facilities"),
        F.count("*").alias("facility_days"),
        F.sum("mds_census").alias("resident_days"),
        F.round(F.avg("mds_census"), 1).alias("avg_daily_census"),
        F.round(F.sum("total_nurse_hrs"), 0).alias("total_nurse_hours"),
        F.round(F.sum("rn_hrs"), 0).alias("rn_hours"),
        F.round(F.sum("lpn_hrs"), 0).alias("lpn_hours"),
        F.round(F.sum("aide_hrs"), 0).alias("aide_hours"),
        F.round(F.sum("total_ctr_hrs"), 0).alias("contract_hours"),
        F.round(F.sum("total_nurse_hrs") / F.sum("mds_census"), 3).alias("total_hprd"),
        F.round(F.sum("rn_hrs") / F.sum("mds_census"), 3).alias("rn_hprd"),
        F.round(F.sum("aide_hrs") / F.sum("mds_census"), 3).alias("aide_hprd"),
        F.round(F.sum("mds_census") * 24 / F.sum("total_nurse_hrs"), 2).alias("residents_per_nurse_on_duty"),
        F.round(F.sum("total_ctr_hrs") / F.sum("total_nurse_hrs"), 4).alias("contract_hrs_pct"),
        F.round(F.avg(F.col("below_fed_min_total").cast("int")), 4).alias("pct_days_below_fed_min"),
        F.round(F.avg(F.col("zero_rn_day").cast("int")), 4).alias("pct_days_zero_rn"),
        F.round(F.sum(F.when(F.col("certified_beds").isNotNull(), F.col("mds_census"))) / F.sum("certified_beds"), 4).alias("occupancy_rate"),
    )


def gold_marts(fact: DataFrame, dim: DataFrame) -> dict[str, DataFrame]:
    fac_q = _weighted(fact, ["ccn", "cy_qtr"])
    weekend = (fact.where("is_valid_for_metrics").groupBy("ccn", "cy_qtr")
               .agg((F.sum(F.when(F.col("is_weekend"), F.col("total_nurse_hrs"))) /
                     F.sum(F.when(F.col("is_weekend"), F.col("mds_census")))).alias("weekend_hprd"),
                    (F.sum(F.when(~F.col("is_weekend"), F.col("total_nurse_hrs"))) /
                     F.sum(F.when(~F.col("is_weekend"), F.col("mds_census")))).alias("weekday_hprd")))
    fac_q = (fac_q.join(weekend, ["ccn", "cy_qtr"], "left")
             .withColumn("weekend_drop_pct", F.round(1 - F.col("weekend_hprd") / F.col("weekday_hprd"), 4))
             .join(dim.select("ccn", "provider_name", "city", "state", "ownership_type", "ownership_group",
                              "certified_beds", "overall_rating", "staffing_rating", "nursing_turnover_pct",
                              "readmit_rate_fy2022", "facility_size"), "ccn", "left")
             # staffing adequacy vs. patient load: actual hours vs. the hours the federal minimum would require
             .withColumn("staffing_gap_hprd", F.round(F.col("total_hprd") - F.lit(FED_MIN_TOTAL_HPRD), 3)))

    return {
        "agg_facility_quarter": fac_q,
        "agg_facility_month": _weighted(fact, ["ccn", "state", "month"]),
        "agg_state_month": _weighted(fact, ["state", "month"]),
        "agg_state_ownership": _weighted(fact, ["state", "ownership_group"]),
        "agg_national_day": _weighted(fact, ["work_date", "day_of_week", "is_weekend"]),
        "agg_state_quarter": _weighted(fact, ["state", "cy_qtr"]),
    }


def gold_facility_profile_metrics(dim: DataFrame) -> dict[str, DataFrame]:
    """Metrics that come straight from CMS Provider Info (no PBJ needed) - used to answer the business questions."""
    d = dim.where(F.col("reported_total_hprd") >= 1)  # under 1 hour per resident per day is not plausible (incomplete PBJ submission)
    by_state_type = d.groupBy("state", "ownership_group").agg(
        F.count("*").alias("facilities"),
        F.round(F.avg("reported_total_hprd"), 3).alias("avg_total_hprd"),
        F.round(F.avg("reported_rn_hprd"), 3).alias("avg_rn_hprd"),
        F.round(F.avg("nursing_turnover_pct"), 1).alias("avg_nursing_turnover_pct"),
        F.round(F.avg("occupancy_rate"), 4).alias("avg_occupancy_rate"),
        F.round(F.avg("readmit_rate_fy2022"), 4).alias("avg_readmit_rate"),
    )
    by_occupancy = d.groupBy("occupancy_band").agg(
        F.count("*").alias("facilities"),
        F.round(F.avg("reported_total_hprd"), 3).alias("avg_total_hprd"),
        F.round(F.avg("reported_rn_hprd"), 3).alias("avg_rn_hprd"),
        F.round(F.avg("readmit_rate_fy2022"), 4).alias("avg_readmit_rate"),
    )
    staffing_quintile = d.withColumn("staffing_quintile", F.ntile(5).over(Window.orderBy("reported_total_hprd")))
    by_quintile = staffing_quintile.groupBy("staffing_quintile").agg(
        F.count("*").alias("facilities"),
        F.round(F.min("reported_total_hprd"), 2).alias("min_hprd"),
        F.round(F.max("reported_total_hprd"), 2).alias("max_hprd"),
        F.round(F.avg("readmit_rate_fy2022"), 4).alias("avg_readmit_rate"),
        F.round(F.avg("short_stay_rehospitalized_pct"), 2).alias("avg_short_stay_rehosp_pct") if "short_stay_rehospitalized_pct" in d.columns else F.lit(None).cast("double").alias("avg_short_stay_rehosp_pct"),
        F.round(F.avg("overall_rating"), 2).alias("avg_overall_rating"),
        F.round(F.avg("nursing_turnover_pct"), 1).alias("avg_nursing_turnover_pct"),
    )
    return {"profile_state_ownership": by_state_type, "profile_occupancy_band": by_occupancy,
            "profile_staffing_quintile": by_quintile}
