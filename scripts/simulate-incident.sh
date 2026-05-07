#!/usr/bin/env bash
# Simulate incidents for agent testing.
# Usage: ./simulate-incident.sh <type> [namespace]

set -euo pipefail

TYPE="${1:-cpu-spike}"
NAMESPACE="${2:-staging}"

log() { echo "[simulate] $*"; }

case "$TYPE" in
  cpu-spike)
    log "Simulating CPU spike in $NAMESPACE..."
    kubectl run stress-test \
      --image=polinux/stress \
      --namespace="$NAMESPACE" \
      --restart=Never \
      --rm \
      --timeout=300s \
      -- stress --cpu 4 --timeout 120 &
    log "CPU stress started. PID=$!"
    log "Wait 30s then trigger triage:"
    log "  python ai-agents/incident-triage-agent/pipeline.py --namespace $NAMESPACE --alert-name HighCPUThrottling"
    ;;

  oom)
    log "Simulating OOM in $NAMESPACE..."
    kubectl run oom-test \
      --image=polinux/stress \
      --namespace="$NAMESPACE" \
      --restart=Never \
      --rm \
      --limits=memory=128Mi \
      -- stress --vm 2 --vm-bytes 256M --timeout 60
    ;;

  pod-crash)
    log "Simulating crash-looping pod in $NAMESPACE..."
    kubectl apply -n "$NAMESPACE" -f - <<EOF
apiVersion: v1
kind: Pod
metadata:
  name: crash-loop-test
  labels:
    simulate: "true"
spec:
  containers:
    - name: crash
      image: busybox
      command: ["/bin/sh", "-c", "echo 'crashing...' && exit 1"]
  restartPolicy: Always
EOF
    log "Pod created. Will crash loop. Delete with:"
    log "  kubectl delete pod crash-loop-test -n $NAMESPACE"
    ;;

  latency)
    log "Simulating high latency with toxiproxy..."
    if ! command -v toxiproxy-cli &>/dev/null; then
      log "toxiproxy-cli not found. Install: brew install toxiproxy"
      exit 1
    fi
    toxiproxy-cli toxic add -t latency -a latency=3000 api-service
    log "3s latency added. Remove with: toxiproxy-cli toxic remove api-service"
    ;;

  drift)
    log "Simulating Terraform drift — manually scaling down deployment..."
    kubectl scale deployment api-service --replicas=0 -n "$NAMESPACE"
    log "Scaled api-service to 0. TF desired is 3."
    log "Run drift detection: gh workflow run ai-validation.yml -f check_type=drift"
    ;;

  *)
    echo "Unknown type: $TYPE"
    echo "Available: cpu-spike, oom, pod-crash, latency, drift"
    exit 1
    ;;
esac
