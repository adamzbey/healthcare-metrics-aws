# Metrics catalog — definitions and real results

Results are from the live AWS run on 2 December 2026: PBJ Q2 2024 (1 April – 30 June 2024),
1,325,324 facility-days from 14,564 nursing homes, joined to Provider Info (Oct 2024) and
FY2024 SNF VBP. CSVs for every query are in `results/`.

All ratios are weighted: SUM(hours) / SUM(resident-days), never an average of daily ratios.

## Core metrics

| # | Metric | Formula | SQL | National result |
|---|---|---|---|---|
| 1 | Nurse hours per resident per day (HPRD) | total_nurse_hrs / mds_census | 01 | 3.71 (federal minimum 3.48) |
| 2 | Residents per nursing staff on duty | census × 24 / total_nurse_hrs | 01, 13 | 6.2 weekday, 7.4 weekend |
| 3 | Contract (agency) share of hours | total_ctr_hrs / total_nurse_hrs | 03 | 7.0%; VT highest at 29.6% |
| 4 | Occupancy | census / certified beds | 04, 09 | 79% |
| 5 | 30-day readmission rate | SNF VBP risk-standardised rate | 06, 07 | 20.2% |

Supporting: total nursing hours by state and month (02), nursing staff turnover (12; 49% national,
VT 62%), weekend vs weekday staffing (13; 3.25 vs 3.90 HPRD), days below the federal minimum
(39% of facility-days), and days with no RN hours (11,007).

## The four business questions

1. **Staffing vs occupancy** (04, 09). Staffing does not rise with occupancy. HPRD is 3.95 under
   60% occupancy and 3.82 over 90%, and the correlation is −0.09.
2. **Highest overtime** (10). PBJ has no overtime field, so a proxy is used: homes with 30+ residents
   ranked by the share of days below 3.48 HPRD, then by the contract share. Facility-quarters under
   1 HPRD are excluded as incomplete submissions. Top: Hill Country Nursing and Rehab (TX), below the
   minimum every day with 100% contract hours.
3. **Average staffing by state and type** (08). Non-profit 4.40, government 4.18, for-profit 3.65 HPRD
   (for-profit = 10,523 of 14,358 homes). Highest: AK 6.01, OR 5.01, ND 4.65. Lowest: MO 3.24,
   IL 3.25, TX 3.30.
4. **Length of stay** (11). No admission or discharge dates exist in any of the source files. Census is the
   stand-in: average residents a day were 1,213,685 in April, 1,214,462 in May and 1,216,502 in
   June (+0.2%), so the trend is flat.

## Staffing vs quality (Provider Info + VBP, homes with reported HPRD ≥ 1)

| Staffing quintile | HPRD range | Readmission | Star rating | Turnover |
|---|---|---|---|---|
| 1 (lowest) | 1.01–3.21 | 20.33% | 2.2 | 51.9% |
| 2 | 3.21–3.52 | 20.37% | 2.47 | 50.9% |
| 3 | 3.52–3.83 | 20.36% | 2.79 | 49.3% |
| 4 | 3.83–4.33 | 20.17% | 3.1 | 47.5% |
| 5 (highest) | 4.33–17.54 | 19.79% | 3.76 | 43.8% |

Correlations (10,494 homes): HPRD vs readmission −0.091, RN HPRD vs readmission −0.108,
turnover vs readmission +0.069, HPRD vs star rating +0.378.

## Data quality on the real file

0 rows quarantined, 0 duplicate facility-days. Flagged and excluded from averages: 2,677 days with no
staff hours, 320 days with zero census, 75 days over 24 HPRD. Employee + contract hours matched the
total on every row.
