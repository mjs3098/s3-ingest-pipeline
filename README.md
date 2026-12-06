# S3 ingest pipeline (practice project)

A small practice project: copy objects from a third-party S3 bucket into our own bucket,
deployed to Kubernetes through a CI/CD pipeline.

Status: work in progress. Pipeline, Kubernetes manifests and the copy job (with tests) are in place.
Terraform is validated (not yet applied). The CronJob manifest is written and deployable; not yet run on a cluster. CI (GitHub Actions) builds the copy-job image to GHCR on each push to main.

**AWS deployment: not started.** The AWS organisation's service control policies restrict member accounts to `us-east-1`, `us-west-2` and `eu-north-1`. `eu-west-1` is blocked there, so deploy to `eu-north-1`. The `eu-west-1` default in the Terraform and the test commands below is a leftover and needs changing before deployment. Guardrail policies in the management account are not to be edited to get around this.

## Layout

- `copy_job.py`: the copy job
- `tests/`: pytest suite with mocked S3
- `Dockerfile.copy-job`: container image for the copy job
- `Dockerfile.hello-web`: example image: a static page served by busybox httpd
- `terraform/`: destination bucket, IRSA copy role, and provider-side grant (`terraform/provider/`)
- `k8s/copy-job-cronjob.yaml`: Namespace, ServiceAccount, ConfigMap and CronJob for the copy job
- `k8s/hello-web.yaml`, `k8s/hello-web-servicemonitor.yaml`: example web workload and its Prometheus scrape config
- `scripts/hello-web.sh`: generates the hello-web page at image build time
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
AWS_ACCESS_KEY_ID=testing AWS_SECRET_ACCESS_KEY=testing AWS_DEFAULT_REGION=eu-west-1 .venv/bin/python -m pytest -q
```

Configuration is by environment variable: `SOURCE_BUCKET`, `SOURCE_PREFIX`, `DEST_BUCKET`, `DEST_PREFIX`.

## Architecture and CI

Diagrams (rendered by GitHub): [docs/pipeline-diagram.md](docs/pipeline-diagram.md)

- **CI:** GitHub Actions runs tests, Terraform checks and manifest validation on every push. On `main`, it builds the copy-job image and pushes it to GitHub Container Registry.
- **Runtime (target):** a Kubernetes CronJob in the `ingest` namespace assumes an IAM role through its service account. The role reads only the provider's `incoming/` prefix and writes only to our `trials/` prefix, in a separate AWS account.
