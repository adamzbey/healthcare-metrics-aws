-- QUALITY - Correlation coefficients (-1..+1) between staffing and outcomes, facility level (Provider Info + VBP)
SELECT COUNT(*)                                                         AS facilities,
       ROUND(CORR(reported_total_hprd, readmit_rate_fy2022), 3)         AS corr_total_hprd_vs_readmission,
       ROUND(CORR(reported_rn_hprd, readmit_rate_fy2022), 3)            AS corr_rn_hprd_vs_readmission,
       ROUND(CORR(nursing_turnover_pct, readmit_rate_fy2022), 3)        AS corr_turnover_vs_readmission,
       ROUND(CORR(reported_total_hprd, occupancy_rate), 3)              AS corr_total_hprd_vs_occupancy,
       ROUND(CORR(reported_total_hprd, overall_rating), 3)              AS corr_total_hprd_vs_star_rating
FROM hm_gold.dim_facility
WHERE reported_total_hprd >= 1 AND readmit_rate_fy2022 IS NOT NULL;
