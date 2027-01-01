"""Command line entry point.

Commands:
  python run.py news YYYY-MM-DD [YYYY-MM-DD ...]
  python run.py llm
  python run.py viewer
  python run.py loop
  python run.py ablation
  python run.py final
  python run.py validate FILE [FILE ...]
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def load_dotenv(path: Path | None = None) -> None:
    """Load KEY=VALUE lines from .env into os.environ without overriding existing values."""
    import os

    env_path = path or (ROOT / ".env")
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def cmd_validate(files: list[str]) -> int:
    return subprocess.call([sys.executable, str(ROOT / "check_puzzle.py"), *files])


def cmd_news(dates: list[str]) -> int:
    from crossword.news import fetch_news

    for date in dates:
        corpus = fetch_news(date)
        counts = {}
        for a in corpus.articles:
            counts[a.topic.value] = counts.get(a.topic.value, 0) + 1
        print(f"{date}: {len(corpus.articles)} articles {counts}")
    return 0


def cmd_viewer() -> int:
    return subprocess.call([sys.executable, str(ROOT / "scripts" / "build_viewer_data.py")])


def cmd_llm() -> int:
    from crossword.llm import build_default_llm, extract_json

    llm = build_default_llm()
    reply = llm.complete(
        "Return only JSON.",
        'Reply with only {"provider": "openai-compatible", "ok": true}',
        purpose="smoke.test",
    )
    print(reply)
    print(extract_json(reply))
    return 0


def _build_agents():
    from crossword.creator import CreatorAgent
    from crossword.improve import ImproverAgent
    from crossword.llm import build_default_llm
    from crossword.news import NewsStore
    from crossword.player import PlayerAgent

    llm = build_default_llm()
    return CreatorAgent(llm), PlayerAgent(llm), ImproverAgent(llm), NewsStore()


def cmd_loop() -> int:
    from crossword.loop import SelfImprovementLoop

    creator, player, improver, store = _build_agents()
    loop = SelfImprovementLoop(creator, player, improver, store)
    results = loop.run()
    print(f"completed {len(results)} rounds")
    return 0


def cmd_ablation() -> int:
    from crossword.loop import SelfImprovementLoop

    creator, player, improver, store = _build_agents()
    loop = SelfImprovementLoop(creator, player, improver, store)
    results = loop.run_ablation()
    print(f"completed {len(results)} ablation rounds")
    return 0


def cmd_final() -> int:
    from crossword.loop import FinalRunner

    creator, player, _, store = _build_agents()
    runner = FinalRunner(creator, player, store)
    results = runner.run()
    runner.copy_submission(results)
    print(f"completed {len(results)} final puzzles")
    return 0


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Crossword engine that learns")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_news = sub.add_parser("news", help="fetch one or more days of news")
    p_news.add_argument("dates", nargs="+", help="YYYY-MM-DD")
    p_news.set_defaults(func=lambda a: cmd_news(a.dates))

    p_viewer = sub.add_parser("viewer", help="rebuild viewer/data.js and viewer/standalone.html")
    p_viewer.set_defaults(func=lambda a: cmd_viewer())

    p_llm = sub.add_parser("llm", help="smoke test the configured LLM provider")
    p_llm.set_defaults(func=lambda a: cmd_llm())

    p_loop = sub.add_parser("loop", help="run the 5-round self-improvement loop")
    p_loop.set_defaults(func=lambda a: cmd_loop())

    p_abl = sub.add_parser("ablation", help="replay the frozen seed policy on training days")
    p_abl.set_defaults(func=lambda a: cmd_ablation())

    p_final = sub.add_parser("final", help="run the final creator on 3 unseen days")
    p_final.set_defaults(func=lambda a: cmd_final())

    p_val = sub.add_parser("validate", help="check puzzle JSON files")
    p_val.add_argument("files", nargs="+")
    p_val.set_defaults(func=lambda a: cmd_validate(a.files))

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
