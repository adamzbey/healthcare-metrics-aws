-- METRIC 3 - Permanent (employed) vs. temporary (contract / agency) staff, by state (PBJ)
-- Contract labour is the cost-pressure signal in this data: agency hours typically cost far more than employee hours.
SELECT state,
       facilities,
       total_nurse_hours,
       contract_hours,
       ROUND(contract_hrs_pct * 100, 1)                                     AS contract_pct,
       ROUND((total_nurse_hours - contract_hours) / NULLIF(contract_hours, 0), 1) AS employee_to_contract_ratio
FROM hm_gold.agg_state_quarter
ORDER BY contract_pct DESC;
