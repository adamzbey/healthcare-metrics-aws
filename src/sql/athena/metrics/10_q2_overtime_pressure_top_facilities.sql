-- QUESTION 2 - "Highest overtime" facilities.
-- PBJ has no per-nurse rows or shift times, so true overtime (hours over 40 a week per person) cannot be measured.
-- Best available proxy: homes where the floor is chronically short (days below the federal 3.48 HPRD minimum)
-- AND they lean on agency staff - the two situations that drive overtime in practice.
SELECT ccn, provider_name, state,
       avg_daily_census,
       total_hprd,
       ROUND(pct_days_below_fed_min * 100, 1) AS pct_days_below_fed_min,
       ROUND(contract_hrs_pct * 100, 1)       AS contract_pct,
       ROUND(weekend_drop_pct * 100, 1)       AS weekend_drop_pct,
       nursing_turnover_pct
FROM hm_gold.agg_facility_quarter
WHERE avg_daily_census >= 30 AND total_hprd >= 1
ORDER BY pct_days_below_fed_min DESC, contract_hrs_pct DESC
LIMIT 25;
