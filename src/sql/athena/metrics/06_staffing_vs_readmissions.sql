-- QUALITY - Staffing level vs. 30-day readmission rate (Provider Info staffing + SNF VBP readmission rate)
-- Facilities split into 5 equal groups (quintiles) from least to most staffed.
SELECT staffing_quintile,
       facilities,
       min_hprd,
       max_hprd,
       ROUND(avg_readmit_rate * 100, 2) AS avg_readmit_pct,
       avg_short_stay_rehosp_pct,
       avg_overall_rating,
       avg_nursing_turnover_pct
FROM hm_gold.profile_staffing_quintile
ORDER BY staffing_quintile;
