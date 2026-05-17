from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ResearchRequest(BaseModel):
    topic: str = Field(..., min_length=2)
    max_papers: int = Field(default=15, ge=1, le=30)
    detail_level: Literal["beginner", "intermediate", "advanced"] = "beginner"


class Paper(BaseModel):
    title: str
    authors: list[str] = Field(default_factory=list)
    abstract: str | None = None
    description: str | None = None
    year: int | None = None
    url: str | None = None
    pdf_url: str | None = None
    source: str
    citation_count: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    full_text: str | None = None
    summary: str | None = None
    insights: list[str] = Field(default_factory=list)


class ResearchReport(BaseModel):
    topic_id: int
    topic: str
    summary: str
    key_insights: list[str]
    trends: list[str]
    recommended_sources: list[str]
    detail_level: str = "beginner"
    basic_information: list[str] = Field(default_factory=list)
    real_world_scenarios: list[str] = Field(default_factory=list)
    case_studies: list[str] = Field(default_factory=list)
    causes: list[str] = Field(default_factory=list)
    impacts: list[str] = Field(default_factory=list)
    solutions: list[str] = Field(default_factory=list)
    conclusion: str = ""
    graph_stats: list[dict[str, Any]] = Field(default_factory=list)
    real_time_signals: list[dict[str, Any]] = Field(default_factory=list)
    reasoning_trace: list[dict[str, Any]] = Field(default_factory=list)
    report_sections: list[dict[str, Any]] = Field(default_factory=list)
    source_notes: list[dict[str, Any]] = Field(default_factory=list)
    synthesis_source: str = "unknown"
    papers: list[Paper]
    created_at: datetime


class TopicSummary(BaseModel):
    id: int
    topic: str
    summary: str | None = ""
    created_at: datetime | None = None


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=2)
    limit: int = Field(default=5, ge=1, le=20)
    topic_id: int | None = None


class SearchResult(BaseModel):
    paper_id: int
    title: str
    score: float
    summary: str | None = None
    url: str | None = None


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=2)
    limit: int = Field(default=5, ge=1, le=10)


class ChatResponse(BaseModel):
    topic_id: int
    answer: str
    evidence: list[SearchResult]
    created_at: datetime


class ConversationMessage(BaseModel):
    id: int
    role: str
    content: str
    evidence: list[SearchResult] = Field(default_factory=list)
    created_at: datetime


class TopicMemory(BaseModel):
    topic_id: int
    topic: str
    summary: str
    message_count: int
    recent_messages: list[ConversationMessage]
    updated_at: datetime | None = None
