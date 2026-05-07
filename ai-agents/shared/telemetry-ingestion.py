"""Collect telemetry from Kubernetes, Prometheus, and cloud logging."""

from __future__ import annotations

import subprocess
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from kubernetes import client, config as k8s_config
import requests


@dataclass
class ClusterSnapshot:
    namespace: str
    timestamp: datetime
    pod_statuses: list[dict[str, Any]]
    recent_events: list[dict[str, Any]]
    node_metrics: list[dict[str, Any]]
    deployment_statuses: list[dict[str, Any]]


@dataclass
class MetricSnapshot:
    query: str
    values: list[tuple[float, float]]  # (timestamp, value)
    labels: dict[str, str]


class KubernetesCollector:
    def __init__(self, context: str | None = None):
        if context:
            k8s_config.load_kube_config(context=context)
        else:
            try:
                k8s_config.load_incluster_config()
            except k8s_config.ConfigException:
                k8s_config.load_kube_config()

        self.v1 = client.CoreV1Api()
        self.apps_v1 = client.AppsV1Api()
        self.events_v1 = client.EventsV1Api()

    def snapshot(self, namespace: str) -> ClusterSnapshot:
        pods = self.v1.list_namespaced_pod(namespace=namespace)
        events = self.v1.list_namespaced_event(namespace=namespace)
        nodes = self.v1.list_node()
        deployments = self.apps_v1.list_namespaced_deployment(namespace=namespace)

        return ClusterSnapshot(
            namespace=namespace,
            timestamp=datetime.utcnow(),
            pod_statuses=self._extract_pod_statuses(pods),
            recent_events=self._extract_events(events, limit=50),
            node_metrics=self._extract_node_info(nodes),
            deployment_statuses=self._extract_deployments(deployments),
        )

    def get_pod_logs(self, namespace: str, pod_name: str, tail_lines: int = 200) -> str:
        return self.v1.read_namespaced_pod_log(
            name=pod_name,
            namespace=namespace,
            tail_lines=tail_lines,
        )

    def _extract_pod_statuses(self, pods) -> list[dict[str, Any]]:
        result = []
        for pod in pods.items:
            result.append({
                "name": pod.metadata.name,
                "phase": pod.status.phase,
                "conditions": [
                    {"type": c.type, "status": c.status, "reason": c.reason}
                    for c in (pod.status.conditions or [])
                ],
                "restarts": sum(
                    cs.restart_count for cs in (pod.status.container_statuses or [])
                ),
            })
        return result

    def _extract_events(self, events, limit: int = 50) -> list[dict[str, Any]]:
        items = sorted(
            events.items,
            key=lambda e: e.metadata.creation_timestamp or datetime.min,
            reverse=True,
        )[:limit]
        return [
            {
                "reason": e.reason,
                "message": e.message,
                "count": e.count,
                "type": e.type,
                "involved_object": e.involved_object.name,
                "timestamp": str(e.metadata.creation_timestamp),
            }
            for e in items
        ]

    def _extract_node_info(self, nodes) -> list[dict[str, Any]]:
        return [
            {
                "name": n.metadata.name,
                "conditions": [
                    {"type": c.type, "status": c.status}
                    for c in (n.status.conditions or [])
                ],
                "capacity": dict(n.status.capacity or {}),
                "allocatable": dict(n.status.allocatable or {}),
            }
            for n in nodes.items
        ]

    def _extract_deployments(self, deployments) -> list[dict[str, Any]]:
        return [
            {
                "name": d.metadata.name,
                "desired": d.spec.replicas,
                "ready": d.status.ready_replicas,
                "available": d.status.available_replicas,
            }
            for d in deployments.items
        ]


class PrometheusCollector:
    def __init__(self, url: str = "http://prometheus.observability.svc:9090"):
        self.url = url.rstrip("/")

    def query(self, promql: str) -> list[MetricSnapshot]:
        resp = requests.get(f"{self.url}/api/v1/query", params={"query": promql}, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        results = []
        for r in data.get("data", {}).get("result", []):
            results.append(MetricSnapshot(
                query=promql,
                values=[(float(r["value"][0]), float(r["value"][1]))],
                labels=r.get("metric", {}),
            ))
        return results

    def query_range(self, promql: str, minutes: int = 30) -> list[MetricSnapshot]:
        end = datetime.utcnow()
        start = end - timedelta(minutes=minutes)
        resp = requests.get(
            f"{self.url}/api/v1/query_range",
            params={
                "query": promql,
                "start": start.timestamp(),
                "end": end.timestamp(),
                "step": "60s",
            },
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        results = []
        for r in data.get("data", {}).get("result", []):
            results.append(MetricSnapshot(
                query=promql,
                values=[(float(v[0]), float(v[1])) for v in r.get("values", [])],
                labels=r.get("metric", {}),
            ))
        return results
