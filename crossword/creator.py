"""Creator agent: news corpus + policy + memory -> one puzzle."""

from __future__ import annotations

from .grid import GridBuilder
from .llm import LLMClient
from .types import CandidateAnswer, GridLayout, NewsCorpus, Puzzle


class CreatorAgent:
    """Turns one day of news into a 9x9 puzzle with 8 sourced words."""

    def __init__(self, llm: LLMClient, grid_builder: GridBuilder | None = None) -> None:
        self.llm = llm
        self.grid_builder = grid_builder or GridBuilder()
        self.last_candidates: list[CandidateAnswer] = []

    def propose_candidates(self, news: NewsCorpus, policy: dict, memory: str) -> list[CandidateAnswer]:
        """Ask the LLM for candidate answers, clues, topics and source article ids."""
        raise NotImplementedError("TODO: creator candidate prompt + parsing")

    def filter_candidates(self, candidates: list[CandidateAnswer], news: NewsCorpus, policy: dict) -> list[CandidateAnswer]:
        """Drop invalid answers, clues that contain the answer, or bad source links."""
        raise NotImplementedError("TODO: rule checks before grid packing")

    def fit_grid(self, candidates: list[CandidateAnswer], policy: dict) -> tuple[GridLayout, list[CandidateAnswer]]:
        """Pick 8 candidates matching the policy topic quota and pack them into the grid."""
        raise NotImplementedError("TODO: subset selection + GridBuilder.build")

    def attach_clues(self, layout: GridLayout, chosen: list[CandidateAnswer], news: NewsCorpus) -> Puzzle:
        """Join grid ids and positions with clues, topics and source metadata."""
        raise NotImplementedError("TODO: assemble words in standard numbering order")

    def create(self, news: NewsCorpus, policy: dict, memory: str, puzzle_id: str) -> Puzzle:
        """Full creation pipeline for one day."""
        raise NotImplementedError("TODO: propose, filter, fit, attach, validate")


def render_policy(policy: dict) -> str:
    """Readable rendering of the creator policy for prompts."""
    raise NotImplementedError("TODO")


def check_policy(policy: dict) -> list[str]:
    """Return policy validation errors, empty when valid."""
    raise NotImplementedError("TODO")
