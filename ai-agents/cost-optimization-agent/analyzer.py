"""Cost optimization agent — identifies waste across multi-cloud k8s workloads."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import yaml

from ai_agents.shared.llm_client import LLMClient, LLMConfig, Provider
from ai_agents.shared.telemetry_ingestion import KubernetesCollector, PrometheusCollector


SYSTEM_PROMPT = """
You are a FinOps expert analyzing Kubernetes workloads for cost optimization opportunities.

Analyze CPU/memory requests vs actual usage, idle nodes, over-provisioned clusters,
unused PVCs, and workloads that could move to spot/preemptible instances.

Output format (YAML):
```yaml
total_estimated_monthly_waste_usd: 0
findings:
  - type: over_provisioned|idle_resource|spot_candidate|unused_storage|oversized_node
    resource: ""
    namespace: ""
    current_cost_usd_month: 0
    potential_saving_usd_month: 0
    recommendation: ""
    effort: low|medium|high
    risk: low|medium|high
priority_actions:
  - ""
```
""".strip()


@dataclass
class WorkloadMetrics:
    namespace: str
    deployment: str
    cpu_requested_m: float
    cpu_used_p90_m: float
    memory_requested_mb: float
    memory_used_p90_mb: float
    replicas: int


def collect_workload_metrics(
    namespace: str,
    prometheus_url: str = "http://prometheus.observability.svc:9090",
) -> list[WorkloadMetrics]:
    prom = PrometheusCollector(url=prometheus_url)
    k8s = KubernetesCollector()

    snapshot = k8s.snapshot(namespace)
    results = []

    for dep in snapshot.deployment_statuses:
        name = dep["name"]
        try:
            cpu_req = prom.query(
                f'kube_pod_container_resource_requests{{namespace="{namespace}",resource="cpu",container="{name}"}}'
            )
            cpu_used = prom.query_range(
                f'quantile_over_time(0.9, rate(container_cpu_usage_seconds_total{{namespace="{namespace}",container="{name}"}}[5m])[30m:1m])',
                minutes=30,
            )
            mem_req = prom.query(
                f'kube_pod_container_resource_requests{{namespace="{namespace}",resource="memory",container="{name}"}}'
            )
            mem_used = prom.query_range(
                f'quantile_over_time(0.9, container_memory_working_set_bytes{{namespace="{namespace}",container="{name}"}}[30m:1m])',
                minutes=30,
            )

            cpu_req_val = cpu_req[0].values[0][1] * 1000 if cpu_req else 0
            cpu_used_val = (cpu_used[0].values[-1][1] * 1000) if cpu_used else 0
            mem_req_val = mem_req[0].values[0][1] / 1024 / 1024 if mem_req else 0
            mem_used_val = (mem_used[0].values[-1][1] / 1024 / 1024) if mem_used else 0

            results.append(WorkloadMetrics(
                namespace=namespace,
                deployment=name,
                cpu_requested_m=cpu_req_val,
                cpu_used_p90_m=cpu_used_val,
                memory_requested_mb=mem_req_val,
                memory_used_p90_mb=mem_used_val,
                replicas=dep.get("desired") or 1,
            ))
        except Exception as e:
            print(f"[cost] Failed to collect metrics for {name}: {e}")

    return results


def analyze_costs(
    namespaces: list[str],
    prometheus_url: str = "http://prometheus.observability.svc:9090",
) -> dict:
    all_metrics = []
    for ns in namespaces:
        all_metrics.extend(collect_workload_metrics(ns, prometheus_url))

    metrics_yaml = yaml.dump(
        [
            {
                "deployment": f"{m.namespace}/{m.deployment}",
                "replicas": m.replicas,
                "cpu_requested_m": round(m.cpu_requested_m, 1),
                "cpu_used_p90_m": round(m.cpu_used_p90_m, 1),
                "cpu_utilization_pct": round(m.cpu_used_p90_m / m.cpu_requested_m * 100, 1)
                if m.cpu_requested_m > 0 else 0,
                "memory_requested_mb": round(m.memory_requested_mb, 1),
                "memory_used_p90_mb": round(m.memory_used_p90_mb, 1),
                "memory_utilization_pct": round(m.memory_used_p90_mb / m.memory_requested_mb * 100, 1)
                if m.memory_requested_mb > 0 else 0,
            }
            for m in all_metrics
        ],
        default_flow_style=False,
    )

    llm = LLMClient(LLMConfig(
        provider=Provider.CLAUDE,
        model="claude-sonnet-4-6",
        max_tokens=4096,
        temperature=0.0,
        system_prompt=SYSTEM_PROMPT,
    ))

    response = llm.complete(f"Analyze these workload metrics and identify cost savings:\n\n{metrics_yaml}")

    raw = response.content
    if "```yaml" in raw:
        raw = raw.split("```yaml")[1].split("```")[0].strip()

    return yaml.safe_load(raw)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--namespaces", nargs="+", default=["production", "staging"])
    parser.add_argument("--prometheus-url", default="http://prometheus.observability.svc:9090")
    args = parser.parse_args()

    result = analyze_costs(args.namespaces, args.prometheus_url)
    print(yaml.dump(result, default_flow_style=False))
