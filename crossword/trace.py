"""Lightweight JSONL trace logging for agents and the viewer.

Every event is one JSON object per line. New runs write traces inside their
own folder under runs/<run_id>/traces/ (events.jsonl and llm_calls.jsonl).
Legacy single-file paths such as runs/traces/events.jsonl keep working.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path
from typing import Any, Iterable

# Patterns that look like credentials. Traces and run artifacts are scrubbed
# with these before they reach disk so keys never leak into the viewer.
_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._\-]{8,}"), r"\1[redacted]"),
    (re.compile(r"\boc_sk_[A-Za-z0-9_\-]{4,}"), "[redacted]"),
    (re.compile(r"\bnvapi-[A-Za-z0-9_\-]{4,}"), "[redacted]"),
    (re.compile(r"\bsk-tinyfish[A-Za-z0-9_\-]*"), "[redacted]"),
    (re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{12,}"), "[redacted]"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}"), "[redacted]"),
)
_SECRET_ENV_KEYS = ("LLM_API_KEY", "NVIDIA_API_KEY", "OPENCODE_API_KEY", "TINYFISH_API_KEY")
_MIN_SECRET_LEN = 6


def _known_secrets(extra: Iterable[str] = ()) -> list[str]:
    values = [v for v in extra if v]
    for key in _SECRET_ENV_KEYS:
        value = os.environ.get(key, "")
        if value:
            values.append(value)
    return [v for v in values if len(v) >= _MIN_SECRET_LEN]


def redact_text(text: str, *, extra: Iterable[str] = ()) -> str:
    """Replace credential-looking substrings with [redacted]."""
    out = text
    for secret in _known_secrets(extra):
        if secret in out:
            out = out.replace(secret, "[redacted]")
    for pattern, repl in _SECRET_PATTERNS:
        out = pattern.sub(repl, out)
    return out


def sanitize(value: Any, *, extra: Iterable[str] = ()) -> Any:
    """Recursively scrub secrets from JSON-like values."""
    if isinstance(value, str):
        return redact_text(value, extra=extra)
    if isinstance(value, list):
        return [sanitize(v, extra=extra) for v in value]
    if isinstance(value, tuple):
        return [sanitize(v, extra=extra) for v in value]
    if isinstance(value, dict):
        return {k: sanitize(v, extra=extra) for k, v in value.items()}
    return value


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    """Read a JSONL file, skipping blank lines and malformed records."""
    events: list[dict[str, Any]] = []
    p = Path(path)
    if not p.exists():
        return events
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except Exception:
            continue
        if isinstance(item, dict):
            events.append(item)
    return events


class TraceLogger:
    def __init__(
        self,
        path: str = "runs/traces/events.jsonl",
        *,
        llm_calls_path: str | None = None,
        redact: bool = False,
    ) -> None:
        self.path = Path(path)
        self.llm_calls_path = Path(llm_calls_path) if llm_calls_path else self.path
        self.redact = redact

    def _record(self, event: dict[str, Any]) -> dict[str, Any]:
        record = {"ts": dt.datetime.now(dt.timezone.utc).isoformat(), **event}
        return sanitize(record) if self.redact else record

    def _append(self, path: Path, record: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def write(self, event: dict[str, Any]) -> None:
        """Append one event. llm_call events go to the LLM trace file when set."""
        record = self._record(event)
        target = self.path
        if record.get("event") == "llm_call" and self.llm_calls_path != self.path:
            target = self.llm_calls_path
        self._append(target, record)

    def event(self, *, agent: str, event: str, round: int | None = None, data: Any = None, **extra: Any) -> None:
        record = self._record({"agent": agent, "event": event, "round": round, "data": data, **extra})
        self._append(self.path, record)

    def llm_call(
        self,
        *,
        agent: str,
        purpose: str,
        model: str,
        system: str,
        prompt: str,
        response: str,
        elapsed_s: float,
        usage: dict[str, Any] | None = None,
        round: int | None = None,
    ) -> None:
        record = self._record({
            "agent": agent,
            "event": "llm_call",
            "round": round,
            "purpose": purpose,
            "model": model,
            "elapsed_s": elapsed_s,
            "usage": usage or {},
            "system": system,
            "prompt": prompt,
            "response": response,
        })
        self._append(self.llm_calls_path, record)


def trace_path_from_env(default: str | None = None) -> str | None:
    return os.environ.get("LLM_TRACE_PATH") or default
