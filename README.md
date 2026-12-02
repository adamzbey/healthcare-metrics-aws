# Healthcare Metrics — end-to-end AWS data pipeline

A unified view of US nursing-home staffing and quality: nurse-to-patient ratios, hours worked,
contract (agency) reliance, occupancy, turnover and readmissions, from raw CMS files in Google Drive
to an interactive Streamlit dashboard. AWS services only.

![architecture](docs/images/architecture.png)

## What's in this repo

| Folder | What it holds |
|---|---|
| `config/datasets.json` | Which Google Drive file goes to which dataset, and which are used |
| `src/ingestion/gdrive_incremental_ingest/` | Lambda (container image) that copies new/changed Drive files to S3 |
| `src/glue/jobs/` | Two Spark jobs: `raw_to_silver.py`, `silver_to_gold.py`, shared logic in `hm_transforms.py` |
| `src/orchestration/state_machine.asl.json` | Step Functions workflow: ingest → silver → gold → catalog |
| `src/sql/athena/metrics/` | 13 metric and business-question queries (Athena SQL) |
| `src/sql/athena/dq/` | Data-quality profile of the real PBJ file |
| `dashboard/` | Streamlit app + Dockerfile (runs on ECS Fargate, reads Athena) |
| `analysis/initial_data_analysis.py` | Step 2 profiling: missing values, duplicates, outliers, join coverage, charts |
| `scripts/` | CloudShell scripts: `config.sh`, `01_setup.sh` … `08_deploy_dashboard.sh`, `cleanup.sh` |
| `local/` | Run the full pipeline on a laptop (`run_pipeline_local.py`) + sample PBJ generator |
| `tests/` | pytest: ingestion (fake Drive + moto) and transformations (Spark) |
| `docs/` | Solution design, data dictionary, metric catalog, data profile, SME approval request, requirements check (`requirements_check.md`) |

## Deploy (AWS CloudShell, us-east-1)

```bash
git clone https://github.com/adamzbey/healthcare-metrics-aws.git ~/hm && cd ~/hm/scripts
bash 01_setup.sh          # bucket, DynamoDB manifest, Glue databases, Athena workgroup, IAM roles
bash 02_build_push.sh     # build + smoke-test + push the Lambda and dashboard images to ECR
bash 03_deploy_lambda.sh  # ingestion Lambda from the ECR image
bash 04_deploy_glue.sh    # Glue jobs + crawlers
bash 05_deploy_pipeline.sh# Step Functions + daily EventBridge schedule
bash 06_run_pipeline.sh   # run it now and wait
bash 07_query_metrics.sh  # every metric query through Athena -> results/*.csv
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
