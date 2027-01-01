"""Offline tests for news parsing, reading packs, storage and tracing."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from crossword.news import (  # noqa: E402
    NewsStore,
    build_creator_digest,
    build_reading_pack,
    extract_article_text,
    parse_rss,
)
from crossword.trace import TraceLogger  # noqa: E402
from crossword.types import Article, NewsCorpus, Persona, Topic  # noqa: E402


def _corpus():
    return NewsCorpus(
        news_date="2026-12-30",
        source="test",
        articles=[
            Article("a01", "India win ODI", "https://example.com/a1", "BBC", "2026-12-30", "2026-12-30T10:00:00+05:30", Topic.SPORTS, "Full sport body."),
            Article("a02", "New film opens", "https://example.com/a2", "BBC", "2026-12-30", "2026-12-30T11:00:00+05:30", Topic.ENTERTAINMENT, "Full film body."),
            Article("a03", "Budget passes", "https://example.com/a3", "The Hindu", "2026-12-30", "2026-12-30T12:00:00+05:30", Topic.CURRENT_AFFAIRS, "Full budget body."),
        ],
    )


def test_reading_pack_full_text_only_for_favorite_topic():
    pack = build_reading_pack(_corpus(), Persona.SPORTS_FAN)
    assert "Full sport body." in pack.text
    assert "Full film body." not in pack.text
    assert "Full budget body." not in pack.text
    assert "India win ODI" in pack.text and "New film opens" in pack.text
    ent = build_reading_pack(_corpus(), Persona.ENTERTAINMENT_FAN)
    assert "Full film body." in ent.text and "Full sport body." not in ent.text
    ca = build_reading_pack(_corpus(), Persona.CURRENT_AFFAIRS_FAN)
    assert "Full budget body." in ca.text and "Full sport body." not in ca.text


def test_creator_digest_contains_articles():
    digest = build_creator_digest(_corpus(), max_body_chars=50)
    assert "NEWS DATE: 2026-12-30" in digest
    assert "[a01]" in digest and "India win ODI" in digest and "Full sport body." in digest


def test_news_store_roundtrip(tmp_path):
    store = NewsStore(str(tmp_path))
    assert not store.has("2026-12-30")
    store.save(_corpus())
    assert store.has("2026-12-30")
    loaded = store.load("2026-12-30")
    assert loaded.news_date == "2026-12-30" and len(loaded.articles) == 3
    assert loaded.articles[1].topic == Topic.ENTERTAINMENT


def test_parse_rss_reads_dates_in_ist():
    xml = b"""<?xml version="1.0"?><rss><channel><item>
    <title>Test story - Example</title>
    <link>https://news.google.com/rss/articles/abc?oc=5</link>
    <pubDate>Wed, 30 Dec 2026 20:30:00 GMT</pubDate>
    <source url="https://example.com">Example</source>
    </item></channel></rss>"""
    items = parse_rss(xml)
    assert len(items) == 1
    assert items[0]["outlet"] == "Example"
    assert items[0]["published_ist"].isoformat().startswith("2026-12-31T02:00:00")


def test_extract_article_text_json_ld_and_paragraphs():
    body = "This is a full article sentence. " * 20
    page = '<html><script type="application/ld+json">' + json.dumps({"@type": "NewsArticle", "articleBody": body}) + "</script></html>"
    assert extract_article_text(page).startswith("This is a full article")
    html_page = "<html><body><article>" + "".join("<p>Paragraph number " + str(i) + " with enough words to be kept in the article body.</p>" for i in range(6)) + "</article></body></html>"
    text = extract_article_text(html_page)
    assert "Paragraph number 0" in text and "Paragraph number 5" in text


def test_trace_logger_writes_jsonl(tmp_path):
    path = tmp_path / "trace.jsonl"
    logger = TraceLogger(str(path))
    logger.llm_call(agent="creator", purpose="creator.candidates", model="m", system="s", prompt="p", response="r", elapsed_s=1.2, usage={"total_tokens": 10})
    logger.event(agent="player", event="play", data={"solved": 5})
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    first = json.loads(lines[0])
    assert first["agent"] == "creator" and first["elapsed_s"] == 1.2 and "ts" in first
    second = json.loads(lines[1])
    assert second["event"] == "play" and second["data"]["solved"] == 5
