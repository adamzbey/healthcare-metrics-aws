-- OPERATIONAL - Weekend vs. weekday staffing (PBJ). Weekends are when coverage usually thins out.
SELECT CASE WHEN is_weekend THEN 'Weekend' ELSE 'Weekday' END AS day_type,
       ROUND(SUM(total_hprd * resident_days) / SUM(resident_days), 3)               AS total_hprd,
       ROUND(SUM(residents_per_nurse_on_duty * resident_days) / SUM(resident_days), 2) AS residents_per_nurse_on_duty
FROM hm_gold.agg_national_day
GROUP BY 1;
