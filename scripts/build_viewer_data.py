#!/usr/bin/env python3
"""Collect repo artifacts into viewer/data.js for the static viewer.

Reads both the new self-contained run folders under runs/<run_id>/ and the
legacy layout (runs/loop, runs/final, runs/ablation, submission, runs/traces).
Always adds the bundled sample puzzle as a run so the viewer is useful before
any live run exists. Secrets are never read: only LLM_MODEL and the base URL
host from .env are shown, and the payload is scrubbed before writing.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from crossword import config as cw_config  # noqa: E402
from crossword.runs import safe_base_url_host  # noqa: E402
from crossword.trace import read_jsonl, sanitize  # noqa: E402
from crossword.validate import validate_dict  # noqa: E402

MODULES = [
    ("crossword/types.py", "Data model", ["Persona", "Topic", "Direction", "Article", "Word", "Puzzle", "Play"]),
    ("crossword/config.py", "Settings", ["PERSONA_SPECS", "TRAINING_DATES", "FINAL_DATES", "SEED_POLICY"]),
    ("crossword/llm.py", "LLM client", ["OpenAICompatLLM", "extract_json", "build_default_llm"]),
    ("crossword/io.py", "Serialization", ["puzzle_to_dict", "puzzle_from_dict", "corpus_to_dict"]),
    ("crossword/validate.py", "Validator wrapper", ["validate_dict", "validate_file"]),
    ("crossword/prompts.py", "Prompt loader", ["render_prompt", "load_prompt"]),
    ("crossword/trace.py", "Trace logger", ["TraceLogger", "read_jsonl", "sanitize"]),
    ("crossword/runs.py", "Run store", ["RunStore", "RunHandle", "list_runs", "load_run"]),
    ("crossword/news.py", "News corpus", ["fetch_news", "load_news", "build_reading_pack"]),
    ("crossword/grid.py", "Grid packer", ["GridBuilder.build", "GridBuilder.number", "GridBuilder.check"]),
    ("crossword/creator.py", "Creator agent", ["CreatorAgent.create", "propose_candidates", "fit_grid"]),
    ("crossword/player.py", "Player agents", ["PlayerAgent.play", "simulate_play", "reading_pack"]),
    ("crossword/improve.py", "Improver agent", ["ImproverAgent.propose_update", "apply_update", "write_log_entry"]),
    ("crossword/loop.py", "Orchestration", ["SelfImprovementLoop.run", "FinalRunner.run", "run_ablation"]),
    ("run.py", "CLI", ["news", "llm", "loop", "ablation", "final", "validate"]),
]

NOTES = {
    "crossword/types.py": "Dataclasses and enums shared by every module.",
    "crossword/config.py": "Grid size, personas, dates and seed policy.",
    "crossword/io.py": "Puzzle, play and corpus JSON conversion.",
    "crossword/validate.py": "Runs the bundled check_puzzle rules.",
    "crossword/prompts.py": "Loads prompts/*.md templates.",
    "crossword/llm.py": "OpenAI-compatible HTTP client. Logs calls when a trace path is set.",
    "crossword/trace.py": "JSONL logger with secret redaction. Split events and LLM calls inside a run folder.",
    "crossword/runs.py": "One self-contained folder per run: manifest, config snapshots, news, puzzles, plays, log, traces.",
    "crossword/news.py": "Google News RSS by exact date, publisher fetch, cached corpora, persona reading packs.",
    "crossword/grid.py": "Backtracking packer, standard numbering, layout checks matching check_puzzle.py.",
    "crossword/creator.py": "Stub: candidates, filtering, grid fit, clue and source assembly.",
    "crossword/player.py": "Stub: public puzzle view, reading pack, persona guesses, miss-streak simulator.",
    "crossword/improve.py": "Stub: summarize plays, propose bounded policy patch, write log entry.",
    "crossword/loop.py": "Stub: 5-round loop, frozen-policy ablation, final unseen run.",
    "run.py": "CLI for news, llm, viewer, loop, ablation, final and validate.",
}

TRACE_TEXT_LIMIT = 8000
TRACE_DATA_LIMIT = 4000
TRACE_LIMIT_PER_RUN = 400


def _rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except Exception:
        return path.as_posix()


def _read_json(path: Path) -> Any:
    try:
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _read_text(path: Path) -> str | None:
    try:
        if not path.is_file():
            return None
        return path.read_text(encoding="utf-8")
    except Exception:
        return None


def read_public_env(root: Path = ROOT) -> dict[str, str]:
    """Read only the public model and base URL host from .env."""
    out = {"model": "", "host": ""}
    env = root / ".env"
    if not env.is_file():
        return out
    model = ""
    base_url = ""
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key in {"LLM_MODEL", "OPENCODE_MODEL"} and not model:
            model = value
        elif key in {"LLM_BASE_URL", "OPENCODE_BASE_URL"} and not base_url:
            base_url = value
    out["model"] = model
    out["host"] = safe_base_url_host(base_url)
    return out


def module_status(root: Path, rel: str) -> dict[str, Any]:
    path = root / rel
    symbols = next((s for f, _, s in MODULES if f == rel), [])
    name = next((n for f, n, _ in MODULES if f == rel), rel)
    if not path.exists():
        return {"path": rel, "name": name, "status": "missing", "todo_count": 0, "symbols": symbols, "note": ""}
    text = path.read_text(encoding="utf-8")
    todos = text.count("NotImplementedError")
    return {
        "path": rel,
        "name": name,
        "status": "implemented" if todos == 0 else "stub",
        "todo_count": todos,
        "symbols": symbols,
        "note": NOTES.get(rel, "Implemented." if todos == 0 else ""),
    }


def config_constants() -> dict[str, Any]:
    return {
        "GRID_SIZE": cw_config.GRID_SIZE,
        "WORD_COUNT": cw_config.WORD_COUNT,
        "TARGET_MIN_SOLVED": cw_config.TARGET_MIN_SOLVED,
        "TARGET_MAX_SOLVED": cw_config.TARGET_MAX_SOLVED,
        "TRAINING_DATES": list(cw_config.TRAINING_DATES),
        "FINAL_DATES": list(cw_config.FINAL_DATES),
        "FINAL_PUZZLE_IDS": list(cw_config.FINAL_PUZZLE_IDS),
        "SEED_POLICY": cw_config.SEED_POLICY,
        "PERSONAS": [
            {
                "id": spec.persona.value,
                "favorite_topics": sorted(topic.value for topic in spec.favorite_topics),
                "miss_limit": spec.miss_limit,
                "description": spec.description,
            }
            for spec in cw_config.PERSONA_SPECS.values()
        ],
    }


def _slim_trace(event: dict[str, Any], source: str) -> dict[str, Any]:
    slim: dict[str, Any] = {}
    for key in ("ts", "round", "agent", "event", "purpose", "model", "elapsed_s", "usage"):
        if key in event:
            slim[key] = event.get(key)
    if "data" in event and event.get("data") is not None:
        try:
            data_text = json.dumps(event.get("data"), ensure_ascii=False)
        except Exception:
            data_text = str(event.get("data"))
        if len(data_text) > TRACE_DATA_LIMIT:
            slim["data"] = data_text[:TRACE_DATA_LIMIT] + " ... (truncated)"
        else:
            slim["data"] = event.get("data")
    for field in ("system", "prompt", "response"):
        if field in event and event[field] is not None:
            slim[field] = str(event[field])[:TRACE_TEXT_LIMIT]
    slim["source_file"] = source
    return slim


def _load_traces(paths: list[Path], root: Path, limit: int = TRACE_LIMIT_PER_RUN) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for path in sorted(set(paths)):
        lines = read_jsonl(path)
        for event in lines[-300:]:
            events.append(_slim_trace(event, _rel(path, root)))
    return events[-limit:]


def collect_news(root: Path) -> dict[str, Any]:
    out: dict[str, Any] = {}
    news_dir = root / "data" / "news"
    if not news_dir.is_dir():
        return out
    for path in sorted(news_dir.glob("*.json")):
        data = _read_json(path)
        if not isinstance(data, dict) or "articles" not in data:
            continue
        date = str(data.get("news_date") or path.stem)
        out[date] = {
            "news_date": date,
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
                if isinstance(a, dict)
            ],
        }
    return out


def _normalize_corpus(data: Any, fallback_date: str) -> dict[str, Any] | None:
    if not isinstance(data, dict) or not isinstance(data.get("articles"), list):
        return None
    date = str(data.get("news_date") or fallback_date)
    return {
        "news_date": date,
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
            if isinstance(a, dict)
        ],
    }


def _puzzle_item(data: Any, path: Path, root: Path, run_id: str, kind: str, label: str | None = None) -> dict[str, Any] | None:
    if not isinstance(data, dict) or "grid" not in data or "words" not in data:
        return None
    item = dict(data)
    item.setdefault("puzzle_id", path.stem)
    item.setdefault("news_date", "")
    item.setdefault("plays", [])
    item["source_path"] = _rel(path, root)
    item["run_id"] = run_id
    item["kind"] = kind
    item["label"] = label or str(item.get("puzzle_id") or path.stem)
    item["validation"] = validate_dict(item)
    return item


def _refresh_validation(puzzles: list[dict[str, Any]]) -> None:
    for item in puzzles:
        item["validation"] = validate_dict(item)


def _round_number(value: Any) -> int:
    text = str(value or "")
    digits = "".join(ch for ch in text if ch.isdigit())
    try:
        return int(digits) if digits else 999
    except Exception:
        return 999


def _load_log(path: Path) -> list[dict[str, Any]]:
    data = _read_json(path)
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        items = data.get("entries") or data.get("rounds")
        if isinstance(items, list):
            return [x for x in items if isinstance(x, dict)]
        return [data]
    return []


def _merge_plays(puzzles: list[dict[str, Any]], plays_files: list[tuple[Path, Any]]) -> list[dict[str, Any]]:
    by_id = {str(p.get("puzzle_id")): p for p in puzzles}
    extra: list[dict[str, Any]] = []
    for path, data in plays_files:
        if isinstance(data, list):
            pid = path.stem
            plays = [x for x in data if isinstance(x, dict)]
        elif isinstance(data, dict) and isinstance(data.get("plays"), list):
            pid = str(data.get("puzzle_id") or path.stem)
            plays = [x for x in data["plays"] if isinstance(x, dict)]
        elif isinstance(data, dict) and "persona" in data:
            pid = str(data.get("puzzle_id") or path.stem)
            plays = [data]
        else:
            continue
        if pid not in by_id and path.parent.name in by_id:
            pid = path.parent.name
        puzzle = by_id.get(pid)
        if puzzle is None:
            for play in plays:
                item = dict(play)
                item.setdefault("puzzle_id", pid)
                extra.append(item)
            continue
        existing = puzzle.setdefault("plays", [])
        seen = {str(p.get("persona")) for p in existing if isinstance(p, dict)}
        for play in plays:
            if str(play.get("persona")) not in seen:
                existing.append(play)
                seen.add(str(play.get("persona")))
    return extra


def _file_list(run_dir: Path, root: Path, files: list[Path] | None = None) -> list[dict[str, Any]]:
    if files is None:
        files = [p for p in run_dir.rglob("*") if p.is_file()] if run_dir.is_dir() else []
    out = []
    for path in sorted(set(files)):
        try:
            size = path.stat().st_size
        except Exception:
            size = 0
        out.append({"path": _rel(path, root), "bytes": size})
    return out


def _collect_rounds(round_dirs: list[Path], log_entries: list[dict[str, Any]], root: Path) -> list[dict[str, Any]]:
    rounds: list[dict[str, Any]] = []
    for rdir in sorted(round_dirs, key=lambda p: (_round_number(p.name), p.name)):
        entry = _read_json(rdir / "log_entry.json")
        if not isinstance(entry, dict):
            continue
        item = dict(entry)
        num = item.get("round", item.get("round_no", _round_number(rdir.name)))
        try:
            item["round"] = int(num)
        except Exception:
            item["round"] = _round_number(num)
        item.setdefault("round_no", item["round"])
        pb = _read_json(rdir / "policy_before.json")
        pa = _read_json(rdir / "policy_after.json")
        if pb is not None:
            item["policy_before"] = pb
        if pa is not None:
            item["policy_after"] = pa
        item["snapshot_dir"] = _rel(rdir, root)
        rounds.append(item)
    if not rounds and log_entries:
        for entry in log_entries:
            item = dict(entry)
            num = item.get("round", item.get("round_no", len(rounds) + 1))
            try:
                item["round"] = int(num)
            except Exception:
                item["round"] = _round_number(num)
            item.setdefault("round_no", item["round"])
            rounds.append(item)
    rounds.sort(key=lambda r: _round_number(r.get("round")))
    return rounds


def load_run_view(run_dir: Path, root: Path, news_out: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Build one viewer run object from a runs/<run_id>/ folder."""
    manifest = _read_json(run_dir / "manifest.json")
    if not isinstance(manifest, dict):
        return None
    run_id = str(manifest.get("run_id") or run_dir.name)
    kind = str(manifest.get("kind") or "experiment")
    name = str(manifest.get("name") or run_id)
    config_dir = run_dir / "config"

    root_policy_before = _read_json(config_dir / "policy_before.json")
    if root_policy_before is None:
        root_policy_before = _read_json(config_dir / "policy.json")
    root_policy_after = _read_json(config_dir / "policy_after.json")
    root_memory_before = _read_text(config_dir / "memory_before.md")
    if root_memory_before is None:
        root_memory_before = _read_text(config_dir / "memory.md")
    root_memory_after = _read_text(config_dir / "memory_after.md")

    round_dirs = [p for p in config_dir.glob("round-*") if p.is_dir()] if config_dir.is_dir() else []
    improvement_log = _load_log(run_dir / "improvement_log.json")
    rounds = _collect_rounds(round_dirs, improvement_log, root)

    for item in rounds:
        if "policy_before" not in item or "policy_after" not in item:
            rdir = config_dir / f"round-{item.get('round')}"
            if rdir.is_dir():
                if "policy_before" not in item:
                    pb = _read_json(rdir / "policy_before.json")
                    if pb is not None:
                        item["policy_before"] = pb
                if "policy_after" not in item:
                    pa = _read_json(rdir / "policy_after.json")
                    if pa is not None:
                        item["policy_after"] = pa

    last_after = next((r["policy_after"] for r in reversed(rounds) if r.get("policy_after") is not None), None)
    first_before = next((r["policy_before"] for r in rounds if r.get("policy_before") is not None), None)
    policy_after = root_policy_after if root_policy_after is not None else last_after
    policy_before = root_policy_before if root_policy_before is not None else first_before
    policy = policy_after if policy_after is not None else (policy_before if policy_before is not None else {})

    memory_after = root_memory_after
    memory_before = root_memory_before
    if memory_after is None:
        for rdir in sorted(round_dirs, key=lambda p: _round_number(p.name), reverse=True):
            text = _read_text(rdir / "memory_after.md")
            if text is not None:
                memory_after = text
                break
    if memory_before is None:
        for rdir in sorted(round_dirs, key=lambda p: _round_number(p.name)):
            text = _read_text(rdir / "memory_before.md")
            if text is not None:
                memory_before = text
                break
    memory = memory_after if memory_after is not None else (memory_before or "")

    config = _read_json(config_dir / "config.json")
    if not isinstance(config, dict):
        config = {}
    prompts = _read_json(config_dir / "prompts.json")
    if not isinstance(prompts, dict):
        prompts = {}

    puzzles: list[dict[str, Any]] = []
    puzzles_dir = run_dir / "puzzles"
    if puzzles_dir.is_dir():
        for path in sorted(puzzles_dir.rglob("*.json")):
            item = _puzzle_item(_read_json(path), path, root, run_id, kind)
            if item:
                puzzles.append(item)
    plays_files: list[tuple[Path, Any]] = []
    plays_dir = run_dir / "plays"
    if plays_dir.is_dir():
        for path in sorted(plays_dir.rglob("*.json")):
            plays_files.append((path, _read_json(path)))
    extra_plays = _merge_plays(puzzles, plays_files)
    _refresh_validation(puzzles)

    news_files: list[Path] = []
    run_news: list[str] = []
    news_dir = run_dir / "news"
    if news_dir.is_dir():
        for path in sorted(news_dir.glob("*.json")):
            data = _read_json(path)
            corpus = _normalize_corpus(data, path.stem)
            if not corpus:
                continue
            news_files.append(path)
            run_news.append(corpus["news_date"])
            if news_out is not None and corpus["news_date"] not in news_out:
                news_out[corpus["news_date"]] = corpus
    news_dates = sorted({str(d) for d in (manifest.get("dates") or []) if d} | set(run_news))

    traces = _load_traces([p for p in (run_dir / "traces").rglob("*.jsonl")] if (run_dir / "traces").is_dir() else [], root)

    return {
        "run_id": run_id,
        "kind": kind,
        "name": name,
        "manifest": manifest,
        "policy": policy if isinstance(policy, dict) else {},
        "policy_before": policy_before if isinstance(policy_before, dict) else None,
        "policy_after": policy_after if isinstance(policy_after, dict) else None,
        "memory": memory or "",
        "memory_before": memory_before,
        "config": config,
        "prompts": prompts,
        "puzzles": puzzles,
        "plays": extra_plays,
        "rounds": rounds,
        "improvement_log": improvement_log,
        "traces": traces,
        "news_dates": news_dates,
        "files": _file_list(run_dir, root),
        "legacy": False,
        "is_sample": False,
        "path": _rel(run_dir, root),
    }


def collect_run_views(root: Path, news_out: dict[str, Any]) -> list[dict[str, Any]]:
    runs_dir = root / "runs"
    views: list[dict[str, Any]] = []
    if not runs_dir.is_dir():
        return views
    for run_dir in sorted(runs_dir.iterdir()):
        if not run_dir.is_dir() or not (run_dir / "manifest.json").is_file():
            continue
        view = load_run_view(run_dir, root, news_out)
        if view:
            views.append(view)
    views.sort(key=lambda r: (str(r["manifest"].get("started_at") or ""), r["run_id"]), reverse=True)
    return views


def _state_snapshot(root: Path) -> tuple[dict[str, Any] | None, str | None]:
    policy = _read_json(root / "state" / "policy.json")
    memory = _read_text(root / "state" / "memory.md")
    return (policy if isinstance(policy, dict) else None), memory


def _legacy_view(
    root: Path,
    rel_dir: str,
    run_id: str,
    kind: str,
    name: str,
    notes: str,
    *,
    include_traces: bool = False,
    include_state: bool = True,
    extra_trace_globs: tuple[str, ...] = (),
) -> dict[str, Any] | None:
    base = root / rel_dir
    if not base.exists():
        return None
    puzzle_paths = sorted(base.rglob("*.json"))
    puzzles: list[dict[str, Any]] = []
    found_files: list[Path] = []
    for path in puzzle_paths:
        if path.name in {"log_entry.json", "policy_before.json", "policy_after.json", "prompts.json", "config.json"}:
            continue
        data = _read_json(path)
        if isinstance(data, dict) and "grid" in data and "words" in data:
            item = _puzzle_item(data, path, root, run_id, kind)
            if item:
                puzzles.append(item)
                found_files.append(path)
    # Plays stored separately next to a round puzzle.
    plays_files: list[tuple[Path, Any]] = []
    for path in puzzle_paths:
        if path in found_files or path.name in {"log_entry.json", "policy_before.json", "policy_after.json", "prompts.json", "config.json"}:
            continue
        data = _read_json(path)
        if isinstance(data, dict) and isinstance(data.get("plays"), list):
            plays_files.append((path, data))
            found_files.append(path)
        elif isinstance(data, list) and data and isinstance(data[0], dict) and "persona" in data[0]:
            plays_files.append((path, data))
            found_files.append(path)
    extra_plays = _merge_plays(puzzles, plays_files)
    _refresh_validation(puzzles)

    log_path = base / "improvement_log.json"
    if not log_path.is_file() and (root / "submission" / "improvement_log.json").is_file():
        log_path = root / "submission" / "improvement_log.json"
    improvement_log = _load_log(log_path)
    if log_path.is_file():
        found_files.append(log_path)

    round_dirs = sorted([p for p in base.rglob("round-*") if p.is_dir()], key=lambda p: (_round_number(p.name), str(p)))
    rounds = _collect_rounds(round_dirs, improvement_log, root)
    for rdir in round_dirs:
        for fname in ("log_entry.json", "policy_before.json", "policy_after.json"):
            if (rdir / fname).is_file():
                found_files.append(rdir / fname)

    policy_state, memory_state = _state_snapshot(root) if include_state else (None, None)
    first_before = next((r["policy_before"] for r in rounds if r.get("policy_before") is not None), None)
    last_after = next((r["policy_after"] for r in reversed(rounds) if r.get("policy_after") is not None), None)
    policy_after = last_after
    policy_before = first_before if first_before is not None else policy_state
    policy = policy_after if policy_after is not None else (policy_before or {})

    own_trace_paths: list[Path] = [p for p in base.rglob("*.jsonl") if p.is_file()] if include_traces else []
    if not puzzles and not rounds and not improvement_log and not own_trace_paths:
        return None

    traces: list[dict[str, Any]] = []
    if include_traces:
        trace_paths: list[Path] = list(own_trace_paths)
        for pattern in extra_trace_globs:
            trace_paths.extend(p for p in root.glob(pattern) if p.is_file())
        traces = _load_traces(trace_paths, root)
        found_files.extend(trace_paths)
    news_dates = sorted({str(p.get("news_date")) for p in puzzles if p.get("news_date")})
    manifest = {
        "schema": 1,
        "run_id": run_id,
        "kind": kind,
        "name": name,
        "started_at": None,
        "finished_at": None,
        "status": "legacy",
        "model": "",
        "base_url_host": "",
        "git_commit": "",
        "dates": news_dates,
        "notes": notes,
        "summary": {},
        "artifacts": {},
        "legacy": True,
    }
    return {
        "run_id": run_id,
        "kind": kind,
        "name": name,
        "manifest": manifest,
        "policy": policy if isinstance(policy, dict) else {},
        "policy_before": policy_before if isinstance(policy_before, dict) else None,
        "policy_after": policy_after if isinstance(policy_after, dict) else None,
        "memory": memory_state or "",
        "memory_before": memory_state,
        "config": {},
        "prompts": {},
        "puzzles": puzzles,
        "plays": extra_plays,
        "rounds": rounds,
        "improvement_log": improvement_log,
        "traces": traces,
        "news_dates": news_dates,
        "files": _file_list(base, root, found_files),
        "legacy": True,
        "is_sample": False,
        "path": rel_dir,
    }


def collect_legacy_views(root: Path) -> list[dict[str, Any]]:
    candidates = [
        _legacy_view(
            root,
            "runs/loop",
            "legacy-loop",
            "loop",
            "Legacy loop",
            "Collected from the legacy runs/loop layout.",
            include_traces=True,
            extra_trace_globs=("runs/traces/*.jsonl",),
        ),
        _legacy_view(
            root,
            "runs/ablation",
            "legacy-ablation",
            "ablation",
            "Legacy ablation",
            "Collected from the legacy runs/ablation layout.",
            include_traces=True,
        ),
        _legacy_view(
            root,
            "runs/final",
            "legacy-final",
            "final",
            "Legacy final",
            "Collected from the legacy runs/final layout.",
            include_traces=True,
        ),
        _legacy_view(
            root,
            "submission",
            "legacy-submission",
            "final",
            "Submission files",
            "Collected from the submission/ folder.",
        ),
    ]
    views = [v for v in candidates if v]
    if any(v["traces"] for v in views):
        return views
    trace_dir = root / "runs" / "traces"
    trace_paths = sorted(trace_dir.glob("*.jsonl")) if trace_dir.is_dir() else []
    if not trace_paths:
        return views
    traces = _load_traces(trace_paths, root)
    if not traces:
        return views
    manifest = {
        "schema": 1,
        "run_id": "legacy-traces",
        "kind": "experiment",
        "name": "Legacy traces",
        "started_at": None,
        "finished_at": None,
        "status": "legacy",
        "model": "",
        "base_url_host": "",
        "git_commit": "",
        "dates": [],
        "notes": "Collected from the legacy runs/traces/*.jsonl layout.",
        "summary": {"events": len(traces)},
        "artifacts": {},
        "legacy": True,
    }
    views.append({
        "run_id": "legacy-traces",
        "kind": "experiment",
        "name": "Legacy traces",
        "manifest": manifest,
        "policy": {},
        "policy_before": None,
        "policy_after": None,
        "memory": "",
        "memory_before": None,
        "config": {},
        "prompts": {},
        "puzzles": [],
        "plays": [],
        "rounds": [],
        "improvement_log": [],
        "traces": traces,
        "news_dates": [],
        "files": _file_list(trace_dir, root, trace_paths),
        "legacy": True,
        "is_sample": False,
        "path": "runs/traces",
    })
    return views


def sample_run_view(root: Path) -> dict[str, Any] | None:
    path = root / "examples" / "sample_puzzle.json"
    data = _read_json(path)
    if not isinstance(data, dict):
        return None
    puzzle = _puzzle_item(data, path, root, "sample", "sample", label="Sample puzzle")
    if not puzzle:
        return None
    policy, memory = _state_snapshot(root)
    news_dates = [str(puzzle.get("news_date"))] if puzzle.get("news_date") else []
    manifest = {
        "schema": 1,
        "run_id": "sample",
        "kind": "sample",
        "name": "Sample puzzle",
        "started_at": None,
        "finished_at": None,
        "status": "reference",
        "model": "",
        "base_url_host": "",
        "git_commit": "",
        "dates": news_dates,
        "notes": "Bundled fixture from the assignment with example plays. Always available before live runs exist.",
        "summary": {},
        "artifacts": {},
        "sample": True,
    }
    return {
        "run_id": "sample",
        "kind": "sample",
        "name": "Sample puzzle",
        "manifest": manifest,
        "policy": policy or {},
        "policy_before": policy,
        "policy_after": None,
        "memory": memory or "",
        "memory_before": memory,
        "config": {},
        "prompts": {},
        "puzzles": [puzzle],
        "plays": [],
        "rounds": [],
        "improvement_log": [],
        "traces": [],
        "news_dates": news_dates,
        "files": _file_list(root / "examples", root, [path]),
        "legacy": False,
        "is_sample": True,
        "path": "examples/sample_puzzle.json",
    }


def build_payload(root: Path = ROOT) -> dict[str, Any]:
    env_public = read_public_env(root)
    news = collect_news(root)
    new_runs = collect_run_views(root, news)
    legacy = collect_legacy_views(root)
    sample = sample_run_view(root)

    runs: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for view in [*new_runs, *legacy] + ([sample] if sample else []):
        rid = view["run_id"]
        if rid in seen_ids:
            base = rid
            n = 2
            while f"{base}-{n}" in seen_ids:
                n += 1
            rid = f"{base}-{n}"
            view["run_id"] = rid
        seen_ids.add(rid)
        runs.append(view)

    payload = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "project": {
            "name": "dubdub crossword engine",
            "repo": "https://github.com/haroon0x/dubdub-crossword",
            "model": env_public["model"] or "unset",
            "host": env_public["host"],
        },
        "config": config_constants(),
        "modules": [module_status(root, rel) for rel, _, _ in MODULES],
        "news": news,
        "runs": runs,
    }
    return sanitize(payload)


def write_site(payload: dict[str, Any], root: Path = ROOT) -> tuple[Path, Path, str]:
    viewer = root / "viewer"
    viewer.mkdir(parents=True, exist_ok=True)
    data_json = json.dumps(payload, ensure_ascii=False, indent=2).replace("</", "<\\/")
    data_js = "window.CROSSWORD_VIEW = " + data_json + ";\n"
    out_path = viewer / "data.js"
    out_path.write_text(data_js, encoding="utf-8")

    index = (viewer / "index.html").read_text(encoding="utf-8")
    css = (viewer / "styles.css").read_text(encoding="utf-8")
    js = (viewer / "app.js").read_text(encoding="utf-8")
    standalone = (
        index.replace('<link rel="stylesheet" href="styles.css">', "<style>\n" + css + "\n</style>")
        .replace('<script src="data.js"></script>', "<script>\n" + data_js + "\n</script>")
        .replace('<script src="app.js"></script>', "<script>\n" + js + "\n</script>")
    )
    standalone_path = viewer / "standalone.html"
    standalone_path.write_text(standalone, encoding="utf-8")
    summary = (
        f"{len(payload.get('runs', []))} runs, "
        f"{sum(len(r.get('puzzles', [])) for r in payload.get('runs', []))} puzzles, "
        f"{len(payload.get('news', {}))} news days, "
        f"{sum(len(r.get('traces', [])) for r in payload.get('runs', []))} trace events"
    )
    return out_path, standalone_path, summary


def main() -> None:
    payload = build_payload(ROOT)
    out_path, standalone_path, summary = write_site(payload, ROOT)
    print(f"wrote {out_path} ({out_path.stat().st_size} bytes): {summary}")
    print(f"wrote {standalone_path} ({standalone_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
