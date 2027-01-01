"""Tests for the viewer data builder: run folders, legacy paths, sample, secrets."""

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from crossword.runs import RunStore  # noqa: E402
from scripts.build_viewer_data import build_payload, write_site  # noqa: E402

SAMPLE = json.loads((ROOT / "examples" / "sample_puzzle.json").read_text(encoding="utf-8"))


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        path.write_text(data, encoding="utf-8")
    else:
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _fixture_root(tmp_path: Path) -> Path:
    root = tmp_path
    _write(root / "examples" / "sample_puzzle.json", SAMPLE)
    _write(
        root / "data" / "news" / "2026-12-30.json",
        {
            "news_date": "2026-12-30",
            "source": "test",
            "articles": [
                {
                    "id": "a1",
                    "title": "Sample headline",
                    "url": "https://example.com/story",
                    "outlet": "Example",
                    "published_date": "2026-12-30",
                    "published_at": "2026-12-30T10:00:00+05:30",
                    "topic": "sports",
                    "body": "Full body text for the reading pack.",
                }
            ],
        },
    )
    _write(
        root / "state" / "policy.json",
        {"version": 0, "topic_quota": {"sports": 3, "entertainment": 3, "current_affairs": 2}, "notes": []},
    )
    _write(root / "state" / "memory.md", "# Creator memory\n\nSeed memory.\n")
    fake_oc = "oc_" + "sk_" + "testsecretvalue123456"
    _write(
        root / ".env",
        "LLM_API_KEY=" + fake_oc + "\nLLM_MODEL=test/model\nLLM_BASE_URL=https://user:pw@api.example.test/v1?key=leak\n",
    )

    # New-style run folder.
    store = RunStore(root / "runs", repo_root=root)
    run = store.create(
        "experiment",
        "New run",
        dates=["2026-12-30"],
        notes="A new-style run folder.",
        started_at="2027-01-02T10:00:00+00:00",
    )
    run.save_policy({"version": 1, "topic_quota": {"sports": 4, "entertainment": 2, "current_affairs": 2}}, when="after")
    run.save_memory("# Memory after\n", when="after")
    run.save_config({"temperature": 0.2})
    run.save_news({"news_date": "2026-12-30", "source": "test", "articles": []})
    puzzle = json.loads(json.dumps(SAMPLE))
    puzzle["puzzle_id"] = "round-1"
    plays = puzzle.pop("plays")
    run.save_puzzle(puzzle, puzzle_id="round-1")
    run.save_plays("round-1", plays)
    trace = run.trace()
    trace.event(agent="creator", event="candidate.pool", round=1, data={"count": 14})
    trace.llm_call(
        agent="creator",
        purpose="creator.candidates",
        model="test/model",
        system="sys",
        prompt="key " + fake_oc + " here",
        response='{"ok": true}',
        elapsed_s=1.5,
        usage={"total_tokens": 42},
        round=1,
    )
    run.save_improvement_log([{"round_no": 1, "diagnosis": "More sports."}])
    run.finish("completed", summary={"mean_solved": 5.3})
    new_id = run.run_id

    # Legacy loop layout.
    loop_dir = root / "runs" / "loop"
    legacy_puzzle = json.loads(json.dumps(SAMPLE))
    _write(loop_dir / "round-1" / "puzzle.json", legacy_puzzle)
    _write(loop_dir / "round-1" / "policy_before.json", {"version": 0})
    _write(loop_dir / "round-1" / "policy_after.json", {"version": 1})
    entry = {
        "round_no": 1,
        "news_date": "2026-12-30",
        "puzzle_id": legacy_puzzle["puzzle_id"],
        "solved": {"sports_fan": 5, "entertainment_fan": 6, "current_affairs_fan": 5},
        "changes": ["Raised sports quota."],
        "diagnosis": "Sports clues landed.",
    }
    _write(loop_dir / "round-1" / "log_entry.json", entry)
    _write(loop_dir / "improvement_log.json", [entry])
    fake_nv = "nv" + "api-" + "legacysecret123"
    _write(root / "runs" / "traces" / "llm_calls.jsonl", json.dumps({"ts": "2027-01-01T00:00:00+00:00", "agent": "creator", "event": "llm_call", "purpose": "legacy.prompt", "prompt": "token " + fake_nv, "response": "ok"}) + "\n")

    # Legacy final folder.
    final_puzzle = json.loads(json.dumps(SAMPLE))
    final_puzzle["puzzle_id"] = "final-2"
    _write(root / "runs" / "final" / "final-2.json", final_puzzle)
    return root


def test_build_payload_new_and_legacy_runs(tmp_path):
    root = _fixture_root(tmp_path)
    payload = build_payload(root)

    assert payload["project"]["model"] == "test/model"
    assert payload["project"]["host"] == "api.example.test"
    assert "2026-12-30" in payload["news"]
    ids = [r["run_id"] for r in payload["runs"]]
    sample_index = ids.index("sample")
    assert sample_index == len(ids) - 1
    assert "legacy-loop" in ids and "legacy-final" in ids

    new_run = next(r for r in payload["runs"] if r["run_id"].startswith("2027") and r["kind"] == "experiment")
    assert new_run["name"] == "New run"
    assert len(new_run["puzzles"]) == 1
    assert new_run["puzzles"][0]["puzzle_id"] == "round-1"
    assert new_run["puzzles"][0]["plays"], "plays saved separately must attach to the puzzle"
    assert len(new_run["puzzles"][0]["plays"]) == 3
    assert new_run["puzzles"][0]["validation"] == []
    assert len(new_run["traces"]) == 2
    assert {t["event"] for t in new_run["traces"]} == {"candidate.pool", "llm_call"}
    assert new_run["improvement_log"][0]["diagnosis"] == "More sports."
    assert new_run["policy"]["version"] == 1
    assert new_run["memory"] == "# Memory after\n"
    assert new_run["news_dates"] == ["2026-12-30"]
    assert any(f["path"].endswith("manifest.json") for f in new_run["files"])
    assert new_run["manifest"]["summary"] == {"mean_solved": 5.3}

    legacy_loop = next(r for r in payload["runs"] if r["run_id"] == "legacy-loop")
    assert legacy_loop["legacy"] is True
    assert len(legacy_loop["puzzles"]) == 1
    assert len(legacy_loop["rounds"]) == 1
    assert legacy_loop["rounds"][0]["policy_after"] == {"version": 1}
    assert legacy_loop["improvement_log"][0]["changes"] == ["Raised sports quota."]
    assert legacy_loop["traces"] and legacy_loop["traces"][0]["purpose"] == "legacy.prompt"
    assert legacy_loop["policy"] == {"version": 1}

    legacy_final = next(r for r in payload["runs"] if r["run_id"] == "legacy-final")
    assert [p["puzzle_id"] for p in legacy_final["puzzles"]] == ["final-2"]

    sample = next(r for r in payload["runs"] if r["run_id"] == "sample")
    assert sample["is_sample"] is True
    assert sample["puzzles"][0]["puzzle_id"] == "final-1"
    assert len(sample["puzzles"][0]["plays"]) == 3
    assert sample["policy"]["version"] == 0

    serialized = json.dumps(payload)
    for bad in ("oc_" + "sk_", "nv" + "api-", "testsecretvalue", "legacysecret", "user:pw", "LLM_API_KEY", "key=leak"):
        assert bad not in serialized, bad


def test_write_site_builds_standalone_without_secrets(tmp_path):
    root = _fixture_root(tmp_path)
    viewer = root / "viewer"
    viewer.mkdir()
    for name in ("index.html", "styles.css", "app.js"):
        shutil.copy(ROOT / "viewer" / name, viewer / name)
    payload = build_payload(root)
    data_path, standalone_path, summary = write_site(payload, root)
    assert data_path.exists() and standalone_path.exists()
    assert "runs" in summary
    data_text = data_path.read_text(encoding="utf-8")
    standalone = standalone_path.read_text(encoding="utf-8")
    assert data_text.startswith("window.CROSSWORD_VIEW = ")
    assert '<link rel="stylesheet" href="styles.css">' not in standalone
    assert '<script src="data.js"></script>' not in standalone
    assert '<script src="app.js"></script>' not in standalone
    assert "<style>" in standalone
    assert "New run" in standalone
    for bad in ("oc_" + "sk_", "nv" + "api-", "testsecretvalue", "legacysecret"):
        assert bad not in data_text and bad not in standalone, bad


def test_builder_handles_empty_repo(tmp_path):
    root = tmp_path
    _write(root / "examples" / "sample_puzzle.json", SAMPLE)
    payload = build_payload(root)
    assert [r["run_id"] for r in payload["runs"]] == ["sample"]
    assert payload["news"] == {}
    assert payload["runs"][0]["traces"] == []
