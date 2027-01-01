"""Static configuration: limits, personas, dates, seed policy."""

from __future__ import annotations

from .types import Persona, PersonaSpec, Topic

GRID_SIZE = 9
WORD_COUNT = 8
MIN_WORD_LENGTH = 3
MAX_WORD_LENGTH = 9

TOPICS: tuple[Topic, ...] = (Topic.SPORTS, Topic.ENTERTAINMENT, Topic.CURRENT_AFFAIRS)
PUZZLE_TOPICS: tuple[str, ...] = ("sports", "entertainment", "current_affairs")

PERSONA_SPECS: dict[Persona, PersonaSpec] = {
    Persona.SPORTS_FAN: PersonaSpec(
        persona=Persona.SPORTS_FAN,
        favorite_topics=frozenset({Topic.SPORTS}),
        miss_limit=3,
        description="Reads full sports articles, everything else headlines only.",
    ),
    Persona.ENTERTAINMENT_FAN: PersonaSpec(
        persona=Persona.ENTERTAINMENT_FAN,
        favorite_topics=frozenset({Topic.ENTERTAINMENT}),
        miss_limit=4,
        description="Reads full entertainment articles, everything else headlines only.",
    ),
    Persona.CURRENT_AFFAIRS_FAN: PersonaSpec(
        persona=Persona.CURRENT_AFFAIRS_FAN,
        favorite_topics=frozenset({Topic.CURRENT_AFFAIRS}),
        miss_limit=6,
        description="Reads full politics, business and tech articles, everything else headlines only.",
    ),
}

TARGET_MIN_SOLVED = 5
TARGET_MAX_SOLVED = 6

# 5 training rounds, each on a different day's news.
TRAINING_DATES: tuple[str, ...] = (
    "2026-12-26",
    "2026-12-27",
    "2026-12-28",
    "2026-12-29",
    "2026-12-30",
)

# 3 unseen days for the final run, including the day before submission.
FINAL_DATES: tuple[str, ...] = ("2026-12-31", "2027-01-01", "2027-01-02")
FINAL_PUZZLE_IDS: tuple[str, ...] = ("final-1", "final-2", "final-3")

SEED_POLICY: dict = {
    "version": 0,
    "topic_quota": {"sports": 3, "entertainment": 3, "current_affairs": 2},
    "notes": [],
}
