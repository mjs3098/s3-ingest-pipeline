# S3 ingest pipeline (practice project)

A small practice project: copy objects from a third-party S3 bucket into our own bucket,
deployed to Kubernetes through a CI/CD pipeline.

Status: work in progress. Pipeline, Kubernetes manifests and the copy job (with tests) are in place.
Terraform is validated (not yet applied). The CronJob manifest is written and deployable; not yet run on a cluster. CI (GitHub Actions) builds the copy-job image to GHCR on each push to main.

## Layout

- `.gitlab-ci.yml`: pipeline definition
- `Dockerfile`: container image for the job
- `k8s/`: Kubernetes manifests
- `hello.sh`: placeholder payload from the first pipeline exercise

## Planned design

- Cross-account read from the provider bucket with a least-privilege IAM role.
- Idempotent copy with checksum verification.
- Failures routed to a dead-letter queue.
- Destination bucket: owner-enforced ownership, versioning, KMS encryption.
- Infrastructure in Terraform. Workload deployed as a Kubernetes CronJob.

No AWS account access is shared. Credentials are never stored in this repo.

## Copy job

`copy_job.py` lists objects under the source prefix, skips any already copied with the same
size, copies the rest with a managed transfer, and checks the destination size afterwards.
Failures go to `failures.json` and the job exits non-zero, so the pipeline can flag them.

Run the tests (mocked S3, no AWS account needed):

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
AWS_ACCESS_KEY_ID=testing AWS_SECRET_ACCESS_KEY=testing AWS_DEFAULT_REGION=eu-west-1 .venv/bin/python -m pytest -q
```

Configuration is by environment variable: `SOURCE_BUCKET`, `SOURCE_PREFIX`, `DEST_BUCKET`, `DEST_PREFIX`.
