# Loki Log Queries

## Error Patterns

```logql
# All errors in production last 1h
{namespace="production"} |= "ERROR" | logfmt | line_format "{{.timestamp}} {{.level}} {{.msg}}"

# OOM kills
{namespace="production"} |= "OOMKilled"

# 5xx errors with request context
{namespace="production", app="api-service"} |= "status=5" | logfmt | status >= 500
```

## Deployment Issues

```logql
# ImagePullBackOff
{namespace="production"} |= "ImagePullBackOff"

# CrashLoopBackOff with reason
{namespace="production"} |= "CrashLoopBackOff" | logfmt
```

## Database

```logql
# Slow queries (>1s)
{namespace="production"} |= "slow_query" | logfmt | duration > 1000ms

# Connection pool exhaustion
{namespace="production"} |= "connection pool" |= "exhausted" or "timeout"

# Replica lag warnings
{namespace="production"} |= "replication" |= "lag"
```

## AI Agent Logs

```logql
# All agent runs
{namespace="sre-platform", app="sre-agent"} | logfmt

# Failed triage calls
{namespace="sre-platform"} |= "triage" |= "error" or "failed"

# Token usage tracking
{namespace="sre-platform"} |= "tokens" | logfmt | input_tokens > 10000
```

## Cost Monitoring

```logql
# High-cost LLM calls
{namespace="sre-platform"} |= "llm" | logfmt | output_tokens > 2000

# Agent latency
{namespace="sre-platform"} |= "agent" | logfmt | duration_ms > 60000
```
