"""Simple prompt loader.

Prompt files live in prompts/ as plain text with $placeholder fields.
Edit those files to write your own prompts; no code change is needed.
"""

from __future__ import annotations

from pathlib import Path
from string import Template

PROMPT_DIR = Path(__file__).resolve().parents[1] / "prompts"


def load_prompt(name: str) -> Template:
    """Load prompts/<name>.md as a string.Template."""
    path = PROMPT_DIR / f"{name}.md"
    if not path.exists():
        raise FileNotFoundError(f"prompt file not found: {path}")
    return Template(path.read_text(encoding="utf-8"))


def render_prompt(name: str, **values: object) -> str:
    """Fill $placeholders in prompts/<name>.md. Unknown placeholders stay as-is."""
    return load_prompt(name).safe_substitute(**values)


def list_prompts() -> list[str]:
    return sorted(p.stem for p in PROMPT_DIR.glob("*.md") if p.name != "README.md")
