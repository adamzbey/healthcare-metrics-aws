-- METRIC 5 - Facilities with the lowest staffing compared with patient load (PBJ)
-- Only homes with 30+ residents a day (tiny homes would dominate) and a quarterly HPRD of at least 1
-- (below that the PBJ submission is incomplete, e.g. 0.004 HPRD, not a real staffing level).
SELECT ccn, provider_name, city, state, ownership_type,
       avg_daily_census,
       total_hprd,
       rn_hprd,
       residents_per_nurse_on_duty,
       staffing_gap_hprd,
       ROUND(pct_days_below_fed_min * 100, 1) AS pct_days_below_fed_min,
       ROUND(contract_hrs_pct * 100, 1)       AS contract_pct,
       overall_rating
FROM hm_gold.agg_facility_quarter
WHERE avg_daily_census >= 30 AND total_hprd >= 1
ORDER BY total_hprd ASC
LIMIT 25;
