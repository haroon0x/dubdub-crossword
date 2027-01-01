"""Player agent: three stateless personas with different reading habits."""

from __future__ import annotations

from .llm import LLMClient
from .types import Attempt, NewsCorpus, Persona, Play, Puzzle, PuzzleView, ReadingPack


class PlayerAgent:
    """Plays a puzzle once as one persona. Never receives answers or memory."""

    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm

    def public_view(self, puzzle: Puzzle) -> PuzzleView:
        """Strip answers, sources and topics; expose only id, length and clue."""
        raise NotImplementedError("TODO")

    def reading_pack(self, news: NewsCorpus, persona: Persona) -> ReadingPack:
        """Full text for favorite topics, headline only for the rest."""
        raise NotImplementedError("TODO")

    def decide_attempts(self, view: PuzzleView, pack: ReadingPack, persona: Persona) -> list[Attempt]:
        """Ask the LLM persona for all 8 guesses in the order it wants to try them."""
        raise NotImplementedError("TODO: player prompt + JSON parsing")

    def play(self, puzzle: Puzzle, news: NewsCorpus, persona: Persona) -> Play:
        """Run the decision and the miss-streak simulator."""
        raise NotImplementedError("TODO: decide_attempts -> simulate_play")


def simulate_play(persona: Persona, attempts: list[Attempt], answer_key: dict[str, str]) -> Play:
    """Apply guesses in order, reset streak on a correct guess, stop at the miss limit."""
    raise NotImplementedError("TODO: enforce attempts, gave_up, words_solved")


def reading_pack_text(news: NewsCorpus, persona: Persona) -> str:
    """Plain text form of the reading pack handed to the player LLM."""
    raise NotImplementedError("TODO")
