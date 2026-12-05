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

## 3. What happens when you deploy a service to Kubernetes

`kubectl apply` sends a manifest to the cluster. Each step below hands off to the next.

```mermaid
flowchart TD
    A["kubectl apply -f deployment.yaml"] --> B["API server<br/>authenticate and authorise"]
    B --> C["Admission controllers<br/>mutate, then validate"]
    C --> D[("etcd<br/>desired state saved")]
    D --> E["Deployment controller<br/>creates a ReplicaSet"]
    E --> F["ReplicaSet controller<br/>creates Pods"]
    F --> G["Scheduler<br/>filter and score nodes, assign each Pod"]
    G --> H["kubelet on the node<br/>pull image, CNI network, volumes, start containers"]
    H --> I["Readiness probe passes"]
    I --> J["Endpoints updated<br/>kube-proxy routes Service traffic to ready Pods"]
```
