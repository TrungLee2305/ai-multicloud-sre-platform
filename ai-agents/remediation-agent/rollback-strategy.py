"""Rollback strategy executor — validates and executes rollback steps safely."""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from typing import Callable

from kubernetes import client, config as k8s_config


@dataclass
class RollbackAction:
    name: str
    fn: Callable[[], str]
    dry_run: bool = True


class RollbackExecutor:
    def __init__(self, namespace: str, dry_run: bool = True):
        self.namespace = namespace
        self.dry_run = dry_run
        try:
            k8s_config.load_incluster_config()
        except k8s_config.ConfigException:
            k8s_config.load_kube_config()
        self.apps_v1 = client.AppsV1Api()

    def rollback_deployment(self, deployment_name: str, revision: int = 0) -> str:
        """revision=0 rolls back to previous."""
        if self.dry_run:
            return f"[DRY RUN] Would rollback {deployment_name} to revision {revision or 'previous'}"
        result = subprocess.run(
            ["kubectl", "rollout", "undo", f"deployment/{deployment_name}",
             "-n", self.namespace] + (["--to-revision", str(revision)] if revision else []),
            capture_output=True, text=True, timeout=60,
        )
        if result.returncode != 0:
            raise RuntimeError(f"Rollback failed: {result.stderr}")
        return result.stdout.strip()

    def scale_deployment(self, deployment_name: str, replicas: int) -> str:
        if self.dry_run:
            return f"[DRY RUN] Would scale {deployment_name} to {replicas} replicas"
        self.apps_v1.patch_namespaced_deployment_scale(
            name=deployment_name,
            namespace=self.namespace,
            body={"spec": {"replicas": replicas}},
        )
        return f"Scaled {deployment_name} to {replicas}"

    def restart_deployment(self, deployment_name: str) -> str:
        if self.dry_run:
            return f"[DRY RUN] Would restart {deployment_name}"
        result = subprocess.run(
            ["kubectl", "rollout", "restart", f"deployment/{deployment_name}", "-n", self.namespace],
            capture_output=True, text=True, timeout=60,
        )
        if result.returncode != 0:
            raise RuntimeError(f"Restart failed: {result.stderr}")
        return result.stdout.strip()

    def execute_plan(self, steps: list[dict]) -> list[dict]:
        """Execute remediation steps in order, stop on high-risk failure."""
        results = []
        for step in steps:
            action = step.get("action", "")
            command = step.get("command", "")
            risk = step.get("risk", "low")
            requires_approval = step.get("requires_approval", False)

            if requires_approval and not self.dry_run:
                print(f"Step {step.get('id')}: {action}")
                print(f"Command: {command}")
                resp = input("Approve? [y/N] ").strip().lower()
                if resp != "y":
                    results.append({"step": step.get("id"), "status": "skipped"})
                    continue

            try:
                if "rollback" in action.lower():
                    dep = command.split("/")[-1] if "/" in command else action
                    out = self.rollback_deployment(dep)
                elif "scale" in action.lower():
                    parts = command.split()
                    dep = parts[-2] if len(parts) >= 2 else action
                    replicas = int(parts[-1]) if parts[-1].isdigit() else 1
                    out = self.scale_deployment(dep, replicas)
                elif "restart" in action.lower():
                    dep = command.split("/")[-1] if "/" in command else action
                    out = self.restart_deployment(dep)
                else:
                    if self.dry_run:
                        out = f"[DRY RUN] {command}"
                    else:
                        result = subprocess.run(
                            command, shell=True, capture_output=True, text=True, timeout=120,
                        )
                        out = result.stdout + result.stderr

                results.append({"step": step.get("id"), "status": "done", "output": out})
                print(f"[rollback] Step {step.get('id')} done: {out[:100]}")

            except Exception as e:
                results.append({"step": step.get("id"), "status": "failed", "error": str(e)})
                if risk == "high":
                    print(f"[rollback] High-risk step failed — halting. {e}")
                    break

        return results
