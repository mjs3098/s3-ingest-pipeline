"""Copy new objects from a provider S3 bucket into our own bucket.

Idempotent: objects already present in the destination with the same size are skipped,
so the job can be rerun safely (for example, by a Kubernetes CronJob retry).

Configuration (environment variables):
    SOURCE_BUCKET   provider bucket to read from (required)
    SOURCE_PREFIX   only copy keys under this prefix (default: all keys)
    DEST_BUCKET     our bucket to write to (required)
    DEST_PREFIX     prefix to write under in the destination (default: none)
    FAILURES_FILE   where to write failed keys as JSON (default: failures.json)

Exit code is 0 when every object is copied or already present, 1 when any copy failed.
"""

import json
import logging
import os
import sys
from dataclasses import dataclass, field

import boto3
from botocore.exceptions import ClientError

log = logging.getLogger("copy_job")


@dataclass
class Config:
    source_bucket: str
    dest_bucket: str
    source_prefix: str = ""
    dest_prefix: str = ""
    failures_file: str = "failures.json"

    @classmethod
    def from_env(cls) -> "Config":
        try:
            return cls(
                source_bucket=os.environ["SOURCE_BUCKET"],
                dest_bucket=os.environ["DEST_BUCKET"],
                source_prefix=os.environ.get("SOURCE_PREFIX", ""),
                dest_prefix=os.environ.get("DEST_PREFIX", ""),
                failures_file=os.environ.get("FAILURES_FILE", "failures.json"),
            )
        except KeyError as missing:
            raise SystemExit(f"Missing required environment variable: {missing.args[0]}")


@dataclass
class Summary:
    copied: int = 0
    skipped: int = 0
    failed: list = field(default_factory=list)


def dest_key_for(source_key: str, cfg: Config) -> str:
    """Map a source key to its destination key, swapping the source prefix for the dest prefix."""
    relative = source_key[len(cfg.source_prefix):]
    return cfg.dest_prefix + relative


def list_source_objects(s3, cfg: Config):
    """Yield (key, size) for every object under the source prefix."""
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=cfg.source_bucket, Prefix=cfg.source_prefix):
        for obj in page.get("Contents", []):
            yield obj["Key"], obj["Size"]


def already_copied(s3, bucket: str, key: str, size: int) -> bool:
    """True if the destination already has this key with the same size."""
    try:
        head = s3.head_object(Bucket=bucket, Key=key)
    except ClientError as err:
        if err.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
            return False
        raise
    return head["ContentLength"] == size


def copy_one(s3, cfg: Config, key: str, size: int) -> None:
    """Copy one object and verify the destination size matches the source."""
    dest_key = dest_key_for(key, cfg)
    s3.copy(
        CopySource={"Bucket": cfg.source_bucket, "Key": key},
        Bucket=cfg.dest_bucket,
        Key=dest_key,
    )  # managed transfer: multipart for large objects, retries built in
    dest_size = s3.head_object(Bucket=cfg.dest_bucket, Key=dest_key)["ContentLength"]
    if dest_size != size:
        raise IOError(f"size mismatch for {key}: source {size}, destination {dest_size}")


def run(s3, cfg: Config) -> Summary:
    summary = Summary()
    for key, size in list_source_objects(s3, cfg):
        try:
            if already_copied(s3, cfg.dest_bucket, dest_key_for(key, cfg), size):
                summary.skipped += 1
                continue
            copy_one(s3, cfg, key, size)
            summary.copied += 1
            log.info("copied %s", key)
        except Exception as exc:  # record and continue; one bad object shouldn't stop the batch
            log.error("failed %s: %s", key, exc)
            summary.failed.append({"key": key, "error": str(exc)})
    return summary


def write_failures(path: str, failed: list) -> None:
    """Write failures to a file that a later step (or an SQS dead-letter queue) can pick up."""
    with open(path, "w") as fh:
        json.dump(failed, fh, indent=2)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = Config.from_env()
    s3 = boto3.client("s3")
    summary = run(s3, cfg)
    write_failures(cfg.failures_file, summary.failed)
    log.info("done: copied=%d skipped=%d failed=%d", summary.copied, summary.skipped, len(summary.failed))
    return 1 if summary.failed else 0


if __name__ == "__main__":
    sys.exit(main())
