"""News layer: dated corpus fetching, caching, digest and reading-pack views."""

from __future__ import annotations

from typing import Protocol

from .types import NewsCorpus, Persona, ReadingPack

TOPICS = ("sports", "entertainment", "current_affairs")


class NewsSource(Protocol):
    def fetch_day(self, date: str) -> NewsCorpus:
        """Fetch all articles published on `date`."""
        ...


class NewsStore:
    """JSON cache for one corpus per date under cache_dir/<date>.json."""

    def __init__(self, cache_dir: str = "data/news") -> None:
        self.cache_dir = cache_dir

    def path_for(self, date: str) -> str:
        raise NotImplementedError("TODO: join cache_dir and <date>.json")

    def has(self, date: str) -> bool:
        raise NotImplementedError("TODO")

    def load(self, date: str) -> NewsCorpus:
        raise NotImplementedError("TODO: read and deserialize NewsCorpus")

    def save(self, corpus: NewsCorpus) -> None:
        raise NotImplementedError("TODO: serialize and write NewsCorpus")


def fetch_news(date: str, cache_dir: str = "data/news") -> NewsCorpus:
    """Fetch one day's news from the chosen dated source and cache it."""
    raise NotImplementedError("TODO: implement dated news fetch")


def load_news(date: str, cache_dir: str = "data/news") -> NewsCorpus:
    """Load a cached day of news."""
    raise NotImplementedError("TODO: load from NewsStore")


def build_creator_digest(corpus: NewsCorpus, max_body_chars: int = 900) -> str:
    """News text shown to the creator: headline, metadata and truncated body."""
    raise NotImplementedError("TODO")


def build_reading_pack(corpus: NewsCorpus, persona: Persona) -> ReadingPack:
    """Player view: full text for favorite topics, headline only otherwise."""
    raise NotImplementedError("TODO")
