"""Tests for serialization, validator wrapper and prompt templates."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from crossword.io import (  # noqa: E402
    corpus_from_dict,
    corpus_to_dict,
    load_puzzle,
    puzzle_from_dict,
    puzzle_to_dict,
    save_puzzle,
)
from crossword.prompts import list_prompts, render_prompt  # noqa: E402
from crossword.types import Article, NewsCorpus, Topic  # noqa: E402
from crossword.validate import is_valid_file, validate_dict, validate_file  # noqa: E402


def _sample_path() -> Path:
    return ROOT / "examples" / "sample_puzzle.json"


def test_puzzle_roundtrip_matches_sample():
    data = json.loads(_sample_path().read_text(encoding="utf-8"))
    puzzle = puzzle_from_dict(data)
    assert puzzle_to_dict(puzzle) == data


def test_save_and_load_puzzle(tmp_path):
    puzzle = load_puzzle(str(_sample_path()))
    out = tmp_path / "puzzle.json"
    save_puzzle(puzzle, str(out))
    assert load_puzzle(str(out)) == puzzle


def test_corpus_roundtrip():
    corpus = NewsCorpus(
        news_date="2026-12-30",
        source="test",
        articles=[
            Article(
                id="a01",
                title="Test headline",
                url="https://example.com/story",
                outlet="Example",
                published_date="2026-12-30",
                published_at="2026-12-30T10:00:00+05:30",
                topic=Topic.SPORTS,
                body="Body text.",
            )
        ],
    )
    assert corpus_from_dict(corpus_to_dict(corpus)) == corpus


def test_validator_wrapper():
    assert validate_file(str(_sample_path())) == []
    assert is_valid_file(str(_sample_path()))
    data = json.loads(_sample_path().read_text(encoding="utf-8"))
    data["words"][0]["source"]["published_date"] = "2000-01-01"
    assert validate_dict(data)
    assert validate_file("/no/such/file.json")


def test_prompt_templates_load_and_render():
    names = list_prompts()
    assert {"creator", "player_system", "player_user", "improver"} <= set(names)
    text = render_prompt("creator", news_date="2026-12-30", policy="p", memory="m", news_digest="d")
    assert "2026-12-30" in text and "p" in text


def test_load_dotenv(tmp_path, monkeypatch):
    import os

    import run

    env_file = tmp_path / ".env"
    env_file.write_text("CROSSWORD_TEST_KEY=abc123\n# comment\n", encoding="utf-8")
    monkeypatch.delenv("CROSSWORD_TEST_KEY", raising=False)
    run.load_dotenv(env_file)
    assert os.environ["CROSSWORD_TEST_KEY"] == "abc123"
