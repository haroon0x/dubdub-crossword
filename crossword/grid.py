"""Grid layer: 9x9 packing, standard numbering, layout checks."""

from __future__ import annotations

from .types import GridLayout, Placement, Puzzle

SIZE = 9


class GridBuilder:
    """Places 8 answers in a 9x9 grid with only valid crossings."""

    def build(self, answers: list[str]) -> GridLayout | None:
        """Return a connected letter grid and its placements, or None if no layout fits."""
        raise NotImplementedError("TODO: backtracking packer")

    def number(self, grid: list[str]) -> dict[str, Placement]:
        """Assign standard crossword ids: scan cells top-left to bottom-right."""
        raise NotImplementedError("TODO: number across/down starts in scan order")

    def check(self, grid: list[str]) -> list[str]:
        """Return layout errors (runs, connectivity, grid size), empty when valid."""
        raise NotImplementedError("TODO")


def build_grid(answers: list[str]) -> GridLayout:
    """Convenience wrapper around GridBuilder.build."""
    raise NotImplementedError("TODO")


def validate_puzzle_file(path: str) -> list[str]:
    """Run the starter check_puzzle.py rules on a puzzle JSON file."""
    from .validate import validate_file

    return validate_file(path)
