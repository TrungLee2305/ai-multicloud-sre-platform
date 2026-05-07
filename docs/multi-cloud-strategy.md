# Multi-Cloud Strategy

## Why Multi-Cloud

| Driver | Detail |
|--------|--------|
| Vendor risk | No single-cloud lock-in for critical workloads |
| Latency | Regional proximity — Alibaba for SEA/China, AWS for global |
| Cost | Spot/preemptible pricing competition between providers |
| Compliance | Data residency requirements per market |

## Cloud Allocation

| Cloud | Primary Use | Rationale |
|-------|-------------|-----------|
| AWS (EKS) | Global API, ML inference | Broadest service catalog, mature EKS |
| Alibaba (ACK) | SEA/China production | Regulatory, latency, local market |
| Azure (AKS) | Enterprise integrations | M365/AD dependencies |
| GCP (GKE) | Data pipelines, BigQuery | Best-in-class managed data services |

## Terraform Strategy

Shared modules in `terraform/modules/` provide consistent abstractions:

- `eks-cluster` / `aks-cluster` / `gke-cluster` / `observability-stack`
- Cloud-specific configs in `terraform/<cloud>/`
- Common variables: cluster version, node sizes, tags schema

All clusters are tagged consistently:
```hcl
tags = {
  Project     = "ai-sre-platform"
  Environment = var.environment
  Cloud       = var.cloud_provider
  ManagedBy   = "terraform"
}
```

## Observability Unification

Single Grafana instance federates Prometheus from all clouds via:
- Thanos (global query layer)
- Loki with cloud-specific tenant IDs
- Unified alert routing to PagerDuty regardless of origin cloud

Cloud-native logging (CloudWatch, Azure Monitor, Alibaba SLS, Google Cloud Logging) is forwarded to centralized Loki via FluentBit DaemonSet on each cluster.

## Networking

No cross-cloud VPC peering in PoC. Each cloud is isolated.

For production: Cloudflare for global load balancing + health routing across cloud endpoints.

## Incident Response Across Clouds

AI triage agent is cloud-agnostic — it reads from whichever cluster fires the alert, using the kubeconfig context associated with that cluster. Context is stored in AWS Secrets Manager and pulled at runtime.

## Cost Model

| Cloud | Resource | Monthly Est. |
|-------|----------|--------------|
| AWS | EKS cluster (3 nodes m5.xl) | ~$450 |
| Azure | AKS cluster (3 nodes D4s_v3) | ~$520 |
| GCP | GKE cluster (3 nodes n2-std-4) | ~$390 |
| Alibaba | ACK cluster (3 nodes g6.xl) | ~$280 |
| Observability | Prometheus/Grafana/Loki | ~$150 |
| **Total PoC** | | **~$1,790/mo** |

Spot/preemptible for non-critical workloads: ~40% savings on worker nodes.
