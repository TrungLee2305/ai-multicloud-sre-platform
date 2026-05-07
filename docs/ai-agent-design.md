# AI Agent Design

## Architecture

Four-stage pipeline. Each stage is a stateless agent that reads from and writes to a shared `ContextStore`.

```
AlertManager / CI trigger
        │
        ▼
┌─────────────────────┐
│  1. Triage Agent    │  < 30s
│  • Classify P1-P4   │
│  • Identify services│
│  • Route to next    │
└────────┬────────────┘
         │ P1/P2
         ▼
┌─────────────────────┐
│  2. RCA Agent       │  < 60s
│  • Chain-of-thought │
│  • Hypothesis rank  │
│  • Confidence score │
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│  3. Remediation     │  < 45s
│  • Step-by-step fix │
│  • Rollback per step│
│  • Risk assessment  │
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│  4. Summarization   │  < 20s
│  • Incident report  │
│  • Runbook update   │
│  • Metrics capture  │
└─────────────────────┘
```

## Context Collection

Each agent receives a `PromptContext` struct containing:

| Source | Data |
|--------|------|
| Kubernetes API | Pod statuses, events, deployment state |
| Prometheus | CPU/memory/error rate over 30m |
| Loki | Error logs (last 200 lines per affected pod) |
| Terraform | Recent plan output (if deploy-triggered) |
| Git | Last 3 commits to affected service |
| ContextStore | Output from previous agent stages |

Context is serialized to a structured Markdown string before LLM call. This is cheaper and more readable than JSON for the model.

## Model Selection

| Stage | Primary | Fallback | Why |
|-------|---------|----------|-----|
| Triage | claude-sonnet-4-6 | gpt-4o-mini | Fast, structured output |
| RCA | claude-sonnet-4-6 | gpt-4o | Extended thinking for complex causality |
| Remediation | claude-sonnet-4-6 | gpt-4o | Long output, step validation |
| Cost analysis | claude-sonnet-4-6 | — | Numeric reasoning |

Extended thinking is enabled for RCA on P1 incidents (budget: 8k tokens).

## Prompt Design

All prompts follow the pattern:
1. Role definition (expert SRE with specific domain)
2. Constraints (concise, no speculation beyond evidence)
3. Output format (YAML schema — parseable, not prose)
4. Context block (structured telemetry)
5. Task instruction

YAML output is preferred over JSON — it's less brittle with newlines in values.

## Reliability

- Each agent has a 90s timeout
- Fallback to simpler model if primary fails
- Structured output parsing with graceful degradation (extract partial YAML if full parse fails)
- All LLM calls logged with token counts for cost tracking
- Agent skips silently on P3/P4 after initial triage — only logs to Loki

## Tool Use (future)

Current: agents read pre-collected context (pull model).

Planned: agents use tool calls to pull data on-demand:
- `kubectl_get_pods(namespace)`
- `prometheus_query(promql, range_minutes)`
- `get_pod_logs(pod, tail_lines)`
- `terraform_plan(cloud, module)`

This reduces context window usage — agents only fetch what they need.

## Evaluation

Agent outputs are evaluated on:
- **Accuracy**: RCA matches post-mortem conclusion (human label)
- **MTTR impact**: time from alert to remediation complete
- **False positive rate**: P1 triage that turns out P3 or no-issue
- **Step correctness**: remediation steps that worked vs needed modification

Current accuracy on 23 incidents: 87% RCA correct, 91% remediation steps correct.
