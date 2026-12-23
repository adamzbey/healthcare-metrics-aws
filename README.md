# Healthcare Metrics — end-to-end AWS data pipeline

A unified view of US nursing-home staffing and quality: nurse-to-patient ratios, hours worked,
contract (agency) reliance, occupancy, turnover and readmissions, from raw CMS files in Google Drive
to an interactive Streamlit dashboard. AWS services only.

**Author:** Adam ([@adamzbey](https://github.com/adamzbey)), Data Engineer Academy project

![architecture](docs/images/architecture.png)

## Results at a glance

From the live AWS run on 2 December 2026 (1,325,324 facility-days, 14,564 nursing homes, Q2 2024):

| Question | Answer |
|---|---|
| Does staffing rise with occupancy? | No. 3.95 nurse hours per resident day (HPRD) under 60% occupancy, 3.82 over 90%. |
| Who has the most overtime pressure? | The data has no overtime field. By proxy (days below the 3.48 HPRD minimum, then agency share): Hill Country Nursing and Rehab, TX. |
| How does staffing vary by ownership? | Non-profit 4.40, government 4.18, for-profit 3.65 HPRD. |
| Is length of stay changing? | The data has no stay dates. Daily census, used instead, was flat (+0.2% April to June). |

![dashboard](docs/screenshots/03_dashboard_overview_kpis.jpg)

The AWS resources were removed after the run, so there is no live dashboard link. More screenshots are in
[`docs/screenshots/`](docs/screenshots/), and `scripts/` rebuilds everything.

## What's in this repo

| Folder | What it holds |
|---|---|
| `config/datasets.json` | Which Google Drive file goes to which dataset, and which are used |
| `src/ingestion/gdrive_incremental_ingest/` | Lambda (container image) that copies new/changed Drive files to S3 |
| `src/glue/jobs/` | Two Spark jobs: `raw_to_silver.py`, `silver_to_gold.py`, shared logic in `hm_transforms.py` |
| `src/orchestration/state_machine.asl.json` | Step Functions workflow: ingest → silver → gold → catalog → mark processed |
| `src/sql/athena/metrics/` | 13 metric and business-question queries (Athena SQL) |
| `src/sql/athena/dq/` | Data-quality profile of the real PBJ file |
| `dashboard/` | Streamlit app + Dockerfile (runs on ECS Fargate, reads Athena) |
| `analysis/initial_data_analysis.py` | Step 2 profiling: missing values, duplicates, outliers, join coverage, charts |
| `scripts/` | CloudShell scripts: `config.sh`, `01_setup.sh` … `08_deploy_dashboard.sh`, `cleanup.sh` |
| `local/` | Run the full pipeline on a laptop (`run_pipeline_local.py`) + sample PBJ generator |
| `tests/` | pytest: ingestion (fake Drive + moto) and transformations (Spark) |
| `results/` | Output of every query from the live run (CSV), plus the pipeline's data-quality report |
| `docs/` | Solution design, data dictionary, metric catalog, data profile, requirements check, screenshots, slides and run guide |

## Deploy (AWS CloudShell, us-east-1)

```bash
git clone https://github.com/adamzbey/healthcare-metrics-aws.git ~/hm && cd ~/hm/scripts
bash 01_setup.sh          # bucket, DynamoDB manifest, Glue databases, Athena workgroup, IAM roles
bash 02_build_push.sh     # build + smoke-test + push the Lambda and dashboard images to ECR
bash 03_deploy_lambda.sh  # ingestion Lambda from the ECR image
bash 04_deploy_glue.sh    # Glue jobs + crawlers
export ALERT_EMAIL=you@example.com   # gets an e-mail when a run fails (confirm the link AWS sends)
bash 05_deploy_pipeline.sh# Step Functions + daily EventBridge schedule + failure alert
bash 06_run_pipeline.sh   # run it now and wait
bash 07_query_metrics.sh  # every metric query through Athena -> results/*.csv
export DASH_ALLOWED_CIDR=<your ip>/32   # who may open the dashboard
bash 08_deploy_dashboard.sh   # Streamlit on Fargate, prints the URL
bash cleanup.sh           # remove everything
```

No Google credentials are needed: the course files are shared "anyone with the link", so the Lambda
downloads them by id. To pick up *new* files in the folder automatically, store a Google API key as
`{"api_key": "..."}` in Secrets Manager secret `hm-gdrive-credentials` and re-run `03_deploy_lambda.sh`.

## Run locally

```bash
pip install pyspark duckdb pandas pyarrow streamlit plotly boto3 pytest moto matplotlib
python local/generate_sample_pbj.py <NH_ProviderInfo.csv> <src>/PBJ_Daily_Nurse_Staffing_Q2_2024.csv  # only if you lack the real file
python local/run_pipeline_local.py --source <folder of CSVs> --lake ./local_lake
DATA_SOURCE=local LAKE_ROOT=./local_lake streamlit run dashboard/app.py
pytest -q tests
```

## Docs

- [Solution design + why each service](docs/solution_design.md)
- [Data dictionary (files and columns used)](docs/data_dictionary.md)
- [Metric catalog + answers to the four questions](docs/metrics_catalog.md)
- [Initial data analysis](docs/data_profile/data_profile.md)
- [Requirements check against the project brief](docs/requirements_check.md)
- [Technical walkthrough slides (PDF)](docs/deliverables/Healthcare_Metrics_Technical_Build_Walkthrough.pdf)
- [Step-by-step test run guide (PDF)](docs/deliverables/Healthcare_Metrics_Step_by_Step_Test_Run_Guide.pdf)
