"""Evaluate AI agent accuracy against labeled incident dataset."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from ai_agents.shared.llm_client import LLMClient, LLMConfig, Provider


@dataclass
class EvalCase:
    incident_id: str
    input_context: str
    expected_severity: str
    expected_category: str
    expected_root_cause_keywords: list[str]
    ground_truth_steps: list[str]


@dataclass
class EvalResult:
    incident_id: str
    severity_correct: bool
    category_correct: bool
    rca_keywords_found: int
    rca_keywords_total: int
    steps_correct: int
    steps_total: int
    latency_ms: float

    @property
    def rca_accuracy(self) -> float:
        return self.rca_keywords_found / max(self.rca_keywords_total, 1)

    @property
    def steps_accuracy(self) -> float:
        return self.steps_correct / max(self.steps_total, 1)


def load_eval_cases(path: str = "tests/agent-evaluation/cases.yaml") -> list[EvalCase]:
    data = yaml.safe_load(Path(path).read_text())
    return [EvalCase(**c) for c in data["cases"]]


def evaluate_triage(case: EvalCase, llm: LLMClient) -> dict[str, Any]:
    import time

    from ai_agents.shared.context_store import IncidentContext
    from datetime import datetime

    prompt = f"""
Triage this incident:
{case.input_context}
""".strip()

    start = time.monotonic()
    response = llm.complete(prompt)
    latency_ms = (time.monotonic() - start) * 1000

    raw = response.content
    if "```yaml" in raw:
        raw = raw.split("```yaml")[1].split("```")[0].strip()

    try:
        result = yaml.safe_load(raw)
    except yaml.YAMLError:
        return {"error": "parse_failed", "raw": raw[:200]}

    return {
        "incident_id": case.incident_id,
        "severity_correct": result.get("severity") == case.expected_severity,
        "category_correct": result.get("category") == case.expected_category,
        "latency_ms": latency_ms,
        "got_severity": result.get("severity"),
        "got_category": result.get("category"),
    }


def run_evaluation(cases_path: str = "tests/agent-evaluation/cases.yaml") -> dict:
    cases = load_eval_cases(cases_path)
    llm = LLMClient(LLMConfig(
        provider=Provider.CLAUDE,
        model="claude-sonnet-4-6",
        max_tokens=1024,
        temperature=0.0,
        system_prompt="You are an expert SRE. Triage incidents and output YAML.",
    ))

    results = []
    for case in cases:
        print(f"Evaluating {case.incident_id}...")
        result = evaluate_triage(case, llm)
        results.append(result)
        print(f"  severity={'✓' if result.get('severity_correct') else '✗'} "
              f"category={'✓' if result.get('category_correct') else '✗'} "
              f"latency={result.get('latency_ms', 0):.0f}ms")

    severity_acc = sum(1 for r in results if r.get("severity_correct")) / len(results)
    category_acc = sum(1 for r in results if r.get("category_correct")) / len(results)
    avg_latency = sum(r.get("latency_ms", 0) for r in results) / len(results)

    summary = {
        "total_cases": len(results),
        "severity_accuracy": round(severity_acc, 3),
        "category_accuracy": round(category_acc, 3),
        "avg_latency_ms": round(avg_latency, 1),
        "results": results,
    }

    print(f"\n=== Evaluation Summary ===")
    print(f"Severity accuracy: {severity_acc*100:.1f}%")
    print(f"Category accuracy: {category_acc*100:.1f}%")
    print(f"Avg latency: {avg_latency:.0f}ms")

    return summary


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default="tests/agent-evaluation/cases.yaml")
    parser.add_argument("--output", default="tests/agent-evaluation/results.json")
    args = parser.parse_args()

    summary = run_evaluation(args.cases)
    Path(args.output).write_text(json.dumps(summary, indent=2))
    print(f"\nResults saved to {args.output}")
