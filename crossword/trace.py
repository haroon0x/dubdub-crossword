"""Lightweight JSONL trace logging for agents and the viewer.

Every event is one JSON object per line. The viewer reads files under
runs/traces/ and renders prompts, responses, timings and custom data.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any


class TraceLogger:
    def __init__(self, path: str = "runs/traces/events.jsonl") -> None:
        self.path = Path(path)

    def write(self, event: dict[str, Any]) -> None:
        record = {"ts": dt.datetime.now(dt.timezone.utc).isoformat(), **event}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def event(self, *, agent: str, event: str, round: int | None = None, data: Any = None, **extra: Any) -> None:
        self.write({"agent": agent, "event": event, "round": round, "data": data, **extra})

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
        self.write({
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


def trace_path_from_env(default: str | None = None) -> str | None:
    import os

    return os.environ.get("LLM_TRACE_PATH") or default
