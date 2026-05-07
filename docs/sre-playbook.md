# SRE Playbook

## On-Call Responsibilities

- Monitor PagerDuty during shift
- Acknowledge P1/P2 within 5 minutes
- Trigger AI triage within 2 minutes of acknowledgment
- Update incident Slack thread every 15 minutes
- Create incident report within 24h of resolution

## Incident Lifecycle

```
Alert → Triage → Diagnose → Contain → Fix → Verify → Close → Post-mortem
```

**AI assists with:** Triage, Diagnose, Contain, Fix (plan generation)
**Human required for:** Contain execution (high-risk), Post-mortem

## Using AI Agents

### Quick triage
```bash
python ai-agents/incident-triage-agent/pipeline.py \
  --namespace <namespace> \
  --alert-name <alert>
```

### Full pipeline (triage → RCA → remediation)
```bash
# 1. Triage
python ai-agents/incident-triage-agent/pipeline.py \
  --namespace production --alert-name HighErrorRate > /tmp/triage.yaml

# 2. RCA
INCIDENT_ID=$(cat /tmp/triage.yaml | grep incident_id | awk '{print $2}')
python ai-agents/root-cause-analysis-agent/analyzer.py \
  --incident-id $INCIDENT_ID > /tmp/rca.yaml

# 3. Remediation plan
python ai-agents/remediation-agent/planner.py \
  --incident-id $INCIDENT_ID > /tmp/plan.yaml

# 4. Review plan, then execute (dry-run first)
cat /tmp/plan.yaml
```

### Cost analysis
```bash
python ai-agents/cost-optimization-agent/analyzer.py \
  --namespaces production staging
```

## Error Budget

SLO targets:
- API availability: 99.9% (43m/month budget)
- P99 latency: <500ms (90% of requests)
- Error rate: <0.1%

Error budget burn rate alert threshold: 5% budget consumed in 1h (fast burn).

## Terraform Practices

- Never apply without AI review gate in CI
- All changes via PR — no direct `terraform apply` in production
- Drift detection runs every 6h — investigate within 24h
- Module upgrades tested in staging for 1 week before production

## Kubernetes Practices

- Resource requests/limits mandatory — no unlimited containers
- PodDisruptionBudgets for all stateful workloads
- Pod anti-affinity for critical services (spread across nodes)
- Image tags pinned — no `latest` in production manifests

## Toil Reduction Targets

| Task | Before | After (AI) | Reduction |
|------|--------|------------|-----------|
| Incident triage | 15-20 min | 2-3 min | 85% |
| RCA | 30-60 min | 5-10 min | 80% |
| Terraform review | 2-3 days | <4 hours | 70% |
| Runbook update | Manual, often skipped | Auto-generated | 100% |
| Cost analysis | Monthly, manual | Weekly, automated | — |
