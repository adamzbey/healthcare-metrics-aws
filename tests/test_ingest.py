"""Ingestion Lambda tests: fake Google Drive + fake AWS (moto). Run: pytest -q tests"""
import importlib
import io
import json
import os
import sys

import boto3
import pytest
from moto import mock_aws

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src", "ingestion", "gdrive_incremental_ingest"))

FILES = {"F1": ("PBJ_Daily_Nurse_Staffing_Q2_2024.csv", b"PROVNUM,WorkDate\n015009,20240401\n" * 200000),
         "F2": ("NH_ProviderInfo_Oct2024.csv", b"a,b\n1,2\n"),
         "F3": ("random_notes.txt", b"hello")}


class FakeResp:
    def __init__(self, body, ctype="text/csv", version="v1"):
        self.status, self._b = 200, body
        self.headers = {"Content-Type": ctype, "Content-Length": str(len(body)), "ETag": version}
        self.data = body
    def stream(self, n):
        bio = io.BytesIO(self._b)
        while chunk := bio.read(n):
            yield chunk
    def release_conn(self):
        pass


@pytest.fixture
def env(monkeypatch):
    with mock_aws():
        monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
        monkeypatch.setenv("RAW_BUCKET", "lake")
        monkeypatch.setenv("MANIFEST_TABLE", "manifest")
        monkeypatch.delenv("GDRIVE_SECRET_ARN", raising=False)
        cfg = json.load(open(os.path.join(ROOT, "config", "datasets.json")))
        cfg["public_files"] = {k: v[0] for k, v in FILES.items()}
        monkeypatch.setenv("DATASETS_CONFIG", json.dumps(cfg))
        boto3.client("s3").create_bucket(Bucket="lake")
        boto3.client("dynamodb").create_table(TableName="manifest", BillingMode="PAY_PER_REQUEST",
            KeySchema=[{"AttributeName": "file_id", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "file_id", "AttributeType": "S"}])
        import handler
        importlib.reload(handler)
        handler.handler_version = {"F1": "v1", "F2": "v1"}
        def fake_request(method, url, **kw):
            fid = url.split("id=")[1].split("&")[0]
            return FakeResp(FILES[fid][1], version=handler.handler_version.get(fid, "v1"))
        monkeypatch.setattr(handler.HTTP, "request", fake_request)
        yield handler


def keys():
    return sorted(o["Key"] for o in boto3.client("s3").list_objects_v2(Bucket="lake").get("Contents", []))


def test_first_run_copies_recognised_files_only(env):
    out = env.lambda_handler({}, None)
    assert out["files_copied"] == 2 and out["unrecognised_files"] == ["random_notes.txt"]
    assert any("pbj_daily_nurse_staffing/ingest_date=" in k for k in keys())
    body = boto3.client("s3").get_object(Bucket="lake", Key=[k for k in keys() if "PBJ" in k][0])["Body"].read()
    assert body == FILES["F1"][1]  # multipart reassembled byte-for-byte (file > 1 part)


def test_second_run_is_incremental(env):
    env.lambda_handler({}, None)
    out = env.lambda_handler({}, None)
    assert out["files_copied"] == 0 and out["files_unchanged"] == 2 and not out["has_changes"]


def test_changed_file_is_recopied(env):
    env.lambda_handler({}, None)
    env.handler_version["F2"] = "v2"
    FILES["F2"] = (FILES["F2"][0], b"a,b\n1,3\n")
    out = env.lambda_handler({}, None)
    assert out["files_copied"] == 1 and out["datasets_changed"] == "nh_provider_info"


def test_html_instead_of_file_fails_loudly(env, monkeypatch):
    monkeypatch.setattr(env.HTTP, "request", lambda *a, **k: FakeResp(b"<html>", ctype="text/html"))
    with pytest.raises(RuntimeError, match="web page"):
        env.lambda_handler({}, None)
