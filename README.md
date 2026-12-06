# S3 ingest pipeline (practice project)

A small practice project: copy objects from a third-party S3 bucket into our own bucket,
deployed to Kubernetes through a CI/CD pipeline.

Status: work in progress. Pipeline, Kubernetes manifests and the copy job (with tests) are in place.
Terraform is validated (not yet applied). The CronJob manifest is written and deployable; not yet run on a cluster. CI (GitHub Actions) builds the copy-job image to GHCR on each push to main.

**AWS live test: first run done** (single account, see [Live run](#live-run-on-aws)). **Cross-account and cluster deployment: not started.** The AWS organisation's service control policies restrict member accounts to `us-east-1`, `us-west-2` and `eu-north-1`. `eu-west-1` is blocked there, so deploy to `eu-north-1`. The `eu-west-1` default in the Terraform and the test commands below is a leftover and needs changing before deployment. The organisation's guardrail policies should not be edited to work around this.

## Layout

- `copy_job.py`: the copy job
- `tests/`: pytest suite with mocked S3
- `Dockerfile.copy-job`: container image for the copy job
- `terraform/`: destination bucket, IRSA copy role, and provider-side grant (`terraform/provider/`)
- `k8s/copy-job-cronjob.yaml`: Namespace, ServiceAccount, ConfigMap and CronJob for the copy job
- `.github/workflows/ci.yml`: CI pipeline (GitHub Actions)

## Flow

```mermaid
flowchart TD
    CJ["CronJob s3-copy-job<br/>every 15 min, no overlapping runs"] --> POD["Pod<br/>non-root, read-only root FS"]
    POD -->|"AssumeRoleWithWebIdentity<br/>(IRSA, this service account only)"| ROLE["IAM role s3-copy-job<br/>least privilege"]
    ROLE --> SRC[("Provider bucket<br/>prefix incoming/<br/>Get and List only")]
    ROLE --> DST[("Our bucket<br/>prefix trials/<br/>versioned, SSE-S3, TLS only")]
    POD -->|"list objects, paginated"| SRC
    SRC --> CHK{"HEAD destination key:<br/>same size?"}
    CHK -->|yes| SKIP["Skip"]
    CHK -->|no or missing| COPY["Managed copy"]
    COPY --> VERIFY{"Destination size<br/>matches source?"}
    COPY -.->|"write"| DST
    VERIFY -->|yes| OK["copied += 1"]
    VERIFY -->|no| FAIL["Record in failures, continue"]
    COPY -->|"exception"| FAIL
    OK --> END["End of run"]
    SKIP --> END
    FAIL --> END
    END -->|"write failures.json to /scratch"| EXIT{"Any failures?"}
    EXIT -->|no| DONE["Exit 0"]
    EXIT -->|yes| RETRY["Exit 1: Job retries<br/>backoffLimit 2, 30 min deadline"]
```

**CI** (GitHub Actions, on push to `main`): `test`, `terraform`, and `manifests` run in parallel. When all three pass, `image` builds `Dockerfile.copy-job` and pushes it to GHCR, tagged with the commit SHA and `latest`.

## Planned design

- Cross-account read from the provider bucket with a least-privilege IAM role. *(Implemented in Terraform.)*
- Idempotent copy. *(Implemented as a size check only. Comparing ETags or checksums is not implemented yet.)*
- Failures routed to a dead-letter queue. *(Not implemented. Failures are currently written to a pod-local file that is lost when the pod ends.)*
- Destination bucket: owner-enforced ownership, versioning, KMS encryption. *(Ownership, versioning and TLS-only are implemented. Encryption is SSE-S3, not KMS yet.)*
- Infrastructure in Terraform. Workload deployed as a Kubernetes CronJob.

No AWS account access is shared. Credentials are never stored in this repo.

## Copy job

`copy_job.py` lists objects under the source prefix, skips any already copied with the same
size, copies the rest with a managed transfer, and checks the destination size afterwards.
Failures go to `failures.json` and the job exits non-zero, so the pipeline can flag them.

Run the tests (mocked S3, no AWS account needed):

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
AWS_ACCESS_KEY_ID=testing AWS_SECRET_ACCESS_KEY=testing AWS_DEFAULT_REGION=eu-north-1 .venv/bin/python -m pytest -q
```

Configuration is by environment variable: `SOURCE_BUCKET`, `SOURCE_PREFIX`, `DEST_BUCKET`, `DEST_PREFIX`.

## Live run on AWS

The copy job has been run once against real S3 buckets in a single AWS account, in `eu-north-1`. Both buckets had public access blocked.

**Steps run from CloudShell:**
1. Created a provider bucket and a destination bucket, and uploaded `incoming/a.csv` to the provider bucket.
2. Uploaded `copy_job.py` to CloudShell.
3. Set `SOURCE_BUCKET`, `DEST_BUCKET`, `SOURCE_PREFIX=incoming/`, `DEST_PREFIX=trials/` and `AWS_REGION=eu-north-1`, then ran `python3 copy_job.py`.

**Result:** `copied=1 skipped=0 failed=0`, exit code 0, `failures.json` as `[]`. The destination bucket contained `trials/a.csv`, 24 bytes, matching the source.

**Cleanup:** both test buckets and their files were deleted after the runs.

**Second run, same data:** `copied=0 skipped=1 failed=0`, exit code 0. The skip path works on real S3, so reruns don't duplicate files.

**Not yet tested:**
- A separate provider account, so the cross-account role and bucket policy are exercised.
- Deployment as a Kubernetes CronJob with IRSA.

## Architecture and CI

Diagrams (rendered by GitHub): [docs/pipeline-diagram.md](docs/pipeline-diagram.md)

- **CI:** GitHub Actions runs tests, Terraform checks and manifest validation on every push. On `main`, it builds the copy-job image and pushes it to GitHub Container Registry.
- **Runtime (target):** a Kubernetes CronJob in the `ingest` namespace assumes an IAM role through its service account. The role reads only the provider's `incoming/` prefix and writes only to our `trials/` prefix, in a separate AWS account.
