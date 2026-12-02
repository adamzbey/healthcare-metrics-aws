-- QUESTION 3 - Average staffing levels by state and facility type (ownership) - Provider Info, all US nursing homes
SELECT state, ownership_group, facilities,
       avg_total_hprd, avg_rn_hprd, avg_nursing_turnover_pct,
       ROUND(avg_occupancy_rate * 100, 1) AS avg_occupancy_pct
FROM hm_gold.profile_state_ownership
WHERE facilities >= 5
ORDER BY state, ownership_group;
