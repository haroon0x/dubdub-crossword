#!/usr/bin/env python3
"""Collect repo artifacts into viewer/data.js for the static dashboard."""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from crossword.io import load_json  # noqa: E402
from crossword.validate import validate_dict  # noqa: E402

MODULES = [
    ("crossword/types.py", "Data model", ["Persona", "Topic", "Direction", "Article", "Word", "Puzzle", "Play"]),
    ("crossword/config.py", "Settings", ["PERSONA_SPECS", "TRAINING_DATES", "FINAL_DATES", "SEED_POLICY"]),
    ("crossword/llm.py", "LLM client", ["OpenAICompatLLM", "extract_json", "build_default_llm"]),
    ("crossword/io.py", "Serialization", ["puzzle_to_dict", "puzzle_from_dict", "corpus_to_dict"]),
    ("crossword/validate.py", "Validator wrapper", ["validate_dict", "validate_file"]),
    ("crossword/prompts.py", "Prompt loader", ["render_prompt", "load_prompt"]),
    ("crossword/trace.py", "Trace logger", ["TraceLogger.llm_call", "TraceLogger.event"]),
    ("crossword/news.py", "News corpus", ["fetch_news", "load_news", "build_reading_pack", "decode_google_news_link"]),
    ("crossword/grid.py", "Grid packer", ["GridBuilder.build", "GridBuilder.number", "GridBuilder.check"]),
    ("crossword/creator.py", "Creator agent", ["CreatorAgent.create", "propose_candidates", "fit_grid"]),
    ("crossword/player.py", "Player agents", ["PlayerAgent.play", "simulate_play", "reading_pack"]),
    ("crossword/improve.py", "Improver agent", ["ImproverAgent.propose_update", "apply_update", "write_log_entry"]),
    ("crossword/loop.py", "Orchestration", ["SelfImprovementLoop.run", "FinalRunner.run", "run_ablation"]),
    ("run.py", "CLI", ["news", "llm", "loop", "ablation", "final", "validate"]),
]

# Free-form status notes shown on the architecture panel.
NOTES = {
    "crossword/news.py": "Google News RSS with date filter, publisher fetch, cache in data/news, reading packs. 8 articles per topic per day.",
    "crossword/grid.py": "Backtracking packer, standard numbering, layout checks matching check_puzzle.py.",
    "crossword/llm.py": "OpenAI-compatible HTTP client; local .env points at Cloudflare gpt-oss-120b. Logs calls to LLM_TRACE_PATH when set.",
    "crossword/trace.py": "JSONL trace helper read by the viewer's Creator & traces tab.",
    "crossword/creator.py": "Stub: candidate generation, filtering, grid fit, clue attachment.",
    "crossword/player.py": "Stub: public puzzle view, persona reading pack, guess simulation.",
    "crossword/improve.py": "Stub: summarize plays, propose bounded policy patch, write log.",
    "crossword/loop.py": "Stub: 5-round loop, ablation replay, final unseen run.",
}


def read_dotenv_public() -> dict[str, str]:
    out: dict[str, str] = {}
    env = ROOT / ".env"
    if not env.exists():
        return out
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key in {"LLM_MODEL", "LLM_BASE_URL", "OPENCODE_BASE_URL"}:
            out[key] = value.strip()
    return out


def module_status(rel: str) -> dict[str, Any]:
    path = ROOT / rel
    symbols = next((s for f, _, s in MODULES if f == rel), [])
    if not path.exists():
        return {"path": rel, "status": "missing", "todo_count": 0, "symbols": symbols, "note": ""}
    text = path.read_text(encoding="utf-8")
    todos = len(re.findall(r"NotImplementedError", text))
    return {
        "path": rel,
        "name": next((n for f, n, _ in MODULES if f == rel), rel),
        "status": "implemented" if todos == 0 else "stub",
        "todo_count": todos,
        "symbols": symbols,
        "note": NOTES.get(rel, ""),
    }


def collect_puzzles() -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    seen: set[tuple] = set()

    def add(path: Path, kind: str, label: str) -> None:
        try:
            data = load_json(str(path))
        except Exception:
            return
        if not isinstance(data, dict) or "grid" not in data or "words" not in data:
            return
        key = (data.get("puzzle_id"), tuple(data.get("grid", [])))
        if key in seen:
            return
        seen.add(key)
        item = dict(data)
        item["source_path"] = str(path.relative_to(ROOT))
        item["kind"] = kind
        item["label"] = label
        item["validation"] = validate_dict(data)
        found.append(item)

    sample = ROOT / "examples" / "sample_puzzle.json"
    if sample.exists():
        add(sample, "sample", "Sample puzzle (made-up news)")
    for path in sorted((ROOT / "runs" / "final").glob("*.json")):
        add(path, "final", f"Final run: {path.stem}")
    for path in sorted((ROOT / "submission").glob("final-*.json")):
        add(path, "final", f"Submission: {path.stem}")
    for path in sorted((ROOT / "runs" / "loop").glob("round-*/puzzle.json")):
        add(path, "training", f"Training: {path.parent.name}")
    for path in sorted((ROOT / "runs" / "loop").glob("round-*.json")):
        add(path, "training", f"Training: {path.stem}")
    return found


def collect_news() -> dict[str, Any]:
    out: dict[str, Any] = {}
    news_dir = ROOT / "data" / "news"
    if not news_dir.exists():
        return out
    for path in sorted(news_dir.glob("*.json")):
        try:
            data = load_json(str(path))
        except Exception:
            continue
        if not isinstance(data, dict) or "articles" not in data:
            continue
        out[data.get("news_date", path.stem)] = {
            "news_date": data.get("news_date", path.stem),
            "source": data.get("source", ""),
            "articles": [
                {
                    "id": a.get("id"),
                    "title": a.get("title", ""),
                    "url": a.get("url", ""),
                    "outlet": a.get("outlet", ""),
                    "published_date": a.get("published_date", ""),
                    "published_at": a.get("published_at", ""),
                    "topic": a.get("topic", "other"),
                    "body": a.get("body", ""),
                }
                for a in data.get("articles", [])
            ],
        }
    return out


def collect_rounds() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rounds: list[dict[str, Any]] = []
    log_entries: list[dict[str, Any]] = []
    loop_dir = ROOT / "runs" / "loop"
    if not loop_dir.exists():
        return rounds, log_entries

    candidates = [loop_dir / "improvement_log.json", ROOT / "submission" / "improvement_log.json"]
    for path in candidates:
        if path.exists():
            try:
                data = load_json(str(path))
                if isinstance(data, list):
                    log_entries = data
                elif isinstance(data, dict):
                    log_entries = data.get("entries") or data.get("rounds") or []
                break
            except Exception:
                pass
    if not log_entries:
        for path in sorted(loop_dir.glob("round-*/log_entry.json")):
            try:
                log_entries.append(load_json(str(path)))
            except Exception:
                pass

    for path in sorted(loop_dir.glob("round-*/log_entry.json")):
        try:
            data = load_json(str(path))
        except Exception:
            continue
        entry = dict(data)
        rdir = path.parent
        for snap in ("policy_before.json", "policy_after.json"):
            sp = rdir / snap
            if sp.exists():
                entry[snap[:-5]] = load_json(str(sp))
        rounds.append(entry)
    if not rounds and log_entries:
        rounds = list(log_entries)
    return rounds, log_entries


def collect_traces() -> list[dict[str, Any]]:
    traces: list[dict[str, Any]] = []
    runs_dir = ROOT / "runs"
    if not runs_dir.exists():
        return traces
    files = list(runs_dir.glob("traces/*.jsonl")) + list(runs_dir.glob("loop/**/*.jsonl"))
    for path in files:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except Exception:
            continue
        for line in lines[-250:]:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except Exception:
                continue
            if not isinstance(event, dict):
                continue
            slim = {k: event.get(k) for k in ("ts", "round", "agent", "event", "purpose", "model", "elapsed_s", "usage", "data") if k in event}
            for field in ("system", "prompt", "response"):
                if field in event and event[field] is not None:
                    slim[field] = str(event[field])[:8000]
            slim["source_file"] = str(path.relative_to(ROOT))
            traces.append(slim)
    return traces[-400:]


def main() -> None:
    dotenv = read_dotenv_public()
    puzzles = collect_puzzles()
    rounds, log_entries = collect_rounds()
    state_policy = {}
    policy_path = ROOT / "state" / "policy.json"
    if policy_path.exists():
        state_policy = load_json(str(policy_path))
    memory = ""
    memory_path = ROOT / "state" / "memory.md"
    if memory_path.exists():
        memory = memory_path.read_text(encoding="utf-8")
    config = {}
    cfg_path = ROOT / "crossword" / "config.py"
    if cfg_path.exists():
        text = cfg_path.read_text(encoding="utf-8")
        for key in ("TRAINING_DATES", "FINAL_DATES", "FINAL_PUZZLE_IDS", "TARGET_MIN_SOLVED", "TARGET_MAX_SOLVED"):
            m = re.search(rf"{key}[^=]*=\s*(.+)", text)
            if m:
                raw = m.group(1).strip()
                try:
                    config[key] = eval(raw, {"__builtins__": {}}, {})  # noqa: S307 - our own constants
                except Exception:
                    pass
    payload = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "project": {
            "name": "dubdub crossword engine",
            "repo": "https://github.com/haroon0x/dubdub-crossword",
            "model": dotenv.get("LLM_MODEL") or dotenv.get("OPENCODE_MODEL") or "unset",
            "base_url": dotenv.get("LLM_BASE_URL") or dotenv.get("OPENCODE_BASE_URL") or "",
        },
        "config": config,
        "modules": [module_status(rel) for rel, _, _ in MODULES],
        "puzzles": puzzles,
        "news": collect_news(),
        "policy": state_policy,
        "memory": memory,
        "rounds": rounds,
        "improvement_log": log_entries,
        "traces": collect_traces(),
    }
    out_path = ROOT / "viewer" / "data.js"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    data_js = "window.CROSSWORD_VIEW = " + json.dumps(payload, ensure_ascii=False, indent=2) + ";\n"
    out_path.write_text(data_js, encoding="utf-8")

    # Single-file build for easy sharing and preview.
    viewer = ROOT / "viewer"
    index = (viewer / "index.html").read_text(encoding="utf-8")
    css = (viewer / "styles.css").read_text(encoding="utf-8")
    js = (viewer / "app.js").read_text(encoding="utf-8")
    standalone = (
        index.replace('<link rel="stylesheet" href="styles.css">', "<style>\n" + css + "\n</style>")
        .replace('<script src="data.js"></script>', "<script>\n" + data_js + "\n</script>")
        .replace('<script src="app.js"></script>', "<script>\n" + js + "\n</script>")
    )
    (viewer / "standalone.html").write_text(standalone, encoding="utf-8")
    print(f"wrote {out_path} ({out_path.stat().st_size} bytes): {len(puzzles)} puzzles, {len(payload['news'])} news days, {len(rounds)} rounds, {len(payload['traces'])} traces")
    print(f"wrote {viewer / 'standalone.html'} ({(viewer / 'standalone.html').stat().st_size} bytes)")


if __name__ == "__main__":
    main()
