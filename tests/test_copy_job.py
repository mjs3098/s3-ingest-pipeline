import boto3
import pytest
from moto import mock_aws

import copy_job
from copy_job import Config, run

REGION = "eu-west-1"


@pytest.fixture
def buckets():
    """Provider (source) and our (destination) buckets, both empty, inside a mocked AWS."""
    with mock_aws():
        s3 = boto3.client("s3", region_name=REGION)
        for name in ("provider-bucket", "our-bucket"):
            s3.create_bucket(
                Bucket=name,
                CreateBucketConfiguration={"LocationConstraint": REGION},
            )
        yield s3


def put(s3, bucket, key, body=b"data"):
    s3.put_object(Bucket=bucket, Key=key, Body=body)


def cfg(**overrides):
    base = dict(
        source_bucket="provider-bucket",
        dest_bucket="our-bucket",
        source_prefix="incoming/",
        dest_prefix="trials/",
    )
    base.update(overrides)
    return Config(**base)


def dest_keys(s3):
    resp = s3.list_objects_v2(Bucket="our-bucket", Prefix="trials/")
    return sorted(o["Key"] for o in resp.get("Contents", []))


def test_copies_objects_and_maps_prefix(buckets):
    put(buckets, "provider-bucket", "incoming/a.csv", b"aaa")
    put(buckets, "provider-bucket", "incoming/sub/b.csv", b"bb")
    put(buckets, "provider-bucket", "other/ignored.csv", b"x")

    summary = run(buckets, cfg())

    assert summary.copied == 2
    assert summary.skipped == 0
    assert summary.failed == []
    assert dest_keys(buckets) == ["trials/a.csv", "trials/sub/b.csv"]


def test_rerun_is_idempotent(buckets):
    put(buckets, "provider-bucket", "incoming/a.csv", b"aaa")

    first = run(buckets, cfg())
    second = run(buckets, cfg())

    assert first.copied == 1
    assert second.copied == 0
    assert second.skipped == 1
    assert dest_keys(buckets) == ["trials/a.csv"]


def test_size_change_at_source_is_recopied(buckets):
    put(buckets, "provider-bucket", "incoming/a.csv", b"aaa")
    run(buckets, cfg())

    put(buckets, "provider-bucket", "incoming/a.csv", b"aaaaaaaa")  # provider overwrote it
    summary = run(buckets, cfg())

    assert summary.copied == 1
    body = buckets.get_object(Bucket="our-bucket", Key="trials/a.csv")["Body"].read()
    assert body == b"aaaaaaaa"


def test_one_failure_does_not_stop_the_batch(buckets, monkeypatch):
    put(buckets, "provider-bucket", "incoming/bad.csv", b"bad")
    put(buckets, "provider-bucket", "incoming/good.csv", b"good")

    real_copy = copy_job.copy_one

    def flaky_copy(s3, c, key, size):
        if key.endswith("bad.csv"):
            raise RuntimeError("simulated access denied")
        return real_copy(s3, c, key, size)

    monkeypatch.setattr(copy_job, "copy_one", flaky_copy)
    summary = run(buckets, cfg())

    assert summary.copied == 1
    assert summary.failed == [{"key": "incoming/bad.csv", "error": "simulated access denied"}]
    assert dest_keys(buckets) == ["trials/good.csv"]


def test_dest_key_mapping_without_prefixes():
    c = cfg(source_prefix="", dest_prefix="")
    assert copy_job.dest_key_for("x/y.csv", c) == "x/y.csv"
