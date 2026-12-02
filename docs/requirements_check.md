# Requirements check: project brief vs. what was delivered

Checked against `Health_Project_Details.docx` (the video repeats the doc). Status: **Met**, **Met with a stand-in**
(the data does not hold what the brief names, so the nearest measure is used and labelled), **Partly met**, or
**Your step** (only the student can do it).

## Step by step

| Brief | Status | Where / notes |
|---|---|---|
| 1. Download the master PBJ CSV and the supporting files from Google Drive | Met | Ingestion Lambda reads the public folder and copies every file to `s3://…/raw/gdrive/`. The folder holds 21 CSVs + a PDF, not the 1 + 15 the brief says; all were landed. |
| 1. Verify integrity (missing or corrupt files) | Met | Lambda fails a file whose byte count differs from the size the server reports; md5 + modified time stored in the DynamoDB manifest. See `docs/data_profile/data_profile.md` § Integrity check. |
| 2. Analyse schema, relationships, data quality | Met | `docs/data_profile/data_profile.md`: 14 files profiled with pandas, the master PBJ in Athena, the other 6 (over 10 MB) landed in S3 and listed. Join key CCN; match rates per file. |
| 2. Key columns for joins | Met | CCN / `PROVNUM` (left-padded to 6 chars). `docs/data_dictionary.md`. |
| 2. Missing values, duplicates, outliers report | Met | Per-file tables in the data profile; PBJ: 0 duplicates, 0 quarantined, 75 outlier days, 2,677 no-staff days, 320 zero-census days. |
| 2. Python (pandas/NumPy) or SQL | Met | Both: `analysis/initial_data_analysis.py` and `src/sql/athena/dq/pbj_data_quality.sql`. |
| 2. Basic visualisations (e.g. histograms for missing values) | Met | `docs/data_profile/missing_*.png` (one per file with gaps) and `dq_PBJ_Daily_Nurse_Staffing_Q2_2024.png`. |
| 3. Pipeline architecture, AWS services only | Met | `docs/solution_design.md` §3 and §5; diagram `docs/images/architecture.svg/.png`. Google Drive is only the source. |
| 3. Ingest from Google Drive **incrementally** | Met | DynamoDB manifest; unchanged files skipped; a Step Functions choice step skips Glue when nothing changed. |
| 3. Diagram made in draw.io / Miro "etc." | Met | Diagram is a hand-built SVG/PNG. The brief says "tools like", so any tool is fine; redraw in draw.io if your reviewer insists. |
| 3. Solution design document | Met | `docs/solution_design.md`, plus the plain-English guide (Claude Doc). |
| 3. Present to the SME, get **written approval**, then build | **Your step** | `docs/solution_design.md` §9 has the approval block to fill in. Send the design doc + diagram to your SME and paste the reply there. (The build was done first here, so the approval is after the fact.) |
| 3. Data Lake Fundamentals course | **Your step** | Course materials linked from the brief: https://drive.google.com/drive/folders/1Aup9vcLep0KJczAjLgxmw_Dm_IWfyag2 |
| 4. Working pipeline from raw ingestion to warehouse | Met | Ran live on 2 Dec 2026: 1,325,324 PBJ rows, Step Functions succeeded in ~10 min; gold star schema in Glue Catalog, queried by Athena. Screenshots in `docs/screenshots/`. |
| 5. 3–5 metrics from the available data, with SQL / Python | Met | 5 core metrics + supporting ones, `docs/metrics_catalog.md`, SQL in `src/sql/athena/metrics/`. |
| 6. Interactive dashboard (Streamlit) | Met | `dashboard/app.py`, ran on ECS Fargate. Six tabs, state filter. |
| 6. Staffing insights (nurse-to-patient ratio) | Met | Overview and Staffing tabs. |
| 6. Facility performance (occupancy) | Met | Overview, Facilities and 4-questions tabs. |
| 6. Visualisations: bar charts, heatmaps, trends over time | Met | Bar charts, a US state colour map (choropleth heatmap), daily trend lines, scatter plots. |
| 7. Pipeline documentation | Met | `README.md`, `docs/solution_design.md`, plain-English guide. |
| 7. Code files (ETL scripts, SQL) | Met | `src/`, `scripts/`, `tests/`. Public repo: github.com/adamzbey/healthcare-metrics-aws |
| 7. Data dictionary | Met | `docs/data_dictionary.md`. |
| 7. Final dashboard | Met (torn down) | Screenshots `docs/screenshots/03…13`; `scripts/08_deploy_dashboard.sh` brings it back in ~5 min. |
| 7. Files properly named and documented | Met | Numbered scripts and SQL, docstrings, README table. |
| 7. Short video or presentation | Met | 18-slide deck with speaker notes and live screenshots: https://claude.ai/artifact/GJMazvXAqYhX37qztq4CQs (export to PowerPoint or PDF from the deck). |
| 7. Explain the WHY behind each technology | Met | `docs/solution_design.md` §5 and the guide's Architecture section. |

## Metrics the brief lists (it asks for 3–5 that the data supports)

| Brief metric | Status | What was used |
|---|---|---|
| Nurse-to-patient ratio by hospital and state | Met | Nurse hours per resident day (HPRD) and residents per nurse on duty, by facility and state. No department field exists. |
| Total hours worked by hospital, state, month | Met | Query 02. |
| % of nurses working overtime / overtime hours | Met with a stand-in | PBJ has no overtime field. Proxy: share of days below 3.48 HPRD, then contract (agency) share. |
| Shifts per nurse | Not possible | PBJ has hours by role, not individual nurses or shifts. |
| Occupancy trends, bed utilisation, staffing vs occupancy | Met | Census ÷ certified beds; queries 04 and 09. Only one quarter of PBJ data, so "past year" trends are monthly within Q2 2024. |
| Facilities with lowest staffing vs patient load | Met | Query 05. |
| Readmission rate; correlation with staffing | Met | SNF VBP 30-day rate by facility and state; queries 06–07. No diagnosis category exists. |
| Average length of stay | Met with a stand-in | No admission/discharge dates in any file; census trend used instead and labelled. |
| Patient satisfaction, complaints | Partly | No satisfaction survey. Substantiated complaint counts are in Provider Info and kept in the data dictionary, but not charted. |
| Cost metrics (payroll, cost per stay, revenue) | Not possible | No wage, cost or revenue data in the files. |
| Shift utilisation by time of day, peak hours | Not possible | PBJ is daily totals, not hours of the day. Weekend vs weekday used instead (query 13). |
| Permanent vs contract staff ratio | Met | Query 03. |
| Nurse attrition trend | Met (snapshot) | Turnover by state from Provider Info (query 12); one snapshot, so no trend over time. |

## The four questions

| Question | Status | Answer (live data) |
|---|---|---|
| Staffing vs occupancy | Met | No positive link: 3.95 HPRD under 60% occupancy, 3.82 over 90%; correlation −0.09. |
| Highest overtime hours | Met with a stand-in | Overtime proxy ranking; top: Hill Country Nursing and Rehab (TX). |
| Average staffing by state and hospital type | Met | Non-profit 4.40, government 4.18, for-profit 3.65 HPRD; AK highest, MO lowest. |
| Length-of-stay trends | Met with a stand-in | Census flat across Apr–Jun 2024 (+0.2%). |

## One wording difference
The brief says "hospitals". The data is CMS **nursing-home** (skilled nursing facility) data, so the whole build says
facility or nursing home. Worth one sentence in your submission.
