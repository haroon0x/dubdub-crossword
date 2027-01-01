"""News layer: date-filtered Google News RSS discovery, article fetch, cache.

Pulls one day's articles for three topic buckets, keeps only stories whose
India-time published date matches the requested day, resolves the Google News
redirect to the publisher URL, extracts article text, and caches the corpus as
data/news/<date>.json.
"""

from __future__ import annotations

import datetime as dt
import email.utils
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from typing import Protocol
from zoneinfo import ZoneInfo

from .config import PERSONA_SPECS, PUZZLE_TOPICS
from .io import corpus_from_dict, corpus_to_dict
from .types import Article, NewsCorpus, Persona, ReadingPack, Topic

IST = ZoneInfo("Asia/Kolkata")
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
TOPICS = PUZZLE_TOPICS

# Single-keyword queries work much better than OR groups with Google News RSS.
QUERY_TERMS: dict[str, list[str]] = {
    "sports": ["cricket", "football", "tennis", "sports", "IPL", "FIFA", "hockey", "badminton", "Olympics"],
    "entertainment": ["Bollywood", "film", "movie", "music", "singer", "actor", "box office", "OTT", "celebrity"],
    "current_affairs": ["politics", "economy", "business", "technology", "parliament", "stock market", "startup", "AI", "election"],
}

PREFERRED_OUTLETS = {
    "BBC", "BBC Sport", "The Guardian", "The Hindu", "The Indian Express", "NDTV", "Hindustan Times",
    "ESPN", "ESPNcricinfo", "Al Jazeera", "The Associated Press", "Reuters", "DW", "The Telegraph",
    "The Times of India", "Mint", "LiveMint", "Business Standard", "The Economic Times", "Firstpost",
    "WION", "CNBC", "TechCrunch", "The Verge", "Variety", "The Hollywood Reporter", "Billboard",
    "Rolling Stone", "Eurosport", "Sky Sports", "Formula 1", "NBA", "ICC", "BCCI", "PTI",
}

MAX_BODY_CHARS = 6000
MIN_BODY_CHARS = 400


class NewsSource(Protocol):
    def fetch_day(self, date: str) -> NewsCorpus:
        ...


def _get(url: str, *, timeout: float = 15.0, retries: int = 1, data: bytes | None = None, headers: dict | None = None) -> bytes:
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT, **(headers or {})})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read(2_000_000)
        except Exception as exc:  # noqa: BLE001
            last = exc
            if attempt < retries:
                time.sleep(1.0 * (attempt + 1))
    raise RuntimeError(f"GET failed {url}: {last}")


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


class _ParagraphExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "header", "footer", "aside", "form", "figure", "iframe", "template"}
    BLOCK = {"p", "h2", "h3", "blockquote", "li"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip_depth = 0
        self.in_article = 0
        self.capture_depth = 0
        self.buf: list[str] = []
        self.paragraphs: list[str] = []
        self.article_paragraphs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.SKIP:
            self.skip_depth += 1
            return
        if self.skip_depth:
            return
        if tag == "article":
            self.in_article += 1
        if tag in self.BLOCK:
            self.capture_depth += 1
            self.buf = []

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP:
            self.skip_depth = max(0, self.skip_depth - 1)
            return
        if self.skip_depth:
            return
        if tag in self.BLOCK and self.capture_depth:
            self.capture_depth -= 1
            text = _clean(" ".join(self.buf))
            if len(text) >= 35:
                self.paragraphs.append(text)
                if self.in_article:
                    self.article_paragraphs.append(text)
            self.buf = []
        if tag == "article":
            self.in_article = max(0, self.in_article - 1)

    def handle_data(self, data: str) -> None:
        if self.capture_depth and not self.skip_depth:
            self.buf.append(data)


def extract_article_text(page: str) -> str:
    """Return readable article text from HTML, or an empty string."""
    for match in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', page, re.S | re.I):
        try:
            data = json.loads(match.group(1).strip())
        except Exception:  # noqa: BLE001
            continue
        stack = [data]
        while stack:
            item = stack.pop()
            if isinstance(item, list):
                stack.extend(item)
            elif isinstance(item, dict):
                body = item.get("articleBody")
                if isinstance(body, str) and len(_clean(body)) >= MIN_BODY_CHARS:
                    return _clean(body)[:MAX_BODY_CHARS]
                stack.extend(item.values())

    parser = _ParagraphExtractor()
    try:
        parser.feed(page)
    except Exception:  # noqa: BLE001
        pass
    source = parser.article_paragraphs if sum(len(x) for x in parser.article_paragraphs) >= MIN_BODY_CHARS else parser.paragraphs
    seen: set[str] = set()
    chosen: list[str] = []
    for para in source:
        if para not in seen:
            seen.add(para)
            chosen.append(para)
    return "\n\n".join(chosen)[:MAX_BODY_CHARS]


def parse_rss(xml_bytes: bytes) -> list[dict]:
    """Parse Google News RSS items with their India-time publication timestamp."""
    root = ET.fromstring(xml_bytes)
    items: list[dict] = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        src = item.find("source")
        outlet = (src.text or "").strip() if src is not None else ""
        if not (title and link and pub):
            continue
        try:
            published = email.utils.parsedate_to_datetime(pub)
        except Exception:  # noqa: BLE001
            continue
        if published.tzinfo is None:
            published = published.replace(tzinfo=dt.timezone.utc)
        items.append({
            "title": title,
            "link": link,
            "outlet": outlet,
            "published_ist": published.astimezone(IST),
        })
    return items


def google_news_search(query: str, date: str, *, edition: str = "IN") -> list[dict]:
    """Query Google News RSS for one keyword around a date. Filter by date yourself."""
    day = dt.date.fromisoformat(date)
    q = f"{query} after:{(day - dt.timedelta(days=1)).isoformat()} before:{(day + dt.timedelta(days=2)).isoformat()}"
    if edition == "US":
        params = {"q": q, "hl": "en-US", "gl": "US", "ceid": "US:en"}
    else:
        params = {"q": q, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"}
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(params)
    try:
        return parse_rss(_get(url, timeout=20))
    except Exception:  # noqa: BLE001
        return []


def decode_google_news_link(link: str) -> str:
    """Resolve a news.google.com/rss/articles/... link to the publisher URL."""
    if "/articles/" not in link:
        return link
    try:
        page = _get(link, timeout=15).decode("utf-8", "ignore")
    except Exception:  # noqa: BLE001
        return ""
    ts = re.search(r'data-n-a-ts="([^"]+)"', page)
    sg = re.search(r'data-n-a-sg="([^"]+)"', page)
    if not ts or not sg:
        return ""
    article_id = link.split("/articles/")[1].split("?")[0]
    inner = (
        '["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],'
        f'"X","X",1,[1,1,1],1,1,null,0,0,null,0],"{article_id}",{ts.group(1)},"{sg.group(1)}"]'
    )
    payload = "f.req=" + urllib.parse.quote(json.dumps([[["Fbv4je", inner]]]))
    try:
        raw = _get(
            "https://news.google.com/_/DotsSplashUi/data/batchexecute",
            timeout=15,
            data=payload.encode(),
            headers={"content-type": "application/x-www-form-urlencoded;charset=UTF-8"},
        ).decode("utf-8", "ignore")
        parsed = json.loads(raw.split("\n\n", 1)[1])
        for item in parsed:
            if isinstance(item, list) and len(item) > 2 and item[0] == "wrb.fr" and item[1] == "Fbv4je":
                url = json.loads(item[2])[1]
                return url if isinstance(url, str) else ""
    except Exception:  # noqa: BLE001
        pass
    return ""


class NewsStore:
    """JSON cache for one corpus per date under cache_dir/<date>.json."""

    def __init__(self, cache_dir: str = "data/news") -> None:
        self.cache_dir = cache_dir

    def path_for(self, date: str) -> str:
        return str(Path(self.cache_dir) / f"{date}.json")

    def has(self, date: str) -> bool:
        return Path(self.path_for(date)).exists()

    def load(self, date: str) -> NewsCorpus:
        return corpus_from_dict(json.loads(Path(self.path_for(date)).read_text(encoding="utf-8")))

    def save(self, corpus: NewsCorpus) -> None:
        path = Path(self.path_for(corpus.news_date))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(corpus_to_dict(corpus), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _clean_title(title: str, outlet: str) -> str:
    text = _clean(title)
    suffix = " - " + outlet
    return text[: -len(suffix)].strip() if outlet and text.endswith(suffix) else text


def fetch_news(
    date: str,
    cache_dir: str = "data/news",
    *,
    per_topic: int = 8,
    max_per_outlet: int = 2,
    force: bool = False,
    verbose: bool = True,
) -> NewsCorpus:
    """Fetch, filter, cache and return one day's news corpus."""
    store = NewsStore(cache_dir)
    if store.has(date) and not force:
        return store.load(date)

    day = dt.date.fromisoformat(date)
    articles: list[Article] = []
    used_titles: set[str] = set()
    used_urls: set[str] = set()

    for topic in TOPICS:
        candidates: list[dict] = []
        seen_links: set[str] = set()
        queries = [(kw, "IN") for kw in QUERY_TERMS[topic]] + [(kw, "US") for kw in QUERY_TERMS[topic][:4]]
        for keyword, edition in queries:
            for item in google_news_search(keyword, date, edition=edition):
                if item["published_ist"].date() != day or item["link"] in seen_links:
                    continue
                seen_links.add(item["link"])
                outlet = item["outlet"]
                title = _clean_title(item["title"], outlet)
                norm = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
                if not norm or norm in used_titles:
                    continue
                candidates.append({
                    "title": title,
                    "norm": norm,
                    "link": item["link"],
                    "outlet": outlet,
                    "published_at": item["published_ist"].isoformat(),
                    "preferred": outlet in PREFERRED_OUTLETS,
                })

        preferred = [c for c in candidates if c["preferred"]]
        by_outlet: dict[str, list[dict]] = {}
        for cand in preferred:
            by_outlet.setdefault(cand["outlet"], []).append(cand)
        ordered: list[dict] = []
        while any(by_outlet.values()):
            for outlet in list(by_outlet):
                if by_outlet[outlet]:
                    ordered.append(by_outlet[outlet].pop(0))
        ordered.extend(c for c in candidates if not c["preferred"])

        if verbose:
            print(f"  [{date}] {topic}: {len(candidates)} dated candidates ({len(preferred)} preferred)", flush=True)

        kept = 0
        outlet_counts: dict[str, int] = {}
        attempts = 0
        for cand in ordered:
            if kept >= per_topic or attempts >= per_topic * 4:
                break
            if outlet_counts.get(cand["outlet"], 0) >= max_per_outlet:
                continue
            attempts += 1
            try:
                url = decode_google_news_link(cand["link"])
                if not url.startswith("http") or url in used_urls:
                    continue
                page = _get(url, timeout=10, retries=1).decode("utf-8", "ignore")
                body = extract_article_text(page)
            except Exception:  # noqa: BLE001
                continue
            if len(body) < MIN_BODY_CHARS:
                continue
            used_titles.add(cand["norm"])
            used_urls.add(url)
            outlet_counts[cand["outlet"]] = outlet_counts.get(cand["outlet"], 0) + 1
            articles.append(Article(
                id=f"a{len(articles) + 1:02d}",
                title=cand["title"],
                url=url,
                outlet=cand["outlet"],
                published_date=date,
                published_at=cand["published_at"],
                topic=Topic(topic),
                body=body,
            ))
            kept += 1
            if verbose:
                print(f"    + {topic}: {cand['title'][:70]} ({cand['outlet']}, {len(body)} chars)", flush=True)

    corpus = NewsCorpus(
        news_date=date,
        articles=articles,
        source="Google News RSS (date filtered) with publisher pages",
    )
    store.save(corpus)
    return corpus


def load_news(date: str, cache_dir: str = "data/news") -> NewsCorpus:
    """Load a cached day of news."""
    return NewsStore(cache_dir).load(date)


def build_creator_digest(corpus: NewsCorpus, max_body_chars: int = 900) -> str:
    """News text shown to the creator: headline, metadata and truncated body."""
    lines = [f"NEWS DATE: {corpus.news_date}"]
    for a in corpus.articles:
        body = a.body[:max_body_chars].replace("\n", " ")
        lines.append(f"[{a.id}] topic={a.topic.value} | {a.outlet} | {a.title} | {a.url}")
        lines.append(f"TEXT: {body}")
    return "\n".join(lines)


def build_reading_pack(corpus: NewsCorpus, persona: Persona) -> ReadingPack:
    """Player view: full text for favorite topics, headline only otherwise."""
    spec = PERSONA_SPECS[persona]
    lines = [f"NEWS DATE: {corpus.news_date}"]
    for a in corpus.articles:
        lines.append(f"[{a.id}] {a.topic.value.upper()} | {a.outlet} | HEADLINE: {a.title}")
        if a.topic in spec.favorite_topics:
            lines.append("FULL ARTICLE: " + a.body.replace("\n", " "))
        else:
            lines.append("(Headline only. You did not read this article.)")
    return ReadingPack(news_date=corpus.news_date, persona=persona, text="\n".join(lines))


def reading_pack_text(corpus: NewsCorpus, persona: Persona) -> str:
    return build_reading_pack(corpus, persona).text


if __name__ == "__main__":
    import sys

    for d in sys.argv[1:]:
        c = fetch_news(d, force=True)
        counts = {t: sum(1 for a in c.articles if a.topic.value == t) for t in TOPICS}
        print(d, len(c.articles), "articles", counts)
