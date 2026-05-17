import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.models.schemas import ConversationMessage, Paper, ResearchReport, TopicMemory


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return cleaned[:80] or "topic"


class EvidenceStore:
    def topic_dir(self, topic_id: int, topic: str | None = None) -> Path:
        root = Path(settings.evidence_root)
        if topic:
            return root / f"{topic_id:04d}-{_slug(topic)}"
        matches = sorted(root.glob(f"{topic_id:04d}-*"))
        if matches:
            return matches[0]
        return root / f"{topic_id:04d}-topic"

    def faiss_index_path(self, topic_id: int, topic: str | None = None) -> Path:
        directory = self.topic_dir(topic_id, topic)
        directory.mkdir(parents=True, exist_ok=True)
        return directory / "faiss.index"

    def save_research_evidence(self, report: ResearchReport) -> None:
        directory = self.topic_dir(report.topic_id, report.topic)
        directory.mkdir(parents=True, exist_ok=True)
        self._write_json(directory / "report.json", report.model_dump(mode="json"))
        self._write_json(
            directory / "papers.json",
            [paper.model_dump(mode="json") for paper in report.papers],
        )
        conversation_path = directory / "conversation.json"
        if not conversation_path.exists():
            self._write_json(conversation_path, [])

    def save_topic_knowledge(self, topic_id: int, topic: str, knowledge: dict[str, Any]) -> None:
        directory = self.topic_dir(topic_id, topic)
        directory.mkdir(parents=True, exist_ok=True)
        self._write_json(directory / "merged_topic_knowledge.json", knowledge)

    def save_conversation(self, topic_id: int, topic: str, messages: list[ConversationMessage]) -> None:
        directory = self.topic_dir(topic_id, topic)
        directory.mkdir(parents=True, exist_ok=True)
        self._write_json(
            directory / "conversation.json",
            [message.model_dump(mode="json") for message in messages],
        )

    def save_memory(self, memory: TopicMemory) -> None:
        directory = self.topic_dir(memory.topic_id, memory.topic)
        directory.mkdir(parents=True, exist_ok=True)
        self._write_json(directory / "conversation_memory.json", memory.model_dump(mode="json"))

    def load_memory(self, topic_id: int, topic: str) -> dict:
        directory = self.topic_dir(topic_id, topic)
        return self._read_json(directory / "conversation_memory.json", {})

    def list_topic_exports(self) -> list[dict]:
        root = Path(settings.evidence_root)
        topics: list[dict] = []
        for path in sorted(root.glob("*")):
            if not path.is_dir():
                continue
            report = self._read_json(path / "report.json", {})
            if not report:
                continue
            topics.append(
                {
                    "id": report.get("topic_id"),
                    "topic": report.get("topic") or path.name,
                    "created_at": report.get("created_at"),
                    "summary": report.get("summary"),
                }
            )
        return [topic for topic in topics if topic.get("id") is not None]

    def load_report_export(self, topic_id: int, topic: str | None = None) -> dict:
        return self._read_json(self.topic_dir(topic_id, topic) / "report.json", {})

    def load_paper_exports(self, topic_id: int, topic: str | None = None) -> list[Paper]:
        papers = self._read_json(self.topic_dir(topic_id, topic) / "papers.json", [])
        return [Paper(**paper) for paper in papers]

    def append_event(self, topic_id: int, topic: str, event: dict[str, Any]) -> None:
        directory = self.topic_dir(topic_id, topic)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / "events.json"
        events = self._read_json(path, [])
        events.append({"created_at": datetime.utcnow().isoformat(), **event})
        self._write_json(path, events)

    def _read_json(self, path: Path, default):
        if not path.exists():
            return default
        return json.loads(path.read_text(encoding="utf-8"))

    def _write_json(self, path: Path, value) -> None:
        path.write_text(json.dumps(value, indent=2, ensure_ascii=True), encoding="utf-8")
