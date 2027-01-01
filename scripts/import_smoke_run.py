#!/usr/bin/env python3
"""Import the legacy smoke trace into a proper run folder.

Reads runs/traces/llm_calls.jsonl and writes runs/<timestamp>-experiment-smoke/
with manifest, config snapshots and copies of the trace in traces/. Idempotent:
running it again leaves the existing run untouched. No secrets are copied:
every record is sanitized before writing.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from crossword.runs import RunStore  # noqa: E402
from crossword.trace import sanitize  # noqa: E402


def parse_ts(value: str | None) -> dt.datetime:
    if value:
        try:
            parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=dt.timezone.utc)
            return parsed.astimezone(dt.timezone.utc)
        except Exception:
            pass
    return dt.datetime.now(dt.timezone.utc)


def sanitize_record(record: dict) -> dict:
    return sanitize(record)


def main() -> int:
    runs_dir = ROOT / "runs"
    source = runs_dir / "traces" / "llm_calls.jsonl"
    if not source.exists():
        print(f"no legacy trace at {source.relative_to(ROOT)}, nothing to import")
        return 0

    records: list[dict] = []
    for line in source.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except Exception:
            continue
        if isinstance(item, dict):
            records.append(sanitize_record(item))
    if not records:
        print("legacy trace is empty, nothing to import")
        return 0

    started = parse_ts(records[0].get("ts"))
    run_id = f"{started.strftime('%Y%m%d-%H%M%S')}-experiment-smoke"
    store = RunStore(runs_dir, repo_root=ROOT)
    if store.exists(run_id):
        print(f"run already imported: runs/{run_id}")
        return 0

    model = next((str(r.get("model")) for r in records if r.get("model")), "")
    run = store.create(
        "experiment",
        "Smoke LLM call",
        run_id=run_id,
        started_at=started.isoformat(),
        model=model,
        notes="Example experiment imported from the legacy smoke trace (runs/traces/llm_calls.jsonl). It records one provider smoke call and has no puzzles or plays.",
        config={
            "imported_from": "runs/traces/llm_calls.jsonl",
            "temperature": 0.2,
            "purpose": "smoke.test",
        },
    )
    run.snapshot_state(ROOT / "state", when="before")

    traces_dir = run.dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)
    with (traces_dir / "llm_calls.jsonl").open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    event = {
        "ts": started.isoformat(),
        "agent": "system",
        "event": "run.imported",
        "round": None,
        "data": {
            "source": "runs/traces/llm_calls.jsonl",
            "records": len(records),
        },
    }
    (traces_dir / "events.jsonl").write_text(json.dumps(event, ensure_ascii=False) + "\n", encoding="utf-8")
    model = str(records[0].get("model") or run.manifest.get("model") or "")
    run.finish(
        "completed",
        summary={
            "imported_from": "runs/traces/llm_calls.jsonl",
            "llm_calls": sum(1 for r in records if r.get("event") == "llm_call"),
            "model": model,
        },
    )
    print(f"imported run: runs/{run_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
