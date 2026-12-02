"""Small helpers shared by the Glue job entry points (argument parsing, writing small text files)."""
from __future__ import annotations

import os


def get_args(argv: list[str]) -> dict:
    defaults = {"LAKE_ROOT": None, "DATASETS": "all", "JOB_NAME": "hm-raw-to-silver"}
    try:  # inside AWS Glue
        from awsglue.utils import getResolvedOptions
        defaults.update(getResolvedOptions(argv, [k for k in ("JOB_NAME", "LAKE_ROOT") if f"--{k}" in argv]))
        if "--DATASETS" in argv:
            defaults.update(getResolvedOptions(argv, ["DATASETS"]))
    except ImportError:  # local run
        for i, a in enumerate(argv):
            if a.startswith("--") and i + 1 < len(argv):
                defaults[a[2:]] = argv[i + 1]
    if not defaults["LAKE_ROOT"]:
        raise SystemExit("--LAKE_ROOT is required")
    return defaults


def write_text(spark: SparkSession, path: str, text: str) -> None:
    if path.startswith("s3://"):
        import boto3
        bucket, key = path[5:].split("/", 1)
        boto3.client("s3").put_object(Bucket=bucket, Key=key, Body=text.encode())
    else:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)
