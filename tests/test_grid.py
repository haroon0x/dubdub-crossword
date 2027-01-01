"""Tests for the 9x9 grid packer, numbering and layout checks."""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from crossword.grid import GridBuilder, build_grid, extract_runs  # noqa: E402
from crossword.io import load_puzzle  # noqa: E402
from crossword.types import Direction  # noqa: E402
from crossword.validate import validate_dict  # noqa: E402

SAMPLE_WORDS = ["TRAILER", "WICKET", "ALBUM", "BUDGET", "MEDAL", "MERGER", "ACTOR", "SINGER"]


def test_build_sample_words():
    builder = GridBuilder()
    started = time.time()
    layout = builder.build(SAMPLE_WORDS)
    assert layout is not None
    assert time.time() - started < 3.0
    assert len(layout.grid) == 9 and all(len(row) == 9 for row in layout.grid)
    assert builder.check(layout.grid) == []
    runs = extract_runs(layout.grid)
    assert len(runs) == 8
    assert {run["answer"] for run in runs.values()} == set(SAMPLE_WORDS)
    assert sorted(p.word_index for p in layout.placements) == list(range(8))
    assert [p.answer for p in sorted(layout.placements, key=lambda p: p.word_index)] == SAMPLE_WORDS


def test_built_layout_passes_bundled_validator():
    builder = GridBuilder()
    layout = builder.build(SAMPLE_WORDS)
    assert layout is not None
    numbered = builder.number(layout.grid)
    assert len(numbered) == 8
    words = []
    for p in layout.placements:
        match = [
            (wid, np)
            for wid, np in numbered.items()
            if np.direction == p.direction and np.row == p.row + 1 and np.col == p.col + 1 and np.answer == p.answer
        ]
        assert len(match) == 1
        wid, np = match[0]
        words.append({
            "id": wid,
            "direction": np.direction.value,
            "row": np.row,
            "col": np.col,
            "answer": np.answer,
            "clue": "Test clue",
            "topic": "other",
            "source": {"title": "Test", "url": "https://example.com", "published_date": "2026-12-30"},
        })
    puzzle = {
        "puzzle_id": "test-1",
        "news_date": "2026-12-30",
        "grid": layout.grid,
        "words": words,
        "plays": [
            {"persona": "sports_fan", "attempts": [], "gave_up": False, "words_solved": 0},
            {"persona": "entertainment_fan", "attempts": [], "gave_up": False, "words_solved": 0},
            {"persona": "current_affairs_fan", "attempts": [], "gave_up": False, "words_solved": 0},
        ],
    }
    assert validate_dict(puzzle) == []


def test_number_matches_sample_puzzle():
    builder = GridBuilder()
    puzzle = load_puzzle(str(ROOT / "examples" / "sample_puzzle.json"))
    numbered = builder.number(puzzle.grid)
    assert set(numbered) == {w.id for w in puzzle.words}
    for w in puzzle.words:
        p = numbered[w.id]
        assert p.direction == w.direction
        assert (p.row, p.col) == (w.row, w.col)
        assert p.answer == w.answer


def test_build_grid_wrapper_and_errors():
    layout = build_grid(SAMPLE_WORDS)
    assert GridBuilder().check(layout.grid) == []
    assert GridBuilder().build(["ALBUM"] * 8) is None
    assert GridBuilder().build(["AB", "ALBUM", "BUDGET", "MEDAL", "MERGER", "ACTOR", "SINGER", "TRAILER"]) is None
    assert GridBuilder().build(SAMPLE_WORDS[:7]) is None


def test_check_rejects_bad_grids():
    builder = GridBuilder()
    assert builder.check(["#" * 9] * 8)
    bad = ["#" * 9] * 9
    assert builder.check(bad)
    single = ["#" * 9 for _ in range(9)]
    single[4] = "####A####"
    assert builder.check(single)
