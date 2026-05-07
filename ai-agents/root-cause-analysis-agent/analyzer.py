"""Root Cause Analysis agent — long-chain reasoning over collected context."""

from __future__ import annotations

from datetime import datetime

import yaml

from ai_agents.shared.context_store import ContextStore
from ai_agents.shared.llm_client import LLMClient, LLMConfig, Provider


SYSTEM_PROMPT = """
You are an expert SRE performing root cause analysis.
Given Kubernetes telemetry, metrics, logs, and deployment history, identify the root cause.

Use chain-of-thought reasoning:
1. Enumerate all anomalies observed in the data
2. Form hypotheses ranked by likelihood
3. Eliminate hypotheses that contradict evidence
4. State the most probable root cause with confidence level
5. Identify contributing factors

Output format (YAML):
```yaml
root_cause:
  description: ""
  confidence: 0-100
  category: resource_exhaustion|misconfiguration|code_bug|dependency_failure|infra_failure|cascade_failure
contributing_factors:
  - ""
timeline:
  - time: ""
    event: ""
evidence:
  supporting:
    - ""
  contradicting:
    - ""
remediation_priority: immediate|short_term|long_term
```
""".strip()


def analyze(incident_id: str) -> dict:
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
Perform root cause analysis for incident {incident_id}.

Initial triage hypothesis: {ctx.root_cause}

Full context:
{ctx.to_prompt_context()}

Analysis time: {datetime.utcnow().isoformat()}
""".strip()

    print(f"[rca] Analyzing {incident_id}...")
    response = llm.complete(prompt)

    raw = response.content
    if "```yaml" in raw:
        raw = raw.split("```yaml")[1].split("```")[0].strip()

    result = yaml.safe_load(raw)

    ctx.root_cause = result.get("root_cause", {}).get("description", "")
    store.save(ctx)

    print(f"[rca] Done — confidence={result.get('root_cause', {}).get('confidence')}%")
    return result


if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser()
    parser.add_argument("--incident-id", required=True)
    args = parser.parse_args()

    result = analyze(args.incident_id)
    print(yaml.dump(result, default_flow_style=False))
