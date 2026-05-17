from fastapi import APIRouter, HTTPException

from app.models.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationMessage,
    Paper,
    ResearchReport,
    ResearchRequest,
    SearchRequest,
    SearchResult,
    TopicMemory,
    TopicSummary,
)
from app.services.evidence import EvidenceStore
from app.services.llm import GroqResearchLLM
from app.services.repository import ResearchRepository
from app.services.vector_store import EmbeddingService, FaissVectorStore
from app.workflows.research_graph import ResearchWorkflow

router = APIRouter()

workflow = ResearchWorkflow()
repository = ResearchRepository()
embeddings = EmbeddingService()
evidence_store = EvidenceStore()
llm = GroqResearchLLM()


@router.post("/research", response_model=ResearchReport)
async def run_research(request: ResearchRequest) -> ResearchReport:
    report = await workflow.run(request.topic, request.max_papers, request.detail_level)
    if not report.papers:
        raise HTTPException(
            status_code=404,
            detail="No papers were found. Check API keys, network access, or try another topic.",
        )
    return report


@router.get("/topics", response_model=list[TopicSummary])
async def list_topics() -> list[TopicSummary]:
    return await repository.list_topics()


@router.get("/topics/{topic_id}/papers", response_model=list[Paper])
async def papers_for_topic(topic_id: int) -> list[Paper]:
    papers = await repository.papers_for_topic(topic_id)
    if not papers:
        raise HTTPException(status_code=404, detail="Topic not found or has no papers.")
    return papers


@router.get("/topics/{topic_id}/report", response_model=ResearchReport)
async def report_for_topic(topic_id: int) -> ResearchReport | dict:
    topic = await repository.topic_name(topic_id)
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found.")
    report = evidence_store.load_report_export(topic_id, topic)
    if not report:
        raise HTTPException(
            status_code=404,
            detail="Saved report details were not found. Generate this topic again to create chart intelligence.",
        )
    return report


@router.post("/search", response_model=list[SearchResult])
async def semantic_search(request: SearchRequest) -> list[SearchResult]:
    if request.topic_id is None:
        raise HTTPException(status_code=400, detail="topic_id is required for topic-wise search.")
    topic = await repository.topic_name(request.topic_id)
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found.")
    vector = embeddings.encode([request.query])
    vector_store = FaissVectorStore(request.topic_id, topic)
    scored_ids = vector_store.search(vector, request.limit)
    return await repository.search_results(scored_ids, request.topic_id)


@router.post("/topics/{topic_id}/search", response_model=list[SearchResult])
async def topic_semantic_search(topic_id: int, request: SearchRequest) -> list[SearchResult]:
    topic = await repository.topic_name(topic_id)
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found.")
    vector = embeddings.encode([request.query])
    vector_store = FaissVectorStore(topic_id, topic)
    scored_ids = vector_store.search(vector, request.limit)
    return await repository.search_results(scored_ids, topic_id)


@router.post("/topics/{topic_id}/chat", response_model=ChatResponse)
async def chat_with_topic(topic_id: int, request: ChatRequest) -> ChatResponse:
    topic = await repository.topic_name(topic_id)
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found.")

    vector = embeddings.encode([request.message])
    vector_store = FaissVectorStore(topic_id, topic)
    scored_ids = vector_store.search(vector, request.limit)
    evidence = await repository.search_results(scored_ids, topic_id)
    context = await repository.paper_context([item.paper_id for item in evidence])
    if not context:
        context = "\n\n".join(
            f"Title: {item.title}\nSummary: {item.summary or ''}" for item in evidence
        )
    answer = await llm.answer_topic_question(topic, request.message, context)

    await repository.add_conversation_message(topic_id, "user", request.message)
    assistant_message = await repository.add_conversation_message(
        topic_id, "assistant", answer, evidence
    )
    messages = await repository.conversation_for_topic(topic_id)
    evidence_store.save_conversation(topic_id, topic, messages)
    memory_summary = await llm.summarize_conversation_memory(topic, messages)
    memory = TopicMemory(
        topic_id=topic_id,
        topic=topic,
        summary=memory_summary,
        message_count=len(messages),
        recent_messages=messages[-12:],
        updated_at=assistant_message.created_at,
    )
    evidence_store.save_memory(memory)

    return ChatResponse(
        topic_id=topic_id,
        answer=answer,
        evidence=evidence,
        created_at=assistant_message.created_at,
    )


@router.get("/topics/{topic_id}/conversation", response_model=list[ConversationMessage])
async def topic_conversation(topic_id: int) -> list[ConversationMessage]:
    topic = await repository.topic_name(topic_id)
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found.")
    messages = await repository.conversation_for_topic(topic_id)
    evidence_store.save_conversation(topic_id, topic, messages)
    return messages


@router.get("/topics/{topic_id}/memory", response_model=TopicMemory)
async def topic_memory(topic_id: int) -> TopicMemory | dict:
    topic = await repository.topic_name(topic_id)
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found.")
    memory = evidence_store.load_memory(topic_id, topic)
    if memory:
        return memory

    messages = await repository.conversation_for_topic(topic_id)
    if not messages:
        summary = await repository.topic_summary(topic_id)
        return {
            "topic_id": topic_id,
            "topic": topic,
            "summary": summary or "",
            "message_count": 0,
            "recent_messages": [],
            "updated_at": None,
        }
    memory_summary = await llm.summarize_conversation_memory(topic, messages)
    memory_model = TopicMemory(
        topic_id=topic_id,
        topic=topic,
        summary=memory_summary,
        message_count=len(messages),
        recent_messages=messages[-12:],
        updated_at=messages[-1].created_at,
    )
    evidence_store.save_memory(memory_model)
    return memory_model.model_dump(mode="json")
