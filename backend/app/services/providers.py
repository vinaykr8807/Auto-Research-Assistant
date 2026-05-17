import asyncio
import html
import logging
import re
from abc import ABC, abstractmethod
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import httpx

from app.core.config import settings
from app.models.schemas import Paper

logger = logging.getLogger(__name__)

BLOCKED_EVIDENCE_DOMAINS = {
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


class ResearchProvider(ABC):
    name: str

    @abstractmethod
    async def search(self, topic: str, limit: int) -> list[Paper]:
        raise NotImplementedError


def _safe_year(value: Any) -> int | None:
    try:
        if value is None:
            return None
        text = str(value)
        arxiv_match = re.search(r"\b(?:arxiv:)?([0-9]{2})(0[1-9]|1[0-2])\.\d{4,5}", text, flags=re.IGNORECASE)
        if arxiv_match:
            return 2000 + int(arxiv_match.group(1))
        year_match = re.search(r"\b(19\d{2}|20\d{2})\b", text)
        if year_match:
            return int(year_match.group(1))
        return int(text[:4])
    except (TypeError, ValueError):
        return None


def _safe_int(value: Any) -> int | None:
    try:
        if value is None:
            return None
        if isinstance(value, dict):
            value = value.get("value") or value.get("count") or value.get("total")
        return int(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _authors(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if item]
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return [str(value)]


def _clean_html(value: str | None) -> str:
    if not value:
        return ""
    value = re.sub(r"<[^>]+>", " ", value)
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def _duckduckgo_link(value: str | None) -> str | None:
    if not value:
        return None
    value = html.unescape(value)
    parsed = urlparse(value)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        target = parse_qs(parsed.query).get("uddg", [None])[0]
        return unquote(target) if target else value
    return value


def _host(value: str | None) -> str:
    if not value:
        return ""
    try:
        return urlparse(value).hostname or ""
    except Exception:
        return ""


def _is_blocked_domain(value: str | None) -> bool:
    host = _host(value).lower().removeprefix("www.")
    return any(host == domain or host.endswith(f".{domain}") for domain in BLOCKED_EVIDENCE_DOMAINS)


def _looks_research_like(title: str, snippet: str, url: str | None) -> bool:
    text = f"{title} {snippet} {url or ''}".lower()
    if _is_blocked_domain(url):
        return False
    bad_terms = ["posted on", "sign in", "login", "profile", "jobs", "newsletter", *ENTERTAINMENT_TERMS]
    if any(term in text for term in bad_terms):
        return False
    good_terms = [
        "paper", "research", "study", "survey", "review", "journal", "conference",
        "arxiv", "doi", "pdf", "nature", "springer", "ieee", "acm", "pubmed",
        "sciencedirect", "mdpi", "frontiers", "plos", "sage", "wiley",
    ]
    return any(term in text for term in good_terms)


def _research_query(topic: str) -> str:
    normalized = topic.strip().lower()
    if normalized in {"transformer", "transformers"}:
        return (
            "transformer neural network architecture self-attention deep learning "
            "large language models survey paper benchmark -movie -film -franchise -toy"
        )
    return f"{topic} research paper abstract latest evidence"


class DuckDuckGoProvider(ResearchProvider):
    name = "duckduckgo"
    url = "https://duckduckgo.com/html/"

    async def search(self, topic: str, limit: int) -> list[Paper]:
        query = _research_query(topic)
        headers = {
            "User-Agent": "Mozilla/5.0 AutoResearchAssistant/1.0",
            "Accept": "text/html,application/xhtml+xml",
        }
        try:
            async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
                response = await client.get(self.url, params={"q": query}, headers=headers)
                response.raise_for_status()
        except Exception as exc:  # pragma: no cover - external provider failures
            logger.warning("DuckDuckGo search failed: %s", exc)
            return []

        blocks = re.findall(
            r'<div class="result results_links.*?</div>\s*</div>',
            response.text,
            flags=re.DOTALL,
        )
        papers: list[Paper] = []
        for block in blocks[:limit]:
            link_match = re.search(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.DOTALL)
            if not link_match:
                continue
            snippet_match = re.search(r'<a[^>]+class="result__snippet"[^>]*>(.*?)</a>', block, re.DOTALL)
            url = _duckduckgo_link(link_match.group(1))
            title = _clean_html(link_match.group(2)) or "Untitled source"
            snippet = _clean_html(snippet_match.group(1) if snippet_match else "")
            if not _looks_research_like(title, snippet, url):
                continue
            papers.append(
                Paper(
                    title=title,
                    abstract=snippet or None,
                    description=snippet or None,
                    url=url,
                    source=self.name,
                    metadata={"provider": self.name, "query": query},
                )
            )
        return papers


class SerperProvider(ResearchProvider):
    name = "serper"
    url = "https://google.serper.dev/scholar"

    async def search(self, topic: str, limit: int) -> list[Paper]:
        if not settings.serper_api_key:
            logger.info("Skipping Serper: missing SERPER_API_KEY")
            return []

        payload = {"q": _research_query(topic), "num": limit}
        headers = {"X-API-KEY": settings.serper_api_key, "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(self.url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()

        papers: list[Paper] = []
        for item in data.get("organic", [])[:limit]:
            papers.append(
                Paper(
                    title=item.get("title") or "Untitled paper",
                    authors=_authors(item.get("authors")),
                    abstract=item.get("snippet"),
                    description=item.get("snippet"),
                    year=_safe_year(item.get("year") or item.get("publicationInfo")),
                    url=item.get("link"),
                    source=self.name,
                    citation_count=_safe_int(item.get("citedBy")),
                    metadata=item,
                )
            )
        return papers


class TavilyProvider(ResearchProvider):
    name = "tavily"

    async def search(self, topic: str, limit: int) -> list[Paper]:
        if not settings.effective_tavily_api_key:
            logger.info("Skipping Tavily: missing TAVILY_API_KEY")
            return []

        try:
            from tavily import TavilyClient
        except ImportError:
            logger.warning("Skipping Tavily: tavily-python is not installed")
            return []

        def _run() -> list[Paper]:
            client = TavilyClient(api_key=settings.effective_tavily_api_key)
            result = client.search(
                query=_research_query(topic),
                search_depth="advanced",
                max_results=limit,
                include_answer=False,
                include_raw_content=True,
            )
            papers: list[Paper] = []
            for item in result.get("results", [])[:limit]:
                content = item.get("raw_content") or item.get("content")
                papers.append(
                    Paper(
                        title=item.get("title") or "Untitled source",
                        abstract=item.get("content"),
                        description=item.get("content"),
                        url=item.get("url"),
                        source=self.name,
                        full_text=content,
                        metadata=item,
                    )
                )
            return papers

        return await asyncio.to_thread(_run)


class ScholarlyProvider(ResearchProvider):
    name = "scholarly"

    async def search(self, topic: str, limit: int) -> list[Paper]:
        if not settings.scholarly_enabled:
            return []
        try:
            from scholarly import scholarly
        except ImportError:
            logger.warning("Skipping scholarly: package is not installed")
            return []

        def _run() -> list[Paper]:
            results = scholarly.search_pubs(topic)
            papers: list[Paper] = []
            for _ in range(limit):
                try:
                    item = next(results)
                except StopIteration:
                    break
                bib = item.get("bib", {})
                papers.append(
                    Paper(
                        title=bib.get("title") or "Untitled paper",
                        authors=_authors(bib.get("author")),
                        abstract=bib.get("abstract"),
                        description=bib.get("abstract"),
                        year=_safe_year(bib.get("pub_year")),
                        url=item.get("pub_url"),
                        source=self.name,
                        citation_count=_safe_int(item.get("num_citations")),
                        metadata=item,
                    )
                )
            return papers

        return await asyncio.to_thread(_run)


class FindPapersProvider(ResearchProvider):
    name = "findpapers"

    async def search(self, topic: str, limit: int) -> list[Paper]:
        if not settings.findpapers_enabled:
            return []
        try:
            import findpapers  # type: ignore
        except ImportError:
            logger.warning("Skipping findpapers: package is not installed")
            return []

        def _run() -> list[Paper]:
            if not hasattr(findpapers, "search"):
                return []
            results = findpapers.search(topic, limit=limit)
            papers: list[Paper] = []
            for item in list(results)[:limit]:
                data = item if isinstance(item, dict) else {}
                title = getattr(item, "title", None) or data.get("title", "Untitled paper")
                papers.append(
                    Paper(
                        title=title,
                        authors=_authors(getattr(item, "authors", None) or data.get("authors")),
                        abstract=getattr(item, "abstract", None) or data.get("abstract"),
                        description=getattr(item, "abstract", None) or data.get("abstract"),
                        year=_safe_year(getattr(item, "year", None) or data.get("year")),
                        url=getattr(item, "url", None) or data.get("url"),
                        pdf_url=getattr(item, "pdf_url", None) or data.get("pdf_url"),
                        source=self.name,
                        metadata=data,
                    )
                )
            return papers

        return await asyncio.to_thread(_run)


class LitStudyProvider(ResearchProvider):
    name = "litstudy"

    async def search(self, topic: str, limit: int) -> list[Paper]:
        if not settings.litstudy_enabled:
            return []
        try:
            import litstudy  # type: ignore
        except ImportError:
            logger.warning("Skipping litstudy: package is not installed")
            return []

        def _run() -> list[Paper]:
            papers: list[Paper] = []
            searchers = [
                getattr(litstudy, "search_crossref", None),
                getattr(litstudy, "search_arxiv", None),
                getattr(litstudy, "search_pubmed", None),
            ]
            for searcher in [item for item in searchers if item]:
                try:
                    docs = searcher(topic, limit=limit)
                except Exception as exc:  # pragma: no cover - provider-specific network failures
                    logger.warning("litstudy searcher failed: %s", exc)
                    continue
                for doc in list(docs)[:limit]:
                    papers.append(
                        Paper(
                            title=getattr(doc, "title", None) or "Untitled paper",
                            authors=_authors(getattr(doc, "authors", None)),
                            abstract=getattr(doc, "abstract", None),
                            description=getattr(doc, "abstract", None),
                            year=_safe_year(getattr(doc, "publication_year", None)),
                            url=getattr(doc, "url", None),
                            source=self.name,
                            metadata={"provider": self.name},
                        )
                    )
                    if len(papers) >= limit:
                        return papers
            return papers

        return await asyncio.to_thread(_run)


class PyPaperBotProvider(ResearchProvider):
    name = "pypaperbot"

    async def search(self, topic: str, limit: int) -> list[Paper]:
        if not settings.pypaperbot_enabled:
            return []
        logger.info("PyPaperBot is configured as a download provider; direct metadata search is disabled")
        return []


class PybliometricsProvider(ResearchProvider):
    name = "pybliometrics"

    async def search(self, topic: str, limit: int) -> list[Paper]:
        if not settings.pybliometrics_enabled:
            return []
        try:
            from pybliometrics.scopus import ScopusSearch
        except ImportError:
            logger.warning("Skipping pybliometrics: package is not installed")
            return []

        def _run() -> list[Paper]:
            search = ScopusSearch(f"TITLE-ABS-KEY({topic})", refresh=True)
            papers: list[Paper] = []
            for item in (search.results or [])[:limit]:
                papers.append(
                    Paper(
                        title=getattr(item, "title", None) or "Untitled paper",
                        authors=_authors(getattr(item, "author_names", None)),
                        abstract=getattr(item, "description", None),
                        description=getattr(item, "description", None),
                        year=_safe_year(getattr(item, "coverDate", None)),
                        url=getattr(item, "doi", None),
                        source=self.name,
                        citation_count=_safe_int(getattr(item, "citedby_count", None)),
                        metadata={"eid": getattr(item, "eid", None), "doi": getattr(item, "doi", None)},
                    )
                )
            return papers

        return await asyncio.to_thread(_run)


def default_providers() -> list[ResearchProvider]:
    return [
        DuckDuckGoProvider(),
        SerperProvider(),
        TavilyProvider(),
        ScholarlyProvider(),
        FindPapersProvider(),
        LitStudyProvider(),
        PyPaperBotProvider(),
        PybliometricsProvider(),
    ]
