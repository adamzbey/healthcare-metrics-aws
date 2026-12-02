-- METRIC 1 - Nurse-to-patient ratio by state (PBJ, Q2 2024)
-- total_hprd = nursing hours per resident per day  (SUM(hours) / SUM(residents) - weighted, not an average of averages)
-- residents_per_nurse_on_duty = residents / average number of nursing staff on the floor at any moment
SELECT state,
       facilities,
       avg_daily_census,
       total_hprd,
       rn_hprd,
       aide_hprd,
       residents_per_nurse_on_duty,
       pct_days_below_fed_min
FROM hm_gold.agg_state_quarter
ORDER BY total_hprd DESC;
