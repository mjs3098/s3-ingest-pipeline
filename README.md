# S3 ingest pipeline (practice project)

A small practice project: copy objects from a third-party S3 bucket into our own bucket,
deployed to Kubernetes through a CI/CD pipeline.

Status: work in progress. Pipeline and Kubernetes manifests are in place. The copy job and
Terraform are next.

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
