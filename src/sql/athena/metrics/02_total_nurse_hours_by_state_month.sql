-- METRIC 2 - Total hours worked by nursing staff, by state and month (PBJ)
SELECT state,
       month,
       facilities,
       total_nurse_hours,
       rn_hours,
       lpn_hours,
       aide_hours,
       ROUND(total_nurse_hours / facilities, 0) AS hours_per_facility
FROM hm_gold.agg_state_month
ORDER BY state, month;
