"""Player agent: three stateless personas with different reading habits."""

from __future__ import annotations

import re

from .config import PERSONA_SPECS
from .llm import LLMClient, extract_json
from .news import build_reading_pack
from .prompts import render_prompt
from .types import Attempt, ClueView, NewsCorpus, Persona, Play, Puzzle, PuzzleView, ReadingPack

PERSONA_LABELS = {
    Persona.SPORTS_FAN: "a sports fan",
    Persona.ENTERTAINMENT_FAN: "an entertainment fan",
    Persona.CURRENT_AFFAIRS_FAN: "a current affairs fan",
}

FAVORITE_LABELS = {
    Persona.SPORTS_FAN: "sports (cricket, football and other sport)",
    Persona.ENTERTAINMENT_FAN: "entertainment (films, music and celebrities)",
    Persona.CURRENT_AFFAIRS_FAN: "current affairs (politics, business and tech)",
}


def _clean_guess(value: object) -> str:
    """Uppercase letters only; empty or non-letter guesses become empty."""
    return re.sub(r"[^A-Z]", "", str(value or "").upper())


def _parse_attempts(text: str, view: PuzzleView) -> list[Attempt]:
    """Validate model JSON and preserve the player's chosen attempt order."""
    data = extract_json(text)
    if not isinstance(data, dict) or not isinstance(data.get("attempts"), list):
        raise ValueError('expected {"attempts": [...]}')
    clue_ids = [clue.id for clue in view.clues]
    allowed = set(clue_ids)
    seen: set[str] = set()
    attempts: list[Attempt] = []
    for item in data["attempts"]:
        if not isinstance(item, dict):
            raise ValueError("each attempt must be an object")
        word = str(item.get("word", "")).strip().upper()
        if word not in allowed:
            raise ValueError(f"unknown word id: {word!r}")
        if word in seen:
            raise ValueError(f"duplicate word id: {word}")
        seen.add(word)
        attempts.append(Attempt(word=word, guess=_clean_guess(item.get("guess", ""))))
    missing = [word for word in clue_ids if word not in seen]
    if missing:
        raise ValueError(f"missing word ids: {missing}")
    return attempts


class PlayerAgent:
    """Plays a puzzle once as one persona. Never receives answers or memory."""

    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm

    def public_view(self, puzzle: Puzzle) -> PuzzleView:
        """Strip answers, sources and topics; expose only id, length and clue."""
        clues = [ClueView(id=w.id, length=len(w.answer), clue=w.clue) for w in puzzle.words]
        return PuzzleView(puzzle_id=puzzle.puzzle_id, news_date=puzzle.news_date, clues=clues)

    def reading_pack(self, news: NewsCorpus, persona: Persona) -> ReadingPack:
        """Full text for favorite topics, headline only for the rest."""
        return build_reading_pack(news, persona)

    def _system_prompt(self, view: PuzzleView, persona: Persona) -> str:
        spec = PERSONA_SPECS[persona]
        return render_prompt(
            "player_system",
            persona_label=PERSONA_LABELS[persona],
            favorite_topics=FAVORITE_LABELS[persona],
            miss_limit=spec.miss_limit,
            news_date=view.news_date,
        )

    def _user_prompt(self, view: PuzzleView, pack: ReadingPack) -> str:
        clues = "\n".join(f"{c.id} ({c.length} letters): {c.clue}" for c in view.clues)
        return render_prompt(
            "player_user",
            news_date=view.news_date,
            reading_pack=pack.text,
            clues=clues,
            word_count=len(view.clues),
        )

    def decide_attempts(self, view: PuzzleView, pack: ReadingPack, persona: Persona) -> list[Attempt]:
        """Ask the LLM persona for all 8 guesses in the order it wants to try them."""
        system = self._system_prompt(view, persona)
        base_user = self._user_prompt(view, pack)
        prompt = base_user
        for _ in range(2):
            raw = self.llm.complete(system, prompt, purpose=f"player.{persona.value}")
            try:
                return _parse_attempts(raw, view)
            except Exception as exc:  # noqa: BLE001 - retry once on bad JSON or ids
                prompt = (
                    base_user
                    + f"\n\nYour previous reply could not be used: {exc}. "
                    + f"Reply again with valid JSON containing all {len(view.clues)} attempts, each word once."
                )
        # Safe fallback so one bad generation does not crash a run. Empty guesses count as misses.
        return [Attempt(word=clue.id, guess="") for clue in view.clues]

    def play(self, puzzle: Puzzle, news: NewsCorpus, persona: Persona) -> Play:
        """Run the decision and the miss-streak simulator."""
        view = self.public_view(puzzle)
        pack = self.reading_pack(news, persona)
        attempts = self.decide_attempts(view, pack, persona)
        answer_key = {w.id: w.answer for w in puzzle.words}
        return simulate_play(persona, attempts, answer_key)


def simulate_play(persona: Persona, attempts: list[Attempt], answer_key: dict[str, str]) -> Play:
    """Apply guesses in order, reset streak on a correct guess, stop at the miss limit."""
    limit = PERSONA_SPECS[persona].miss_limit
    streak = 0
    solved: set[str] = set()
    kept: list[Attempt] = []
    for attempt in attempts:
        word = str(attempt.word).strip()
        if word not in answer_key:
            continue
        guess = _clean_guess(attempt.guess)
        if guess == answer_key[word]:
            solved.add(word)
            streak = 0
        else:
            streak += 1
        kept.append(Attempt(word=word, guess=guess))
        if streak >= limit:
            break
    return Play(
        persona=persona,
        attempts=kept,
        gave_up=streak >= limit,
        words_solved=len(solved),
    )


def reading_pack_text(news: NewsCorpus, persona: Persona) -> str:
    """Plain text form of the reading pack handed to the player LLM."""
    return build_reading_pack(news, persona).text
