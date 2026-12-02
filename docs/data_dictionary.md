# Data dictionary — what was used

## Source files

| File (Google Drive) | Used? | Grain | Why / why not |
|---|---|---|---|
| PBJ_Daily_Nurse_Staffing_Q2_2024.csv (master) | **Yes** | facility × day (Apr–Jun 2024) | Hours by role, employee vs contract, daily census |
| NH_ProviderInfo_Oct2024.csv | **Yes** | facility | Beds, ownership, ratings, reported staffing, turnover → occupancy, facility type, attrition |
| FY_2024_SNF_VBP_Facility_Performance.csv | **Yes** | facility | 30-day risk-standardised readmission rate |
| NH_QualityMsr_Claims_Oct2024.csv | **Yes** | facility × measure | Short-stay rehospitalisation (521), ED visits (522), long-stay hospitalisations (551/552) |
| NH_StateUSAverages_Oct2024.csv | **Yes** (silver) | state | CMS's own state benchmarks, for sanity checks |
| The other 16 CSVs + data dictionary PDF | Landed in raw only | various | Inspections, citations, penalties, ownership, vaccination, QRP: not needed for the chosen metrics, kept for later |

Join key everywhere: **CCN** (CMS Certification Number), 6 characters. PBJ calls it `PROVNUM`;
it is left-padded with zeros because spreadsheets drop the leading zero (015009 → 15009).

## PBJ columns (as used)

| Source column(s) | Silver column | Meaning |
|---|---|---|
| PROVNUM | ccn | Facility id (6 chars) |
| PROVNAME, CITY, STATE, COUNTY_NAME, COUNTY_FIPS | provider_name, city, state, county_name, county_fips | Facility location |
| CY_Qtr | cy_qtr | Calendar quarter, e.g. 2024Q2 (partition) |
| WorkDate (YYYYMMDD) | work_date, month, day_of_week, is_weekend | The day |
| MDScensus | mds_census | Residents in the building that day |
| Hrs_RNDON + Hrs_RNadmin + Hrs_RN | rn_hrs | Registered-nurse hours (CMS definition includes director of nursing and admin RNs) |
| Hrs_LPNadmin + Hrs_LPN | lpn_hrs | Licensed practical nurse hours |
| Hrs_CNA + Hrs_NAtrn + Hrs_MedAide | aide_hrs | Nurse aide hours |
| rn_hrs + lpn_hrs + aide_hrs | total_nurse_hrs | All nursing hours |
| *_emp / *_ctr per role | total_emp_hrs / total_ctr_hrs | Employee vs contract (agency) hours |

## Provider Info columns (as used)

CMS Certification Number (CCN) → ccn · Provider Name · City/Town · State · County/Parish ·
Ownership Type → ownership_type and ownership_group (For profit / Non profit / Government) ·
Provider Type · Provider Resides in Hospital · Number of Certified Beds → certified_beds ·
Average Number of Residents per Day → avg_residents_per_day · Overall / Health Inspection / QM /
Staffing Rating · Reported RN / LPN / Nurse Aide / Total Nurse Staffing Hours per Resident per Day ·
weekend staffing HPRD · Total nursing staff turnover · Registered Nurse turnover · Nursing Case-Mix
Index · Case-Mix and Adjusted Total Nurse Staffing HPRD · substantiated complaints · fines · penalties.

Derived: `occupancy_rate = avg_residents_per_day / certified_beds`.

## Derived metrics (gold)

| Column | Formula | Plain meaning |
|---|---|---|
| total_hprd | total_nurse_hrs / mds_census | Nursing hours each resident gets per day |
| rn_hprd, aide_hprd | role hours / census | Same, by role |
| residents_per_nurse_on_duty | census × 24 / total_nurse_hrs | How many residents one nursing staff member covers at an average moment |
| contract_hrs_pct | total_ctr_hrs / total_nurse_hrs | Share of hours worked by agency staff |
| occupancy_rate | census / certified_beds | How full the building is |
| below_fed_min_total | total_hprd < 3.48 | Day below the 2024 federal minimum |
| zero_rn_day | rn_hrs = 0 | Day with no RN hours at all |
| weekend_drop_pct | 1 − weekend HPRD / weekday HPRD | How much staffing thins out on weekends |
| readmit_rate_fy2022 | from SNF VBP | Share of residents readmitted to hospital within 30 days (risk-adjusted) |
