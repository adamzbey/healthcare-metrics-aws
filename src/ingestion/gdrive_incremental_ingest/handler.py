"""
Google Drive -> S3 incremental ingestion (AWS Lambda).

What it does, in plain words:
  1. Lists every file in the configured Google Drive folders (plus any single file ids).
  2. Looks each file up in a DynamoDB "manifest" table that remembers what we already copied.
  3. Copies only files that are NEW or CHANGED (different md5 checksum / modified time)
     into the S3 raw zone, streaming them in 16 MB parts so a 220 MB CSV never sits in memory.
  4. Records the copy in the manifest as "pending" and returns the datasets that still need
     processing, so the next step (Glue) only processes what changed.
  5. After Glue and the crawlers succeed, Step Functions calls this Lambda again with
     {"action": "mark_processed", "files": [...]} to clear "pending". If a run fails before that,
     the files stay pending and the next run processes them without copying them again.

Auth to Google Drive - three modes:
  public (default, no secret)  the course files are shared "anyone with the link", so each file in
                               config "public_files" is downloaded by id. No Google Cloud project needed.
                               Change detection: size + Last-Modified/ETag headers, then an md5 of the bytes.
  api_key                      secret {"api_key": "AIza..."}: lists the Drive folders (new files are picked
                               up automatically) and uses Drive's own md5Checksum/modifiedTime.
  service_account              secret = the full service-account JSON; share the folder with its e-mail.

Environment variables:
  RAW_BUCKET           S3 bucket for the data lake
  RAW_PREFIX           prefix for the raw zone (default "raw/gdrive")
  MANIFEST_TABLE       DynamoDB table name
  GDRIVE_SECRET_ARN    (optional) Secrets Manager secret holding an api_key or service-account JSON
  DATASETS_CONFIG      JSON string of config/datasets.json (set by CloudFormation), or path to a file
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from datetime import datetime, timezone
from typing import Iterator
from urllib.parse import urlencode

import boto3
import urllib3
from botocore.exceptions import ClientError

LOG = logging.getLogger()
LOG.setLevel(logging.INFO)

DRIVE_API = "https://www.googleapis.com/drive/v3"
PART_SIZE = int(os.environ.get("PART_SIZE_MB", "16")) * 1024 * 1024  # S3 multipart part size (min 5 MB)
HTTP = urllib3.PoolManager(retries=urllib3.Retry(total=5, backoff_factor=1.5, status_forcelist=[429, 500, 502, 503, 504]))

s3 = boto3.client("s3")
ddb = boto3.resource("dynamodb")
secrets = boto3.client("secretsmanager")


# ----------------------------------------------------------------------------- config
def load_config() -> dict:
    raw = os.environ.get("DATASETS_CONFIG", "")
    if raw.strip().startswith("{"):
        return json.loads(raw)
    path = raw or os.path.join(os.path.dirname(__file__), "datasets.json")
    with open(path) as fh:
        return json.load(fh)


def classify(file_name: str, datasets: list[dict]) -> str | None:
    for ds in datasets:
        if re.search(ds["pattern"], file_name):
            return ds["name"]
    return None


# ----------------------------------------------------------------------------- auth
class DriveAuth:
    """Returns either an Authorization header (service account) or an API-key query param."""

    def __init__(self, secret: dict):
        self.secret = secret
        self._token = None
        self._token_exp = 0.0

    def _service_account_token(self) -> str:
        # google-auth is packaged with the function (see requirements.txt)
        from google.oauth2 import service_account
        from google.auth.transport.requests import Request

        if self._token and time.time() < self._token_exp - 60:
            return self._token
        creds = service_account.Credentials.from_service_account_info(
            self.secret, scopes=["https://www.googleapis.com/auth/drive.readonly"]
        )
        creds.refresh(Request())
        self._token = creds.token
        self._token_exp = creds.expiry.replace(tzinfo=timezone.utc).timestamp() if creds.expiry else time.time() + 3000
        return self._token

    def apply(self, params: dict) -> tuple[dict, dict]:
        params = dict(params)
        params["supportsAllDrives"] = "true"
        if self.secret.get("type") == "service_account":
            return params, {"Authorization": f"Bearer {self._service_account_token()}"}
        params["key"] = self.secret["api_key"]
        return params, {}


def get_json(auth: DriveAuth, path: str, params: dict) -> dict:
    params, headers = auth.apply(params)
    resp = HTTP.request("GET", f"{DRIVE_API}/{path}?{urlencode(params)}", headers=headers)
    if resp.status != 200:
        raise RuntimeError(f"Drive API {path} failed {resp.status}: {resp.data[:300]!r}")
    return json.loads(resp.data)


FIELDS = "id,name,mimeType,md5Checksum,modifiedTime,size"


def list_folder(auth: DriveAuth, folder_id: str) -> Iterator[dict]:
    token = None
    while True:
        params = {
            "q": f"'{folder_id}' in parents and trashed = false",
            "fields": f"nextPageToken,files({FIELDS})",
            "pageSize": "1000",
            "includeItemsFromAllDrives": "true",
        }
        if token:
            params["pageToken"] = token
        page = get_json(auth, "files", params)
        for f in page.get("files", []):
            if f["mimeType"] == "application/vnd.google-apps.folder":
                yield from list_folder(auth, f["id"])  # recurse into sub-folders
            else:
                yield f
        token = page.get("nextPageToken")
        if not token:
            return


# ----------------------------------------------------------------------------- copy
def _multipart(chunks, bucket: str, key: str, metadata: dict, md5=None, expected: int | None = None) -> int:
    """Upload an iterator of byte chunks to S3 in PART_SIZE pieces. Returns bytes written.

    If the byte count differs from `expected`, the upload is aborted, so any earlier copy at `key` survives.
    """
    mpu = s3.create_multipart_upload(Bucket=bucket, Key=key, Metadata=metadata)
    parts, n, total, buf = [], 1, 0, bytearray()
    try:
        for chunk in chunks:
            if md5 is not None:
                md5.update(chunk)
            buf.extend(chunk)
            if len(buf) >= PART_SIZE:
                etag = s3.upload_part(Bucket=bucket, Key=key, UploadId=mpu["UploadId"], PartNumber=n, Body=bytes(buf))["ETag"]
                parts.append({"ETag": etag, "PartNumber": n})
                total += len(buf); n += 1; buf = bytearray()
        if buf or not parts:
            etag = s3.upload_part(Bucket=bucket, Key=key, UploadId=mpu["UploadId"], PartNumber=n, Body=bytes(buf))["ETag"]
            parts.append({"ETag": etag, "PartNumber": n}); total += len(buf)
        if expected is not None and total != expected:  # integrity check #1: byte count
            raise RuntimeError(f"size mismatch for {key.rsplit('/', 1)[-1]}: got {total}, source says {expected}")
        s3.complete_multipart_upload(Bucket=bucket, Key=key, UploadId=mpu["UploadId"], MultipartUpload={"Parts": parts})
    except Exception:
        s3.abort_multipart_upload(Bucket=bucket, Key=key, UploadId=mpu["UploadId"])
        raise
    return total


def stream_to_s3(auth: DriveAuth, f: dict, bucket: str, key: str) -> int:
    """Download a Drive file and upload it to S3 with multipart upload, part by part."""
    params, headers = auth.apply({"alt": "media", "acknowledgeAbuse": "true"})
    resp = HTTP.request("GET", f"{DRIVE_API}/files/{f['id']}?{urlencode(params)}", headers=headers, preload_content=False)
    if resp.status != 200:
        raise RuntimeError(f"download {f['name']} failed {resp.status}")
    try:
        return _multipart(resp.stream(1024 * 1024), bucket, key, {"gdrive-id": f["id"], "gdrive-md5": f.get("md5Checksum", "")},
                          expected=int(f["size"]) if f.get("size") else None)
    finally:
        resp.release_conn()


def is_changed(item: dict | None, f: dict) -> bool:
    if not item:
        return True
    return item.get("md5Checksum") != f.get("md5Checksum") or item.get("modifiedTime") != f.get("modifiedTime")


# ----------------------------------------------------------------------------- public-link mode
PUBLIC_URL = "https://drive.usercontent.google.com/download"


def ingest_public(file_id: str, name: str, item: dict | None, bucket: str, key: str, force: bool) -> dict | None:
    """Download a link-shared file without credentials. Returns manifest fields, or None if unchanged."""
    url = f"{PUBLIC_URL}?{urlencode({'id': file_id, 'export': 'download', 'confirm': 't'})}"
    resp = HTTP.request("GET", url, preload_content=False)
    try:
        if resp.status != 200:
            raise RuntimeError(f"download {name} failed {resp.status}")
        if "text/html" in resp.headers.get("Content-Type", ""):
            raise RuntimeError(f"{name}: Google returned a web page instead of the file (is it still shared 'anyone with the link'?)")
        size_hdr = resp.headers.get("Content-Length", "")
        version = resp.headers.get("ETag") or resp.headers.get("Last-Modified") or ""
        if not force and item and size_hdr and version and item.get("size_header") == size_hdr and item.get("version_header") == version:
            return None  # same size and same server version: skip without downloading
        md5 = hashlib.md5()
        total = _multipart(resp.stream(1024 * 1024), bucket, key, {"gdrive-id": file_id}, md5,
                           expected=int(size_hdr) if size_hdr else None)
    finally:
        resp.release_conn()
    if not force and item and item.get("md5Checksum") == md5.hexdigest():
        if item.get("s3_key") != key:  # same-day re-run writes to the same key: that is the only copy, keep it
            s3.delete_object(Bucket=bucket, Key=key)  # bytes identical to last copy: not a new version
        return None
    return {"md5Checksum": md5.hexdigest(), "modifiedTime": version, "size_header": size_hdr,
            "version_header": version, "size_bytes": total}


# ----------------------------------------------------------------------------- handler
def mark_processed(table, files: list[dict]) -> dict:
    """Clear the pending flag, but only if the file was not copied again since this run read it."""
    done = 0
    for f in files:
        try:
            table.update_item(
                Key={"file_id": f["file_id"]},
                UpdateExpression="SET pending = :no, processed_at = :now",
                ConditionExpression="ingested_at = :seen",
                ExpressionAttributeValues={":no": False, ":now": datetime.now(timezone.utc).isoformat(), ":seen": f["ingested_at"]})
            done += 1
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            LOG.info("newer copy of %s exists, left pending", f["file_id"])
    LOG.info("marked %s of %s files processed", done, len(files))
    return {"files_marked_processed": done}


def lambda_handler(event, context):
    if (event or {}).get("action") == "mark_processed":
        return mark_processed(ddb.Table(os.environ["MANIFEST_TABLE"]), event["files"])
    cfg = load_config()
    bucket = os.environ["RAW_BUCKET"]
    prefix = os.environ.get("RAW_PREFIX", "raw/gdrive").strip("/")
    table = ddb.Table(os.environ["MANIFEST_TABLE"])
    secret_arn = os.environ.get("GDRIVE_SECRET_ARN", "")
    force = bool((event or {}).get("force_full_reload"))
    only = set((event or {}).get("only_files", []))  # optional: limit a run to some file names
    ingest_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    new_objects, pending, skipped, unknown = [], [], 0, []

    def land(file_id: str, name: str, copy_fn) -> None:
        nonlocal skipped
        dataset = classify(name, cfg["datasets"])
        if not dataset:
            unknown.append(name); return
        if only and name not in only:
            return
        item = table.get_item(Key={"file_id": file_id}).get("Item")
        key = f"{prefix}/{dataset}/ingest_date={ingest_date}/{name}"
        meta = copy_fn(item, key)
        if meta is None:
            skipped += 1; LOG.info("unchanged: %s", name)
            if item.get("pending"):  # copied by an earlier run that failed before processing finished
                pending.append({"file_id": file_id, "dataset": dataset, "ingested_at": item["ingested_at"]})
                LOG.info("still pending from an earlier run: %s", name)
            return
        ingested_at = datetime.now(timezone.utc).isoformat()
        table.put_item(Item={"file_id": file_id, "file_name": name, "dataset": dataset, "s3_key": key,
                             "ingested_at": ingested_at, "pending": True, **meta})
        pending.append({"file_id": file_id, "dataset": dataset, "ingested_at": ingested_at})
        new_objects.append({"dataset": dataset, "s3_key": key, "bytes": meta["size_bytes"]})
        LOG.info("copied %s -> s3://%s/%s (%s bytes)", name, bucket, key, meta["size_bytes"])

    if not secret_arn:  # ---------------- public-link mode
        mode = "public"
        for fid, name in cfg["public_files"].items():
            land(fid, name, lambda item, key, fid=fid, name=name: ingest_public(fid, name, item, bucket, key, force))
    else:               # ---------------- Drive API mode (api_key or service_account)
        secret = json.loads(secrets.get_secret_value(SecretId=secret_arn)["SecretString"])
        mode = "service_account" if secret.get("type") == "service_account" else "api_key"
        auth = DriveAuth(secret)
        files = []
        for folder in cfg.get("drive_folder_ids", []):
            files.extend(list_folder(auth, folder))
        seen = {f["id"] for f in files}
        for fid in cfg.get("drive_file_ids", []):
            if fid not in seen:
                files.append(get_json(auth, f"files/{fid}", {"fields": FIELDS}))

        def api_copy(item, key, f):
            if not force and not is_changed(item, f):
                return None
            size = stream_to_s3(auth, f, bucket, key)
            return {"md5Checksum": f.get("md5Checksum", ""), "modifiedTime": f.get("modifiedTime", ""), "size_bytes": size}

        for f in files:
            land(f["id"], f["name"], lambda item, key, f=f: api_copy(item, key, f))

    result = {
        "mode": mode,
        "ingest_date": ingest_date,
        "files_copied": len(new_objects),
        "files_unchanged": skipped,
        "unrecognised_files": unknown,
        "new_objects": new_objects,
        "pending_files": pending,  # copied now, or by an earlier run that failed before processing finished
        "datasets_changed": ",".join(sorted({p["dataset"] for p in pending})) or "none",
        "has_changes": bool(pending),
    }
    LOG.info(json.dumps({k: v for k, v in result.items() if k not in ("new_objects", "pending_files")}))
    return result
