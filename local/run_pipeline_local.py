"""
Run the whole pipeline on a laptop, using a local folder in place of the S3 bucket.

  python local/run_pipeline_local.py --source <folder with the downloaded CSVs> --lake ./local_lake

Steps (the same ones Step Functions runs in AWS):
  1. "Ingest": copy each source CSV into raw/gdrive/<dataset>/ingest_date=<today>/  (the Lambda does this from Google Drive)
  2. Glue job raw_to_silver
  3. Glue job silver_to_gold
  4. Run every Athena metric query in src/sql/athena against the gold tables with DuckDB, to prove the SQL works
"""
import argparse
import glob
import json
import os
import re
import shutil
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src", "glue", "jobs"))


def ingest(source: str, lake: str) -> list[str]:
    cfg = json.load(open(os.path.join(ROOT, "config", "datasets.json")))
    landed = []
    for path in sorted(glob.glob(os.path.join(source, "*"))):
        name = os.path.basename(path)
        ds = next((d["name"] for d in cfg["datasets"] if re.search(d["pattern"], name)), None)
        if not ds:
            continue
        dest = os.path.join(lake, "raw", "gdrive", ds, f"ingest_date={date.today()}", name)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(path, dest)
        landed.append(f"{ds}: {name}")
    return landed


def run_sql(lake: str, out_dir: str) -> dict:
    import duckdb
    con = duckdb.connect()
    for t in glob.glob(os.path.join(lake, "gold", "*")):
        name = os.path.basename(t)
        con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{t}/**/*.parquet', hive_partitioning=true)")
    results = {}
    os.makedirs(out_dir, exist_ok=True)
    for f in sorted(glob.glob(os.path.join(ROOT, "src", "sql", "athena", "metrics", "*.sql"))):
        sql = open(f).read().replace("hm_gold.", "")
        try:
            df = con.execute(sql).fetchdf()
            df.to_csv(os.path.join(out_dir, os.path.basename(f).replace(".sql", ".csv")), index=False)
            results[os.path.basename(f)] = f"OK ({len(df)} rows)"
        except Exception as exc:  # report and continue
            results[os.path.basename(f)] = f"FAILED: {exc}"
    return results


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--lake", default=os.path.join(ROOT, "local_lake"))
    a = ap.parse_args()
    lake = os.path.abspath(a.lake)

    from pyspark.sql import SparkSession
    import raw_to_silver
    import silver_to_gold

    print("1) ingest:", *ingest(a.source, lake), sep="\n   ")
    spark = (SparkSession.builder.master("local[*]").appName("hm-local")
             .config("spark.driver.memory", "6g").config("spark.sql.shuffle.partitions", "16")
             .config("spark.ui.enabled", "false").getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    print("2) raw -> silver"); raw_to_silver.run(spark, lake, "all")
    print("3) silver -> gold"); silver_to_gold.run(spark, lake)
    spark.stop()
    print("4) metric SQL:")
    for k, v in run_sql(lake, os.path.join(lake, "metric_results")).items():
        print(f"   {k}: {v}")
