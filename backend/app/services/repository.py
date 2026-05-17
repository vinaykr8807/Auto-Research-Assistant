import json

from sqlalchemy import select

from app.db.database import AsyncSessionLocal
from app.db.models import ConversationRecord, PaperRecord, TopicRecord
from app.models.schemas import ConversationMessage, Paper, ResearchReport, SearchResult
from app.services.evidence import EvidenceStore


class ResearchRepository:
    def __init__(self) -> None:
        self.evidence_store = EvidenceStore()

    async def save_report(self, topic: str, report: dict, papers: list[Paper]) -> ResearchReport:
        summary = self._as_text(report.get("summary"))
        key_insights = self._as_list(report.get("key_insights"))
        trends = self._as_list(report.get("trends"))
        recommended_sources = self._as_list(report.get("recommended_sources"))
        async with AsyncSessionLocal() as session:
            topic_record = TopicRecord(
                topic=topic,
                report_summary=summary,
                key_insights=json.dumps(key_insights),
                trends=json.dumps(trends),
                recommended_sources=json.dumps(recommended_sources),
            )
            session.add(topic_record)
            await session.flush()

            records: list[PaperRecord] = []
            for paper in papers:
                record = PaperRecord(
                    topic_id=topic_record.id,
                    title=paper.title,
                    authors=json.dumps(paper.authors),
                    abstract=paper.abstract,
                    description=paper.description,
                    year=paper.year,
                    url=paper.url,
                    pdf_url=paper.pdf_url,
                    source=paper.source,
                    citation_count=paper.citation_count,
                    full_text=paper.full_text,
                    summary=paper.summary,
                    insights=json.dumps(paper.insights),
                    metadata_json=json.dumps(paper.metadata),
                )
                session.add(record)
                records.append(record)

            await session.flush()
            await session.commit()
            await session.refresh(topic_record)

            return ResearchReport(
                topic_id=topic_record.id,
                topic=topic,
                summary=summary,
                key_insights=key_insights,
                trends=trends,
                recommended_sources=recommended_sources,
                detail_level=report.get("detail_level", "beginner"),
                basic_information=self._as_list(report.get("basic_information")),
                real_world_scenarios=self._as_list(report.get("real_world_scenarios")),
                case_studies=self._as_list(report.get("case_studies")),
                causes=self._as_list(report.get("causes")),
                impacts=self._as_list(report.get("impacts")),
                solutions=self._as_list(report.get("solutions")),
                conclusion=self._as_text(report.get("conclusion")),
                graph_stats=report.get("graph_stats", []),
                real_time_signals=report.get("real_time_signals", []),
                reasoning_trace=report.get("reasoning_trace", []),
                report_sections=report.get("report_sections", []),
                source_notes=report.get("source_notes", []),
                synthesis_source=report.get("synthesis_source", "unknown"),
                papers=papers,
                created_at=topic_record.created_at,
            )

    def _as_text(self, value) -> str:
        if value is None:
            return ""
        if isinstance(value, str):
            return value
        if isinstance(value, list):
            return " ".join(self._as_text(item) for item in value if self._as_text(item))
        if isinstance(value, dict):
            for key in ("text", "summary", "body", "content", "title", "description"):
                if value.get(key):
                    return self._as_text(value.get(key))
            return json.dumps(value, ensure_ascii=True)
        return str(value)

    def _as_list(self, value) -> list[str]:
        if value is None:
            return []
        values = value if isinstance(value, list) else [value]
        items: list[str] = []
        for item in values:
            text = self._as_text(item).strip()
            if text:
                items.append(text)
        return items

    async def update_embedding_ids(self, paper_ids: list[int], embedding_ids: list[int]) -> None:
        async with AsyncSessionLocal() as session:
            for paper_id, embedding_id in zip(paper_ids, embedding_ids):
                record = await session.get(PaperRecord, paper_id)
                if record:
                    record.embedding_id = embedding_id
            await session.commit()

    async def latest_paper_ids_for_topic(self, topic_id: int) -> list[int]:
        async with AsyncSessionLocal() as session:
            rows = await session.execute(
                select(PaperRecord.id).where(PaperRecord.topic_id == topic_id).order_by(PaperRecord.id)
            )
            return [row[0] for row in rows.all()]

    async def topic_name(self, topic_id: int) -> str | None:
        async with AsyncSessionLocal() as session:
            topic = await session.get(TopicRecord, topic_id)
            if topic:
                return topic.topic
        exported = self.evidence_store.load_report_export(topic_id)
        return exported.get("topic") if exported else None

    async def topic_summary(self, topic_id: int) -> str | None:
        async with AsyncSessionLocal() as session:
            topic = await session.get(TopicRecord, topic_id)
            if topic:
                return topic.report_summary
        exported = self.evidence_store.load_report_export(topic_id)
        return exported.get("summary") if exported else None

    async def list_topics(self) -> list[dict]:
        async with AsyncSessionLocal() as session:
            rows = await session.execute(select(TopicRecord).order_by(TopicRecord.id.desc()))
            topics = [
                {
                    "id": topic.id,
                    "topic": topic.topic,
                    "created_at": topic.created_at,
                    "summary": topic.report_summary,
                }
                for topic in rows.scalars().all()
            ]
        seen = {topic["id"] for topic in topics}
        for exported in self.evidence_store.list_topic_exports():
            if exported["id"] not in seen:
                topics.append(exported)
        return sorted(topics, key=lambda item: item["id"], reverse=True)

    async def papers_for_topic(self, topic_id: int) -> list[Paper]:
        async with AsyncSessionLocal() as session:
            rows = await session.execute(
                select(PaperRecord).where(PaperRecord.topic_id == topic_id).order_by(PaperRecord.id)
            )
            papers = [self._to_paper(record) for record in rows.scalars().all()]
        if papers:
            return papers
        return self.evidence_store.load_paper_exports(topic_id)

    async def search_results(
        self, scored_ids: list[tuple[int, float]], topic_id: int | None = None
    ) -> list[SearchResult]:
        if not scored_ids:
            return []
        score_by_id = dict(scored_ids)
        async with AsyncSessionLocal() as session:
            query = select(PaperRecord).where(PaperRecord.id.in_(score_by_id.keys()))
            if topic_id is not None:
                query = query.where(PaperRecord.topic_id == topic_id)
            rows = await session.execute(query)
            records = rows.scalars().all()
            records.sort(key=lambda item: score_by_id[item.id], reverse=True)
            results = [
                SearchResult(
                    paper_id=record.id,
                    title=record.title,
                    score=score_by_id[record.id],
                    summary=record.summary,
                    url=record.url,
                )
                for record in records
            ]
        if results or topic_id is None:
            return results
        exported = self.evidence_store.load_paper_exports(topic_id)
        fallback: list[SearchResult] = []
        for paper_id, score in scored_ids:
            index = paper_id - 1
            if index < 0 or index >= len(exported):
                index = len(fallback)
            if index < 0 or index >= len(exported):
                continue
            paper = exported[index]
            fallback.append(
                SearchResult(
                    paper_id=paper_id,
                    title=paper.title,
                    score=score,
                    summary=paper.summary,
                    url=paper.url,
                )
            )
        return fallback

    async def add_conversation_message(
        self,
        topic_id: int,
        role: str,
        content: str,
        evidence: list[SearchResult] | None = None,
    ) -> ConversationMessage:
        async with AsyncSessionLocal() as session:
            record = ConversationRecord(
                topic_id=topic_id,
                role=role,
                content=content,
                evidence_json=json.dumps([item.model_dump(mode="json") for item in evidence or []]),
            )
            session.add(record)
            await session.flush()
            await session.commit()
            await session.refresh(record)
            return self._to_message(record)

    async def conversation_for_topic(self, topic_id: int) -> list[ConversationMessage]:
        async with AsyncSessionLocal() as session:
            rows = await session.execute(
                select(ConversationRecord)
                .where(ConversationRecord.topic_id == topic_id)
                .order_by(ConversationRecord.id)
            )
            return [self._to_message(record) for record in rows.scalars().all()]

    async def paper_context(self, paper_ids: list[int]) -> str:
        if not paper_ids:
            return ""
        async with AsyncSessionLocal() as session:
            rows = await session.execute(select(PaperRecord).where(PaperRecord.id.in_(paper_ids)))
            records = rows.scalars().all()
            by_id = {record.id: record for record in records}
            ordered = [by_id[paper_id] for paper_id in paper_ids if paper_id in by_id]
            
            blocks: list[str] = []
            for record in ordered:
                # Use full_text if it's substantial, otherwise fall back to metadata
                content = record.full_text if (record.full_text and len(record.full_text.strip()) > 300) else (record.abstract or record.description or record.summary or "")
                # Keep chat evidence compact so smaller Groq models do not exceed TPM limits.
                truncated = content[:1800] + ("..." if len(content) > 1800 else "")
                blocks.append(f"Title: {record.title}\nSource: {record.source}\nContent: {truncated}")
            
            context = "\n\n---\n\n".join(blocks)
        return context or ""

    def _to_paper(self, record: PaperRecord) -> Paper:
        return Paper(
            title=record.title,
            authors=json.loads(record.authors or "[]"),
            abstract=record.abstract,
            description=record.description,
            year=record.year,
            url=record.url,
            pdf_url=record.pdf_url,
            source=record.source,
            citation_count=record.citation_count,
            full_text=record.full_text,
            summary=record.summary,
            insights=json.loads(record.insights or "[]"),
            metadata=json.loads(record.metadata_json or "{}"),
        )

    def _to_message(self, record: ConversationRecord) -> ConversationMessage:
        return ConversationMessage(
            id=record.id,
            role=record.role,
            content=record.content,
            evidence=[
                SearchResult(**item)
                for item in json.loads(record.evidence_json or "[]")
            ],
            created_at=record.created_at,
        )
