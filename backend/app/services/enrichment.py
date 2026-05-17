import asyncio
import html
import logging
import re
from urllib.parse import parse_qs, unquote, urlparse

import httpx

from app.core.config import settings
from app.models.schemas import Paper

logger = logging.getLogger(__name__)

BLOCKED_FETCH_DOMAINS = {
    "linkedin.com",
    "facebook.com",
    "twitter.com",
    "x.com",
    "reddit.com",
    "youtube.com",
    "instagram.com",
    "pinterest.com",
    "medium.com",
    "wikipedia.org",
    "wikimedia.org",
    "imdb.com",
    "rottentomatoes.com",
    "fandom.com",
}

ENTERTAINMENT_TERMS = {
    "film series", "box office", "movie", "movies", "cast", "franchise",
    "revenge of the fallen", "dark of the moon", "age of extinction",
    "optimus prime", "bumblebee", "decepticon", "autobot",
}


class TavilyEnrichmentService:
    async def enrich_many(self, papers: list[Paper]) -> list[Paper]:
        if not settings.tinyfish_api_key and not settings.effective_tavily_api_key:
            return papers

        tasks = [self.enrich(paper) for paper in papers]
        return await asyncio.gather(*tasks)

    async def enrich(self, paper: Paper) -> Paper:
        # Skip if already has substantial full text (PDF download already succeeded)
        if paper.full_text and len(paper.full_text.strip()) > 500:
            return paper
        if paper.url:
            extracted = await self._extract_url(paper.url)
            if extracted and len(extracted.strip()) > 300:
                paper.full_text = extracted
                return paper
        search_text = await self._search_text(paper.title)
        if search_text and len(search_text.strip()) > 200:
            paper.full_text = search_text
        return paper

    async def topic_signals(self, topic: str) -> list[dict]:
        tasks = [
            self._duckduckgo_topic_signals(topic),
            self._serper_topic_signals(topic),
            self._tavily_topic_signals(topic),
        ]
        results = await asyncio.gather(*tasks)
        signals: list[dict] = []
        seen: set[str] = set()
        for group in results:
            for item in group:
                key = (item.get("url") or item.get("title") or "").lower()
                if not key or key in seen:
                    continue
                seen.add(key)
                signals.append(item)
        signals = signals[:10]
        await self._hydrate_signal_snippets(signals)
        return signals[:8]

    async def _duckduckgo_topic_signals(self, topic: str) -> list[dict]:
        query = self._web_prompt(topic)
        headers = {
            "User-Agent": "Mozilla/5.0 AutoResearchAssistant/1.0",
            "Accept": "text/html,application/xhtml+xml",
        }
        try:
            async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
                response = await client.get("https://duckduckgo.com/html/", params={"q": query}, headers=headers)
                response.raise_for_status()
        except Exception as exc:  # pragma: no cover - external provider failures
            logger.warning("DuckDuckGo signal search failed: %s", exc)
            return []

        blocks = re.findall(
            r'<div class="result results_links.*?</div>\s*</div>',
            response.text,
            flags=re.DOTALL,
        )
        signals: list[dict] = []
        for block in blocks[:5]:
            link_match = re.search(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.DOTALL)
            if not link_match:
                continue
            snippet_match = re.search(r'<a[^>]+class="result__snippet"[^>]*>(.*?)</a>', block, re.DOTALL)
            signals.append(
                {
                    "source": "duckduckgo",
                    "title": self._clean_html(link_match.group(2)) or "Untitled source",
                    "url": self._duckduckgo_link(link_match.group(1)),
                    "snippet": self._clean_html(snippet_match.group(1) if snippet_match else ""),
                }
            )
        return [item for item in signals if self._is_allowed_signal(item)]

    async def _tavily_topic_signals(self, topic: str) -> list[dict]:
        if not settings.effective_tavily_api_key:
            return []
        payload = {
            "query": f"{topic} latest statistics trends impact real world examples",
            "search_depth": "advanced",
            "max_results": 5,
            "include_raw_content": False,
        }
        data = await self._post_json("https://api.tavily.com/search", payload)
        if not data:
            return []
        return [
            {
                "source": "tavily",
                "title": item.get("title") or "Untitled source",
                "url": item.get("url"),
                "snippet": item.get("content") or "",
            }
            for item in data.get("results", [])
        ]

    async def _serper_topic_signals(self, topic: str) -> list[dict]:
        if not settings.serper_api_key:
            return []
        payload = {"q": self._web_prompt(topic), "num": 5}
        headers = {"X-API-KEY": settings.serper_api_key, "Content-Type": "application/json"}
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post("https://google.serper.dev/search", json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
        except Exception as exc:  # pragma: no cover - external provider failures
            logger.warning("Serper signal search failed: %s", exc)
            return []
        return [
            {
                "source": "serper",
                "title": item.get("title") or "Untitled source",
                "url": item.get("link"),
                "snippet": item.get("snippet") or "",
            }
            for item in data.get("organic", [])
            if self._is_allowed_signal({"url": item.get("link"), "title": item.get("title"), "snippet": item.get("snippet")})
        ]

    async def _extract_url(self, url: str) -> str | None:
        if self._is_blocked_url(url):
            return None
        tinyfish = await self._tinyfish_fetch(url)
        if tinyfish:
            return tinyfish
        payload = {"urls": [url], "extract_depth": "advanced"}
        return await self._post_tavily("https://api.tavily.com/extract", payload, "raw_content")

    async def _search_text(self, query: str) -> str | None:
        urls = await self._search_urls(query)
        fetched = await self._tinyfish_fetch_many(urls[:3])
        if fetched:
            return fetched[:12000]

        payload = {
            "query": f"{query} abstract research paper",
            "search_depth": "advanced",
            "max_results": 3,
            "include_raw_content": True,
        }
        data = await self._post_json("https://api.tavily.com/search", payload)
        if not data:
            return None
        chunks = [
            item.get("raw_content") or item.get("content") or ""
            for item in data.get("results", [])
        ]
        text = "\n\n".join(chunk for chunk in chunks if chunk)
        return text[:12000] if text else None

    async def _search_urls(self, query: str) -> list[str]:
        results = await asyncio.gather(
            self._duckduckgo_topic_signals(f"{query} research paper abstract"),
            self._serper_topic_signals(f"{query} research paper abstract"),
        )
        urls: list[str] = []
        seen: set[str] = set()
        for group in results:
            for item in group:
                url = item.get("url")
                if not url or url in seen:
                    continue
                seen.add(url)
                urls.append(url)
        return urls

    async def _hydrate_signal_snippets(self, signals: list[dict]) -> None:
        missing = [item for item in signals if item.get("url") and len(item.get("snippet") or "") < 120]
        if not missing:
            return
        fetched = await self._tinyfish_fetch_pages([item["url"] for item in missing[:3]])
        by_url = {item.get("url"): item for item in fetched}
        for signal in missing:
            page = by_url.get(signal.get("url"))
            text = page.get("text") if page else None
            if text:
                signal["snippet"] = text[:500]
                signal["fetched_by"] = "tinyfish"

    async def _tinyfish_fetch(self, url: str) -> str | None:
        pages = await self._tinyfish_fetch_pages([url])
        if not pages:
            return None
        text = pages[0].get("text")
        return text[:12000] if isinstance(text, str) and text.strip() else None

    async def _tinyfish_fetch_many(self, urls: list[str]) -> str | None:
        pages = await self._tinyfish_fetch_pages(urls)
        chunks = [
            f"Title: {page.get('title') or 'Untitled source'}\nURL: {page.get('url')}\n{page.get('text')}"
            for page in pages
            if isinstance(page.get("text"), str) and page.get("text")
        ]
        return "\n\n---\n\n".join(chunks) if chunks else None

    async def _tinyfish_fetch_pages(self, urls: list[str]) -> list[dict]:
        if not settings.tinyfish_api_key or not urls:
            return []
        urls = [url for url in urls if not self._is_blocked_url(url)]
        if not urls:
            return []
        payload = {
            "urls": urls[:10],
            "format": "markdown",
            "links": False,
            "image_links": False,
        }
        headers = {"X-API-Key": settings.tinyfish_api_key, "Content-Type": "application/json"}
        try:
            async with httpx.AsyncClient(timeout=150) as client:
                response = await client.post("https://api.fetch.tinyfish.ai", json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
        except Exception as exc:  # pragma: no cover - external API failures
            logger.warning("TinyFish fetch failed: %s", exc)
            return []
        return [
            page
            for page in data.get("results", [])
            if isinstance(page.get("text"), str) and page.get("text").strip()
        ]

    async def _post_tavily(self, url: str, payload: dict, key: str) -> str | None:
        data = await self._post_json(url, payload)
        if not data:
            return None
        results = data.get("results") or []
        if not results:
            return None
        value = results[0].get(key) or results[0].get("content")
        return value[:12000] if value else None

    async def _post_json(self, url: str, payload: dict) -> dict | None:
        if not settings.effective_tavily_api_key:
            return None
        payload = {**payload, "api_key": settings.effective_tavily_api_key}
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(url, json=payload)
                response.raise_for_status()
                return response.json()
        except Exception as exc:  # pragma: no cover - external API failures
            logger.warning("Tavily enrichment failed: %s", exc)
            return None

    def _web_prompt(self, topic: str) -> str:
        normalized = topic.strip().lower()
        if normalized in {"transformer", "transformers"}:
            return (
                "transformer neural network architecture self-attention deep learning "
                "large language models research survey benchmark 2024 2025 2026 "
                "-movie -film -franchise -toy"
            )
        return (
            f"{topic} latest research evidence statistics trends real world examples "
            "papers reports benchmarks 2024 2025 2026"
        )

    def _clean_html(self, value: str | None) -> str:
        if not value:
            return ""
        value = re.sub(r"<[^>]+>", " ", value)
        value = html.unescape(value)
        return re.sub(r"\s+", " ", value).strip()

    def _duckduckgo_link(self, value: str | None) -> str | None:
        if not value:
            return None
        value = html.unescape(value)
        parsed = urlparse(value)
        if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
            target = parse_qs(parsed.query).get("uddg", [None])[0]
            return unquote(target) if target else value
        return value

    def _is_blocked_url(self, url: str | None) -> bool:
        if not url:
            return True
        try:
            host = (urlparse(url).hostname or "").lower().removeprefix("www.")
        except Exception:
            return True
        if any(host == domain or host.endswith(f".{domain}") for domain in BLOCKED_FETCH_DOMAINS):
            return True
        return "trk=public_post" in url or "public_post" in url

    def _is_allowed_signal(self, item: dict) -> bool:
        if self._is_blocked_url(item.get("url")):
            return False
        text = " ".join(str(item.get(key) or "") for key in ("title", "snippet", "url")).lower()
        if any(term in text for term in ENTERTAINMENT_TERMS):
            return False
        return True
