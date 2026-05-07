# SRE Runbook

## Pod Crash Looping

**Detection:** `PodCrashLooping` alert — restart rate >5 in 5m

**Steps:**
1. Check pod logs: `kubectl logs <pod> -n <ns> --previous`
2. Check events: `kubectl describe pod <pod> -n <ns>`
3. Check resource limits: OOMKilled = increase memory limit
4. Check liveness probe: misconfigured probe can cause restart loop
5. If code bug: rollback deployment

**AI triage command:**
```bash
python ai-agents/incident-triage-agent/pipeline.py \
  --namespace <ns> --alert-name PodCrashLooping
```

---

## High CPU Throttling

**Detection:** `HighCPUThrottling` alert — throttled >80% for 10m

**Steps:**
1. Identify throttled containers: `kubectl top pods -n <ns>`
2. Check if load spike or code regression (compare deploy time vs alert time)
3. Quick mitigation: scale horizontally
4. Root fix: increase CPU limit or optimize code

**Commands:**
```bash
kubectl scale deployment <name> --replicas=<n> -n <ns>
kubectl set resources deployment <name> --limits=cpu=2 -n <ns>
```

---

## High Error Rate (5xx)

**Detection:** `HighErrorRate` alert — 5xx >5% for 5m

**Steps:**
1. Check which endpoint is erroring: Grafana → Error Rate dashboard
2. Check pod logs for stack traces
3. Check downstream dependencies (DB, external APIs)
4. If recent deploy: rollback

**Rollback:**
```bash
kubectl rollout undo deployment/<name> -n <ns>
kubectl rollout status deployment/<name> -n <ns>
```

---

## Node Not Ready

**Detection:** `NodeNotReady` alert

**Steps:**
1. Describe node: `kubectl describe node <node>`
2. Check node conditions — DiskPressure, MemoryPressure, PIDPressure
3. Check cloud console for hardware issues
4. Cordon + drain if hardware fault: 
   ```bash
   kubectl cordon <node>
   kubectl drain <node> --ignore-daemonsets --delete-emptydir-data
   ```
5. Terminate and let autoscaler replace (for cloud nodes)

---

## Terraform Drift

**Detection:** Scheduled drift detection workflow

**Steps:**
1. Review AI drift report in GitHub Actions run
2. For unintentional drift: `terraform apply` to reconcile
3. For intentional drift: update IaC to match reality
4. Never manually reconcile without updating IaC

---

## Database Latency

**Detection:** High p99 latency on DB-backed endpoints

**Steps:**
1. Check DB metrics: connections, query time, replication lag
2. Check for long-running queries: `SHOW PROCESSLIST` (MySQL) or `pg_stat_activity` (PG)
3. Check connection pool exhaustion in app logs
4. Scale read replicas or increase pool size as immediate mitigation
5. Kill long-running queries if blocking

---

## Escalation

| Severity | Action | SLA |
|----------|--------|-----|
| P1 | Page on-call + backup + management | 15m response |
| P2 | Page on-call | 30m response |
| P3 | Slack #sre-alerts | Next business day |
| P4 | Jira ticket | Best effort |
