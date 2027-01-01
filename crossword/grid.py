"""Grid layer: 9x9 packing, standard numbering, layout checks.

The packer places 8 answers on a 9x9 board under the same rules as
check_puzzle.py:
- words may only touch at shared letters (no accidental adjacent runs);
- all letter cells are connected;
- exactly the 8 placed words appear as across/down runs.
"""

from __future__ import annotations

import time

from .config import GRID_SIZE, MAX_WORD_LENGTH, MIN_WORD_LENGTH, WORD_COUNT
from .types import Direction, GridLayout, Placement

SIZE = GRID_SIZE


def _at(grid: list[str], r: int, c: int) -> str:
    if 0 <= r < SIZE and 0 <= c < SIZE:
        return grid[r][c]
    return "#"


def extract_runs(grid: list[str]) -> dict[str, dict]:
    """Return {word_id: {direction, row, col, answer}} using standard numbering."""
    runs: dict[str, dict] = {}
    if len(grid) != SIZE or any(len(row) != SIZE for row in grid):
        return runs
    number = 0
    for r in range(SIZE):
        for c in range(SIZE):
            if _at(grid, r, c) == "#":
                continue
            starts: list[tuple[str, str]] = []
            for direction, dr, dc in (("across", 0, 1), ("down", 1, 0)):
                if _at(grid, r - dr, c - dc) == "#" and _at(grid, r + dr, c + dc) != "#":
                    letters: list[str] = []
                    y, x = r, c
                    while _at(grid, y, x) != "#":
                        letters.append(_at(grid, y, x))
                        y += dr
                        x += dc
                    starts.append((direction, "".join(letters)))
            if starts:
                number += 1
                for direction, answer in starts:
                    suffix = "A" if direction == "across" else "D"
                    runs[f"{number}{suffix}"] = {
                        "direction": direction,
                        "row": r + 1,
                        "col": c + 1,
                        "answer": answer,
                    }
    return runs


def _is_connected(grid: list[str]) -> bool:
    cells = {(r, c) for r in range(SIZE) for c in range(SIZE) if _at(grid, r, c) != "#"}
    if not cells:
        return False
    seen: set[tuple[int, int]] = set()
    todo = [next(iter(cells))]
    while todo:
        r, c = todo.pop()
        if (r, c) in seen or (r, c) not in cells:
            continue
        seen.add((r, c))
        todo.extend([(r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)])
    return seen == cells


class _Board:
    """Grid state plus which word owns each cell in each direction."""

    def __init__(self) -> None:
        self.cells: list[list[str | None]] = [[None] * SIZE for _ in range(SIZE)]
        self.across_owner: dict[tuple[int, int], int] = {}
        self.down_owner: dict[tuple[int, int], int] = {}

    def clone(self) -> "_Board":
        other = _Board()
        other.cells = [row[:] for row in self.cells]
        other.across_owner = dict(self.across_owner)
        other.down_owner = dict(self.down_owner)
        return other

    def get(self, r: int, c: int) -> str | None:
        if 0 <= r < SIZE and 0 <= c < SIZE:
            return self.cells[r][c]
        return None

    def can_place(self, answer: str, direction: Direction, row: int, col: int) -> tuple[bool, int]:
        """Return (valid, crossings) for placing answer at 0-based row, col."""
        dr, dc = (0, 1) if direction == Direction.ACROSS else (1, 0)
        length = len(answer)
        end_r, end_c = row + dr * (length - 1), col + dc * (length - 1)
        if not (0 <= row < SIZE and 0 <= col < SIZE and 0 <= end_r < SIZE and 0 <= end_c < SIZE):
            return False, 0
        # The word must not extend an existing run along its own line.
        if self.get(row - dr, col - dc) is not None or self.get(end_r + dr, end_c + dc) is not None:
            return False, 0
        own = self.across_owner if direction == Direction.ACROSS else self.down_owner
        other = self.down_owner if direction == Direction.ACROSS else self.across_owner
        crossings = 0
        for i, letter in enumerate(answer):
            r, c = row + dr * i, col + dc * i
            existing = self.cells[r][c]
            if existing is not None:
                if existing != letter or (r, c) in own or (r, c) not in other:
                    return False, 0
                crossings += 1
            else:
                # New cells must not sit beside a parallel word, else they
                # would create an accidental run.
                if direction == Direction.ACROSS:
                    if self.get(r - 1, c) is not None or self.get(r + 1, c) is not None:
                        return False, 0
                else:
                    if self.get(r, c - 1) is not None or self.get(r, c + 1) is not None:
                        return False, 0
        return True, crossings

    def place(self, placement: Placement) -> "_Board":
        board = self.clone()
        dr, dc = (0, 1) if placement.direction == Direction.ACROSS else (1, 0)
        own = board.across_owner if placement.direction == Direction.ACROSS else board.down_owner
        for i, letter in enumerate(placement.answer):
            r, c = placement.row + dr * i, placement.col + dc * i
            board.cells[r][c] = letter
            own[(r, c)] = placement.word_index
        return board

    def lines(self) -> list[str]:
        return ["".join(ch or "#" for ch in row) for row in self.cells]


class _Packer:
    def __init__(self, answers: list[str], time_budget: float, max_solutions: int) -> None:
        self.answers = answers
        self.deadline = time.time() + time_budget
        self.max_solutions = max_solutions
        self.solutions: list[tuple[int, int, list[Placement]]] = []

    def _placements(self, board: _Board, index: int) -> list[tuple[float, Placement]]:
        answer = self.answers[index]
        out: list[tuple[float, Placement]] = []
        for direction, dr, dc in ((Direction.ACROSS, 0, 1), (Direction.DOWN, 1, 0)):
            max_r = SIZE - (len(answer) if dr else 1)
            max_c = SIZE - (len(answer) if dc else 1)
            for r in range(max_r + 1):
                for c in range(max_c + 1):
                    ok, crossings = board.can_place(answer, direction, r, c)
                    if ok and crossings > 0:
                        centre = abs(r + dr * (len(answer) - 1) / 2 - 4) + abs(c + dc * (len(answer) - 1) / 2 - 4)
                        score = crossings * 10 - centre
                        out.append((score, Placement(index, direction, r, c, answer)))
        out.sort(key=lambda item: -item[0])
        return out

    def _record(self, board: _Board, placed: list[Placement]) -> None:
        grid = board.lines()
        runs = extract_runs(grid)
        if len(runs) != WORD_COUNT:
            return
        if {run["answer"] for run in runs.values()} != set(self.answers):
            return
        if not _is_connected(grid):
            return
        cells = [(r, c) for r in range(SIZE) for c in range(SIZE) if board.cells[r][c]]
        height = max(r for r, _ in cells) - min(r for r, _ in cells) + 1
        width = max(c for _, c in cells) - min(c for _, c in cells) + 1
        crossings = sum(len(p.answer) for p in placed) - len(cells)
        self.solutions.append((crossings, -(height * width), list(placed)))

    def run(self, board: _Board, placed: list[Placement], remaining: list[int]) -> None:
        if time.time() > self.deadline or len(self.solutions) >= self.max_solutions:
            return
        if not remaining:
            self._record(board, placed)
            return
        choices: list[tuple[int, list[tuple[float, Placement]]]] = []
        for index in remaining:
            options = self._placements(board, index)
            if options:
                choices.append((index, options))
        if not choices:
            return
        # Try the most constrained word first, but also branch over other
        # words: placing another word can unlock new crossing options.
        choices.sort(key=lambda item: (len(item[1]), item[0]))
        for index, options in choices:
            rest = [i for i in remaining if i != index]
            for _, placement in options[:8]:
                self.run(board.place(placement), placed + [placement], rest)
                if time.time() > self.deadline or len(self.solutions) >= self.max_solutions:
                    return

    def pack(self) -> list[Placement] | None:
        anchor = max(range(len(self.answers)), key=lambda i: (len(self.answers[i]), -i))
        answer = self.answers[anchor]
        others = [i for i in range(len(self.answers)) if i != anchor]
        started = time.time()
        for direction in (Direction.ACROSS, Direction.DOWN):
            for r in range(SIZE):
                for c in range(SIZE):
                    if time.time() > self.deadline:
                        break
                    empty = _Board()
                    ok, _ = empty.can_place(answer, direction, r, c)
                    if not ok:
                        continue
                    first = Placement(anchor, direction, r, c, answer)
                    self.run(empty.place(first), [first], others)
                    if len(self.solutions) >= self.max_solutions:
                        break
                if self.solutions or time.time() > self.deadline:
                    break
            if self.solutions or time.time() > self.deadline:
                break
        if not self.solutions:
            return None
        self.solutions.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return self.solutions[0][2]


def _shift_to_top_left(placements: list[Placement]) -> list[Placement]:
    min_row = min(p.row for p in placements)
    min_col = min(p.col for p in placements)
    return [
        Placement(p.word_index, p.direction, p.row - min_row, p.col - min_col, p.answer)
        for p in placements
    ]


def _grid_from_placements(placements: list[Placement]) -> list[str]:
    cells: list[list[str]] = [["#"] * SIZE for _ in range(SIZE)]
    for p in placements:
        dr, dc = (0, 1) if p.direction == Direction.ACROSS else (1, 0)
        for i, letter in enumerate(p.answer):
            cells[p.row + dr * i][p.col + dc * i] = letter
    return ["".join(row) for row in cells]


class GridBuilder:
    """Places 8 answers in a 9x9 grid with only valid crossings."""

    def __init__(self, *, time_budget: float = 2.0, max_solutions: int = 8) -> None:
        self.time_budget = time_budget
        self.max_solutions = max_solutions

    def build(self, answers: list[str]) -> GridLayout | None:
        """Return a connected letter grid and its placements, or None if no layout fits."""
        words = [str(a).strip().upper() for a in answers]
        if len(words) != WORD_COUNT or len(set(words)) != WORD_COUNT:
            return None
        if any(not w.isalpha() or not (MIN_WORD_LENGTH <= len(w) <= MAX_WORD_LENGTH) for w in words):
            return None
        packed = _Packer(words, self.time_budget, self.max_solutions).pack()
        if not packed:
            return None
        packed = sorted(_shift_to_top_left(packed), key=lambda p: p.word_index)
        grid = _grid_from_placements(packed)
        if self.check(grid):
            return None
        return GridLayout(grid=grid, placements=packed)

    def number(self, grid: list[str]) -> dict[str, Placement]:
        """Assign standard crossword ids: scan cells top-left to bottom-right.

        Placement.word_index is -1 here because numbering only sees the grid.
        """
        numbered: dict[str, Placement] = {}
        if len(grid) != SIZE or any(len(row) != SIZE for row in grid):
            return numbered
        number = 0
        for r in range(SIZE):
            for c in range(SIZE):
                if _at(grid, r, c) == "#":
                    continue
                starts: list[tuple[Direction, str]] = []
                for direction, dr, dc in ((Direction.ACROSS, 0, 1), (Direction.DOWN, 1, 0)):
                    if _at(grid, r - dr, c - dc) == "#" and _at(grid, r + dr, c + dc) != "#":
                        letters: list[str] = []
                        y, x = r, c
                        while _at(grid, y, x) != "#":
                            letters.append(_at(grid, y, x))
                            y += dr
                            x += dc
                        starts.append((direction, "".join(letters)))
                if starts:
                    number += 1
                    for direction, answer in starts:
                        suffix = "A" if direction == Direction.ACROSS else "D"
                        numbered[f"{number}{suffix}"] = Placement(-1, direction, r + 1, c + 1, answer)
        return numbered

    def check(self, grid: list[str]) -> list[str]:
        """Return layout errors (runs, connectivity, grid size), empty when valid."""
        errors: list[str] = []
        if not isinstance(grid, list) or len(grid) != SIZE:
            return [f"grid must have {SIZE} rows"]
        if any(not isinstance(row, str) or len(row) != SIZE or any(ch not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ#" for ch in row) for row in grid):
            return [f"each row must be {SIZE} characters of A-Z or #"]
        runs = extract_runs(grid)
        if len(runs) != WORD_COUNT:
            errors.append(f"grid has {len(runs)} runs, expected {WORD_COUNT}")
        answers = [run["answer"] for run in runs.values()]
        if len(set(answers)) != len(answers):
            errors.append("duplicate answer in grid")
        for word_id, run in runs.items():
            if len(run["answer"]) < MIN_WORD_LENGTH:
                errors.append(f"{word_id}: answer shorter than {MIN_WORD_LENGTH}")
            if len(run["answer"]) > MAX_WORD_LENGTH:
                errors.append(f"{word_id}: answer longer than {MAX_WORD_LENGTH}")
        if not _is_connected(grid):
            errors.append("words are not all connected")
        covered: set[tuple[int, int]] = set()
        for run in runs.values():
            r, c = run["row"] - 1, run["col"] - 1
            for i in range(len(run["answer"])):
                if run["direction"] == "across":
                    covered.add((r, c + i))
                else:
                    covered.add((r + i, c))
        letters = {(r, c) for r in range(SIZE) for c in range(SIZE) if grid[r][c] != "#"}
        if covered != letters:
            errors.append("some letters do not belong to a valid run")
        return errors


def build_grid(answers: list[str]) -> GridLayout:
    """Convenience wrapper around GridBuilder.build; raises ValueError if unfittable."""
    layout = GridBuilder().build(answers)
    if layout is None:
        raise ValueError("could not fit these 8 answers into a 9x9 grid")
    return layout


def validate_puzzle_file(path: str) -> list[str]:
    """Run the starter check_puzzle.py rules on a puzzle JSON file."""
    from .validate import validate_file

    return validate_file(path)
