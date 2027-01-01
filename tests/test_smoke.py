"""Basic smoke tests for the scaffold."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_sample_puzzle_passes_validator():
    sample = ROOT / "examples" / "sample_puzzle.json"
    result = subprocess.run(
        [sys.executable, str(ROOT / "check_puzzle.py"), str(sample)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS" in result.stdout


def test_policy_is_valid_json():
    policy = json.loads((ROOT / "state" / "policy.json").read_text(encoding="utf-8"))
    assert sum(policy["topic_quota"].values()) == 8
