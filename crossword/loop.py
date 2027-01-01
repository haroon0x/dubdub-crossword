"""Orchestration: 5-round learning loop, frozen-policy ablation, final unseen run."""

from __future__ import annotations

from .config import FINAL_DATES, FINAL_PUZZLE_IDS, TRAINING_DATES
from .creator import CreatorAgent
from .improve import ImproverAgent
from .news import NewsStore
from .player import PlayerAgent
from .types import FinalResult, Persona, Play, Puzzle, RoundResult


class SelfImprovementLoop:
    """Runs rounds 1..5. No human edits between rounds."""

    def __init__(
        self,
        creator: CreatorAgent,
        player: PlayerAgent,
        improver: ImproverAgent,
        store: NewsStore,
        *,
        dates: tuple[str, ...] = TRAINING_DATES,
        state_dir: str = "state",
        runs_dir: str = "runs/loop",
    ) -> None:
        self.creator = creator
        self.player = player
        self.improver = improver
        self.store = store
        self.dates = dates
        self.state_dir = state_dir
        self.runs_dir = runs_dir
        self.history: list[dict] = []

    def play_all(self, puzzle: Puzzle, news) -> list[Play]:
        """Play one puzzle as all three personas."""
        raise NotImplementedError("TODO")

    def run_round(self, round_no: int, date: str, policy: dict, memory: str) -> RoundResult:
        """Create puzzle, play it, improve policy, save artifacts and log entry."""
        raise NotImplementedError("TODO")

    def run(self) -> list[RoundResult]:
        """Run all 5 rounds on TRAINING_DATES, one command, no manual steps."""
        raise NotImplementedError("TODO")

    def run_ablation(self, output_dir: str = "runs/ablation") -> list[RoundResult]:
        """Replay the frozen seed policy on the same training days for comparison."""
        raise NotImplementedError("TODO")


class FinalRunner:
    """Runs the final creator on 3 unseen days with the learned policy, no updates after."""

    def __init__(
        self,
        creator: CreatorAgent,
        player: PlayerAgent,
        store: NewsStore,
        *,
        dates: tuple[str, ...] = FINAL_DATES,
        puzzle_ids: tuple[str, ...] = FINAL_PUZZLE_IDS,
    ) -> None:
        self.creator = creator
        self.player = player
        self.store = store
        self.dates = dates
        self.puzzle_ids = puzzle_ids

    def run(self, output_dir: str = "runs/final") -> list[FinalResult]:
        """Create and play final-1..3, validate with check_puzzle.py."""
        raise NotImplementedError("TODO")

    def copy_submission(self, results: list[FinalResult], submission_dir: str = "submission") -> None:
        """Copy the 3 validated JSON files into the submission folder."""
        raise NotImplementedError("TODO")


PERSONAS: tuple[Persona, ...] = (
    Persona.SPORTS_FAN,
    Persona.ENTERTAINMENT_FAN,
    Persona.CURRENT_AFFAIRS_FAN,
)
