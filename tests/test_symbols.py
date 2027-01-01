"""Import the whole public symbol surface and check configuration invariants."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_core_symbols_import():
    from crossword import config, creator, grid, improve, io, llm, loop, news, player, types  # noqa: F401

    assert config.GRID_SIZE == 9
    assert config.WORD_COUNT == 8
    assert config.TARGET_MIN_SOLVED == 5
    assert config.TARGET_MAX_SOLVED == 6
    assert len(config.TRAINING_DATES) == 5
    assert len(config.FINAL_DATES) == 3
    assert len(config.FINAL_PUZZLE_IDS) == 3
    assert sum(config.SEED_POLICY["topic_quota"].values()) == 8


def test_persona_specs_match_brief():
    from crossword.config import PERSONA_SPECS
    from crossword.types import Persona

    assert set(PERSONA_SPECS) == set(Persona)
    assert PERSONA_SPECS[Persona.SPORTS_FAN].miss_limit == 3
    assert PERSONA_SPECS[Persona.ENTERTAINMENT_FAN].miss_limit == 4
    assert PERSONA_SPECS[Persona.CURRENT_AFFAIRS_FAN].miss_limit == 6


def test_agent_classes_expose_expected_methods():
    from crossword.creator import CreatorAgent
    from crossword.improve import ImproverAgent
    from crossword.player import PlayerAgent

    for cls, method in [
        (CreatorAgent, "create"),
        (PlayerAgent, "play"),
        (ImproverAgent, "propose_update"),
    ]:
        assert callable(getattr(cls, method))
