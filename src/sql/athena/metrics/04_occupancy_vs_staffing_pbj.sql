-- METRIC 4 / QUESTION 1 - How does staffing change with occupancy? (PBJ facility-quarter + certified beds)
SELECT CASE WHEN occupancy_rate < 0.6 THEN '1: <60%'
            WHEN occupancy_rate < 0.7 THEN '2: 60-70%'
            WHEN occupancy_rate < 0.8 THEN '3: 70-80%'
            WHEN occupancy_rate < 0.9 THEN '4: 80-90%'
            ELSE '5: 90%+' END                        AS occupancy_band,
       COUNT(*)                                       AS facilities,
       ROUND(AVG(total_hprd), 2)                      AS avg_total_hprd,
       ROUND(AVG(rn_hprd), 2)                         AS avg_rn_hprd,
       ROUND(AVG(residents_per_nurse_on_duty), 1)     AS avg_residents_per_nurse,
       ROUND(AVG(pct_days_below_fed_min) * 100, 1)    AS avg_pct_days_below_fed_min
FROM hm_gold.agg_facility_quarter
WHERE occupancy_rate IS NOT NULL
GROUP BY 1
ORDER BY 1;
