import asyncio
import logging
import re
from urllib.parse import urlparse

from app.core.config import settings
from app.models.schemas import Paper
from app.services.providers import ResearchProvider, default_providers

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


def _fingerprint(paper: Paper) -> str:
    key = paper.url or paper.title
    return re.sub(r"[^a-z0-9]+", "", key.lower())


def _paper_score(paper: Paper) -> tuple[int, int, int]:
    if _is_blocked_paper(paper):
        return (-10, -10, -10)
    academic = 1 if _looks_academic(paper) else 0
    has_abstract = 1 if paper.abstract or paper.description else 0
    has_full_text = 1 if paper.full_text else 0
    citations = paper.citation_count or 0
    return academic, has_full_text, has_abstract + min(citations, 100)


def _host(value: str | None) -> str:
    if not value:
        return ""
    try:
        return urlparse(value).hostname or ""
    except Exception:
        return ""


def _is_blocked_paper(paper: Paper) -> bool:
    host = _host(paper.url).lower().removeprefix("www.")
    if any(host == domain or host.endswith(f".{domain}") for domain in BLOCKED_EVIDENCE_DOMAINS):
        return True
    text = f"{paper.title} {paper.description or ''} {paper.abstract or ''}".lower()
    return any(
        term in text
        for term in ["posted on the topic", "sign in to view", "public_post", "trk=public_post", *ENTERTAINMENT_TERMS]
    )


def _looks_academic(paper: Paper) -> bool:
    text = f"{paper.source or ''} {paper.url or ''} {paper.title or ''} {paper.description or ''}".lower()
    return any(
        term in text
        for term in [
            "paper", "research", "study", "survey", "review", "journal", "conference",
            "arxiv", "doi", "pdf", "nature", "springer", "ieee", "acm", "pubmed",
            "sciencedirect", "mdpi", "frontiers", "plos", "sage", "wiley",
        ]
    )


class ParallelResearchCollector:
    def __init__(self, providers: list[ResearchProvider] | None = None) -> None:
        self.providers = providers or default_providers()

    async def collect(self, topic: str, limit: int | None = None) -> list[Paper]:
        max_papers = limit or settings.max_papers
        per_provider_limit = max(max_papers, 5)

        tasks = [
            self._safe_search(provider, topic, per_provider_limit)
            for provider in self.providers
        ]
        provider_results = await asyncio.gather(*tasks)

        merged: dict[str, Paper] = {}
        for papers in provider_results:
            for paper in papers:
                if _is_blocked_paper(paper) or not _looks_academic(paper):
                    continue
                fp = _fingerprint(paper)
                if not fp:
                    continue
                existing = merged.get(fp)
                if not existing or _paper_score(paper) > _paper_score(existing):
                    merged[fp] = paper
                elif existing and paper.source not in existing.source:
                    existing.source = f"{existing.source},{paper.source}"

        ranked = sorted(merged.values(), key=_paper_score, reverse=True)
        return ranked[:max_papers]

    async def _safe_search(
        self, provider: ResearchProvider, topic: str, limit: int
    ) -> list[Paper]:
        try:
            return await provider.search(topic, limit)
        except Exception as exc:  # pragma: no cover - external provider failures are expected
            logger.warning("%s provider failed: %s", provider.name, exc)
            return []
