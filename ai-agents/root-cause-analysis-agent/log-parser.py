"""Parse and structure raw logs for LLM context compression."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Iterator


LOG_PATTERN = re.compile(
    r"(?P<timestamp>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?)"
    r".*?(?P<level>DEBUG|INFO|WARN(?:ING)?|ERROR|CRITICAL|FATAL)"
    r".*?(?P<message>.+)$",
    re.IGNORECASE,
)

ERROR_KEYWORDS = frozenset([
    "exception", "error", "fatal", "panic", "oom", "killed",
    "connection refused", "timeout", "failed", "crash", "segfault",
    "out of memory", "evicted", "backoff",
])


@dataclass
class LogEntry:
    timestamp: datetime | None
    level: str
    message: str
    raw: str


def parse_logs(raw: str) -> list[LogEntry]:
    entries = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        m = LOG_PATTERN.match(line)
        if m:
            ts = None
            try:
                ts_str = m.group("timestamp").replace(" ", "T")
                if ts_str.endswith("Z"):
                    ts_str = ts_str[:-1] + "+00:00"
                ts = datetime.fromisoformat(ts_str)
            except ValueError:
                pass
            entries.append(LogEntry(
                timestamp=ts,
                level=m.group("level").upper(),
                message=m.group("message").strip(),
                raw=line,
            ))
        else:
            entries.append(LogEntry(timestamp=None, level="UNKNOWN", message=line, raw=line))
    return entries


def filter_errors(entries: list[LogEntry]) -> list[LogEntry]:
    return [
        e for e in entries
        if e.level in ("ERROR", "FATAL", "CRITICAL", "WARNING", "WARN")
        or any(kw in e.message.lower() for kw in ERROR_KEYWORDS)
    ]


def summarize_for_llm(raw_logs: dict[str, str], max_chars_per_pod: int = 2000) -> str:
    """Compress multi-pod logs into a dense string for LLM prompt."""
    sections = []
    for pod_name, raw in raw_logs.items():
        entries = parse_logs(raw)
        errors = filter_errors(entries)

        if not errors:
            # No errors — just last 5 lines
            tail = entries[-5:]
        else:
            tail = errors[-20:]

        lines = [f"=== {pod_name} ({len(errors)} errors) ==="]
        total = 0
        for e in tail:
            line = e.raw[:200]
            total += len(line)
            if total > max_chars_per_pod:
                lines.append("... (truncated)")
                break
            lines.append(line)
        sections.append("\n".join(lines))

    return "\n\n".join(sections)
