# Pipeline diagrams

## 1. CI pipeline (GitHub Actions)

Runs on every push and pull request. The image is only built and pushed on `main`.

```mermaid
flowchart LR
    push["Push to main or pull request"] --> test["test<br/>pytest, mocked S3"]
    push --> tf["terraform<br/>fmt + validate (root and provider)"]
    push --> mf["manifests<br/>kubeconform"]
    test --> img
    tf --> img
    mf --> img
    img["image<br/>build + push, main only"] --> ghcr[("GHCR<br/>s3-copy-job:sha")]
```

## 2. Runtime design (target state)

Copy job runs in EKS and reads only the provider's prefix, then writes only to ours.

```mermaid
flowchart LR
    subgraph provider["Provider AWS account"]
        pb[("Provider bucket<br/>incoming/")]
    end
    subgraph ours["Our AWS account"]
        role["IAM role<br/>s3-copy-job"]
        db[("Our bucket<br/>trials/, versioned, TLS only")]
        subgraph eks["EKS cluster, namespace: ingest"]
            cj["CronJob every 15 min<br/>concurrencyPolicy: Forbid"]
            sa["ServiceAccount s3-copy-job"]
        end
    end
    cj --> sa
    sa -. "IRSA: assumes role" .-> role
    role -- "ListBucket + GetObject<br/>(bucket policy grants it)" --> pb
    cj -- "PutObject" --> db
    cj -. "failures.json" .-> scratch["emptyDir /scratch"]
```

The dotted arrows show relationships that are set up but not yet run against real AWS.
