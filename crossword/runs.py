"""Run store: every run and experiment gets its own self-contained folder.

Folder layout under runs/<run_id>/:

    manifest.json          run metadata, status, summary, artifact index
    config/                policy_before/after, memory, prompts, config, per-round snapshots
    news/                  copies of the day corpora used by the run
    puzzles/               puzzle JSON files
    plays/                 play logs per puzzle
    improvement_log.json   policy update log
    traces/                events.jsonl and llm_calls.jsonl

Runs are listed in runs/index.json for quick loading. Legacy paths such as
runs/loop/, runs/final/ and runs/traces/ are left alone and still readable by
the viewer builder.

Typical use:

    from crossword.runs import RunStore

    store = RunStore("runs")
    run = store.create("experiment", "prompt tweak", dates=["2026-12-30"])
    run.save_policy(policy, when="before")
    run.save_memory(memory, when="before")
    run.save_config({"temperature": 0.2})
    run.save_puzzle(puzzle)
    run.save_plays(puzzle.puzzle_id, puzzle.plays)
    trace = run.trace()
    trace.event(agent="creator", event="start", round=1, data={"date": "2026-12-30"})
    trace.llm_call(agent="creator", purpose="candidates", model="...", system="...", prompt="...", response="...", elapsed_s=1.2)
    run.finish("completed", summary={"mean_solved": 5.3})
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import json
import os
import re
import secrets
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any, Iterable

from .trace import TraceLogger, sanitize

SCHEMA_VERSION = 1
DEFAULT_RUNS_ROOT = "runs"
RUN_KINDS: tuple[str, ...] = ("loop", "final", "ablation", "experiment")
LEGACY_DIRS = frozenset({"loop", "final", "ablation", "traces"})
MANIFEST_NAME = "manifest.json"
INDEX_NAME = "index.json"
_SUBDIRS = ("config", "news", "puzzles", "plays", "traces")


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def slugify(value: Any, fallback: str = "run", max_len: int = 40) -> str:
    """Filesystem-safe lowercase slug."""
    raw = str(value or "").strip().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", raw).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    slug = slug[:max_len].strip("-")
    return slug or fallback


def _safe_name(value: Any, fallback: str = "item") -> str:
    """Safe single path segment that keeps dots and dashes for ids like final-1."""
    raw = str(value or "").strip()
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", raw).strip(".-")
    return cleaned[:80] or fallback


def safe_base_url_host(url: str | None) -> str:
    """Return only the host of a base URL so no credentials or paths leak."""
    if not url:
        return ""
    candidate = str(url).strip()
    parsed = urllib.parse.urlparse(candidate if "://" in candidate else "https://" + candidate)
    try:
        return parsed.hostname or ""
    except Exception:
        return ""


def git_commit(repo_root: Path | None = None) -> str:
    """Short git commit if the directory is a git work tree, else empty string."""
    if repo_root is None:
        return ""
    try:
        result = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except Exception:
        return ""
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


def _iso_or_now(value: str | None) -> str:
    if value:
        return str(value)
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _env_model() -> str:
    return os.environ.get("LLM_MODEL") or os.environ.get("OPENCODE_MODEL") or ""


def _env_base_url_host() -> str:
    raw = os.environ.get("LLM_BASE_URL") or os.environ.get("OPENCODE_BASE_URL") or ""
    return safe_base_url_host(raw)


def _write_json_file(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    safe = sanitize(data)
    path.write_text(json.dumps(safe, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _write_text_file(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(sanitize(str(text)), encoding="utf-8")


def _read_json_file(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _to_jsonable(value: Any) -> Any:
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return dataclasses.asdict(value)
    if hasattr(value, "__dict__") and not isinstance(value, (str, bytes, dict, list)):
        return dict(vars(value))
    return value


def _empty_artifacts() -> dict[str, Any]:
    return {
        "config": [],
        "news": [],
        "puzzles": [],
        "plays": [],
        "traces": [],
        "improvement_log": None,
    }


class RunHandle:
    """Handle for one run folder. All writers keep manifest and index in sync."""

    def __init__(self, store: "RunStore", run_dir: Path, manifest: dict[str, Any]) -> None:
        self.store = store
        self.dir = Path(run_dir)
        self.manifest = manifest
        self.manifest.setdefault("artifacts", _empty_artifacts())
        for key, default in _empty_artifacts().items():
            self.manifest["artifacts"].setdefault(key, default)

    # ----- basic properties -----
    @property
    def path(self) -> Path:
        return self.dir

    @property
    def run_id(self) -> str:
        return str(self.manifest["run_id"])

    @property
    def kind(self) -> str:
        return str(self.manifest.get("kind", "experiment"))

    @property
    def trace_dir(self) -> Path:
        return self.dir / "traces"

    @property
    def events_path(self) -> Path:
        return self.trace_dir / "events.jsonl"

    @property
    def llm_calls_path(self) -> Path:
        return self.trace_dir / "llm_calls.jsonl"

    def __repr__(self) -> str:
        return f"RunHandle({self.run_id!r}, kind={self.kind!r}, status={self.manifest.get('status')!r})"

    def __enter__(self) -> "RunHandle":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        if exc_type is None:
            if self.manifest.get("status") == "running":
                self.finish("completed")
        else:
            if self.manifest.get("status") == "running":
                self.finish("failed", summary={"error": f"{exc_type.__name__}: {exc}"})
        return False

    # ----- manifest + index -----
    def _save_manifest(self) -> None:
        _write_json_file(self.dir / MANIFEST_NAME, self.manifest)

    def _register_artifact(self, category: str, rel_path: str) -> None:
        artifacts = self.manifest.setdefault("artifacts", _empty_artifacts())
        if category == "improvement_log":
            artifacts["improvement_log"] = rel_path
            return
        items = artifacts.setdefault(category, [])
        if rel_path not in items:
            items.append(rel_path)
            items.sort()

    def index_entry(self) -> dict[str, Any]:
        artifacts = self.manifest.get("artifacts", {})
        return {
            "run_id": self.run_id,
            "kind": self.kind,
            "name": self.manifest.get("name", self.run_id),
            "started_at": self.manifest.get("started_at"),
            "finished_at": self.manifest.get("finished_at"),
            "status": self.manifest.get("status", "running"),
            "model": self.manifest.get("model", ""),
            "base_url_host": self.manifest.get("base_url_host", ""),
            "git_commit": self.manifest.get("git_commit", ""),
            "dates": list(self.manifest.get("dates") or []),
            "summary": self.manifest.get("summary", {}),
            "puzzle_count": len(artifacts.get("puzzles", [])),
            "play_count": len(artifacts.get("plays", [])),
            "trace_files": list(artifacts.get("traces", [])),
            "improvement_log": artifacts.get("improvement_log"),
            "path": self.store._relative_to_repo(self.dir),
        }

    def _sync_index(self) -> None:
        self.store._index_upsert(self.index_entry())

    def update_manifest(self, **fields: Any) -> dict[str, Any]:
        """Merge metadata fields into the manifest and update the index."""
        for key, value in fields.items():
            self.manifest[key] = sanitize(value)
        self._save_manifest()
        self._sync_index()
        return self.manifest

    def refresh_artifacts(self) -> dict[str, Any]:
        """Scan the run folder and rebuild the artifact lists in the manifest."""
        artifacts = _empty_artifacts()

        def rels(subdir: str, pattern: str) -> list[str]:
            base = self.dir / subdir
            if not base.exists():
                return []
            found = sorted(p.relative_to(self.dir).as_posix() for p in base.rglob(pattern) if p.is_file())
            return found

        artifacts["config"] = rels("config", "*")
        artifacts["news"] = rels("news", "*.json")
        artifacts["puzzles"] = rels("puzzles", "*.json")
        artifacts["plays"] = rels("plays", "*.json")
        artifacts["traces"] = rels("traces", "*.jsonl")
        log_path = self.dir / "improvement_log.json"
        artifacts["improvement_log"] = "improvement_log.json" if log_path.exists() else None
        self.manifest["artifacts"] = artifacts
        return artifacts

    # ----- config snapshots -----
    def save_config(self, data: Any, name: str = "config") -> Path:
        clean = _safe_name(name, "config")
        if not clean.endswith(".json"):
            clean += ".json"
        path = self.dir / "config" / clean
        _write_json_file(path, data)
        self._register_artifact("config", f"config/{clean}")
        self._save_manifest()
        self._sync_index()
        return path

    def save_policy(self, policy: dict[str, Any], when: str = "after") -> Path:
        suffix = slugify(when, "after", 20)
        path = self.dir / "config" / f"policy_{suffix}.json"
        _write_json_file(path, policy)
        self._register_artifact("config", f"config/{path.name}")
        self._save_manifest()
        self._sync_index()
        return path

    def save_memory(self, memory: str, when: str = "after") -> Path:
        suffix = slugify(when, "after", 20)
        path = self.dir / "config" / f"memory_{suffix}.md"
        _write_text_file(path, memory)
        self._register_artifact("config", f"config/{path.name}")
        self._save_manifest()
        self._sync_index()
        return path

    def save_prompts(self, prompts: dict[str, Any]) -> Path:
        path = self.dir / "config" / "prompts.json"
        _write_json_file(path, prompts)
        self._register_artifact("config", "config/prompts.json")
        self._save_manifest()
        self._sync_index()
        return path

    def snapshot_state(self, state_dir: str | Path = "state", when: str = "before") -> list[Path]:
        """Copy state/policy.json and state/memory.md into config/ snapshots."""
        saved: list[Path] = []
        base = Path(state_dir)
        policy_path = base / "policy.json"
        memory_path = base / "memory.md"
        if policy_path.exists():
            saved.append(self.save_policy(_read_json_file(policy_path), when=when))
        if memory_path.exists():
            saved.append(self.save_memory(memory_path.read_text(encoding="utf-8"), when=when))
        return saved

    # ----- news, puzzles, plays, log -----
    def save_news(self, corpus: Any, date: str | None = None) -> Path:
        """Copy one day corpus into news/<date>.json.

        Accepts a NewsCorpus, a dict, or a path to an existing corpus JSON.
        """
        if isinstance(corpus, (str, Path)):
            src = Path(corpus)
            data = _read_json_file(src)
            day = date or str(data.get("news_date") or src.stem)
            raw_text = src.read_text(encoding="utf-8")
            path = self.dir / "news" / f"{_safe_name(day, 'news')}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(sanitize(raw_text), encoding="utf-8")
        else:
            if hasattr(corpus, "articles") and hasattr(corpus, "news_date"):
                from .io import corpus_to_dict

                data = corpus_to_dict(corpus)
            else:
                data = corpus
            day = date or str(data.get("news_date") or "unknown")
            path = self.dir / "news" / f"{_safe_name(day, 'news')}.json"
            _write_json_file(path, data)
        dates = list(self.manifest.get("dates") or [])
        if day not in dates:
            dates.append(day)
            dates.sort()
        self.manifest["dates"] = dates
        self._register_artifact("news", f"news/{path.name}")
        self._save_manifest()
        self._sync_index()
        return path

    def copy_news_from_cache(self, date: str, cache_dir: str | Path = "data/news") -> Path | None:
        src = Path(cache_dir) / f"{date}.json"
        if not src.exists():
            return None
        return self.save_news(src, date=date)

    def save_puzzle(self, puzzle: Any, puzzle_id: str | None = None, filename: str | None = None) -> Path:
        """Save one puzzle JSON (Puzzle dataclass or dict) under puzzles/."""
        from .io import puzzle_to_dict

        if hasattr(puzzle, "words") and hasattr(puzzle, "grid") and not isinstance(puzzle, dict):
            data = puzzle_to_dict(puzzle)
        elif isinstance(puzzle, dict):
            data = dict(puzzle)
        else:
            data = _to_jsonable(puzzle)
        pid = puzzle_id or (data.get("puzzle_id") if isinstance(data, dict) else None) or filename or f"puzzle-{len(self.manifest['artifacts']['puzzles']) + 1}"
        if filename:
            name = _safe_name(filename, "puzzle")
            if not name.endswith(".json"):
                name += ".json"
        else:
            name = f"{_safe_name(pid, 'puzzle')}.json"
        path = self.dir / "puzzles" / name
        _write_json_file(path, data)
        self._register_artifact("puzzles", f"puzzles/{name}")
        self._save_manifest()
        self._sync_index()
        return path

    def save_plays(self, puzzle_id: str, plays: Any) -> Path:
        """Save play logs for one puzzle under plays/<puzzle_id>.json."""
        from .io import play_to_dict

        if isinstance(plays, dict) and "plays" in plays:
            payload = dict(plays)
            payload.setdefault("puzzle_id", puzzle_id)
            items = payload["plays"]
        elif isinstance(plays, dict):
            payload = {"puzzle_id": puzzle_id, "plays": [plays]}
            items = payload["plays"]
        else:
            items = list(plays or [])
            payload = {"puzzle_id": puzzle_id, "plays": items}
        converted = []
        for item in payload["plays"]:
            if hasattr(item, "persona") and hasattr(item, "attempts"):
                converted.append(play_to_dict(item))
            else:
                converted.append(item)
        payload["plays"] = converted
        name = f"{_safe_name(puzzle_id, 'plays')}.json"
        path = self.dir / "plays" / name
        _write_json_file(path, payload)
        self._register_artifact("plays", f"plays/{name}")
        self._save_manifest()
        self._sync_index()
        return path

    def save_improvement_log(self, entries: Any) -> Path:
        """Write improvement_log.json (list of entries or a dict with entries)."""
        path = self.dir / "improvement_log.json"
        _write_json_file(path, entries)
        self._register_artifact("improvement_log", "improvement_log.json")
        self._save_manifest()
        self._sync_index()
        return path

    # Alias with the shorter name used in the brief.
    save_log = save_improvement_log

    def append_improvement_entry(self, entry: Any) -> list[Any]:
        path = self.dir / "improvement_log.json"
        entries: list[Any] = []
        if path.exists():
            existing = _read_json_file(path)
            if isinstance(existing, list):
                entries = list(existing)
            elif isinstance(existing, dict):
                entries = list(existing.get("entries") or existing.get("rounds") or [])
        entries.append(_to_jsonable(entry))
        self.save_improvement_log(entries)
        return entries

    def save_round(
        self,
        round_no: int,
        *,
        puzzle: Any = None,
        plays: Any = None,
        policy_before: dict[str, Any] | None = None,
        policy_after: dict[str, Any] | None = None,
        memory_before: str | None = None,
        memory_after: str | None = None,
        log_entry: Any = None,
    ) -> dict[str, str]:
        """Convenience bundle for one learning-loop round."""
        paths: dict[str, str] = {}
        pid = None
        if isinstance(puzzle, dict):
            pid = puzzle.get("puzzle_id")
        elif puzzle is not None:
            pid = getattr(puzzle, "puzzle_id", None)
        pid = pid or f"round-{round_no}"
        if puzzle is not None:
            paths["puzzle"] = str(self.save_puzzle(puzzle, puzzle_id=pid))
        if plays is not None:
            paths["plays"] = str(self.save_plays(pid, plays))

        cfg_dir = self.dir / "config" / f"round-{round_no}"

        def cfg_json(name: str, value: Any) -> None:
            target = cfg_dir / name
            _write_json_file(target, _to_jsonable(value))
            self._register_artifact("config", f"config/round-{round_no}/{name}")
            paths[name] = str(target)

        def cfg_text(name: str, value: str) -> None:
            target = cfg_dir / name
            _write_text_file(target, value)
            self._register_artifact("config", f"config/round-{round_no}/{name}")
            paths[name] = str(target)

        if policy_before is not None:
            cfg_json("policy_before.json", policy_before)
        if policy_after is not None:
            cfg_json("policy_after.json", policy_after)
        if memory_before is not None:
            cfg_text("memory_before.md", memory_before)
        if memory_after is not None:
            cfg_text("memory_after.md", memory_after)
        if log_entry is not None:
            cfg_json("log_entry.json", log_entry)
        self._save_manifest()
        self._sync_index()
        return paths

    # ----- traces -----
    def trace(self, name: str | None = None) -> TraceLogger:
        """TraceLogger writing inside this run's traces folder.

        With no name, returns a split logger: events go to traces/events.jsonl
        and LLM calls go to traces/llm_calls.jsonl. With a name, returns a
        single-file logger at traces/<name>.
        """
        self.trace_dir.mkdir(parents=True, exist_ok=True)
        if name is None:
            self._register_artifact("traces", "traces/events.jsonl")
            self._register_artifact("traces", "traces/llm_calls.jsonl")
            self._save_manifest()
            self._sync_index()
            return TraceLogger(self.events_path, llm_calls_path=str(self.llm_calls_path), redact=True)
        clean = _safe_name(name, "events.jsonl")
        self._register_artifact("traces", f"traces/{clean}")
        self._save_manifest()
        self._sync_index()
        return TraceLogger(self.trace_dir / clean, redact=True)

    def logger(self) -> TraceLogger:
        return self.trace()

    def log_event(self, *, agent: str, event: str, round: int | None = None, data: Any = None, **extra: Any) -> None:
        self.trace().event(agent=agent, event=event, round=round, data=data, **extra)

    # ----- lifecycle -----
    def finish(self, status: str = "completed", summary: Any = None, notes: str | None = None) -> dict[str, Any]:
        if summary is not None:
            if isinstance(self.manifest.get("summary"), dict) and isinstance(summary, dict):
                merged = dict(self.manifest["summary"])
                merged.update(summary)
                self.manifest["summary"] = merged
            else:
                self.manifest["summary"] = _to_jsonable(summary)
        if notes is not None:
            self.manifest["notes"] = notes
        self.manifest["finished_at"] = now_iso()
        self.manifest["status"] = status
        self.refresh_artifacts()
        self._save_manifest()
        self._sync_index()
        return self.manifest


class RunStore:
    """Directory of run folders plus runs/index.json."""

    def __init__(self, root: str | Path = DEFAULT_RUNS_ROOT, *, repo_root: str | Path | None = None) -> None:
        self.root = Path(root)
        if repo_root is not None:
            self.repo_root = Path(repo_root)
        else:
            resolved = self.root.resolve()
            self.repo_root = resolved.parent if resolved.name == "runs" else resolved.parent

    @property
    def index_path(self) -> Path:
        return self.root / INDEX_NAME

    def _relative_to_repo(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.repo_root.resolve()).as_posix()
        except Exception:
            return path.as_posix()

    # ----- ids -----
    def new_run_id(
        self,
        kind: str = "experiment",
        name: str = "",
        *,
        when: str | dt.datetime | None = None,
        slug: str | None = None,
    ) -> str:
        if when is None:
            stamp = dt.datetime.now(dt.timezone.utc)
        elif isinstance(when, dt.datetime):
            stamp = when if when.tzinfo else when.replace(tzinfo=dt.timezone.utc)
        else:
            try:
                stamp = dt.datetime.fromisoformat(str(when).replace("Z", "+00:00"))
                if stamp.tzinfo:
                    stamp = stamp.astimezone(dt.timezone.utc)
            except Exception:
                stamp = dt.datetime.now(dt.timezone.utc)
        ts = stamp.strftime("%Y%m%d-%H%M%S")
        clean_kind = slugify(kind, "experiment", 20)
        raw_slug = slug or (slugify(name, "", 32) if name else "")
        suffix = raw_slug or secrets.token_hex(2)
        base = f"{ts}-{clean_kind}-{suffix}"
        candidate = base
        while (self.root / candidate).exists() or self._index_has(candidate):
            candidate = f"{base}-{secrets.token_hex(1)}"
        return candidate

    def _index_has(self, run_id: str) -> bool:
        index = self._read_index()
        return any(r.get("run_id") == run_id for r in index.get("runs", []))

    # ----- create / load -----
    def create(
        self,
        kind: str = "experiment",
        name: str = "",
        *,
        dates: Iterable[str] | None = None,
        notes: str = "",
        model: str | None = None,
        base_url: str | None = None,
        config: Any = None,
        policy: dict[str, Any] | None = None,
        memory: str | None = None,
        started_at: str | None = None,
        run_id: str | None = None,
        slug: str | None = None,
    ) -> RunHandle:
        clean_kind = slugify(kind, "experiment", 20)
        if clean_kind not in RUN_KINDS:
            raise ValueError(f"unknown run kind {kind!r}, expected one of {RUN_KINDS}")
        display_name = (name or f"{clean_kind} run").strip()
        rid = run_id or self.new_run_id(clean_kind, display_name, when=started_at, slug=slug)
        if not re.fullmatch(r"[A-Za-z0-9._-]+", rid):
            raise ValueError(f"run id must be filesystem-safe: {rid!r}")
        run_dir = self.root / rid
        if (run_dir / MANIFEST_NAME).exists():
            raise FileExistsError(f"run already exists: {rid}")
        for sub in _SUBDIRS:
            (run_dir / sub).mkdir(parents=True, exist_ok=True)
        host = safe_base_url_host(base_url) if base_url else _env_base_url_host()
        manifest: dict[str, Any] = {
            "schema": SCHEMA_VERSION,
            "run_id": rid,
            "kind": clean_kind,
            "name": display_name,
            "started_at": _iso_or_now(started_at),
            "finished_at": None,
            "status": "running",
            "model": model if model is not None else _env_model(),
            "base_url_host": host,
            "git_commit": git_commit(self.repo_root),
            "dates": sorted({str(d) for d in (dates or []) if d}),
            "notes": notes or "",
            "summary": {},
            "artifacts": _empty_artifacts(),
        }
        handle = RunHandle(self, run_dir, manifest)
        handle._save_manifest()
        handle._sync_index()
        if config is not None:
            handle.save_config(config)
        if policy is not None:
            handle.save_policy(policy, when="before")
        if memory is not None:
            handle.save_memory(memory, when="before")
        return handle

    def load(self, run_id: str) -> RunHandle:
        manifest_path = self.root / run_id / MANIFEST_NAME
        if not manifest_path.exists():
            raise FileNotFoundError(f"run not found: {run_id}")
        manifest = _read_json_file(manifest_path)
        return RunHandle(self, self.root / run_id, manifest)

    def exists(self, run_id: str) -> bool:
        return (self.root / run_id / MANIFEST_NAME).exists()

    def finish(
        self,
        run_id: str,
        status: str = "completed",
        summary: Any = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        return self.load(run_id).finish(status=status, summary=summary, notes=notes)

    def run_ids(self) -> list[str]:
        if not self.root.exists():
            return []
        return sorted(
            p.name
            for p in self.root.iterdir()
            if p.is_dir() and (p / MANIFEST_NAME).exists()
        )

    # ----- index -----
    def _read_index(self) -> dict[str, Any]:
        if not self.index_path.exists():
            return {"schema": SCHEMA_VERSION, "updated_at": None, "runs": []}
        try:
            data = _read_json_file(self.index_path)
        except Exception:
            return {"schema": SCHEMA_VERSION, "updated_at": None, "runs": []}
        if not isinstance(data, dict):
            return {"schema": SCHEMA_VERSION, "updated_at": None, "runs": []}
        data.setdefault("runs", [])
        return data

    def _write_index(self, runs: list[dict[str, Any]]) -> None:
        ordered = sorted(runs, key=lambda r: (str(r.get("started_at") or ""), str(r.get("run_id") or "")), reverse=True)
        payload = {"schema": SCHEMA_VERSION, "updated_at": now_iso(), "runs": ordered}
        _write_json_file(self.index_path, payload)

    def _index_upsert(self, entry: dict[str, Any]) -> None:
        index = self._read_index()
        runs = [r for r in index.get("runs", []) if r.get("run_id") != entry.get("run_id")]
        runs.append(sanitize(entry))
        self._write_index(runs)

    def list(self) -> list[dict[str, Any]]:
        """List run metadata newest first, recovering folders missing from index.json."""
        rows: list[dict[str, Any]] = []
        for run_id in self.run_ids():
            manifest_path = self.root / run_id / MANIFEST_NAME
            try:
                manifest = _read_json_file(manifest_path)
            except Exception:
                continue
            artifacts = manifest.get("artifacts") or _empty_artifacts()
            row = {
                "run_id": manifest.get("run_id", run_id),
                "kind": manifest.get("kind", "experiment"),
                "name": manifest.get("name", run_id),
                "started_at": manifest.get("started_at"),
                "finished_at": manifest.get("finished_at"),
                "status": manifest.get("status", "running"),
                "model": manifest.get("model", ""),
                "base_url_host": manifest.get("base_url_host", ""),
                "git_commit": manifest.get("git_commit", ""),
                "dates": list(manifest.get("dates") or []),
                "summary": manifest.get("summary", {}),
                "puzzle_count": len(artifacts.get("puzzles", [])),
                "play_count": len(artifacts.get("plays", [])),
                "trace_files": list(artifacts.get("traces", [])),
                "improvement_log": artifacts.get("improvement_log"),
                "path": self._relative_to_repo(self.root / run_id),
            }
            if not artifacts.get("traces"):
                trace_dir = self.root / run_id / "traces"
                if trace_dir.exists():
                    row["trace_files"] = sorted(p.name for p in trace_dir.glob("*.jsonl"))
            rows.append(row)
        rows.sort(key=lambda r: (str(r.get("started_at") or ""), str(r.get("run_id") or "")), reverse=True)
        # Keep index.json in sync if folders were added by hand or the index was missing.
        current_runs = self._read_index().get("runs", [])
        if rows != current_runs:
            self._write_index(rows)
        return rows

    def rebuild_index(self) -> list[dict[str, Any]]:
        rows = self.list()
        self._write_index(rows)
        return rows


# ----- module level conveniences -----
def create_run(kind: str = "experiment", name: str = "", **kwargs: Any) -> RunHandle:
    root = kwargs.pop("root", DEFAULT_RUNS_ROOT)
    return RunStore(root).create(kind, name, **kwargs)


def load_run(run_id: str, root: str | Path = DEFAULT_RUNS_ROOT) -> RunHandle:
    return RunStore(root).load(run_id)


def list_runs(root: str | Path = DEFAULT_RUNS_ROOT) -> list[dict[str, Any]]:
    return RunStore(root).list()


def list_run_ids(root: str | Path = DEFAULT_RUNS_ROOT) -> list[str]:
    return RunStore(root).run_ids()


def finish_run(run_id: str, status: str = "completed", summary: Any = None, notes: str | None = None, root: str | Path = DEFAULT_RUNS_ROOT) -> dict[str, Any]:
    return RunStore(root).finish(run_id, status=status, summary=summary, notes=notes)


def is_run_dir(path: str | Path) -> bool:
    return (Path(path) / MANIFEST_NAME).is_file()
