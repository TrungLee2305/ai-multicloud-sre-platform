"""Shared context store — passes collected telemetry between agent stages."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass
class IncidentContext:
    incident_id: str
    started_at: datetime
    namespace: str
    alert_name: str
    alert_labels: dict[str, str] = field(default_factory=dict)
    cluster_snapshot: dict[str, Any] = field(default_factory=dict)
    metrics: list[dict[str, Any]] = field(default_factory=list)
    logs: dict[str, str] = field(default_factory=dict)
    terraform_plan: str = ""
    previous_deployments: list[dict[str, Any]] = field(default_factory=list)
    root_cause: str = ""
    remediation_steps: list[str] = field(default_factory=list)
    rollback_plan: str = ""
    risk_assessment: str = ""
    resolved_at: datetime | None = None

    def to_prompt_context(self) -> str:
        """Serialize context to a structured string for LLM consumption."""
        lines = [
            f"## Incident: {self.incident_id}",
            f"Started: {self.started_at.isoformat()}",
            f"Namespace: {self.namespace}",
            f"Alert: {self.alert_name}",
            f"Labels: {json.dumps(self.alert_labels)}",
            "",
            "### Cluster Snapshot",
            json.dumps(self.cluster_snapshot, indent=2),
            "",
            "### Recent Metrics",
            json.dumps(self.metrics, indent=2),
            "",
            "### Relevant Logs",
        ]
        for pod, log in self.logs.items():
            lines += [f"#### {pod}", "```", log[-3000:], "```"]

        if self.terraform_plan:
            lines += ["", "### Terraform Plan (recent)", "```hcl", self.terraform_plan, "```"]

        if self.root_cause:
            lines += ["", "### Root Cause (prior stage)", self.root_cause]

        return "\n".join(lines)


class ContextStore:
    """File-backed store. Replace with Redis/DB for production."""

    def __init__(self, store_dir: str = "/tmp/sre-agent-context"):
        self.store_dir = Path(store_dir)
        self.store_dir.mkdir(parents=True, exist_ok=True)

    def save(self, ctx: IncidentContext) -> None:
        path = self.store_dir / f"{ctx.incident_id}.json"
        data = asdict(ctx)
        data["started_at"] = ctx.started_at.isoformat()
        if ctx.resolved_at:
            data["resolved_at"] = ctx.resolved_at.isoformat()
        path.write_text(json.dumps(data, indent=2))

    def load(self, incident_id: str) -> IncidentContext:
        path = self.store_dir / f"{incident_id}.json"
        data = json.loads(path.read_text())
        data["started_at"] = datetime.fromisoformat(data["started_at"])
        if data.get("resolved_at"):
            data["resolved_at"] = datetime.fromisoformat(data["resolved_at"])
        return IncidentContext(**data)

    def list_active(self) -> list[str]:
        return [
            p.stem for p in self.store_dir.glob("*.json")
            if json.loads(p.read_text()).get("resolved_at") is None
        ]
