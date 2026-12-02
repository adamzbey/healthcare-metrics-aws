-- QUESTION 4 - Length of stay is NOT in any of the 16 files (no admission/discharge dates).
-- Closest available signal: the daily resident census and staffing trend across the quarter, nationally.
SELECT work_date, day_of_week, is_weekend,
       facilities, resident_days AS residents_in_beds,
       total_hprd, residents_per_nurse_on_duty
FROM hm_gold.agg_national_day
ORDER BY work_date;
