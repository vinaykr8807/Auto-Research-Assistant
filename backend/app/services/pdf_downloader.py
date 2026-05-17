"""
PDF discovery + download + text extraction pipeline.

Strategy per paper (in order):
1. If paper.url already ends with .pdf → download directly.
2. Try Semantic Scholar API by title to get openAccessPdf.url.
3. Try Unpaywall (no key needed) by DOI from paper metadata.
4. Try arXiv API by title keywords if the paper looks like an arXiv paper.
5. Try a final Tavily extract pass on the best URL found.

Downloaded PDFs are stored at:
  data/topics/<topic_id>-<slug>/pdfs/<slug>.pdf

Parsed full text is stored back into paper.full_text.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
from pathlib import Path
from typing import Optional

import httpx

from app.core.config import settings
from app.models.schemas import Paper
from app.services.evidence import EvidenceStore, _slug  # noqa: WPS450

logger = logging.getLogger(__name__)

_SEMANTIC_SCHOLAR_URL = "https://api.semanticscholar.org/graph/v1/paper/search"
_UNPAYWALL_URL = "https://api.unpaywall.org/v2/{doi}"
_ARXIV_SEARCH_URL = "https://export.arxiv.org/api/query"


def _pdf_dir(topic_id: int, topic: str) -> Path:
    store = EvidenceStore()
    directory = store.topic_dir(topic_id, topic)
    pdf_dir = directory / "pdfs"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    return pdf_dir


def _safe_filename(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug[:60] or hashlib.md5(title.encode()).hexdigest()[:16]


def _extract_doi(paper: Paper) -> Optional[str]:
    """Try to pull a DOI from the paper's URL or metadata."""
    candidates = [paper.url or ""]
    meta = paper.metadata or {}
    candidates.extend([str(meta.get(k) or "") for k in ("doi", "DOI", "externalIds")])
    for text in candidates:
        match = re.search(r"10\.\d{4,}/\S+", text)
        if match:
            doi = match.group(0).rstrip(")")
            return doi
    return None


def _is_pdf_url(url: str) -> bool:
    if not url:
        return False
    lower = url.lower()
    return (
        ".pdf" in lower or 
        "/pdf/" in lower or 
        "arxiv.org/pdf/" in lower or 
        "openaccess" in lower
    )


async def _download_pdf(url: str, dest: Path) -> bool:
    """Download a PDF file to dest. Returns True on success."""
    try:
        async with httpx.AsyncClient(timeout=45, follow_redirects=True) as client:
            response = await client.get(url)
            if response.status_code == 200 and b"%PDF" in response.content[:8]:
                dest.write_bytes(response.content)
                return True
    except Exception as exc:
        logger.debug("PDF download failed for %s: %s", url, exc)
    return False


def _parse_pdf(path: Path) -> str:
    """Extract text from a PDF using PyMuPDF (fitz). Returns empty string if unavailable."""
    try:
        import fitz  # type: ignore  # PyMuPDF

        doc = fitz.open(str(path))
        pages: list[str] = []
        for page in doc:
            text = page.get_text()
            if text.strip():
                pages.append(text.strip())
        doc.close()
        return "\n\n".join(pages)
    except ImportError:
        logger.warning("PyMuPDF (fitz) not installed — cannot parse PDF text. Run: pip install pymupdf")
        return ""
    except Exception as exc:
        logger.warning("PDF parse failed for %s: %s", path, exc)
        return ""


async def _semantic_scholar_pdf_url(title: str) -> Optional[str]:
    """Query Semantic Scholar for the paper and return its open-access PDF URL."""
    params = {
        "query": title,
        "limit": 3,
        "fields": "title,openAccessPdf,externalIds",
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(_SEMANTIC_SCHOLAR_URL, params=params)
            if response.status_code != 200:
                return None
            data = response.json()
        for item in data.get("data", []):
            oa = item.get("openAccessPdf")
            if oa and oa.get("url"):
                return oa["url"]
    except Exception as exc:
        logger.debug("Semantic Scholar lookup failed: %s", exc)
    return None


async def _unpaywall_pdf_url(doi: str) -> Optional[str]:
    """Try Unpaywall (free, no key) to get an open-access PDF URL for a DOI."""
    url = _UNPAYWALL_URL.format(doi=doi)
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(url, params={"email": "research@assistant.local"})
            if response.status_code != 200:
                return None
            data = response.json()
        best = data.get("best_oa_location") or {}
        pdf_url = best.get("url_for_pdf") or best.get("url")
        if pdf_url and "pdf" in pdf_url.lower():
            return pdf_url
        # Try all oa locations
        for loc in data.get("oa_locations", []):
            pdf_url = loc.get("url_for_pdf") or loc.get("url")
            if pdf_url and "pdf" in pdf_url.lower():
                return pdf_url
    except Exception as exc:
        logger.debug("Unpaywall lookup failed for DOI %s: %s", doi, exc)
    return None


async def _arxiv_pdf_url(title: str) -> Optional[str]:
    """Search arXiv for a matching paper and return its PDF URL."""
    # Only bother if the title has 4+ words (avoid false positives)
    if len(title.split()) < 4:
        return None
    # Build the query manually — httpx would encode '+' as '%2B' which breaks arXiv syntax
    words = [re.sub(r"[^a-zA-Z0-9]", "", w) for w in title.split()[:8] if w]
    words = [w for w in words if w]
    query_str = "+AND+".join(f"ti:{w}" for w in words)
    url = f"{_ARXIV_SEARCH_URL}?search_query={query_str}&max_results=3"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(url)
        content = response.text
        # Parse arXiv atom XML for the PDF link
        pdf_urls = re.findall(r'href="(https://arxiv\.org/pdf/[^"]+)"', content)
        if pdf_urls:
            url = pdf_urls[0]
            if not url.endswith(".pdf"):
                url += ".pdf"
            return url
    except Exception as exc:
        logger.debug("arXiv search failed for '%s': %s", title, exc)
    return None


async def _tavily_extract_text(url: str) -> Optional[str]:
    """Fallback: use Tavily /extract for a URL."""
    if not settings.effective_tavily_api_key:
        return None
    payload = {
        "urls": [url],
        "extract_depth": "advanced",
        "api_key": settings.effective_tavily_api_key,
    }
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post("https://api.tavily.com/extract", json=payload)
            response.raise_for_status()
            data = response.json()
        results = data.get("results") or []
        if results:
            text = results[0].get("raw_content") or results[0].get("content") or ""
            return text[:15000] if text else None
    except Exception as exc:
        logger.debug("Tavily extract failed for %s: %s", url, exc)
    return None


class PDFDownloadService:
    """
    For each paper, tries multiple strategies to find and download the PDF,
    parses text with PyMuPDF, and stores the full text on the Paper model.
    Also saves the PDF file to disk under the topic folder.
    """

    async def download_many(
        self,
        papers: list[Paper],
        topic_id: int,
        topic: str,
    ) -> list[Paper]:
        sem = asyncio.Semaphore(3)  # limit concurrent downloads

        async def _limited(paper: Paper) -> Paper:
            async with sem:
                return await self.download_one(paper, topic_id, topic)

        return list(await asyncio.gather(*[_limited(p) for p in papers]))

    async def download_one(
        self,
        paper: Paper,
        topic_id: int,
        topic: str,
    ) -> Paper:
        # Skip if we already have substantial full text (>500 chars of real content)
        if paper.full_text and len(paper.full_text.strip()) > 500:
            logger.debug("Skipping PDF download for '%s' — full_text already present.", paper.title)
            return paper

        pdf_path = _pdf_dir(topic_id, topic) / f"{_safe_filename(paper.title)}.pdf"
        pdf_url: Optional[str] = None

        # ── Strategy 1: existing URL is already a PDF ──────────────────────
        if _is_pdf_url(paper.url or ""):
            pdf_url = paper.url
        elif _is_pdf_url(paper.pdf_url or ""):
            pdf_url = paper.pdf_url

        # ── Strategy 2: Semantic Scholar ───────────────────────────────────
        if not pdf_url:
            pdf_url = await _semantic_scholar_pdf_url(paper.title)
            if pdf_url:
                logger.info("Semantic Scholar PDF found for '%s'", paper.title)

        # ── Strategy 3: Unpaywall via DOI ──────────────────────────────────
        if not pdf_url:
            doi = _extract_doi(paper)
            if doi:
                pdf_url = await _unpaywall_pdf_url(doi)
                if pdf_url:
                    logger.info("Unpaywall PDF found for '%s' (DOI: %s)", paper.title, doi)

        # ── Strategy 4: arXiv ──────────────────────────────────────────────
        if not pdf_url:
            pdf_url = await _arxiv_pdf_url(paper.title)
            if pdf_url:
                logger.info("arXiv PDF found for '%s'", paper.title)

        # ── Download and parse ─────────────────────────────────────────────
        if pdf_url:
            paper.pdf_url = pdf_url
            downloaded = await _download_pdf(pdf_url, pdf_path)
            if downloaded:
                text = await asyncio.to_thread(_parse_pdf, pdf_path)
                if text and len(text.strip()) > 200:
                    paper.full_text = text[:50000]  # cap at 50k chars
                    logger.info(
                        "PDF extracted %d chars for '%s'",
                        len(paper.full_text),
                        paper.title,
                    )
                    return paper

        # ── Strategy 5: Tavily extract on original URL (fallback) ──────────
        if paper.url and not (paper.full_text and len(paper.full_text.strip()) > 500):
            text = await _tavily_extract_text(paper.url)
            if text and len(text.strip()) > 200:
                paper.full_text = text
                logger.info("Tavily extracted %d chars for '%s'", len(text), paper.title)

        return paper
