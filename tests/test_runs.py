"""Tests for the run store, run folders, index and trace plumbing."""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from crossword.io import load_puzzle, puzzle_to_dict  # noqa: E402
from crossword.runs import (  # noqa: E402
    RunStore,
    create_run,
    finish_run,
    is_run_dir,
    list_runs,
    load_run,
    safe_base_url_host,
    slugify,
)
from crossword.trace import TraceLogger, read_jsonl, redact_text  # noqa: E402


def _sample() -> dict:
    return json.loads((ROOT / "examples" / "sample_puzzle.json").read_text(encoding="utf-8"))


def test_create_run_layout_and_manifest(tmp_path):
    store = RunStore(tmp_path / "runs")
    run = store.create(
        "loop",
        "Topic quota tune",
        dates=["2026-12-30", "2026-12-29"],
        notes="first pass",
        model="test/model",
        base_url="https://user:pass@api.example.com/v1?key=secret-token",
    )
    assert re.fullmatch(r"\d{8}-\d{6}-loop-topic-quota-tune", run.run_id), run.run_id
    for sub in ("config", "news", "puzzles", "plays", "traces"):
        assert (run.dir / sub).is_dir()
    manifest = json.loads((run.dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["run_id"] == run.run_id
    assert manifest["kind"] == "loop"
    assert manifest["name"] == "Topic quota tune"
    assert manifest["status"] == "running"
    assert manifest["finished_at"] is None
    assert manifest["model"] == "test/model"
    assert manifest["base_url_host"] == "api.example.com"
    assert manifest["dates"] == ["2026-12-29", "2026-12-30"]
    assert manifest["notes"] == "first pass"
    assert "user" not in json.dumps(manifest) and "secret-token" not in json.dumps(manifest)
    assert isinstance(manifest["git_commit"], str)

    index = json.loads((store.index_path).read_text(encoding="utf-8"))
    assert [r["run_id"] for r in index["runs"]] == [run.run_id]
    entry = index["runs"][0]
    assert entry["kind"] == "loop"
    assert entry["puzzle_count"] == 0
    assert entry["path"].endswith(run.run_id)

    rows = store.list()
    assert [r["run_id"] for r in rows] == [run.run_id]
    assert is_run_dir(run.dir)
    assert store.exists(run.run_id)
    assert store.load(run.run_id).manifest == manifest


def test_run_ids_are_safe_and_unique(tmp_path):
    store = RunStore(tmp_path / "runs")
    first = store.create("experiment", "Same name", started_at="2027-01-01T10:00:00+00:00")
    second = store.create("experiment", "Same name", started_at="2027-01-01T10:00:00+00:00")
    assert first.run_id != second.run_id
    assert first.run_id.startswith("20270101-100000-experiment-same-name")
    assert re.fullmatch(r"[A-Za-z0-9._-]+", second.run_id)
    # Same second, different explicit start: still unique.
    third = store.create("experiment", "Same name", started_at="2027-01-01T10:00:00+00:00")
    assert len({first.run_id, second.run_id, third.run_id}) == 3

    try:
        store.create("experiment", "bad", run_id="../escape")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass
    try:
        store.create("mystery", "bad")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass
    try:
        store.create("experiment", "dup", run_id=first.run_id)
        raise AssertionError("expected FileExistsError")
    except FileExistsError:
        pass

    assert slugify("  Hello, World!  ") == "hello-world"
    assert safe_base_url_host("https://user:pw@host.example:8443/v1") == "host.example"
    assert safe_base_url_host("") == ""


def test_artifacts_snapshots_and_finish(tmp_path):
    store = RunStore(tmp_path / "runs")
    run = store.create("experiment", "Artifacts", dates=["2026-12-30"])
    policy_v0 = {"version": 0, "topic_quota": {"sports": 3, "entertainment": 3, "current_affairs": 2}}
    policy_v1 = {"version": 1, "topic_quota": {"sports": 4, "entertainment": 2, "current_affairs": 2}}

    state = tmp_path / "state"
    state.mkdir()
    (state / "policy.json").write_text(json.dumps(policy_v0), encoding="utf-8")
    (state / "memory.md").write_text("# memory\n", encoding="utf-8")
    saved = run.snapshot_state(state, when="before")
    assert len(saved) == 2
    assert json.loads((run.dir / "config" / "policy_before.json").read_text(encoding="utf-8")) == policy_v0
    assert (run.dir / "config" / "memory_before.md").read_text(encoding="utf-8") == "# memory\n"

    run.save_config({"temperature": 0.2})
    run.save_prompts({"creator": "prompt text"})
    run.save_policy(policy_v1, when="after")
    run.save_memory("# memory after\n", when="after")

    sample = _sample()
    puzzle = load_puzzle(str(ROOT / "examples" / "sample_puzzle.json"))
    p1 = run.save_puzzle(puzzle, puzzle_id="round-1")
    assert json.loads(p1.read_text(encoding="utf-8")) == puzzle_to_dict(puzzle)

    p2 = run.save_plays("round-1", puzzle.plays)
    plays_data = json.loads(p2.read_text(encoding="utf-8"))
    assert plays_data["puzzle_id"] == "round-1"
    assert len(plays_data["plays"]) == 3

    # Round bundle with per-round policy snapshots and log entry.
    log_entry = {"round_no": 1, "solved": {"sports_fan": 5, "entertainment_fan": 6, "current_affairs_fan": 5}}
    paths = run.save_round(
        1,
        puzzle=sample,
        plays=sample["plays"],
        policy_before=policy_v0,
        policy_after=policy_v1,
        memory_before="# before\n",
        memory_after="# after\n",
        log_entry=log_entry,
    )
    assert (run.dir / "config" / "round-1" / "policy_before.json").exists()
    assert (run.dir / "config" / "round-1" / "log_entry.json").exists()
    assert "puzzle" in paths and "plays" in paths

    run.save_news({"news_date": "2026-12-30", "source": "test", "articles": []})
    run.save_improvement_log([log_entry])
    run.append_improvement_entry({"round_no": 2})
    assert len(json.loads((run.dir / "improvement_log.json").read_text(encoding="utf-8"))) == 2

    manifest = run.finish("completed", summary={"mean_solved": 5.3}, notes="done")
    assert manifest["status"] == "completed"
    assert manifest["finished_at"] is not None
    assert manifest["summary"] == {"mean_solved": 5.3}
    assert manifest["notes"] == "done"
    artifacts = manifest["artifacts"]
    assert "config/config.json" in artifacts["config"]
    assert "config/policy_after.json" in artifacts["config"]
    assert "config/prompts.json" in artifacts["config"]
    assert "config/round-1/log_entry.json" in artifacts["config"]
    assert "news/2026-12-30.json" in artifacts["news"]
    # round-1 came from save_puzzle; save_round also wrote the sample's own puzzle id.
    assert artifacts["puzzles"] == ["puzzles/final-1.json", "puzzles/round-1.json"]
    assert artifacts["plays"] == ["plays/final-1.json", "plays/round-1.json"]
    assert artifacts["improvement_log"] == "improvement_log.json"

    row = store.list()[0]
    assert row["status"] == "completed"
    assert row["puzzle_count"] == 2
    assert row["play_count"] == 2
    assert row["summary"] == {"mean_solved": 5.3}


def test_news_accepts_dataclass_and_file(tmp_path):
    store = RunStore(tmp_path / "runs")
    run = store.create("experiment", "News")
    src = tmp_path / "2026-12-31.json"
    payload = {"news_date": "2026-12-31", "source": "cache", "articles": []}
    src.write_text(json.dumps(payload), encoding="utf-8")
    out = run.save_news(src)
    assert json.loads(out.read_text(encoding="utf-8")) == payload
    assert "2026-12-31" in run.manifest["dates"]
    # Copy from a cache directory.
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "2027-01-01.json").write_text(json.dumps({"news_date": "2027-01-01", "articles": []}), encoding="utf-8")
    out2 = run.copy_news_from_cache("2027-01-01", cache)
    assert out2 is not None and "2027-01-01" in run.manifest["dates"]
    assert run.copy_news_from_cache("2099-01-01", cache) is None


def test_trace_logging_split_and_redaction(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "super-secret-env-value-123")
    store = RunStore(tmp_path / "runs")
    run = store.create("experiment", "Trace test")
    trace = run.trace()
    trace.event(agent="creator", event="start", round=1, data={"note": "env super-secret-env-value-123"})
    fake_oc = "oc_" + "sk_" + "abcdef123456"
    fake_nv = "nv" + "api-" + "abcdef123456"
    fake_tf = "sk-" + "tinyfish-abc"
    trace.llm_call(
        agent="creator",
        purpose="candidates",
        model="m",
        system="sys",
        prompt="use " + fake_oc + " and " + fake_nv + " and " + fake_tf,
        response='{"ok": true}',
        elapsed_s=1.25,
        usage={"total_tokens": 12},
        round=1,
    )
    events = read_jsonl(run.dir / "traces" / "events.jsonl")
    calls = read_jsonl(run.dir / "traces" / "llm_calls.jsonl")
    assert len(events) == 1 and events[0]["event"] == "start"
    assert events[0]["data"]["note"].endswith("[redacted]")
    assert len(calls) == 1 and calls[0]["purpose"] == "candidates"
    raw_calls = (run.dir / "traces" / "llm_calls.jsonl").read_text(encoding="utf-8")
    assert fake_oc not in raw_calls and fake_nv not in raw_calls and fake_tf not in raw_calls
    assert "[redacted]" in raw_calls
    assert run.manifest["artifacts"]["traces"] == ["traces/events.jsonl", "traces/llm_calls.jsonl"]

    # Named single-file logger inside the run traces folder.
    single = run.trace("custom.jsonl")
    single.event(agent="player", event="attempt", round=1, data={"x": 1})
    single.llm_call(agent="player", purpose="play", model="m", system="s", prompt="p", response="r", elapsed_s=0.5)
    custom = read_jsonl(run.dir / "traces" / "custom.jsonl")
    assert [e["event"] for e in custom] == ["attempt", "llm_call"]

    # Legacy single-path TraceLogger API keeps working without redaction by default.
    legacy_path = tmp_path / "legacy" / "events.jsonl"
    legacy = TraceLogger(str(legacy_path))
    legacy.event(agent="smoke", event="hello", data={"a": 1})
    keep = "oc_" + "sk_" + "keepme123"
    legacy.llm_call(agent="smoke", purpose="p", model="m", system="s", prompt=keep, response="r", elapsed_s=0.1)
    legacy_events = read_jsonl(legacy_path)
    assert [e["event"] for e in legacy_events] == ["hello", "llm_call"]
    assert legacy_events[1]["prompt"] == keep
    assert isinstance(legacy_events[0]["ts"], str)

    redacted = TraceLogger(str(tmp_path / "redacted.jsonl"), redact=True)
    redacted.llm_call(agent="a", purpose="p", model="m", system="s", prompt="nv" + "api-" + "1234567890", response="r", elapsed_s=0.1)
    assert "nv" + "api-" not in (tmp_path / "redacted.jsonl").read_text(encoding="utf-8")

    assert redact_text("sk-" + "tinyfish-xyz") == "[redacted]"
    assert redact_text("Bea" + "rer abcdefghijklmnop") == "Bea" + "rer [redacted]"


def test_context_manager_records_failure(tmp_path):
    import pytest

    store = RunStore(tmp_path / "runs")
    run = store.create("experiment", "fails")
    with pytest.raises(RuntimeError):
        with run:
            raise RuntimeError("boom")
    manifest = json.loads((run.dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "failed"
    assert manifest["finished_at"] is not None
    assert "RuntimeError: boom" in manifest["summary"]["error"]

    with store.create("experiment", "succeeds") as run2:
        run2.save_config({"ok": True})
    assert json.loads((run2.dir / "manifest.json").read_text(encoding="utf-8"))["status"] == "completed"


def test_list_recovers_unindexed_and_ignores_legacy_dirs(tmp_path):
    runs = tmp_path / "runs"
    store = RunStore(runs)
    run = store.create("experiment", "Recover me")
    # Legacy folders without manifest.json must be ignored by the run store.
    (runs / "loop" / "round-1").mkdir(parents=True)
    (runs / "loop" / "round-1" / "puzzle.json").write_text("{}", encoding="utf-8")
    (runs / "traces").mkdir(parents=True, exist_ok=True)
    (runs / "traces" / "llm_calls.jsonl").write_text('{"event": "llm_call"}\n', encoding="utf-8")
    (runs / "final").mkdir(parents=True, exist_ok=True)
    (runs / "final" / "final-1.json").write_text("{}", encoding="utf-8")

    store.index_path.unlink()
    rows = store.list()
    assert [r["run_id"] for r in rows] == [run.run_id]
    assert store.index_path.exists()
    assert store.run_ids() == [run.run_id]

    # A hand-made manifest folder is discovered too.
    manual = runs / "20990101-000000-final-manual"
    manual.mkdir()
    (manual / "manifest.json").write_text(json.dumps({"run_id": manual.name, "kind": "final", "name": "Manual", "started_at": "2099-01-01T00:00:00+00:00", "status": "completed"}), encoding="utf-8")
    rows = store.list()
    assert rows[0]["run_id"] == manual.name
    assert rows[1]["run_id"] == run.run_id
    assert store.rebuild_index()[0]["run_id"] == manual.name


def test_module_helpers(tmp_path):
    runs = tmp_path / "runs"
    run = create_run("final", "Helpers", root=runs, dates=["2027-01-01"])
    loaded = load_run(run.run_id, root=runs)
    assert loaded.run_id == run.run_id
    finish_run(run.run_id, summary={"ok": True}, root=runs)
    rows = list_runs(root=runs)
    assert rows[0]["status"] == "completed"
    assert rows[0]["summary"] == {"ok": True}
