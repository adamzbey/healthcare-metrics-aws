"""
Healthcare Metrics dashboard (Streamlit).

DATA_SOURCE=athena  -> queries the gold tables in AWS Athena (how it runs on ECS Fargate)
DATA_SOURCE=local   -> reads the gold Parquet folders directly with DuckDB (LAKE_ROOT=<folder>)

Run locally:  DATA_SOURCE=local LAKE_ROOT=./local_lake streamlit run dashboard/app.py
"""
from __future__ import annotations

import os
import time

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

SOURCE = os.environ.get("DATA_SOURCE", "local")
LAKE = os.environ.get("LAKE_ROOT", "./local_lake")
DB = os.environ.get("ATHENA_DB", "hm_gold")
WG = os.environ.get("ATHENA_WORKGROUP", "hm-workgroup")
SAMPLE_BANNER = os.environ.get("SAMPLE_PBJ", "0") == "1"

FED_MIN = 3.48
BLUE, ORANGE, AQUA, GRAY = "#257de0", "#f47230", "#00b894", "#9c9c9c"
SEQ_BLUE = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]

st.set_page_config(page_title="Nursing Home Staffing & Quality", layout="wide")


# ----------------------------------------------------------------------------- data access
@st.cache_resource
def _duck():
    import duckdb
    con = duckdb.connect()
    for t in sorted(os.listdir(os.path.join(LAKE, "gold"))):
        con.execute(f"CREATE VIEW {t} AS SELECT * FROM read_parquet('{LAKE}/gold/{t}/**/*.parquet', hive_partitioning=true)")
    return con


@st.cache_data(ttl=3600, show_spinner=False)
def q(sql: str) -> pd.DataFrame:
    if SOURCE == "local":
        return _duck().execute(sql.replace("{db}.", "")).fetchdf()
    import boto3
    ath = boto3.client("athena")
    qid = ath.start_query_execution(QueryString=sql.replace("{db}", DB), WorkGroup=WG)["QueryExecutionId"]
    while True:
        s = ath.get_query_execution(QueryExecutionId=qid)["QueryExecution"]["Status"]
        if s["State"] in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(0.5)
    if s["State"] != "SUCCEEDED":
        raise RuntimeError(s.get("StateChangeReason", s["State"]))
    rows, cols, token = [], None, None
    while True:
        kw = {"QueryExecutionId": qid, "MaxResults": 1000, **({"NextToken": token} if token else {})}
        page = ath.get_query_results(**kw)
        data = page["ResultSet"]["Rows"]
        if cols is None:
            cols = [c.get("VarCharValue") for c in data[0]["Data"]]; data = data[1:]
        rows += [[c.get("VarCharValue") for c in r["Data"]] for r in data]
        token = page.get("NextToken")
        if not token:
            break
    df = pd.DataFrame(rows, columns=cols)
    return df.apply(lambda s: pd.to_numeric(s, errors="ignore"))


def style(fig: go.Figure, h: int = 380) -> go.Figure:
    fig.update_layout(height=h, margin=dict(l=8, r=8, t=36, b=8), plot_bgcolor="rgba(0,0,0,0)",
                      paper_bgcolor="rgba(0,0,0,0)", font=dict(size=13), legend_title_text="",
                      hoverlabel=dict(font_size=13))
    fig.update_xaxes(showgrid=False, linecolor="rgba(128,128,128,.4)")
    fig.update_yaxes(gridcolor="rgba(128,128,128,.18)", zeroline=False)
    fig.update_traces(selector=dict(type="bar"), marker_line_width=0)
    return fig


# ----------------------------------------------------------------------------- header + filters
st.title("Nursing Home Staffing & Quality")
st.caption("CMS Payroll-Based Journal daily staffing (Q2 2024) joined to CMS Provider Information and SNF VBP readmission rates. "
           "HPRD = nursing hours per resident per day. Federal minimum (2024 rule) = 3.48 HPRD.")
if SAMPLE_BANNER:
    st.warning("Daily staffing tabs are showing the SAMPLE PBJ file used for local testing. "
               "Provider/quality tabs use the real CMS files.", icon="⚠️")

@st.cache_data(ttl=3600)
def gold_tables() -> list[str]:
    if SOURCE == "local":
        return sorted(os.listdir(os.path.join(LAKE, "gold")))
    import boto3
    pages = boto3.client("glue").get_paginator("get_tables").paginate(DatabaseName=DB)
    return [t["Name"] for p in pages for t in p["TableList"]]


has_pbj = "agg_state_quarter" in gold_tables()
states = q("SELECT DISTINCT state FROM {db}.dim_facility WHERE state IS NOT NULL ORDER BY 1")["state"].tolist()
c1, c2 = st.columns([1, 3])
state = c1.selectbox("State", ["All states"] + states)
where_state = "" if state == "All states" else f"AND state = '{state}'"

tabs = st.tabs(["Overview", "Staffing", "Facilities", "Quality", "Operations", "The 4 questions"])

# ----------------------------------------------------------------------------- overview
with tabs[0]:
    k = q(f"""SELECT COUNT(*) n, AVG(reported_total_hprd) hprd, AVG(occupancy_rate) occ,
                     AVG(nursing_turnover_pct) turn, AVG(readmit_rate_fy2022) readm
              FROM {{db}}.dim_facility WHERE reported_total_hprd >= 1 {where_state}""").iloc[0]
    a, b, c, d, e = st.columns(5)
    a.metric("Nursing homes", f"{int(k.n):,}")
    b.metric("Avg nurse hours / resident / day", f"{k.hprd:.2f}", f"{k.hprd - FED_MIN:+.2f} vs 3.48 minimum")
    c.metric("Avg occupancy", f"{k.occ:.0%}")
    d.metric("Avg nursing staff turnover", f"{k.turn:.0f}%")
    e.metric("Avg 30-day readmission", f"{k.readm:.1%}")
    if has_pbj:
        p = q(f"""SELECT SUM(total_nurse_hours) hrs, SUM(contract_hours) ctr, SUM(resident_days) rd,
                         SUM(pct_days_below_fed_min * facility_days) / SUM(facility_days) below
                  FROM {{db}}.agg_state_quarter WHERE 1=1 {where_state}""").iloc[0]
        a, b, c, d = st.columns(4)
        a.metric("Nursing hours worked (Q2 2024)", f"{p.hrs/1e6:,.1f} M")
        b.metric("Residents per nursing staff on duty", f"{p.rd*24/p.hrs:.1f}")
        c.metric("Hours from contract/agency staff", f"{p.ctr/p.hrs:.1%}")
        d.metric("Facility-days below 3.48 HPRD", f"{p.below:.0%}")
    m = q("SELECT state, AVG(reported_total_hprd) hprd, COUNT(*) n FROM {db}.dim_facility WHERE reported_total_hprd >= 1 GROUP BY state")
    fig = px.choropleth(m, locations="state", locationmode="USA-states", color="hprd", scope="usa",
                        color_continuous_scale=SEQ_BLUE, labels={"hprd": "Avg HPRD"},
                        hover_data={"n": ":,", "hprd": ":.2f"}, title="Average nurse staffing hours per resident per day, by state")
    st.plotly_chart(style(fig, 440), use_container_width=True)

# ----------------------------------------------------------------------------- staffing
with tabs[1]:
    if not has_pbj:
        st.info("Daily PBJ tables not loaded yet.")
    else:
        s = q("SELECT * FROM {db}.agg_state_quarter ORDER BY total_hprd DESC")
        fig = px.bar(s, x="state", y="total_hprd", color_discrete_sequence=[BLUE],
                     hover_data={"residents_per_nurse_on_duty": ":.1f", "rn_hprd": ":.2f", "facilities": True},
                     labels={"total_hprd": "Nurse hours per resident per day", "state": ""},
                     title="Nurse-to-patient ratio by state (hours per resident per day)")
        fig.add_hline(y=FED_MIN, line_dash="dot", line_color=GRAY, annotation_text="federal minimum 3.48")
        st.plotly_chart(style(fig), use_container_width=True)
        mo = q(f"SELECT month, SUM(total_nurse_hours) AS nurse_hours, SUM(rn_hours) AS rn, SUM(lpn_hours) AS lpn, SUM(aide_hours) AS aide FROM {{db}}.agg_state_month WHERE 1=1 {where_state} GROUP BY month ORDER BY month")
        long = mo.melt(id_vars="month", value_vars=["rn", "lpn", "aide"], var_name="role", value_name="hours")
        long["role"] = long["role"].map({"rn": "Registered nurses", "lpn": "Licensed practical nurses", "aide": "Nurse aides"})
        fig = px.bar(long, x="month", y="hours", color="role", color_discrete_sequence=[BLUE, ORANGE, AQUA],
                     title=f"Total nursing hours by month and role ({state})", labels={"hours": "Hours", "month": ""})
        fig.update_layout(bargap=0.35)
        st.plotly_chart(style(fig), use_container_width=True)

# ----------------------------------------------------------------------------- facilities
with tabs[2]:
    occ = q("SELECT * FROM {db}.profile_occupancy_band")
    order = ["<60%", "60-70%", "70-80%", "80-90%", "90%+"]
    fig = px.bar(occ, x="occupancy_band", y="avg_total_hprd", category_orders={"occupancy_band": order},
                 color_discrete_sequence=[BLUE], hover_data={"facilities": ":,"},
                 labels={"occupancy_band": "Occupancy (residents / certified beds)", "avg_total_hprd": "Avg nurse HPRD"},
                 title="Staffing vs. occupancy - all US nursing homes")
    st.plotly_chart(style(fig, 340), use_container_width=True)
    if has_pbj:
        st.subheader("Lowest staffing compared with patient load (30+ residents a day)")
        low = q(f"""SELECT provider_name, city, state, ownership_type, ROUND(avg_daily_census,0) residents,
                           total_hprd, residents_per_nurse_on_duty, ROUND(pct_days_below_fed_min*100,0) pct_days_below_min,
                           ROUND(contract_hrs_pct*100,1) contract_pct, overall_rating
                    FROM {{db}}.agg_facility_quarter WHERE avg_daily_census >= 30 AND total_hprd >= 1 {where_state}
                    ORDER BY total_hprd LIMIT 15""")
        st.dataframe(low, use_container_width=True, hide_index=True)
        top = q(f"""SELECT provider_name, state, SUM(resident_days) resident_days FROM {{db}}.agg_facility_quarter
                    WHERE 1=1 {where_state} GROUP BY provider_name, state ORDER BY 3 DESC LIMIT 10""")
        fig = px.bar(top.sort_values("resident_days"), x="resident_days", y="provider_name", orientation="h",
                     color_discrete_sequence=[BLUE], labels={"resident_days": "Resident-days in Q2 2024", "provider_name": ""},
                     title="Top 10 facilities by patient volume (resident-days)")
        st.plotly_chart(style(fig, 420), use_container_width=True)

# ----------------------------------------------------------------------------- quality
with tabs[3]:
    qu = q("SELECT * FROM {db}.profile_staffing_quintile ORDER BY staffing_quintile")
    qu["group"] = qu.apply(lambda r: f"Q{int(r.staffing_quintile)}: {r.min_hprd:.2f}-{r.max_hprd:.2f}", axis=1)
    a, b = st.columns(2)
    qu["readmit_pct"] = qu["avg_readmit_rate"] * 100
    # dot plot, not bars: the differences are tenths of a point, and a bar must start at zero
    fig = px.line(qu, x="group", y="readmit_pct", markers=True, color_discrete_sequence=[BLUE],
                  labels={"group": "Staffing quintile (HPRD range)", "readmit_pct": "30-day readmission %"},
                  title="Readmission rate by staffing level")
    fig.update_traces(line_width=2, marker_size=10)
    a.plotly_chart(style(fig, 360), use_container_width=True)
    fig = px.bar(qu, x="group", y="avg_overall_rating", color_discrete_sequence=[BLUE],
                 labels={"group": "Staffing quintile (HPRD range)", "avg_overall_rating": "Avg overall star rating"},
                 title="Star rating by staffing level")
    b.plotly_chart(style(fig, 360), use_container_width=True)
    corr = q("""SELECT ROUND(CORR(reported_total_hprd, readmit_rate_fy2022),3) staffing_vs_readmission,
                       ROUND(CORR(nursing_turnover_pct, readmit_rate_fy2022),3) turnover_vs_readmission,
                       ROUND(CORR(reported_total_hprd, overall_rating),3) staffing_vs_star_rating
                FROM {db}.dim_facility WHERE reported_total_hprd >= 1 AND readmit_rate_fy2022 IS NOT NULL""")
    st.caption("Correlation coefficients (-1 to +1; near 0 = weak):")
    st.dataframe(corr, hide_index=True)

# ----------------------------------------------------------------------------- operations
with tabs[4]:
    t = q("""SELECT state, ROUND(SUM(avg_nursing_turnover_pct*facilities)/SUM(facilities),1) turnover
             FROM {db}.profile_state_ownership WHERE avg_nursing_turnover_pct IS NOT NULL GROUP BY state ORDER BY 2 DESC""")
    fig = px.bar(t, x="state", y="turnover", color_discrete_sequence=[BLUE],
                 labels={"turnover": "Nursing staff turnover %", "state": ""}, title="Nursing staff turnover (attrition) by state")
    st.plotly_chart(style(fig, 340), use_container_width=True)
    if has_pbj:
        a, b = st.columns(2)
        c = q("SELECT state, contract_hrs_pct*100 contract_pct FROM {db}.agg_state_quarter ORDER BY 2 DESC")
        fig = px.bar(c.head(15), x="state", y="contract_pct", color_discrete_sequence=[ORANGE],
                     labels={"contract_pct": "% of hours from contract staff", "state": ""}, title="Contract vs. permanent staff - top 15 states")
        a.plotly_chart(style(fig, 340), use_container_width=True)
        d = q("SELECT work_date, day_of_week, is_weekend, total_hprd FROM {db}.agg_national_day ORDER BY work_date")
        d["day type"] = d["is_weekend"].astype(str).str.lower().map({"true": "Weekend", "false": "Weekday"})  # Athena returns "true"/"false" text; duckdb returns bools
        fig = px.scatter(d, x="work_date", y="total_hprd", color="day type", color_discrete_sequence=[BLUE, ORANGE],
                         labels={"total_hprd": "Nurse HPRD", "work_date": ""}, title="Daily staffing - weekends dip")
        fig.update_traces(marker_size=8)
        b.plotly_chart(style(fig, 340), use_container_width=True)

# ----------------------------------------------------------------------------- the 4 questions
with tabs[5]:
    so = q(f"SELECT * FROM {{db}}.profile_state_ownership WHERE facilities >= 5 {where_state} ORDER BY state, ownership_group")
    st.markdown("**1. Staffing vs. occupancy.** See *Facilities*: fuller homes do not staff up proportionally; "
                "homes under 60% occupancy have the most hours per resident.")
    st.markdown("**2. Highest overtime.** PBJ has no per-nurse or shift data, so true overtime can't be measured. "
                "Proxy below: homes most often under the federal minimum, then most reliant on agency staff.")
    if has_pbj:
        ot = q(f"""SELECT provider_name, state, ROUND(avg_daily_census,0) residents, total_hprd,
                          ROUND(pct_days_below_fed_min*100,0) pct_days_below_min, ROUND(contract_hrs_pct*100,1) contract_pct
                   FROM {{db}}.agg_facility_quarter WHERE avg_daily_census >= 30 AND total_hprd >= 1 {where_state}
                   ORDER BY pct_days_below_fed_min DESC, contract_hrs_pct DESC LIMIT 10""")
        st.dataframe(ot, hide_index=True, use_container_width=True)
    st.markdown("**3. Average staffing by state and facility type** (ownership):")
    so["w"] = so["avg_total_hprd"] * so["facilities"]
    by_type = so.groupby("ownership_group", as_index=False)[["w", "facilities"]].sum()
    by_type["avg_total_hprd"] = by_type["w"] / by_type["facilities"]
    fig = px.bar(by_type, x="ownership_group", y="avg_total_hprd", color_discrete_sequence=[BLUE],
                 labels={"ownership_group": "", "avg_total_hprd": "Avg nurse HPRD"})
    st.plotly_chart(style(fig, 300), use_container_width=True)
    st.dataframe(so.drop(columns="w"), hide_index=True, use_container_width=True)
    st.markdown("**4. Length of stay over time.** None of the 16 files has admission/discharge dates, so length of stay "
                "can't be calculated. The daily census trend (Operations tab) is the closest available signal.")
