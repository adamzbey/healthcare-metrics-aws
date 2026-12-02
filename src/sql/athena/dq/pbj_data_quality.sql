-- Data-quality profile of the REAL PBJ file once it is in the silver layer (run in Athena, database hm_silver).
SELECT COUNT(*)                                                   AS facility_days,
       COUNT(DISTINCT ccn)                                        AS facilities,
       MIN(work_date)                                             AS first_day,
       MAX(work_date)                                             AS last_day,
       SUM(CASE WHEN flag_zero_census      THEN 1 ELSE 0 END)     AS zero_census_days,
       SUM(CASE WHEN flag_hprd_outlier     THEN 1 ELSE 0 END)     AS hprd_over_24_days,
       SUM(CASE WHEN flag_no_staff_hours   THEN 1 ELSE 0 END)     AS no_staff_hours_days,
       SUM(CASE WHEN flag_emp_ctr_mismatch THEN 1 ELSE 0 END)     AS emp_plus_ctr_not_equal_total,
       SUM(CASE WHEN rn_hrs = 0            THEN 1 ELSE 0 END)     AS zero_rn_days,
       ROUND(AVG(mds_census), 1)                                  AS avg_census,
       ROUND(SUM(total_nurse_hrs) / SUM(mds_census), 3)           AS overall_hprd
FROM hm_silver.pbj_daily_nurse_staffing;

-- Rows set aside by the cleaning rules, by reason:
-- SELECT dq_reason, COUNT(*) FROM hm_silver.pbj_quarantine GROUP BY 1;
