import re
from collections import defaultdict
from datetime import datetime
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from app.models.schemas import Paper, ResearchReport
from app.services.collector import ParallelResearchCollector
from app.services.enrichment import TavilyEnrichmentService
from app.services.evidence import EvidenceStore
from app.services.knowledge import TopicKnowledgeBuilder
from app.services.llm import GroqResearchLLM
from app.services.pdf_downloader import PDFDownloadService
from app.services.repository import ResearchRepository
from app.services.vector_store import (
    EmbeddingService,
    EvidenceChunkSelector,
    FaissVectorStore,
    chunk_research_text,
)


class ResearchState(TypedDict, total=False):
    topic: str
    topic_id: int | None
    max_papers: int
    detail_level: str
    papers: list[Paper]
    real_time_signals: list[dict]
    selected_evidence: list[dict]
    merged_knowledge: dict
    reasoning_trace: list[dict]
    report_payload: dict
    saved_report: ResearchReport


class ResearchWorkflow:
    def __init__(self) -> None:
        self.collector = ParallelResearchCollector()
        self.enrichment = TavilyEnrichmentService()
        self.pdf_downloader = PDFDownloadService()
        self.llm = GroqResearchLLM()
        self.repository = ResearchRepository()
        self.embeddings = EmbeddingService()
        self.chunk_selector = EvidenceChunkSelector(self.embeddings)
        self.knowledge = TopicKnowledgeBuilder()
        self.evidence = EvidenceStore()
        self.graph = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(ResearchState)
        graph.add_node("collect", self._collect)
        graph.add_node("pdf_download", self._pdf_download)
        graph.add_node("enrich", self._enrich)
        graph.add_node("signals", self._signals)
        graph.add_node("summarize", self._summarize)
        graph.add_node("retrieve", self._retrieve)
        graph.add_node("report", self._report)
        graph.add_node("save", self._save)
        graph.add_node("embed", self._embed)

        graph.set_entry_point("collect")
        graph.add_edge("collect", "pdf_download")
        graph.add_edge("pdf_download", "enrich")
        graph.add_edge("enrich", "signals")
        graph.add_edge("signals", "summarize")
        graph.add_edge("summarize", "retrieve")
        graph.add_edge("retrieve", "report")
        graph.add_edge("report", "save")
        graph.add_edge("save", "embed")
        graph.add_edge("embed", END)
        return graph.compile()

    async def run(self, topic: str, max_papers: int, detail_level: str = "beginner") -> ResearchReport:
        state = await self.graph.ainvoke(
            {
                "topic": topic,
                "topic_id": None,
                "max_papers": max_papers,
                "detail_level": detail_level,
                "reasoning_trace": [],
            }
        )
        return state["saved_report"]

    async def _collect(self, state: ResearchState) -> ResearchState:
        papers = await self.collector.collect(state["topic"], state["max_papers"])
        return {
            "papers": papers,
            "reasoning_trace": self._trace(
                state,
                "paper_discovery",
                f"Queried DuckDuckGo, Serper, Tavily, and optional academic providers; kept the top {len(papers)} deduplicated papers.",
            ),
        }

    async def _pdf_download(self, state: ResearchState) -> ResearchState:
        """Attempt to find, download, and parse open-access PDFs for each paper."""
        # We need a stable temp topic_id/name for the folder — use a placeholder
        # that will be replaced once the topic is saved in _save.
        # Use 0 as a staging folder; the embed step later reads from saved_report.
        topic_id = state.get("topic_id") or 0
        papers = await self.pdf_downloader.download_many(
            state["papers"], topic_id, state["topic"]
        )
        pdf_count = sum(1 for p in papers if p.pdf_url)
        full_text_count = sum(1 for p in papers if p.full_text and len(p.full_text.strip()) > 200)
        return {
            "papers": papers,
            "reasoning_trace": self._trace(
                state,
                "pdf_download",
                (
                    f"Attempted PDF discovery for {len(papers)} papers: "
                    f"{pdf_count} PDF URLs found, {full_text_count} successfully parsed to full text "
                    f"via Semantic Scholar, Unpaywall, arXiv, and direct URL strategies."
                ),
            ),
        }

    async def _enrich(self, state: ResearchState) -> ResearchState:
        """Use TinyFish/Tavily extraction as a gap-filler for papers still lacking full text."""
        papers = await self.enrichment.enrich_many(state["papers"])
        full_text_count = sum(1 for paper in papers if paper.full_text and len((paper.full_text or "").strip()) > 200)
        return {
            "papers": papers,
            "reasoning_trace": self._trace(
                state,
                "full_text_extraction",
                f"TinyFish/Tavily gap-fill: {full_text_count} of {len(papers)} papers now have readable full text.",
            ),
        }

    async def _signals(self, state: ResearchState) -> ResearchState:
        signals = await self.enrichment.topic_signals(state["topic"])
        return {
            "real_time_signals": signals,
            "reasoning_trace": self._trace(
                state,
                "real_time_scan",
                f"Collected {len(signals)} recent web signals from DuckDuckGo/Serper/Tavily for statistics, trends, and references.",
            ),
        }

    async def _summarize(self, state: ResearchState) -> ResearchState:
        knowledge = self.knowledge.build(
            state["topic"],
            state["papers"],
            state.get("real_time_signals", []),
        )
        return {
            "papers": state["papers"],
            "merged_knowledge": knowledge,
            "reasoning_trace": self._trace(
                state,
                "merged_topic_knowledge",
                "Merged extracted paper text into one compact keyword JSON locally, without calling Groq per paper.",
            ),
        }

    async def _retrieve(self, state: ResearchState) -> ResearchState:
        paper_payloads = [paper.model_dump(mode="json") for paper in state["papers"]]
        selected = self.chunk_selector.select(state["topic"], paper_payloads)
        return {
            "selected_evidence": selected,
            "reasoning_trace": self._trace(
                state,
                "faiss_retrieval",
                f"Chunked extracted paper text, embedded chunks, and selected {len(selected)} high-similarity FAISS evidence chunks before final synthesis.",
            ),
        }

    async def _report(self, state: ResearchState) -> ResearchState:
        report = await self.llm.generate_report(
            state["topic"],
            state["papers"],
            state.get("selected_evidence", []),
            state.get("real_time_signals", []),
            state.get("detail_level", "beginner"),
            state.get("merged_knowledge", {}),
        )
        report["detail_level"] = state.get("detail_level", "beginner")
        report["graph_stats"] = self._graph_stats(
            state["papers"],
            report,
            state.get("real_time_signals", []),
            state.get("selected_evidence", []),
        )
        report["real_time_signals"] = state.get("real_time_signals", [])
        report["reasoning_trace"] = self._trace(
            state,
            "final_synthesis",
            f"Called Groq once with {sum(1 for p in state['papers'] if p.full_text and len((p.full_text or '').strip()) > 200)} full-text papers + merged knowledge + DuckDuckGo/Serper/Tavily signals.",
        )
        return {"report_payload": report}

    async def _save(self, state: ResearchState) -> ResearchState:
        saved = await self.repository.save_report(
            state["topic"], state["report_payload"], state["papers"]
        )
        # Move staging PDFs (stored under topic_id=0) into the real topic folder
        self._relocate_staging_pdfs(saved.topic_id, saved.topic)
        return {"saved_report": saved}

    def _relocate_staging_pdfs(self, real_topic_id: int, topic: str) -> None:
        """Move any PDFs saved to the staging folder (id=0) into the correct topic folder."""
        import shutil
        staging_dir = self.evidence.topic_dir(0, topic) / "pdfs"
        real_dir = self.evidence.topic_dir(real_topic_id, topic) / "pdfs"
        if not staging_dir.exists():
            return
        real_dir.mkdir(parents=True, exist_ok=True)
        for pdf_file in staging_dir.glob("*.pdf"):
            dest = real_dir / pdf_file.name
            if not dest.exists():
                shutil.move(str(pdf_file), str(dest))
        # Clean up empty staging dirs (silently skip if non-empty)
        try:
            staging_dir.rmdir()
            staging_dir.parent.rmdir()
        except OSError:
            pass

    async def _embed(self, state: ResearchState) -> ResearchState:
        saved = state["saved_report"]
        paper_ids = await self.repository.latest_paper_ids_for_topic(saved.topic_id)
        texts = [
            " ".join(
                [
                    paper.title,
                    paper.abstract or "",
                    paper.description or "",
                    paper.summary or "",
                    paper.full_text or "",
                ]
            )
            for paper in saved.papers
        ]
        if texts and paper_ids:
            chunk_texts: list[str] = []
            chunk_paper_ids: list[int] = []
            chunk_metadata: list[dict] = []
            for paper, paper_id in zip(saved.papers, paper_ids):
                text = " ".join(
                    [
                        paper.title,
                        paper.abstract or "",
                        paper.description or "",
                        paper.summary or "",
                        paper.full_text or "",
                    ]
                )
                chunks = chunk_research_text(text)
                for chunk_index, chunk in enumerate(chunks, start=1):
                    chunk_texts.append(chunk)
                    chunk_paper_ids.append(paper_id)
                    chunk_metadata.append(
                        {
                            "paper_id": paper_id,
                            "title": paper.title,
                            "chunk_index": chunk_index,
                            "source": paper.source,
                            "url": paper.url,
                            "text_preview": chunk[:500],
                        }
                    )
            if not chunk_texts:
                chunk_texts = texts
                chunk_paper_ids = paper_ids
            vectors = self.embeddings.encode(chunk_texts)
            vector_store = FaissVectorStore(saved.topic_id, saved.topic)
            embedding_ids = vector_store.add(vectors, chunk_paper_ids)
            vector_store.save_chunk_metadata(chunk_metadata)
            first_embedding_by_paper: dict[int, int] = {}
            for paper_id, embedding_id in zip(chunk_paper_ids, embedding_ids):
                first_embedding_by_paper.setdefault(paper_id, embedding_id)
            await self.repository.update_embedding_ids(
                list(first_embedding_by_paper.keys()),
                list(first_embedding_by_paper.values()),
            )
        self.evidence.save_research_evidence(saved)
        self.evidence.save_topic_knowledge(
            saved.topic_id,
            saved.topic,
            state.get("merged_knowledge", {}),
        )
        return state

    def _trace(self, state: ResearchState, step: str, detail: str) -> list[dict]:
        return [*state.get("reasoning_trace", []), {"step": step, "detail": detail}]

    def _graph_stats(
        self,
        papers: list[Paper],
        report: dict | None = None,
        real_time_signals: list[dict] | None = None,
        selected_evidence: list[dict] | None = None,
    ) -> list[dict]:
        signals = real_time_signals or []
        evidence = selected_evidence or []
        source_groups: dict[str, dict[str, Any]] = defaultdict(
            lambda: {"paper_count": 0, "signal_count": 0, "papers": [], "sources": []}
        )
        year_groups: dict[str, dict[str, Any]] = defaultdict(lambda: {"papers": [], "sources": []})
        citation_total = 0
        citation_papers = 0
        full_text_count = 0
        abstract_count = 0
        metadata_only_count = 0
        coverage_items = {
            "full text": {
                "label": "Full text",
                "value": 0,
                "detail": "Readable full text was extracted, so the report can use deeper passages.",
                "papers": [],
            },
            "abstract or snippet": {
                "label": "Abstract/snippet",
                "value": 0,
                "detail": "Only abstract/snippet-level text was available from the provider.",
                "papers": [],
            },
            "metadata only": {
                "label": "Metadata only",
                "value": 0,
                "detail": "Only title/source metadata was available; this is weaker evidence.",
                "papers": [],
            },
        }
        for paper in papers:
            source = (paper.source or "unknown").lower()
            paper_note = self._paper_note(paper)
            source_groups[source]["paper_count"] += 1
            source_groups[source]["papers"].append(paper_note)

            year = self._paper_year(paper)
            year_label = str(year) if year else "year not exposed"
            year_groups[year_label]["papers"].append(paper_note)

            if paper.citation_count:
                citation_total += paper.citation_count
                citation_papers += 1
            if paper.full_text:
                full_text_count += 1
                coverage_key = "full text"
            elif paper.abstract or paper.description or paper.summary:
                abstract_count += 1
                coverage_key = "abstract or snippet"
            else:
                metadata_only_count += 1
                coverage_key = "metadata only"
            coverage_items[coverage_key]["value"] += 1
            coverage_items[coverage_key]["papers"].append(paper_note)

        for signal in signals:
            source = (signal.get("source") or "web").lower()
            source_groups[source]["signal_count"] += 1
            source_groups[source]["sources"].append(self._signal_note(signal))
            year = self._extract_year(" ".join(str(signal.get(key) or "") for key in ("title", "snippet", "url")))
            if year:
                year_groups[str(year)]["sources"].append(self._signal_note(signal))

        source_notes = (report or {}).get("source_notes") or []
        theme_items = self._theme_items(source_notes, papers, signals)

        year_items = []
        note_year_groups: dict[str, list[dict]] = defaultdict(list)
        for note in source_notes:
            year = note.get("year") or self._extract_year(
                " ".join(str(note.get(key) or "") for key in ("title", "contribution", "insight", "url"))
            )
            if year:
                note_year_groups[str(year)].append(note)
        if note_year_groups:
            for year, notes in sorted(note_year_groups.items()):
                best = notes[0]
                detail = self._clean_source_text(
                    best.get("insight") or best.get("contribution") or f"Evidence from {year} contributed to the topic.",
                    420,
                )
                year_items.append(
                    {
                        "label": year,
                        "display_label": year,
                        "value": len(notes),
                        "detail": f"{year}: {detail}",
                        "papers": [self._note_to_evidence(note) for note in notes if note.get("kind") == "paper"][:5],
                        "sources": [self._note_to_evidence(note) for note in notes if note.get("kind") != "paper"][:5],
                    }
                )
        else:
            for year, data in sorted(year_groups.items(), key=lambda item: (item[0] == "year not exposed", item[0])):
                count = len(data["papers"]) + len(data["sources"])
                detail = (
                    "Provider metadata did not include a clean publication year for these papers."
                    if year == "year not exposed"
                    else f"{year}: the available evidence mentions this year, but the source did not expose a clean discovery summary."
                )
                year_items.append(
                    {
                        "label": year,
                        "display_label": year,
                        "value": count,
                        "detail": detail,
                        "papers": data["papers"][:5],
                        "sources": data["sources"][:5],
                    }
                )

        stats = [
            {
                "title": "Evidence themes",
                "kind": "bar",
                "description": "Topic-specific evidence themes extracted from source contributions rather than provider counts.",
                "items": theme_items,
            },
            {
                "title": "Publication insights",
                "kind": "bar",
                "description": "What the evidence adds in each year, based on source summaries and extracted publication signals.",
                "items": year_items,
            },
            {
                "title": "Evidence depth",
                "kind": "bar",
                "description": "Whether topic insights came from full paper text or lighter live/snippet evidence.",
                "items": [
                    {
                        "label": "Deep content",
                        "display_label": "Deep (PDF)",
                        "value": full_text_count,
                        "detail": self._depth_detail(source_notes, "paper")
                        or f"{full_text_count} papers had full text available for deeper synthesis.",
                    },
                    {
                        "label": "Context signals",
                        "display_label": "Shallow (Snippet)",
                        "value": abstract_count + metadata_only_count,
                        "detail": self._depth_detail(source_notes, "live")
                        or f"{abstract_count + metadata_only_count} evidence items only provided snippets, titles, or live context.",
                    },
                ],
            },
        ]
        if citation_papers:
            stats.append(
                {
                    "title": "Citation signal",
                    "kind": "bar",
                    "description": "Citation counts are included only when a provider exposes them.",
                    "items": [
                        {
                            "label": "avg citations",
                            "value": round(citation_total / citation_papers, 1),
                            "detail": f"{citation_total} total citations across {citation_papers} papers with citation metadata.",
                        },
                        {
                            "label": "papers with citations",
                            "value": citation_papers,
                            "detail": f"{citation_papers} of {len(papers)} papers exposed citation counts.",
                        },
                    ],
                }
            )
        if report:
            case_items = self._case_study_items(report, papers, signals, evidence)
            if case_items:
                stats.append(
                    {
                        "title": "Case study map",
                        "kind": "network",
                        "description": "Each node links one case to a likely cause, impact, solution, real-world scenario, and supporting evidence.",
                        "items": case_items,
                    }
                )
        return stats

    def _case_study_items(
        self,
        report: dict,
        papers: list[Paper],
        signals: list[dict],
        evidence: list[dict],
    ) -> list[dict]:
        cases = report.get("case_studies", [])[:5]
        causes = report.get("causes", [])
        impacts = report.get("impacts", [])
        solutions = report.get("solutions", [])
        scenarios = report.get("real_world_scenarios", [])
        items = []
        for index, case in enumerate(cases):
            support = self._support_for_case(str(case), papers, signals, evidence)
            cleaned_case = self._clean_source_text(str(case), 360)
            relation_count = sum(
                1
                for group in (causes, impacts, solutions, scenarios)
                if index < len(group) and group[index]
            ) + len(support)
            items.append(
                {
                    "label": self._short_label(cleaned_case, 34) or f"Case {index + 1}",
                    "case_index": index + 1,
                    "value": max(1, relation_count),
                    "detail": cleaned_case,
                    "cause": self._clean_source_text(causes[index % len(causes)], 260) if causes else "",
                    "impact": self._clean_source_text(impacts[index % len(impacts)], 260) if impacts else "",
                    "solution": self._clean_source_text(solutions[index % len(solutions)], 260) if solutions else "",
                    "scenario": self._clean_source_text(scenarios[index % len(scenarios)], 260) if scenarios else "",
                    "case_label": self._short_label(cleaned_case, 28),
                    "cause_label": self._short_label(causes[index % len(causes)] if causes else "", 28),
                    "impact_label": self._short_label(impacts[index % len(impacts)] if impacts else "", 28),
                    "solution_label": self._short_label(solutions[index % len(solutions)] if solutions else "", 28),
                    "scenario_label": self._short_label(scenarios[index % len(scenarios)] if scenarios else "", 28),
                    "sources": support[:4],
                }
            )
        return items

    def _theme_items(self, source_notes: list[dict], papers: list[Paper], signals: list[dict]) -> list[dict]:
        items: list[dict] = []
        if source_notes:
            for note in source_notes[:8]:
                detail = self._clean_source_text(note.get("insight") or note.get("contribution") or "", 460)
                if not detail:
                    continue
                title = self._theme_label_from_detail(detail) or self._clean_source_text(note.get("title") or note.get("source") or "Evidence item", 120)
                value = 3 if note.get("kind") == "paper" else 1
                items.append(
                    {
                        "label": self._short_label(title, 28),
                        "display_label": self._short_label(title, 34),
                        "value": value,
                        "detail": detail,
                        "sources": [self._note_to_evidence(note)],
                    }
                )
        if items:
            return items

        fallback_items = [self._paper_note(paper) for paper in papers[:5]] + [
            self._signal_note(signal) for signal in signals[:3]
        ]
        return [
            {
                "label": self._theme_label_from_detail(item.get("snippet") or item.get("title") or "") or item["display_label"],
                "display_label": self._theme_label_from_detail(item.get("snippet") or item.get("title") or "") or item["display_label"],
                "value": 1,
                "detail": item.get("snippet") or item.get("title") or "Evidence item",
                "sources": [item],
            }
            for item in fallback_items
        ]

    def _theme_label_from_detail(self, value: str) -> str:
        text = self._clean_source_text(value, 220)
        text = re.sub(r"^(this|the)\s+(paper|study|source|article)\s+(proposes|presents|shows|argues|explores|reports|contributes|describes)\s+", "", text, flags=re.IGNORECASE)
        text = re.sub(r"^(research|evidence)\s+(explores|shows|reports)\s+", "", text, flags=re.IGNORECASE)
        words = [word.strip(" ,.;:()[]") for word in text.split() if word.strip(" ,.;:()[]")]
        stop = {
            "this", "that", "with", "from", "into", "using", "based", "paper", "study",
            "source", "article", "evidence", "research", "approach", "method", "provides",
        }
        compact = [word for word in words if word.lower() not in stop]
        label = " ".join(compact[:5] or words[:5])
        return self._clean_source_text(label, 42)

    def _note_to_evidence(self, note: dict) -> dict:
        title = self._clean_source_text(note.get("title") or "Evidence source", 140)
        return {
            "title": title,
            "display_label": self._short_label(title, 46),
            "source": note.get("source") or note.get("kind") or "evidence",
            "url": note.get("url"),
            "snippet": self._clean_source_text(note.get("insight") or note.get("contribution") or "", 260),
            "year": note.get("year"),
        }

    def _depth_detail(self, source_notes: list[dict], kind: str) -> str:
        for note in source_notes:
            if note.get("kind") == kind:
                title = self._short_label(note.get("title") or "", 42)
                insight = self._clean_source_text(note.get("insight") or note.get("contribution") or "", 320)
                if insight:
                    return f"{title}: {insight}" if title else insight
        return ""

    def _support_for_case(
        self,
        case: str,
        papers: list[Paper],
        signals: list[dict],
        evidence: list[dict],
    ) -> list[dict]:
        terms = set(re.findall(r"[a-z0-9]{4,}", case.lower()))
        scored: list[tuple[int, dict]] = []
        for paper in papers:
            text = " ".join(
                [
                    paper.title,
                    paper.abstract or "",
                    paper.description or "",
                    paper.summary or "",
                ]
            ).lower()
            score = sum(1 for term in terms if term in text)
            if score:
                scored.append((score, self._paper_note(paper)))
        for signal in signals:
            text = f"{signal.get('title', '')} {signal.get('snippet', '')}".lower()
            score = sum(1 for term in terms if term in text)
            if score:
                scored.append((score, self._signal_note(signal)))
        for item in evidence:
            text = f"{item.get('title', '')} {item.get('text', '')}".lower()
            score = sum(1 for term in terms if term in text)
            if score:
                scored.append(
                    (
                        score,
                        {
                            "title": item.get("title") or "Selected evidence passage",
                            "source": item.get("source") or "faiss",
                            "url": item.get("url"),
                            "display_label": self._short_label(item.get("title") or "Selected evidence passage", 46),
                            "snippet": self._clean_source_text(str(item.get("text") or ""), 220),
                        },
                    )
                )
        scored.sort(key=lambda item: item[0], reverse=True)
        return [item for _, item in scored[:4]]

    def _paper_year(self, paper: Paper) -> int | None:
        if self._valid_year(paper.year):
            return paper.year
        metadata = paper.metadata or {}
        metadata_text = " ".join(str(value) for value in metadata.values() if value is not None)
        return self._extract_year(
            " ".join(
                [
                    paper.title,
                    paper.abstract or "",
                    paper.description or "",
                    paper.full_text[:1200] if paper.full_text else "",
                    metadata_text,
                ]
            )
        )

    def _extract_year(self, value: str) -> int | None:
        arxiv_match = re.search(r"\b(?:arxiv:)?([0-9]{2})(0[1-9]|1[0-2])\.\d{4,5}", value or "", flags=re.IGNORECASE)
        if arxiv_match:
            year = 2000 + int(arxiv_match.group(1))
            if 1900 <= year <= min(datetime.utcnow().year + 1, 2027):
                return year
        matches = re.findall(r"\b(19\d{2}|20\d{2})\b", value or "")
        if not matches:
            return None
        years = [int(match) for match in matches]
        current_year = min(datetime.utcnow().year + 1, 2027)
        reasonable = [year for year in years if 1900 <= year <= current_year]
        return reasonable[0] if reasonable else None

    def _valid_year(self, value) -> bool:
        try:
            year = int(value)
        except (TypeError, ValueError):
            return False
        current_year = min(datetime.utcnow().year + 1, 2027)
        return 1900 <= year <= current_year

    def _paper_note(self, paper: Paper) -> dict:
        text = paper.summary or paper.abstract or paper.description or paper.full_text or ""
        title = self._clean_source_text(paper.title, 140)
        return {
            "title": title,
            "display_label": self._short_label(title, 46),
            "source": paper.source,
            "url": paper.url,
            "year": self._paper_year(paper),
            "citations": paper.citation_count,
            "snippet": self._compact(text, 220),
        }

    def _signal_note(self, signal: dict) -> dict:
        title = self._clean_source_text(signal.get("title") or "Untitled live source", 140)
        return {
            "title": title,
            "display_label": self._short_label(title, 46),
            "source": signal.get("source") or "web",
            "url": signal.get("url"),
            "snippet": self._compact(signal.get("snippet") or "", 220),
            "year": self._extract_year(
                " ".join(str(signal.get(key) or "") for key in ("title", "snippet", "url"))
            ),
        }

    def _compact(self, value: str, limit: int) -> str:
        text = self._clean_source_text(value, limit)
        return text if len(text) <= limit else f"{text[: limit - 3].rstrip()}..."

    def _clean_source_text(self, value: str, limit: int = 260) -> str:
        text = self._strip_latex_front_matter(str(value or ""))
        text = re.sub(r"!\[[^\]]*]\([^)]+\)", " ", text)
        text = re.sub(r"\[([^\]]+)]\([^)]+\)", r"\1", text)
        text = re.sub(r"`{1,3}[^`]*`{1,3}", " ", text)
        text = re.sub(r"https?://\S+", " ", text)
        text = re.sub(r"[-=]{4,}", " ", text)
        noisy_phrases = [
            "Accept all cookies",
            "Reject optional cookies",
            "Your privacy, your choice",
            "Home Specialties",
            "Browse Articles Posters Abstracts",
            "Cureus Collections",
            "Your privacy",
            "Bibliographic Tools",
            "Bibliographic and Citation Tools",
            "Code, Data, Media",
            "Latest commit History",
            "Repository files navigation",
            "Go to ICLR",
            "OpenReview",
            "Bookmark",
            "screen-reader-main-content",
            "Skip to main content",
            "Connected Papers",
            "Toggle Connected Papers",
            "Litmaps",
            "scite.ai",
            "What is Connected Papers?",
            "Tap or paste here to upload images",
            "Sign up or log in to comment",
            "Upvote",
            "Submitted on",
            "View a PDF of the paper titled",
            "Focus to learn more",
            "arXiv-issued DOI via DataCite",
            "Submission history",
            "Current browse context",
            "References & Citations",
            "export BibTeX citation",
        ]
        for phrase in noisy_phrases:
            text = re.sub(re.escape(phrase), " ", text, flags=re.IGNORECASE)
        content_match = re.search(
            r"\b(Abstract|Review Methodology|Introduction|Background|Methods?|Results?)\b[\s:.-]+(.+)",
            text,
            flags=re.I | re.S,
        )
        if content_match and len(content_match.group(2).strip()) > 90:
            text = content_match.group(0)
        text = re.sub(r"\bAuthors?\s*:\s*[^.]{0,220}", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"\bSubjects?\s*:\s*[^.]{0,180}", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"\bCite as\s*:\s*[^.]{0,180}", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"\[[ xX-]\]\s*[^.;]{0,120}", " ", text)
        text = re.sub(r"\b(BibSonomy|Reddit|Mendeley|Twitter|Facebook|LinkedIn)\b", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"\s+", " ", text).strip(" -:;×")
        return text if len(text) <= limit else f"{text[: limit - 3].rstrip()}..."

    def _short_label(self, value: str, limit: int = 34) -> str:
        text = self._clean_source_text(value, limit * 2)
        if not text:
            return ""
        text = re.sub(r"^(the|a|an)\s+", "", text, flags=re.IGNORECASE)
        words = text.split()
        label = " ".join(words[:7])
        return label if len(label) <= limit else f"{label[: limit - 3].rstrip()}..."

    def _title_label(self, value: str) -> str:
        text = self._clean_source_text(value, 60)
        return text[:1].upper() + text[1:] if text else "Source"

    def _strip_latex_front_matter(self, value: str) -> str:
        text = value or ""
        text = re.sub(r"\\(?:orcid|cormark|fnmark|credit|cortext|affiliation|organization|addressline|city|state|postcode|country)\b(?:\[[^\]]*])?(?:\{[^{}]*})?", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"\[[0-9]+\]\s*\\credit[^.]{0,220}", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"\[[0-9]+\]\s*Corresponding author", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(?:organization|addressline|city|state|postcode|country)\s*=\s*[^,.;\]]+", " ", text, flags=re.IGNORECASE)
        return text
