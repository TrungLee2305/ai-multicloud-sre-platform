"""Remediation planner — generates step-by-step fix plan with rollback."""

from __future__ import annotations

from datetime import datetime

import yaml

from ai_agents.shared.context_store import ContextStore
from ai_agents.shared.llm_client import LLMClient, LLMConfig, Provider


SYSTEM_PROMPT = """
You are an expert SRE remediation planner.
Given a confirmed root cause, generate a concrete, executable remediation plan.

Requirements:
- Steps must be ordered: triage → contain → fix → verify → close
- Each step must include: command or action, expected outcome, rollback if it fails
- Assess risk of each step (low/medium/high)
- Total plan risk must not exceed blast radius from triage
- Prefer reversible actions first
- Include verification criteria for "incident resolved"

Output format (YAML):
```yaml
plan_id: ""
risk_level: low|medium|high|critical
estimated_resolution_minutes: 0
steps:
  - id: 1
    phase: triage|contain|fix|verify|close
    action: ""
    command: ""
    expected_outcome: ""
    rollback: ""
    risk: low|medium|high
    requires_approval: true|false
verification_criteria:
  - ""
runbook_entry: ""
```
""".strip()


def plan_remediation(incident_id: str, rca_result: dict) -> dict:
    store = ContextStore()
    ctx = store.load(incident_id)

    llm = LLMClient(LLMConfig(
        provider=Provider.CLAUDE,
        model="claude-sonnet-4-6",
        max_tokens=4096,
        temperature=0.0,
        system_prompt=SYSTEM_PROMPT,
    ))

    prompt = f"""
Generate remediation plan for incident {incident_id}.

Root Cause:
{yaml.dump(rca_result, default_flow_style=False)}

Cluster Context (summary):
Namespace: {ctx.namespace}
Affected deployments: {[d['name'] for d in ctx.cluster_snapshot.get('deployments', []) if d.get('ready') != d.get('desired')]}
Unhealthy pods: {[p['name'] for p in ctx.cluster_snapshot.get('pods', []) if p.get('phase') != 'Running']}

Time: {datetime.utcnow().isoformat()}
""".strip()

    print(f"[remediation] Planning for {incident_id}...")
    response = llm.complete(prompt)

    raw = response.content
    if "```yaml" in raw:
        raw = raw.split("```yaml")[1].split("```")[0].strip()

    result = yaml.safe_load(raw)

    steps = result.get("steps", [])
    ctx.remediation_steps = [s.get("action", "") for s in steps]
    ctx.rollback_plan = "\n".join(
        f"Step {s.get('id')}: {s.get('rollback', 'N/A')}" for s in steps
    )
    ctx.risk_assessment = result.get("risk_level", "unknown")
    store.save(ctx)

    print(f"[remediation] Plan ready — {len(steps)} steps, risk={result.get('risk_level')}")
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--incident-id", required=True)
    args = parser.parse_args()

    from ai_agents.root_cause_analysis_agent.analyzer import analyze
    rca = analyze(args.incident_id)
    plan = plan_remediation(args.incident_id, rca)
    print(yaml.dump(plan, default_flow_style=False))
