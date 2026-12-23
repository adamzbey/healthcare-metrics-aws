# Solution design — Healthcare Metrics pipeline

## 1. Goal
Give management one place to see how nurse staffing, workload and patient volume relate to quality
across all US nursing homes: nurse-to-patient ratios, hours worked, contract-staff reliance,
occupancy, turnover and readmissions, by facility, state and month.

## 2. Requirements → design decisions

| Requirement (project brief) | Design decision |
|---|---|
| Source is Google Drive, ingest **incrementally** | Lambda keeps a manifest of every file it copied (DynamoDB). Each run copies only new or changed files; if nothing changed, the pipeline stops before any Glue cost. |
| AWS services only | Lambda, ECR, S3, DynamoDB, Glue (jobs, crawlers, Data Catalog), Athena, Step Functions, EventBridge (Scheduler and a failure rule), SNS, ECS Fargate, IAM, CloudWatch, Secrets Manager (optional). |
| Raw data → data warehouse | Medallion data lake on S3 (raw → silver → gold) with the Glue Data Catalog + Athena as the serverless warehouse. |
| Data quality (missing values, duplicates, outliers) | Silver job quarantines bad rows with a reason, removes duplicate facility-days, flags outliers; writes a DQ report per run. |
| 3–5 metrics from available data | 5 core metrics + 3 supporting ones (see metrics catalog), each with its SQL. |
| Interactive dashboard (Streamlit) | Streamlit app in a container on ECS Fargate, querying Athena. |

## 3. Architecture

![architecture](images/architecture.png)

Flow of one run (Step Functions):
1. **Ingest** — Lambda downloads each Drive file that is new or changed and streams it to
   `s3://<bucket>/raw/gdrive/<dataset>/ingest_date=YYYY-MM-DD/<file>` in 16 MB parts, and records it in
   the manifest as `pending`.
2. **Anything new?** — new files, or files still pending from a failed run. If neither, stop (no cost).
3. **Glue raw → silver** — type, clean, de-duplicate, quarantine; Parquet; PBJ partitioned by quarter.
4. **Glue silver → gold** — star schema (`dim_facility`, `fact_facility_day`) and metric tables.
5. **Crawlers** — register/refresh tables in `hm_silver` and `hm_gold` so Athena can query them.
6. **Mark processed** — only now does the manifest clear `pending`.

**When a run fails.** The files it copied stay `pending`, so the next run processes them without
downloading a new copy into the lake. An EventBridge rule watches for runs that end as failed, timed out
or aborted and sends an e-mail through SNS (`ALERT_EMAIL`, set before `05_deploy_pipeline.sh`).

Schedule: EventBridge Scheduler, daily 06:00 America/New_York.

## 4. Data model (gold)

- `dim_facility` — one row per nursing home: name, location, ownership type/group, provider type,
  certified beds, average residents, star ratings, reported staffing HPRD, turnover, fines,
  FY2022 30-day readmission rate (SNF VBP), occupancy rate, size and occupancy bands.
- `fact_facility_day` — one row per facility per day (PBJ): census, hours by role (RN/LPN/aide),
  employee vs contract hours, HPRD, residents per nurse on duty, occupancy, below-minimum flags.
  Partitioned by month.
- Aggregates: `agg_facility_quarter`, `agg_facility_month`, `agg_state_month`, `agg_state_quarter`,
  `agg_state_ownership`, `agg_national_day`, and Provider-Info-only profiles
  (`profile_state_ownership`, `profile_occupancy_band`, `profile_staffing_quintile`).

All ratios are **weighted**: SUM(hours) / SUM(resident-days), never an average of daily ratios.

## 5. Why each service (the "WHY" the brief asks for)

| Service | Job here | Why this and not something else |
|---|---|---|
| **Lambda (container image in ECR)** | Pull files from Drive | A file copy is a short job, so pay-per-run beats a server. The image format matches Module 6, holds up to 10 GB, and the 220 MB CSV is streamed in parts, so memory stays small. |
| **DynamoDB** | Manifest of copied files | Key-value lookups by file id, single-digit ms, pay-per-request, $0 idle. Makes the ingest incremental and idempotent. |
| **S3** | Data lake (raw/silver/gold) | Cheapest durable storage; every other service reads it natively; keeps the raw copy for re-processing. |
| **Glue (Spark) jobs** | Clean and model the data | Serverless Spark: handles 1.3 M+ rows today and scales to many quarters without managing a cluster. Same PySpark code also runs on a laptop for testing. |
| **Glue crawlers + Data Catalog** | Table definitions | Turns Parquet folders into SQL tables automatically, including new partitions. |
| **Athena** | Warehouse / SQL layer | Serverless SQL over S3, pay per data scanned (~cents for this data). No warehouse cluster to size or pay for while idle. Redshift Serverless is the upgrade path if query volume grows. |
| **Step Functions** | Orchestration | Visual, retriable workflow with native Lambda/Glue integrations; skips the expensive steps when nothing changed. Lighter than MWAA (managed Airflow), which has a ~$350/month floor. |
| **EventBridge Scheduler** | Daily trigger | Serverless cron with time-zone support; no box to keep alive. |
| **EventBridge rule + SNS** | Failure alert | Watches the finished status of every run, so it also catches time-outs and aborts, which a catch step inside the workflow would miss. Cents or less per month. |
| **ECS Fargate + Streamlit** | Dashboard | The brief asks for Streamlit; Fargate runs its container without a server to patch. QuickSight was the alternative but needs a subscription. |
| **IAM** | Permissions | One role per service, each limited to this bucket / table / jobs. |
| **CloudWatch Logs** | Monitoring | Every Lambda, Glue and ECS run logs here automatically. |
| **Secrets Manager** (optional) | Google credential | Only needed for Drive API mode (automatic folder listing). Keeps the key out of code and logs. |

## 6. Data-quality rules (silver)

| Rule | Action |
|---|---|
| CCN not 6 characters after padding, bad work date, missing or negative census, negative hours | row → `silver/pbj_quarantine` with `dq_reason` |
| Same facility + same day more than once | keep the row with the most hours, count the rest |
| Census = 0, HPRD > 24, zero staff hours, employee + contract ≠ total | kept but flagged; metrics exclude zero-census and HPRD > 24 days |
| Provider Info reported HPRD < 1 | excluded from staffing comparisons (incomplete PBJ submission) |

## 7. Security
Bucket encrypted (SSE-S3), public access blocked; least-privilege roles; no credentials in code;
Athena results expire after 7 days. The dashboard security group opens only port 8501, and only
to the address in `DASH_ALLOWED_CIDR`. The deploy script stops if it is not set, so opening the dashboard
to everyone (`0.0.0.0/0`) is always a deliberate choice; the data shown is public CMS data.

## 8. Cost (one full run + a day of dashboard)
Glue: 2 jobs × 2 workers × ~2–3 min ≈ $0.15–0.25 per run. Lambda, Step Functions, DynamoDB, Athena
queries: cents. Fargate (0.5 vCPU, 1 GB): ≈ $0.025/hour. S3: < 1 GB ≈ $0.02/month. ECR images ≈
$0.10/month. Everything is removed by `cleanup.sh`.

## 9. SME approval
The brief requires written SME approval of this design before the build. **Status:** design ready
for review. Send this document plus the architecture diagram to the SME and record the reply here:

> Approved by: ______  Date: ______  Comments: ______

## 10. Proposed redesign: Redshift warehouse (submitted for approval, not built)
The current review requirements ask for the staging, core and mart tables to be built inside Amazon
Redshift, with S3 holding only the raw files. This is the design for that version. Sections 1 to 8 describe
what is built today.

![Redshift design](images/architecture_redshift.png)
