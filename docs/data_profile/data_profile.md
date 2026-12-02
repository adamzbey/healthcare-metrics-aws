# Initial data analysis

## Join keys
All facility files join on the 6-character CMS Certification Number (CCN). PBJ calls it `PROVNUM` and some rows lose the leading zero, so it is left-padded to 6 characters before joining.
- FY_2024_SNF_VBP_Facility_Performance: 10,858 facilities, 10,688 (98%) match Provider Info
- NH_CovidVaxProvider_20241027: 14,814 facilities, 14,814 (100%) match Provider Info
- NH_Penalties_Oct2024: 9,255 facilities, 9,255 (100%) match Provider Info
- NH_SurveyDates_Oct2024: 14,814 facilities, 14,814 (100%) match Provider Info
- NH_SurveySummary_Oct2024: 14,814 facilities, 14,814 (100%) match Provider Info
- Skilled_Nursing_Facility_Quality_Reporting_Program_National_Data_Oct2024: 1 facilities, 0 (0%) match Provider Info
- Swing_Bed_SNF_data_Oct2024: 793 facilities, 0 (0%) match Provider Info

## Per-file profile

### PBJ_Daily_Nurse_Staffing_Q2_2024 (master file, 210 MiB)
Profiled in Athena on the live AWS run (`src/sql/athena/dq/pbj_data_quality.sql`, result in `results/pbj_data_quality.csv`),
because the file is too large to download outside AWS here.
- **1,325,324 rows (facility-days) x 33 columns**, 14,564 facilities, 1 April - 30 June 2024
- Missing values: none in the key columns; 0 rows quarantined by the silver job for an unreadable CCN, date or census
- Duplicates on business key ['PROVNUM', 'WorkDate']: **0**
- Employee + contract hours equal the total on every row (0 mismatches)
- Flagged, kept but excluded from averages: 2,677 days with no staff hours, 320 days with zero census, 75 days over 24 hours per resident (outliers)
- 11,007 days with zero RN hours (a real-world finding, not an error)
- Chart: `dq_PBJ_Daily_Nurse_Staffing_Q2_2024.png`

### FY_2024_SNF_VBP_Aggregate_Performance
- **1 rows x 9 columns**
- Columns with any missing values: 0 of 9
- Fully duplicated rows: 0

### FY_2024_SNF_VBP_Facility_Performance
- **10,858 rows x 20 columns**
- Columns with any missing values: 7 of 20
- Most-missing: `Footnote -- SNF VBP Program Ranking` 100%, `Footnote -- Performance Score` 100%, `Footnote -- Incentive Payment Multiplier` 100%, `Footnote -- Performance Period: FY 2022 Risk-Standardized Readmission Rate` 100%, `Footnote -- Achievement Score` 100%, `Footnote -- Improvement Score` 95%, `Footnote -- Baseline Period: FY 2019 Risk-Standardized Readmission Rate` 95%
- Chart: `missing_FY_2024_SNF_VBP_Facility_Performance.png`
- Duplicates on business key ['CMS Certification Number (CCN)']: **0**
- Fully duplicated rows: 0

| numeric column | min | median | max | extreme outliers (3xIQR) | negatives |
|---|---|---|---|---|---|
| SNF VBP Program Ranking | 1.00 | 5,429.50 | 7,275.00 | 0 | 0 |
| Baseline Period: FY 2019 Risk-Standardized Readmission Rate | 0.13 | 0.20 | 0.30 | 2 | 0 |
| Performance Period: FY 2022 Risk-Standardized Readmission Rate | 0.13 | 0.20 | 0.32 | 5 | 0 |
| Achievement Score | 0.00 | 21.54 | 100.00 | 0 | 0 |
| Improvement Score | 0.00 | 0.00 | 90.00 | 0 | 0 |
| Performance Score | 0.00 | 25.49 | 100.00 | 0 | 0 |
| Incentive Payment Multiplier | 0.98 | 0.98 | 1.02 | 0 | 0 |

### NH_CitationDescriptions_Oct2024
- **641 rows x 5 columns**
- Columns with any missing values: 0 of 5
- Fully duplicated rows: 0

| numeric column | min | median | max | extreme outliers (3xIQR) | negatives |
|---|---|---|---|---|---|
| Deficiency Tag Number | 1.00 | 465.00 | 9,211.00 | 12 | 0 |

### NH_CovidVaxAverages_20241027
- **54 rows x 4 columns**
- Columns with any missing values: 0 of 4
- Fully duplicated rows: 0

| numeric column | min | median | max | extreme outliers (3xIQR) | negatives |
|---|---|---|---|---|---|
| Percent of residents who are up-to-date on their vaccines | 10.90 | 24.35 | 62.60 | 1 | 0 |
| Percent of staff who are up-to-date on their vaccines | 1.30 | 5.20 | 34.50 | 2 | 0 |

### NH_CovidVaxProvider_20241027
- **14,814 rows x 5 columns**
- Columns with any missing values: 0 of 5
- Fully duplicated rows: 0

| numeric column | min | median | max | extreme outliers (3xIQR) | negatives |
|---|---|---|---|---|---|
| Percent of residents who are up-to-date on their vaccines | 0.00 | 7.80 | 100.00 | 0 | 0 |
| Percent of staff who are up-to-date on their vaccines | 0.00 | 0.00 | 100.00 | 1,258 | 0 |

### NH_DataCollectionIntervals_Oct2024
- **45 rows x 6 columns**
- Columns with any missing values: 1 of 6
- Most-missing: `Measure Date Range` 100%
- Chart: `missing_NH_DataCollectionIntervals_Oct2024.png`
- Fully duplicated rows: 0

### NH_HlthInspecCutpointsState_Oct2024
- **53 rows x 6 columns**
- Columns with any missing values: 0 of 6
- Fully duplicated rows: 0

### NH_Penalties_Oct2024
- **28,505 rows x 13 columns**
- Columns with any missing values: 3 of 13
- Most-missing: `Payment Denial Length in Days` 89%, `Payment Denial Start Date` 89%, `Fine Amount` 11%
- Chart: `missing_NH_Penalties_Oct2024.png`
- Fully duplicated rows: 0

### NH_ProviderInfo_Oct2024
- **14,814 rows x 103 columns**
- Columns with any missing values: 72 of 103
- Most-missing: `Average Number of Residents per Day Footnote` 100%, `Health Inspection Rating Footnote` 99%, `Overall Rating Footnote` 99%, `QM Rating Footnote` 98%, `Reported Staffing Footnote` 97%, `Physical Therapist Staffing Footnote` 97%, `Special Focus Status` 96%, `Long-Stay QM Rating Footnote` 95%
- Chart: `missing_NH_ProviderInfo_Oct2024.png`
- Duplicates on business key ['CMS Certification Number (CCN)']: **0**
- Fully duplicated rows: 0

| numeric column | min | median | max | extreme outliers (3xIQR) | negatives |
|---|---|---|---|---|---|
| Telephone Number | 1,111.00 | 6,063,980,311.50 | 9,898,958,539.00 | 0 | 0 |
| Provider SSA County Code | 0.00 | 360.00 | 996.00 | 0 | 0 |
| Number of Certified Beds | 4.00 | 100.00 | 843.00 | 141 | 0 |
| Average Number of Residents per Day | 1.00 | 75.60 | 732.30 | 137 | 0 |
| Reported Nurse Aide Staffing Hours per Resident per Day | 0.00 | 2.20 | 9.49 | 110 | 0 |
| Reported LPN Staffing Hours per Resident per Day | 0.00 | 0.86 | 5.53 | 79 | 0 |
| Reported RN Staffing Hours per Resident per Day | 0.00 | 0.57 | 8.04 | 252 | 0 |
| Reported Licensed Staffing Hours per Resident per Day | 0.00 | 1.45 | 9.99 | 311 | 0 |
| Reported Total Nurse Staffing Hours per Resident per Day | 0.00 | 3.66 | 17.54 | 238 | 0 |
| Total number of nurse staff hours per resident per day on the weekend | 0.00 | 3.20 | 16.03 | 210 | 0 |
| Registered Nurse hours per resident per day on the weekend | 0.00 | 0.37 | 6.93 | 268 | 0 |
| Reported Physical Therapist Staffing Hours per Resident Per Day | 0.00 | 0.05 | 2.36 | 261 | 0 |
| Total nursing staff turnover | 0.00 | 48.20 | 100.00 | 0 | 0 |
| Nursing Case-Mix Index | 0.70 | 1.31 | 3.77 | 163 | 0 |
| Nursing Case-Mix Index Ratio | 0.51 | 0.97 | 2.78 | 163 | 0 |
| Case-Mix Nurse Aide Staffing Hours per Resident per Day | 1.18 | 2.22 | 6.37 | 163 | 0 |
| Case-Mix LPN Staffing Hours per Resident per Day | 0.45 | 0.85 | 2.44 | 163 | 0 |
| Case-Mix RN Staffing Hours per Resident per Day | 0.34 | 0.65 | 1.86 | 163 | 0 |
| Case-Mix Total Nurse Staffing Hours per Resident per Day | 1.97 | 3.71 | 10.66 | 163 | 0 |
| Case-Mix Weekend Total Nurse Staffing Hours per Resident per Day | 1.72 | 3.25 | 9.32 | 163 | 0 |
| Adjusted Nurse Aide Staffing Hours per Resident per Day | 0.00 | 2.23 | 8.28 | 59 | 0 |
| Adjusted LPN Staffing Hours per Resident per Day | 0.00 | 0.88 | 5.34 | 29 | 0 |
| Adjusted RN Staffing Hours per Resident per Day | 0.00 | 0.57 | 8.47 | 232 | 0 |
| Adjusted Total Nurse Staffing Hours per Resident per Day | 0.00 | 3.74 | 15.23 | 126 | 0 |
| Adjusted Weekend Total Nurse Staffing Hours per Resident per Day | 0.00 | 3.28 | 13.92 | 121 | 0 |
| Rating Cycle 1 Total Number of Health Deficiencies | 0.00 | 7.00 | 85.00 | 118 | 0 |
| Rating Cycle 1 Number of Standard Health Deficiencies | 0.00 | 6.00 | 65.00 | 92 | 0 |
| Rating Cycle 1 Number of Complaint Health Deficiencies | 0.00 | 1.00 | 68.00 | 410 | 0 |
| Rating Cycle 1 Health Deficiency Score | 0.00 | 48.00 | 1,111.00 | 465 | 0 |
| Rating Cycle 1 Health Revisit Score | 0.00 | 0.00 | 893.00 | 583 | 0 |
| Rating Cycle 1 Total Health Score | 0.00 | 48.00 | 1,943.00 | 504 | 0 |
| Rating Cycle 2 Total Number of Health Deficiencies | 0.00 | 7.00 | 98.00 | 156 | 0 |
| Rating Cycle 2 Number of Standard Health Deficiencies | 0.00 | 5.00 | 70.00 | 60 | 0 |
| Rating Cycle 2 Number of Complaint Health Deficiencies | 0.00 | 1.00 | 73.00 | 411 | 0 |
| Rating Cycle 2 Health Deficiency Score | 0.00 | 44.00 | 1,669.00 | 556 | 0 |
| Rating Cycle 2 Health Revisit Score | 0.00 | 0.00 | 790.00 | 601 | 0 |
| Rating Cycle 2 Total Health Score | 0.00 | 44.00 | 2,370.00 | 652 | 0 |
| Rating Cycle 3 Total Number of Health Deficiencies | 0.00 | 6.00 | 84.00 | 196 | 0 |
| Rating Cycle 3 Number of Standard Health Deficiencies | 0.00 | 5.00 | 56.00 | 47 | 0 |
| Rating Cycle 3 Number of Complaint Health Deficiencies | 0.00 | 0.00 | 68.00 | 555 | 0 |

### NH_StateUSAverages_Oct2024
- **54 rows x 48 columns**
- Columns with any missing values: 34 of 48
- Most-missing: `Percentage of long stay residents experiencing one or more falls with major injury` 4%, `Percentage of long stay residents assessed and appropriately given the pneumococcal vaccine` 4%, `Percentage of long stay residents who received an antipsychotic medication` 4%, `Percentage of long stay residents whose ability to move independently worsened` 4%, `Percentage of high risk long stay residents with pressure ulcers` 4%, `Percentage of long stay residents who received an antianxiety or hypnotic medication` 4%, `Percentage of short stay residents who were rehospitalized after a nursing home admission` 4%, `Percentage of long stay residents assessed and appropriately given the seasonal influenza vaccine` 4%
- Chart: `missing_NH_StateUSAverages_Oct2024.png`
- Duplicates on business key ['State or Nation']: **0**
- Fully duplicated rows: 0

| numeric column | min | median | max | extreme outliers (3xIQR) | negatives |
|---|---|---|---|---|---|
| Cycle 1 Total Number of Health Deficiencies | 3.40 | 8.65 | 17.20 | 0 | 0 |
| Cycle 1 Total Number of Fire Safety Deficiencies | 0.30 | 4.30 | 18.30 | 1 | 0 |
| Cycle 2 Total Number of Health Deficiencies | 2.90 | 8.35 | 20.50 | 0 | 0 |
| Cycle 2 Total Number of Fire Safety Deficiencies | 0.60 | 4.10 | 11.50 | 0 | 0 |
| Cycle 3 Total Number of Health Deficiencies | 3.60 | 7.65 | 20.00 | 0 | 0 |
| Cycle 3 Total Number of Fire Safety Deficiencies | 0.30 | 3.90 | 11.90 | 0 | 0 |
| Average Number of Residents per Day | 12.70 | 78.10 | 163.20 | 0 | 0 |
| Reported Nurse Aide Staffing Hours per Resident per Day | 0.00 | 2.31 | 4.22 | 2 | 0 |
| Reported LPN Staffing Hours per Resident per Day | 0.38 | 0.83 | 1.26 | 0 | 0 |
| Reported RN Staffing Hours per Resident per Day | 0.31 | 0.73 | 3.89 | 4 | 0 |
| Reported Licensed Staffing Hours per Resident per Day | 1.12 | 1.57 | 5.16 | 2 | 0 |
| Reported Total Nurse Staffing Hours per Resident per Day | 3.35 | 3.89 | 7.09 | 1 | 0 |
| Total number of nurse staff hours per resident per day on the weekend | 2.91 | 3.37 | 6.13 | 1 | 0 |
| Registered Nurse hours per resident per day on the weekend | 0.21 | 0.49 | 2.85 | 3 | 0 |
| Reported Physical Therapist Staffing Hours per Resident Per Day | 0.02 | 0.07 | 0.44 | 1 | 0 |
| Total nursing staff turnover | 30.70 | 49.10 | 61.90 | 0 | 0 |
| Registered Nurse turnover | 31.80 | 44.50 | 57.20 | 0 | 0 |
| Nursing Case-Mix Index | 1.19 | 1.32 | 1.53 | 0 | 0 |
| Case-Mix RN Staffing Hours per Resident per Day | 0.58 | 0.65 | 0.75 | 0 | 0 |
| Case-Mix Total Nurse Staffing Hours per Resident per Day | 3.35 | 3.73 | 4.32 | 0 | 0 |
| Case-Mix Weekend Total Nurse Staffing Hours per Resident per Day | 2.93 | 3.26 | 3.77 | 0 | 0 |
| Number of Fines | 0.60 | 1.60 | 5.30 | 1 | 0 |
| Fine Amount in Dollars | 650.00 | 29,435.50 | 140,854.00 | 1 | 0 |
| Percentage of long stay residents whose need for help with daily activities has increased | 8.19 | 14.72 | 21.30 | 0 | 0 |
| Percentage of long stay residents who lose too much weight | 4.07 | 5.91 | 7.91 | 0 | 0 |
| Percentage of low risk long stay residents who lose control of their bowels or bladder | 31.91 | 48.27 | 68.33 | 0 | 0 |
| Percentage of long stay residents with a catheter inserted and left in their bladder | 0.37 | 1.33 | 2.66 | 0 | 0 |
| Percentage of long stay residents with a urinary tract infection | 0.74 | 2.31 | 3.72 | 0 | 0 |
| Percentage of long stay residents who have depressive symptoms | 1.05 | 5.11 | 40.65 | 1 | 0 |
| Percentage of long stay residents who were physically restrained | 0.00 | 0.12 | 1.17 | 1 | 0 |
| Percentage of long stay residents experiencing one or more falls with major injury | 0.82 | 3.47 | 5.33 | 0 | 0 |
| Percentage of long stay residents assessed and appropriately given the pneumococcal vaccine | 86.37 | 93.00 | 99.15 | 0 | 0 |
| Percentage of long stay residents who received an antipsychotic medication | 5.38 | 15.82 | 22.86 | 0 | 0 |
| Percentage of short stay residents assessed and appropriately given the pneumococcal vaccine | 65.81 | 80.90 | 97.54 | 0 | 0 |
| Percentage of short stay residents who newly received an antipsychotic medication | 0.80 | 1.59 | 6.06 | 1 | 0 |
| Percentage of long stay residents whose ability to move independently worsened | 9.95 | 17.03 | 25.17 | 0 | 0 |
| Percentage of long stay residents who received an antianxiety or hypnotic medication | 8.82 | 19.31 | 30.92 | 0 | 0 |
| Percentage of high risk long stay residents with pressure ulcers | 5.26 | 8.03 | 13.95 | 0 | 0 |
| Percentage of long stay residents assessed and appropriately given the seasonal influenza vaccine | 90.16 | 94.91 | 99.10 | 0 | 0 |
| Percentage of short stay residents who made improvements in function | 0.00 | 77.54 | 85.01 | 1 | 0 |

### NH_SurveyDates_Oct2024
- **159,723 rows x 5 columns**
- Columns with any missing values: 0 of 5
- Fully duplicated rows: 0

### NH_SurveySummary_Oct2024
- **44,243 rows x 41 columns**
- Columns with any missing values: 20 of 41
- Most-missing: `Fire Safety Survey Date` 0%, `Count of Hazardous Area Deficiencies` 0%, `Count of Illumination and Emergency Power Deficiencies` 0%, `Count of Laboratories Deficiencies` 0%, `Count of Emergency Preparedness Deficiencies` 0%, `Count of Services Deficiencies` 0%, `Count of Construction Deficiencies` 0%, `Count of Automatic Sprinkler Systems Deficiencies` 0%
- Chart: `missing_NH_SurveySummary_Oct2024.png`
- Fully duplicated rows: 0

| numeric column | min | median | max | extreme outliers (3xIQR) | negatives |
|---|---|---|---|---|---|
| Total Number of Health Deficiencies | 0.00 | 5.00 | 70.00 | 196 | 0 |
| Total Number of Fire Safety Deficiencies | 0.00 | 3.00 | 44.00 | 120 | 0 |
| Count of Quality of Life and Care Deficiencies | 0.00 | 1.00 | 19.00 | 25 | 0 |
| Count of Resident Assessment and Care Planning Deficiencies | 0.00 | 1.00 | 11.00 | 22 | 0 |
| Count of Resident Rights Deficiencies | 0.00 | 1.00 | 17.00 | 74 | 0 |
| Count of Nutrition and Dietary Deficiencies | 0.00 | 0.00 | 11.00 | 339 | 0 |
| Count of Administration Deficiencies | 0.00 | 0.00 | 12.00 | 6,746 | 0 |
| Count of Emergency Preparedness Deficiencies | 0.00 | 0.00 | 25.00 | 10,033 | 0 |
| Count of Egress Deficiencies | 0.00 | 0.00 | 10.00 | 191 | 0 |
| Count of Smoke Deficiencies | 0.00 | 1.00 | 13.00 | 2 | 0 |

### Skilled_Nursing_Facility_Quality_Reporting_Program_National_Data_Oct2024
- **24 rows x 7 columns**
- Columns with any missing values: 0 of 7
- Fully duplicated rows: 0

| numeric column | min | median | max | extreme outliers (3xIQR) | negatives |
|---|---|---|---|---|---|
| Score | 0.80 | 93.00 | 12,962.00 | 3 | 0 |

### Swing_Bed_SNF_data_Oct2024
- **38,064 rows x 16 columns**
- Columns with any missing values: 0 of 16
- Fully duplicated rows: 0

### Files over 10 MB not profiled here
`NH_HealthCitations_Oct2024`, `NH_FireSafetyCitations_Oct2024`, `NH_QualityMsr_MDS_Oct2024`, `NH_QualityMsr_Claims_Oct2024`,
`NH_Ownership_Oct2024` and `Skilled_Nursing_Facility_Quality_Reporting_Program_Provider_Data_Oct2024` are too large to download outside
AWS in this environment. All of them were landed in the raw zone by the ingestion Lambda, with their md5 recorded in the DynamoDB manifest.
`NH_QualityMsr_Claims_Oct2024` was also loaded to silver: 59,256 rows, 0 rejected. Running
`python analysis/initial_data_analysis.py <folder> docs/data_profile` on a folder that holds every file profiles all of them.

## Integrity check (Step 1)
Every file in the Drive folder is checked on download: the ingestion Lambda streams the bytes to S3, counts them and fails the
file if the count differs from the size Drive or the download server reports (a truncated or corrupt transfer). It records each
file's md5 and modified time in the DynamoDB manifest, which is also how later runs spot new or changed files. On the live run
the Lambda raised no size mismatch and the Step Functions run succeeded.
