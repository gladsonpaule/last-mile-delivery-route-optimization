"""
s3_utils.py
------------
Thin wrapper around boto3 for pulling raw GPS telemetry / order data down
from S3 and pushing processed analytical outputs back up.

Credentials are resolved the standard boto3 way (environment variables,
~/.aws/credentials, or an instance/role profile) — nothing is hard-coded
here. Set DELIVERY_S3_BUCKET / AWS_REGION env vars to point this at your
own bucket (see config.py).

This module is written to run against real AWS. If no credentials are
configured, `is_s3_available()` returns False and the pipeline (main.py)
transparently falls back to the local data/raw files produced by
generate_data.py, so the rest of the project still runs end-to-end.
"""
import logging
from pathlib import Path

import boto3
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError

from config import S3_BUCKET, S3_RAW_PREFIX, S3_PROCESSED_PREFIX, AWS_REGION

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _client():
    return boto3.client("s3", region_name=AWS_REGION)


def is_s3_available() -> bool:
    """Quick check so downstream scripts can decide whether to hit S3 or
    fall back to local sample data."""
    try:
        _client().head_bucket(Bucket=S3_BUCKET)
        return True
    except (NoCredentialsError, ClientError, BotoCoreError) as e:
        logger.warning("S3 not available (%s). Falling back to local data.", e)
        return False


def upload_file(local_path: str | Path, s3_key: str, bucket: str = S3_BUCKET):
    local_path = Path(local_path)
    client = _client()
    logger.info("Uploading %s -> s3://%s/%s", local_path, bucket, s3_key)
    client.upload_file(str(local_path), bucket, s3_key)
    return f"s3://{bucket}/{s3_key}"


def upload_raw_telemetry(raw_dir: Path):
    """Push the raw CSVs generated locally up to the 'landing zone' prefix,
    mimicking how a fleet-telematics export would land in S3."""
    uploaded = []
    for csv_file in Path(raw_dir).glob("*.csv"):
        key = f"{S3_RAW_PREFIX}{csv_file.name}"
        uploaded.append(upload_file(csv_file, key))
    return uploaded


def download_file(s3_key: str, local_path: str | Path, bucket: str = S3_BUCKET):
    local_path = Path(local_path)
    local_path.parent.mkdir(parents=True, exist_ok=True)
    client = _client()
    logger.info("Downloading s3://%s/%s -> %s", bucket, s3_key, local_path)
    client.download_file(bucket, s3_key, str(local_path))
    return local_path


def list_objects(prefix: str, bucket: str = S3_BUCKET):
    client = _client()
    paginator = client.get_paginator("list_objects_v2")
    keys = []
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            keys.append(obj["Key"])
    return keys


def upload_processed_outputs(processed_dir: Path):
    """Push cleaned / aggregated outputs back to S3 for Power BI (via the
    S3 connector) or Athena to pick up."""
    uploaded = []
    for csv_file in Path(processed_dir).glob("*.csv"):
        key = f"{S3_PROCESSED_PREFIX}{csv_file.name}"
        uploaded.append(upload_file(csv_file, key))
    return uploaded


if __name__ == "__main__":
    if is_s3_available():
        print(f"Connected to bucket: {S3_BUCKET}")
        print("Raw objects:", list_objects(S3_RAW_PREFIX))
    else:
        print("No AWS credentials/bucket configured — this is expected in local/dev runs.")
        print("Set AWS credentials and DELIVERY_S3_BUCKET to enable real S3 sync.")
