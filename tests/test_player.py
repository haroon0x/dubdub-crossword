"""Tests for the player agent, prompts, reading packs and miss simulator."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from crossword.io import load_puzzle  # noqa: E402
from crossword.player import PlayerAgent, simulate_play  # noqa: E402
from crossword.prompts import list_prompts, render_prompt  # noqa: E402
from crossword.types import (  # noqa: E402
    Article,
    Attempt,
    NewsCorpus,
    Persona,
    Topic,
)


def _sample():
    return load_puzzle(str(ROOT / "examples" / "sample_puzzle.json"))


def _corpus():
    return NewsCorpus(
        news_date="2026-12-30",
        source="test",
        articles=[
            Article("a01", "India win ODI", "https://example.com/a1", "BBC", "2026-12-30", "2026-12-30T10:00:00+05:30", Topic.SPORTS, "Full sport body here."),
            Article("a02", "New film opens", "https://example.com/a2", "BBC", "2026-12-30", "2026-12-30T11:00:00+05:30", Topic.ENTERTAINMENT, "Full film body here."),
        ],
    )


class FakeLLM:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def complete(self, system, prompt, *, purpose="call"):
        self.calls.append({"system": system, "prompt": prompt, "purpose": purpose})
        return self.replies.pop(0)


def test_simulate_play_matches_all_sample_plays():
    puzzle = _sample()
    answers = {w.id: w.answer for w in puzzle.words}
    for play in puzzle.plays:
        sim = simulate_play(play.persona, play.attempts, answers)
        assert sim.words_solved == play.words_solved
        assert sim.gave_up == play.gave_up
        assert [(a.word, a.guess) for a in sim.attempts] == [(a.word, a.guess) for a in play.attempts]


def test_simulate_play_stops_at_limit_and_resets_on_correct():
    answers = {"1A": "ALBUM", "2D": "WICKET", "3A": "ACTOR", "4D": "MEDAL"}
    wrong = Attempt("1A", "WRONG")
    # Sports fan: 2 misses, correct resets, then 3 misses would stop at third miss.
    attempts = [
        wrong, Attempt("2D", "NOPE"), Attempt("1A", "ALBUM"),
        Attempt("2D", "BAD"), Attempt("3A", "NOPE"), Attempt("4D", "NO"),
        Attempt("3A", "ACTOR"),
    ]
    play = simulate_play(Persona.SPORTS_FAN, attempts, answers)
    assert play.words_solved == 1
    assert play.gave_up is True
    assert len(play.attempts) == 6
    assert play.attempts[-1].guess == "NO"

    # Entertainment fan has limit 4, so the same sequence continues and solves the last word.
    ent = simulate_play(Persona.ENTERTAINMENT_FAN, attempts, answers)
    assert ent.words_solved == 2
    assert ent.gave_up is False
    assert len(ent.attempts) == 7


def test_simulate_play_empty_guess_counts_as_miss():
    answers = {"1A": "ALBUM", "2D": "WICKET", "3A": "ACTOR"}
    attempts = [Attempt("1A", ""), Attempt("2D", ""), Attempt("3A", "")]
    play = simulate_play(Persona.SPORTS_FAN, attempts, answers)
    assert play.gave_up is True
    assert play.words_solved == 0
    assert len(play.attempts) == 3


def test_public_view_hides_answers_and_sources():
    puzzle = _sample()
    agent = PlayerAgent(FakeLLM([]))
    view = agent.public_view(puzzle)
    assert view.puzzle_id == puzzle.puzzle_id and view.news_date == puzzle.news_date
    assert len(view.clues) == 8
    for clue, word in zip(view.clues, puzzle.words):
        assert clue.id == word.id and clue.length == len(word.answer) and clue.clue == word.clue
        assert not hasattr(clue, "answer")
        assert not hasattr(clue, "source")
        assert not hasattr(clue, "topic")


def test_reading_pack_full_text_only_for_favorite_topic():
    agent = PlayerAgent(FakeLLM([]))
    corpus = _corpus()
    sports = agent.reading_pack(corpus, Persona.SPORTS_FAN)
    assert "Full sport body here." in sports.text
    assert "Full film body here." not in sports.text
    assert "New film opens" in sports.text
    ent = agent.reading_pack(corpus, Persona.ENTERTAINMENT_FAN)
    assert "Full film body here." in ent.text
    assert "Full sport body here." not in ent.text


def test_prompts_render_for_player():
    names = list_prompts()
    assert "player_system" in names and "player_user" in names
    system = render_prompt(
        "player_system",
        persona_label="a sports fan",
        favorite_topics="sports",
        miss_limit=3,
        news_date="2026-12-30",
    )
    user = render_prompt(
        "player_user",
        news_date="2026-12-30",
        reading_pack="PACK",
        clues="1A (5 letters): test clue",
        word_count=8,
    )
    assert "sports fan" in system and "3 wrong guesses" in system and "no memory" in system
    assert "1A (5 letters): test clue" in user and "8 entries" in user


def test_decide_attempts_retries_and_preserves_order():
    puzzle = _sample()
    view = PlayerAgent(FakeLLM([])).public_view(puzzle)
    pack = PlayerAgent(FakeLLM([])).reading_pack(_corpus(), Persona.SPORTS_FAN)
    ids = [c.id for c in view.clues]
    ordered = list(reversed(ids))
    valid = {"attempts": [{"word": wid, "guess": "album" if i == 0 else ""} for i, wid in enumerate(ordered)]}
    llm = FakeLLM([json.dumps({"attempts": [{"word": ids[0], "guess": "X"}]}), json.dumps(valid)])
    agent = PlayerAgent(llm)
    attempts = agent.decide_attempts(view, pack, Persona.SPORTS_FAN)
    assert [a.word for a in attempts] == ordered
    assert attempts[0].guess == "ALBUM"
    assert all(a.guess == "" for a in attempts[1:])
    assert len(llm.calls) == 2
    assert llm.calls[0]["purpose"] == "player.sports_fan"
    assert "sports fan" in llm.calls[0]["system"]
    assert "1A" in llm.calls[0]["prompt"] and "Clues:" not in llm.calls[0]["prompt"]
    assert "CLUES:" in llm.calls[0]["prompt"]
    assert "could not be used" in llm.calls[1]["prompt"]


def test_decide_attempts_falls_back_to_empty_attempts():
    puzzle = _sample()
    view = PlayerAgent(FakeLLM([])).public_view(puzzle)
    pack = PlayerAgent(FakeLLM([])).reading_pack(_corpus(), Persona.SPORTS_FAN)
    llm = FakeLLM(["not json", "still not json"])
    attempts = PlayerAgent(llm).decide_attempts(view, pack, Persona.SPORTS_FAN)
    assert len(attempts) == 8
    assert all(a.guess == "" for a in attempts)
    assert [a.word for a in attempts] == [c.id for c in view.clues]


def test_play_end_to_end_with_fake_llm():
    puzzle = _sample()
    view = PlayerAgent(FakeLLM([])).public_view(puzzle)
    ids = [c.id for c in view.clues]
    guess = {"1D": "TRAILER", "3A": "ALBUM", "7A": "ACTOR", "8A": "SINGER"}
    reply = {"attempts": [{"word": wid, "guess": guess.get(wid, "")} for wid in ids]}
    llm = FakeLLM([json.dumps(reply)])
    agent = PlayerAgent(llm)
    play = agent.play(puzzle, _corpus(), Persona.SPORTS_FAN)
    assert play.words_solved == 2
    assert play.gave_up is True
    assert len(play.attempts) == 6
    # The sports fan gives up after three empty guesses before ACTOR and SINGER.
    # Check simulator consistency with the raw reply order.
    expected = simulate_play(Persona.SPORTS_FAN, [Attempt(a["word"], a["guess"]) for a in reply["attempts"]], {w.id: w.answer for w in puzzle.words})
    assert play.words_solved == expected.words_solved
    assert play.gave_up == expected.gave_up
