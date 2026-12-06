"""Step-by-step lab for the S3 copy job. Runs entirely against a fake S3 (moto), no AWS cost.

Usage:
    python labs/walkthrough.py          # pauses before each step (press Enter to continue)
    python labs/walkthrough.py --auto   # runs everything without pausing
"""

import inspect
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.update(AWS_ACCESS_KEY_ID="testing", AWS_SECRET_ACCESS_KEY="testing", AWS_DEFAULT_REGION="eu-north-1")

import boto3
from moto import mock_aws

import copy_job
from copy_job import Config

REGION = "eu-north-1"
AUTO = "--auto" in sys.argv


def pause(step_title):
    print(f"\n{'=' * 70}\n{step_title}\n{'=' * 70}")
    if not AUTO:
        input("Press Enter to run this step...")


def show_code(*functions):
    """Print the source of the functions this step uses, so you can read them alongside the output."""
    for fn in functions:
        print(f"\n--- code: {fn.__name__} (copy_job.py line {inspect.getsourcelines(fn)[1]}) ---")
        print(inspect.getsource(fn).rstrip())


def show_bucket(s3, bucket, prefix="", label=""):
    resp = s3.list_objects_v2(Bucket=bucket, Prefix=prefix)
    items = resp.get("Contents", [])
    print(f"\n[{label or bucket}] {len(items)} object(s)")
    for o in items:
        print(f"   {o['Key']:<28} {o['Size']:>5} bytes")
    if not items:
        print("   (empty)")


def show_summary(summary):
    print(f"\nresult: copied={summary.copied}  skipped={summary.skipped}  failed={len(summary.failed)}")
    for f in summary.failed:
        print(f"   failed: {f['key']} -> {f['error']}")


def main():
    with mock_aws():
        s3 = boto3.client("s3", region_name=REGION)
        for b in ("provider-bucket", "our-bucket"):
            s3.create_bucket(Bucket=b, CreateBucketConfiguration={"LocationConstraint": REGION})

        cfg = Config(
            source_bucket="provider-bucket",
            dest_bucket="our-bucket",
            source_prefix="incoming/",
            dest_prefix="trials/",
            failures_file=os.path.join(tempfile.mkdtemp(), "failures.json"),
        )

        # Step 1: set up the provider's data
        pause("STEP 1: the provider puts files in their bucket")
        for key, body in [("incoming/a.csv", b"a" * 10),
                          ("incoming/sub/b.csv", b"b" * 25),
                          ("other/ignored.csv", b"x" * 5)]:
            s3.put_object(Bucket="provider-bucket", Key=key, Body=body)
        show_bucket(s3, "provider-bucket", label="provider bucket, everything")
        print("\nCheck: only incoming/ should be copied. other/ is outside the prefix.")

        # Step 2: listing
        pause("STEP 2: the job lists objects under the source prefix")
        show_code(copy_job.list_source_objects)
        print("\nOutput:")
        for key, size in copy_job.list_source_objects(s3, cfg):
            print(f"   found {key} ({size} bytes)")
        print("\nCheck: other/ignored.csv should NOT appear in the list.")

        # Step 3: first run
        pause("STEP 3: first run copies everything under incoming/")
        show_code(copy_job.already_copied, copy_job.copy_one)
        summary = copy_job.run(s3, cfg)
        show_summary(summary)
        show_bucket(s3, "our-bucket", prefix="trials/", label="our bucket after run 1")
        print("\nCheck: trials/a.csv and trials/sub/b.csv exist, with the same sizes as the source.")

        # Step 4: second run, same data
        pause("STEP 4: second run with unchanged data (idempotency)")
        summary = copy_job.run(s3, cfg)
        show_summary(summary)
        print("\nCheck: copied=0 and skipped=2. Rerunning must not create duplicates.")

        # Step 5: provider changes a file
        pause("STEP 5: provider changes a.csv, so its size changes")
        s3.put_object(Bucket="provider-bucket", Key="incoming/a.csv", Body=b"a" * 99)
        summary = copy_job.run(s3, cfg)
        show_summary(summary)
        print("\nCheck: a.csv was recopied (copied=1) and b.csv was skipped.")
        print("Limit to note: a change that keeps the same size would be skipped. Checksums fix this.")

        # Step 6: a failure mid-batch
        pause("STEP 6: one file fails; the job should keep going and record it")
        s3.put_object(Bucket="provider-bucket", Key="incoming/new.csv", Body=b"n" * 3)
        s3.put_object(Bucket="provider-bucket", Key="incoming/sub/b.csv", Body=b"b" * 40)
        real_copy = copy_job.copy_one

        def broken_copy(s3c, c, key, size):
            if key.endswith("b.csv"):
                raise RuntimeError("simulated AccessDenied")
            return real_copy(s3c, c, key, size)

        copy_job.copy_one = broken_copy
        try:
            summary = copy_job.run(s3, cfg)
        finally:
            copy_job.copy_one = real_copy
        show_summary(summary)
        copy_job.write_failures(cfg.failures_file, summary.failed)
        with open(cfg.failures_file) as fh:
            print(f"\nfailures.json contents: {json.dumps(json.load(fh))}")
        show_bucket(s3, "our-bucket", prefix="trials/", label="our bucket after run 3")
        print("\nCheck: new.csv was copied, the job continued past b.csv, and b.csv is in failures.json.")
        print("Also check: trials/sub/b.csv is still 25 bytes. The provider has a 40-byte version, but the failed copy did not overwrite ours.")

        print("\nLab complete. Next: read copy_job.py from top to bottom, and find each step above in it.")


if __name__ == "__main__":
    main()
