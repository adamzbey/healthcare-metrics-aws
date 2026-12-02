"""Transformation tests on tiny hand-made data. Run: pytest -q tests"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src", "glue", "jobs"))
import hm_transforms as T  # noqa: E402


@pytest.fixture(scope="module")
def spark():
    from pyspark.sql import SparkSession
    s = SparkSession.builder.master("local[2]").config("spark.ui.enabled", "false").getOrCreate()
    s.sparkContext.setLogLevel("ERROR")
    yield s
    s.stop()


def pbj_row(provnum="15009", date="20240401", census="50", rn="40", cna="120", cna_ctr="20"):
    r = {c: "0" for c in T.PBJ_HOUR_COLS}
    r.update({"PROVNUM": provnum, "PROVNAME": "Test Home", "CITY": "OPP", "STATE": "al", "COUNTY_NAME": "X",
              "COUNTY_FIPS": "7", "CY_Qtr": "2024Q2", "WorkDate": date, "MDScensus": census,
              "Hrs_RN": rn, "Hrs_RN_emp": rn, "Hrs_CNA": cna, "Hrs_CNA_emp": str(float(cna) - float(cna_ctr)), "Hrs_CNA_ctr": cna_ctr})
    return r


def test_silver_pbj_cleans_and_derives(spark):
    rows = [pbj_row(), pbj_row(),                         # exact duplicate facility-day
            pbj_row(date="20240402", cna="-5"),           # negative hours -> quarantine
            pbj_row(date="bad"),                          # bad date -> quarantine
            pbj_row(date="20240406", census="NA")]        # missing census -> quarantine
    raw = spark.createDataFrame(rows)
    good, quarantine, stats = T.silver_pbj(raw)
    g = good.collect()
    assert len(g) == 1 and stats == {"rows_quarantined": 3, "duplicate_facility_days_removed": 1}
    r = g[0]
    assert r.ccn == "015009"           # leading zero restored
    assert r.state == "AL"
    assert r.total_nurse_hrs == 160 and r.total_ctr_hrs == 20 and r.rn_hrs == 40
    assert sorted(q.dq_reason for q in quarantine.collect()) == ["bad_work_date", "missing_census", "negative_hours"]


def test_gold_ratios_are_weighted(spark):
    # day 1: 10 residents, 40 h ; day 2: 30 residents, 90 h -> weighted HPRD = 130/40 = 3.25 (simple avg of days would be 3.5)
    raw = spark.createDataFrame([pbj_row(census="10", rn="0", cna="40", cna_ctr="0"),
                                 pbj_row(date="20240402", census="30", rn="0", cna="90", cna_ctr="0")])
    good, _, _ = T.silver_pbj(raw)
    dim = spark.createDataFrame([("015009", 50.0, "For profit", "For profit - Corporation")],
                                "ccn string, certified_beds double, ownership_group string, ownership_type string")
    fact = T.gold_fact_facility_day(good, dim)
    agg = T._weighted(fact, ["ccn"]).collect()[0]
    assert agg.total_hprd == 3.25
    assert agg.occupancy_rate == 0.4            # (10+30) / (50+50)
    assert agg.pct_days_below_fed_min == 0.5    # day 2 = 3.0 HPRD < 3.48
    assert agg.residents_per_nurse_on_duty == round(40 * 24 / 130, 2)
