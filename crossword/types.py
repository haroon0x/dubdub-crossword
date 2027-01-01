"""Core data types and enums shared by all modules.

These are the symbols the rest of the engine talks in. Behaviour is left out.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Persona(str, Enum):
    SPORTS_FAN = "sports_fan"
    ENTERTAINMENT_FAN = "entertainment_fan"
    CURRENT_AFFAIRS_FAN = "current_affairs_fan"


class Topic(str, Enum):
    SPORTS = "sports"
    ENTERTAINMENT = "entertainment"
    CURRENT_AFFAIRS = "current_affairs"
    OTHER = "other"


class Direction(str, Enum):
    ACROSS = "across"
    DOWN = "down"


class EvidenceScope(str, Enum):
    """Whether a clue can be solved from the headline alone or needs the body."""

    HEADLINE = "headline"
    BODY = "body"


@dataclass(frozen=True)
class PersonaSpec:
    persona: Persona
    favorite_topics: frozenset[Topic]
    miss_limit: int
    description: str


@dataclass
class Article:
    id: str
    title: str
    url: str
    outlet: str
    published_date: str
    published_at: str
    topic: Topic
    body: str


@dataclass
class NewsCorpus:
    news_date: str
    articles: list[Article]
    source: str = ""


@dataclass
class Source:
    title: str
    url: str
    published_date: str


@dataclass
class CandidateAnswer:
    answer: str
    topic: Topic
    article_id: str
    clue: str
    evidence_scope: EvidenceScope
    proper_noun: bool
    gloss: str = ""
    rank: int = 0


@dataclass
class Word:
    id: str
    direction: Direction
    row: int
    col: int
    answer: str
    clue: str
    topic: Topic
    source: Source
    evidence_scope: EvidenceScope | None = None
    proper_noun: bool | None = None


@dataclass
class Attempt:
    word: str
    guess: str


@dataclass
class Play:
    persona: Persona
    attempts: list[Attempt]
    gave_up: bool
    words_solved: int


@dataclass
class Puzzle:
    puzzle_id: str
    news_date: str
    grid: list[str]
    words: list[Word]
    plays: list[Play] = field(default_factory=list)


@dataclass
class CandidatePool:
    candidates: list[CandidateAnswer] = field(default_factory=list)


@dataclass
class Placement:
    word_index: int
    direction: Direction
    row: int
    col: int
    answer: str


@dataclass
class GridLayout:
    grid: list[str]
    placements: list[Placement]


@dataclass
class ClueView:
    """What a player sees for one clue: no answer, no source, no topic."""

    id: str
    length: int
    clue: str


@dataclass
class PuzzleView:
    puzzle_id: str
    news_date: str
    clues: list[ClueView]


@dataclass
class ReadingPack:
    news_date: str
    persona: Persona
    text: str


@dataclass
class RoundSummary:
    round_no: int
    news_date: str
    puzzle_id: str
    solved: dict[str, int]
    gave_up: dict[str, bool]
    word_features: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class PolicyUpdate:
    diagnosis: str
    changes: list[str]
    patch: dict[str, Any]


@dataclass
class ImprovementEntry:
    round_no: int
    news_date: str
    puzzle_id: str
    solved: dict[str, int]
    gave_up: dict[str, bool]
    policy_version_before: int
    policy_version_after: int
    changes: list[str]
    diagnosis: str
    mean_solved: float
    in_target_band: int


@dataclass
class RoundResult:
    round_no: int
    news_date: str
    puzzle: Puzzle
    policy_before: dict[str, Any]
    policy_after: dict[str, Any]
    log_entry: ImprovementEntry


@dataclass
class FinalResult:
    puzzle_id: str
    news_date: str
    puzzle: Puzzle
    passes_validator: bool
