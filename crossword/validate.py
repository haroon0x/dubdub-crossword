"""Wrapper around the bundled check_puzzle.py validator."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

_CHECKER_PATH = Path(__file__).resolve().parents[1] / "check_puzzle.py"


def _load_checker():
    spec = importlib.util.spec_from_file_location("check_puzzle_bundled", _CHECKER_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {_CHECKER_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_CHECKER = _load_checker()


def validate_dict(data: dict[str, Any]) -> list[str]:
    """Return validator errors for a puzzle dict, empty list when valid."""
    try:
        return list(_CHECKER.check(data))
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        return [f"bad format: {type(exc).__name__}: {exc}"]


def validate_file(path: str) -> list[str]:
    """Return validator errors for a puzzle JSON file, empty list when valid."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return [f"cannot read JSON: {exc}"]
    return validate_dict(data)


def is_valid_file(path: str) -> bool:
    return not validate_file(path)
