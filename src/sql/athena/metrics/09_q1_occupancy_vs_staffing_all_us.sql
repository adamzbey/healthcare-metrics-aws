-- QUESTION 1 - Staffing vs. occupancy across ALL US nursing homes (Provider Info)
SELECT occupancy_band, facilities, avg_total_hprd, avg_rn_hprd,
       ROUND(avg_readmit_rate * 100, 2) AS avg_readmit_pct
FROM hm_gold.profile_occupancy_band
ORDER BY CASE occupancy_band WHEN '<60%' THEN 1 WHEN '60-70%' THEN 2 WHEN '70-80%' THEN 3 WHEN '80-90%' THEN 4 ELSE 5 END;
