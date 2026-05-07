"""Incident triage pipeline — entry point for AI-assisted SRE response."""

from __future__ import annotations

import argparse
import uuid
from datetime import datetime

import yaml

from ai_agents.shared.context_store import ContextStore, IncidentContext
from ai_agents.shared.llm_client import LLMClient, LLMConfig, Provider
from ai_agents.shared.telemetry_ingestion import KubernetesCollector, PrometheusCollector


CRITICAL_METRICS = [
    'rate(http_requests_total{status=~"5.."}[5m])',
    "container_cpu_usage_seconds_total",
    "container_memory_working_set_bytes",
    'kube_pod_container_status_restarts_total{namespace="{namespace}"}',
]

PROMPT_TEMPLATE = """
Triage the following incident:

{incident_context}

Current time: {current_time}
""".strip()


def run_triage(
    namespace: str,
    alert_name: str,
    alert_labels: dict[str, str],
    k8s_context: str | None = None,
    prometheus_url: str = "http://prometheus.observability.svc:9090",
) -> dict:
    incident_id = f"INC-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"
    print(f"[triage] Starting {incident_id} — {alert_name}")

    k8s = KubernetesCollector(context=k8s_context)
    prom = PrometheusCollector(url=prometheus_url)
    store = ContextStore()

    snapshot = k8s.snapshot(namespace)
    metrics = []
    for q in CRITICAL_METRICS:
        try:
            results = prom.query_range(q.format(namespace=namespace), minutes=30)
            metrics.extend([{"query": q, "values": r.values, "labels": r.labels} for r in results])
        except Exception as e:
            print(f"[triage] metric query failed: {q} — {e}")

    logs = {}
    for pod in snapshot.pod_statuses:
        if pod["phase"] != "Running" or pod["restarts"] > 0:
            try:
                logs[pod["name"]] = k8s.get_pod_logs(namespace, pod["name"])
            except Exception:
                pass

    ctx = IncidentContext(
        incident_id=incident_id,
        started_at=datetime.utcnow(),
        namespace=namespace,
        alert_name=alert_name,
        alert_labels=alert_labels,
        cluster_snapshot={
            "pods": snapshot.pod_statuses,
            "events": snapshot.recent_events,
            "nodes": snapshot.node_metrics,
            "deployments": snapshot.deployment_statuses,
        },
        metrics=metrics,
        logs=logs,
    )
    store.save(ctx)

    with open("ai-agents/incident-triage-agent/prompt.yaml") as f:
        config = yaml.safe_load(f)

    llm = LLMClient(LLMConfig(
        provider=Provider.CLAUDE,
        model=config["model_preference"]["primary"],
        max_tokens=config["model_preference"]["max_tokens"],
        temperature=config["model_preference"]["temperature"],
        system_prompt=config["system_prompt"],
    ))

    prompt = PROMPT_TEMPLATE.format(
        incident_context=ctx.to_prompt_context(),
        current_time=datetime.utcnow().isoformat(),
    )

    print("[triage] Calling LLM...")
    response = llm.complete(prompt)
    triage_result = yaml.safe_load(response.content)

    ctx.root_cause = triage_result.get("initial_hypothesis", "")
    store.save(ctx)

    print(f"[triage] Done — severity={triage_result.get('severity')} "
          f"category={triage_result.get('category')}")
    print(f"[triage] Tokens used: {response.input_tokens} in / {response.output_tokens} out")

    return {"incident_id": incident_id, "triage": triage_result}


def main():
    parser = argparse.ArgumentParser(description="AI Incident Triage Agent")
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--alert-name", required=True)
    parser.add_argument("--k8s-context", default=None)
    parser.add_argument("--prometheus-url", default="http://prometheus.observability.svc:9090")
    args = parser.parse_args()

    result = run_triage(
        namespace=args.namespace,
        alert_name=args.alert_name,
        alert_labels={},
        k8s_context=args.k8s_context,
        prometheus_url=args.prometheus_url,
    )
    print(yaml.dump(result, default_flow_style=False))


if __name__ == "__main__":
    main()
