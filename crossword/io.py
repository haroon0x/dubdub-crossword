"""JSON serialization helpers for puzzles, news and run artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .types import Article, Attempt, Direction, NewsCorpus, Play, Puzzle, Source, Topic, Word


def word_to_dict(word: Word) -> dict[str, Any]:
    return {
        "id": word.id,
        "direction": word.direction.value,
        "row": word.row,
        "col": word.col,
        "answer": word.answer,
        "clue": word.clue,
        "topic": word.topic.value,
        "source": {
            "title": word.source.title,
            "url": word.source.url,
            "published_date": word.source.published_date,
        },
    }


def word_from_dict(data: dict[str, Any]) -> Word:
    source = data["source"]
    return Word(
        id=data["id"],
        direction=Direction(data["direction"]),
        row=int(data["row"]),
        col=int(data["col"]),
        answer=data["answer"],
        clue=data["clue"],
        topic=Topic(data["topic"]),
        source=Source(
            title=source["title"],
            url=source["url"],
            published_date=source["published_date"],
        ),
    )


def play_to_dict(play: Play) -> dict[str, Any]:
    return {
        "persona": play.persona.value,
        "attempts": [{"word": a.word, "guess": a.guess} for a in play.attempts],
        "gave_up": play.gave_up,
        "words_solved": play.words_solved,
    }


def play_from_dict(data: dict[str, Any]) -> Play:
    from .types import Persona

    return Play(
        persona=Persona(data["persona"]),
        attempts=[Attempt(word=a["word"], guess=a.get("guess", "")) for a in data.get("attempts", [])],
        gave_up=bool(data["gave_up"]),
        words_solved=int(data["words_solved"]),
    )


def puzzle_to_dict(puzzle: Puzzle) -> dict[str, Any]:
    """Convert Puzzle to the exact JSON shape check_puzzle.py expects."""
    return {
        "puzzle_id": puzzle.puzzle_id,
        "news_date": puzzle.news_date,
        "grid": list(puzzle.grid),
        "words": [word_to_dict(w) for w in puzzle.words],
        "plays": [play_to_dict(p) for p in puzzle.plays],
    }


def puzzle_from_dict(data: dict[str, Any]) -> Puzzle:
    """Parse the JSON shape into Puzzle."""
    return Puzzle(
        puzzle_id=data["puzzle_id"],
        news_date=data["news_date"],
        grid=list(data["grid"]),
        words=[word_from_dict(w) for w in data["words"]],
        plays=[play_from_dict(p) for p in data.get("plays", [])],
    )


def article_to_dict(article: Article) -> dict[str, Any]:
    return {
        "id": article.id,
        "title": article.title,
        "url": article.url,
        "outlet": article.outlet,
        "published_date": article.published_date,
        "published_at": article.published_at,
        "topic": article.topic.value,
        "body": article.body,
    }


def article_from_dict(data: dict[str, Any]) -> Article:
    return Article(
        id=data["id"],
        title=data["title"],
        url=data["url"],
        outlet=data.get("outlet", ""),
        published_date=data["published_date"],
        published_at=data.get("published_at", data["published_date"]),
        topic=Topic(data["topic"]),
        body=data.get("body", ""),
    )


def corpus_to_dict(corpus: NewsCorpus) -> dict[str, Any]:
    return {
        "news_date": corpus.news_date,
        "source": corpus.source,
        "articles": [article_to_dict(a) for a in corpus.articles],
    }


def corpus_from_dict(data: dict[str, Any]) -> NewsCorpus:
    return NewsCorpus(
        news_date=data["news_date"],
        source=data.get("source", ""),
        articles=[article_from_dict(a) for a in data.get("articles", [])],
    )


def save_json(data: Any, path: str) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_json(path: str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_puzzle(puzzle: Puzzle, path: str) -> None:
    save_json(puzzle_to_dict(puzzle), path)


def load_puzzle(path: str) -> Puzzle:
    return puzzle_from_dict(load_json(path))


def save_corpus(corpus: NewsCorpus, path: str) -> None:
    save_json(corpus_to_dict(corpus), path)


def load_corpus(path: str) -> NewsCorpus:
    return corpus_from_dict(load_json(path))
