-- OPERATIONAL - Nursing staff turnover (attrition) by state, Provider Info (12-month turnover %)
SELECT state,
       SUM(facilities)                                                        AS facilities,
       ROUND(SUM(avg_nursing_turnover_pct * facilities) / SUM(facilities), 1) AS avg_nursing_turnover_pct,
       ROUND(SUM(avg_total_hprd * facilities) / SUM(facilities), 2)           AS avg_total_hprd
FROM hm_gold.profile_state_ownership
WHERE avg_nursing_turnover_pct IS NOT NULL
GROUP BY state
ORDER BY avg_nursing_turnover_pct DESC;
