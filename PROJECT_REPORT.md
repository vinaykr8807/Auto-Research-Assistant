Auto Research Assistant - AI-Powered Research Intelligence System
AI-Powered Academic Evidence Collection, Synthesis & Decision Support Engine

## Project Overview

Auto Research Assistant is an end-to-end research intelligence system designed to transform complex academic discovery tasks into structured, evidence-backed research reports. The platform collects research papers from multiple online and academic sources, extracts full-text evidence from open-access PDFs, enriches missing content through web extraction, builds semantic vector indexes, and generates professional topic-wise reports using large language models. By combining a LangGraph-based research workflow with FastAPI, SQLite, FAISS, SentenceTransformers, Groq, Gemini, Tavily, and a static interactive frontend, the system reduces the manual effort required for literature review and makes research analysis faster, searchable, and reusable.

The system is built around a complete research pipeline that starts from a user-provided topic and ends with a saved research workspace. A user can enter a topic such as "Reinforcement Learning" or "Diffusion Model", select the number of papers, choose the desired understanding level, and generate a detailed report containing summaries, key insights, trends, case studies, causes, impacts, solutions, recommended sources, graph statistics, and reasoning traces. The generated results are stored in both a SQLite database and topic-wise JSON evidence folders, allowing the application to preserve reports, papers, FAISS indexes, conversations, and topic memory for future use.

Beyond simple report generation, Auto Research Assistant includes semantic search, evidence-grounded chat, and an insights dashboard. The system chunks collected paper text, creates embeddings using SentenceTransformers, stores them in a per-topic FAISS vector index, and uses those vectors to retrieve relevant passages during search and chat. Users can browse saved topics, inspect collected papers, view chart intelligence such as evidence themes and publication insights, and ask follow-up research questions inside a topic-specific chatbot. This creates a transparent, evidence-backed research loop where reports, sources, visual analytics, and conversations remain connected.

## Scenario 1: Students, Researchers & Academic Learners

Students and early-stage researchers often spend significant time searching for papers, opening multiple sources, reading abstracts, and manually summarizing findings. This process becomes even more difficult when the topic has many sub-domains, scattered web references, or unclear publication trends. Auto Research Assistant reduces this effort by automatically collecting academic evidence from DuckDuckGo, Serper Scholar, Tavily, and optional academic providers such as Scholarly, FindPapers, LitStudy, PyPaperBot, and Pybliometrics.

For example, a student researching "Diffusion Model" can generate a topic report that summarizes applications such as image generation, video synthesis, hyperspectral image processing, molecular design, and text generation. The system retrieves papers and live research signals, extracts readable full text where possible, selects relevant evidence chunks using FAISS, and produces a structured explanation at beginner, intermediate, or advanced level. Instead of manually comparing many research links, the student receives a single research notebook containing the summary, insights, case studies, recommended sources, evidence depth, and source quality indicators.

## Scenario 2: Research Teams, Analysts & Knowledge Workers

Research teams and analysts frequently need reusable, searchable, and auditable research spaces. Manual research workflows often create scattered notes, repeated searches, and weak traceability between claims and sources. Auto Research Assistant solves this by saving every generated topic as a persistent research workspace containing report exports, paper metadata, extracted text, FAISS indexes, chunk metadata, conversation history, and conversation memory.

For example, a research analyst studying "Reinforcement Learning" can generate a report, inspect the saved papers, open the insights dashboard, and later ask the chatbot follow-up questions such as "What are the major research trends and gaps?" The chatbot retrieves topic-specific evidence from the FAISS vector store and answers using only the saved research context. This makes the tool useful not only for first-pass literature review but also for ongoing research discussions, evidence review, presentation preparation, and topic tracking.

## Architecture Overview

The Auto Research Assistant uses a FastAPI backend for API orchestration, a LangGraph workflow for multi-step research automation, and a static HTML/CSS/JavaScript frontend for user interaction. The frontend provides four main screens: Research, Topics, Insights, and Chat. These screens communicate with the backend through REST APIs exposed under `/api`, while the backend handles paper discovery, full-text extraction, LLM synthesis, persistence, semantic search, and topic memory.

At the core of the backend is the ResearchWorkflow graph. A topic request passes through collection, PDF download, enrichment, live signal scanning, local knowledge building, FAISS retrieval, report generation, saving, and embedding. The collection layer gathers papers from multiple providers and filters weak or non-academic sources. The PDF download layer attempts to discover and parse open-access PDFs using direct links, Semantic Scholar, Unpaywall, arXiv, and Tavily extraction. The knowledge layer builds compact keyword and passage-based topic knowledge locally before a final LLM call generates the structured report.

The system stores structured records in SQLite using SQLAlchemy async models for topics, papers, and conversations. At the same time, it writes topic-wise evidence exports to folders such as `data/topics/0001-reinforcement-learning/`, including `report.json`, `papers.json`, `merged_topic_knowledge.json`, `conversation.json`, `conversation_memory.json`, `faiss.index`, `faiss.map.json`, and `faiss.chunks.json`. This dual persistence strategy supports both database-backed API queries and file-based evidence inspection.

Figure 1: System architecture diagram

## Core Technologies

- **FastAPI Backend**
  Provides REST APIs for research generation, topic listing, paper retrieval, semantic search, topic chat, saved reports, conversation history, memory, and health checks.

- **LangGraph Research Workflow**
  Controls the complete research pipeline through graph nodes: collect, pdf_download, enrich, signals, summarize, retrieve, report, save, and embed.

- **Parallel Research Collection Layer**
  Searches multiple sources including DuckDuckGo, Serper Scholar, Tavily, Scholarly, FindPapers, LitStudy, PyPaperBot, and Pybliometrics, then deduplicates and ranks research-like papers.

- **PDF Discovery & Full-Text Extraction**
  Uses direct PDF links, Semantic Scholar, Unpaywall DOI lookup, arXiv search, Tavily extraction, and PyMuPDF to obtain readable full text from open-access papers.

- **Groq and Gemini LLM Integration**
  Generates structured research reports, answers topic-specific questions, and summarizes conversation memory using configurable Groq and Gemini model rotation.

- **SentenceTransformers Embedding Service**
  Converts paper chunks and user queries into normalized vectors using `sentence-transformers/all-MiniLM-L6-v2`.

- **FAISS Vector Store**
  Stores per-topic semantic indexes for evidence retrieval, topic search, and evidence-grounded chatbot responses.

- **SQLite + SQLAlchemy Async Persistence**
  Maintains database records for topics, papers, embeddings, and conversation messages using an asynchronous SQLite engine.

- **Topic-Wise Evidence Store**
  Exports reports, papers, merged knowledge, conversation memory, and FAISS metadata into structured JSON files under `backend/data/topics/`.

- **Static HTML/CSS/JavaScript Frontend**
  Provides a browser-based interface for generating reports, browsing topics, viewing insights, and chatting with saved evidence.

- **Interactive Insights and Report UI**
  Renders evidence themes, publication insights, evidence depth, case study maps, source notes, diagnostics, and exportable report views.

## Component-Wise Architecture

| Component | Description |
|---|---|
| Static Frontend Interface | Provides Research, Topics, Insights, and Chat pages using HTML, CSS, and JavaScript. It collects user input, displays reports, renders topic charts, and manages saved API settings. |
| FastAPI Application Layer | Exposes backend endpoints such as `/api/research`, `/api/topics`, `/api/topics/{topic_id}/papers`, `/api/topics/{topic_id}/search`, `/api/topics/{topic_id}/chat`, `/api/topics/{topic_id}/report`, `/api/topics/{topic_id}/conversation`, and `/api/topics/{topic_id}/memory`. |
| ResearchWorkflow Graph | Coordinates the complete LangGraph pipeline from paper collection to final embedding. It ensures each topic passes through collection, full-text extraction, enrichment, synthesis, saving, and indexing. |
| Parallel Research Collector | Queries multiple providers in parallel, filters blocked domains, removes non-academic results, deduplicates papers, and ranks results based on academic quality, full text, abstracts, and citation signals. |
| Provider Integration Layer | Contains provider classes for DuckDuckGo, Serper, Tavily, Scholarly, FindPapers, LitStudy, PyPaperBot, and Pybliometrics. Each provider returns normalized paper objects. |
| PDF Download Service | Discovers and downloads open-access PDFs using direct PDF URLs, Semantic Scholar, Unpaywall, arXiv, and Tavily extraction. Parsed text is attached to each paper. |
| Enrichment Service | Uses TinyFish and Tavily to fill missing full-text content and collect real-time topic signals related to trends, statistics, benchmarks, and examples. |
| Topic Knowledge Builder | Builds merged keyword knowledge, paper summaries, top passages, and compact topic evidence locally without calling an LLM for every paper. |
| Evidence Chunk Selector | Chunks paper text, embeds chunks, compares them with a topic query, and selects high-similarity evidence for final report generation. |
| LLM Report Generator | Uses Groq and Gemini candidates to create strict JSON reports containing summary, report sections, key insights, trends, case studies, causes, impacts, solutions, source notes, and recommendations. |
| SQLite Repository | Saves topics, papers, paper metadata, summaries, insights, embeddings, and conversations into the SQLite database through SQLAlchemy async sessions. |
| Evidence Store | Writes and reads topic-wise exports such as `report.json`, `papers.json`, `merged_topic_knowledge.json`, `conversation.json`, and `conversation_memory.json`. |
| FAISS Vector Store | Persists per-topic vector indexes and paper-id maps for semantic search and chatbot evidence retrieval. |
| Chat and Memory Module | Retrieves relevant topic evidence, generates an answer using the LLM, saves the conversation, and creates a durable topic memory summary. |
| Insights Dashboard Module | Displays graph statistics such as evidence themes, publication insights, evidence depth, citation signals, and case study maps from saved report data. |

## Pre-requisites

1. **Python Environment Setup**

   Install Python 3.11 or a compatible Python 3.x version and create a virtual environment for dependency isolation.

   Official Download: https://www.python.org/downloads/

2. **Install Required Backend Libraries**

   Install dependencies from `backend/requirements.txt`.

   Key libraries include:

   - FastAPI: Backend web framework.
   - Uvicorn: ASGI server for running the app.
   - Pydantic and Pydantic Settings: Request validation and environment configuration.
   - SQLAlchemy and aiosqlite: Async SQLite persistence.
   - SentenceTransformers: Embedding generation.
   - FAISS CPU: Vector indexing and semantic search.
   - LangGraph: Research workflow orchestration.
   - LangChain Groq and Groq API: LLM-based report and chat synthesis.
   - Tavily Python: Web search and extraction.
   - PyMuPDF: PDF text parsing.
   - aiofiles and httpx: Async file and network operations.

3. **Optional Academic Provider Libraries**

   Extra academic providers can be installed from `backend/requirements-optional-academic.txt`.

   These include:

   - Scholarly
   - FindPapers
   - LitStudy
   - PyPaperBot
   - Pybliometrics

   On Windows, some packages may require Microsoft C++ Build Tools.

4. **API Credentials**

   The backend supports several API keys through the `.env` file:

   - `SERPER_API_KEY`: Required for Serper Scholar and web search.
   - `TAVILY_API_KEY` or `TAVILY_SEARCH_API_KEY`: Required for Tavily search and extraction.
   - `GROQ_API_KEY` or `GROQ_API_KEYS`: Required for Groq report, chat, and memory generation.
   - `GEMINI_API_KEY` or `GEMINI_API_KEYS`: Optional Gemini fallback model access.
   - `TINYFISH_API_KEY`: Optional TinyFish page extraction.

5. **Frontend Requirements**

   The frontend is static and runs from the same FastAPI server. It uses browser-based JavaScript and external CDN scripts for Lucide icons and Motion animations.

6. **Project Data Directories**

   Ensure the backend can create and access:

   - `backend/data/research.db`
   - `backend/data/topics/`
   - topic folders such as `0001-reinforcement-learning/`
   - FAISS files such as `faiss.index`, `faiss.map.json`, and `faiss.chunks.json`

7. **Optional Development Tools**

   Recommended IDEs for development and debugging:

   - Visual Studio Code: https://code.visualstudio.com/
   - PyCharm Community: https://www.jetbrains.com/pycharm/

## Project Flow

### 1. Environment Setup and Dependency Configuration

- Activity 1.1: Create and activate a Python virtual environment inside the backend folder.
- Activity 1.2: Install core backend dependencies from `requirements.txt`.
- Activity 1.3: Optionally install academic provider dependencies from `requirements-optional-academic.txt`.
- Activity 1.4: Configure `.env` with API keys for Serper, Tavily, Groq, Gemini, and TinyFish.
- Activity 1.5: Verify the configured backend host and port, defaulting to `127.0.0.1:8005`.
- Activity 1.6: Confirm that the `data/` and `data/topics/` directories are created for SQLite, JSON exports, and FAISS indexes.

### 2. Backend API and Database Initialization

- Activity 2.1: Start the FastAPI server using `python run.py`.
- Activity 2.2: Initialize SQLite tables for topics, papers, and conversations during application startup.
- Activity 2.3: Enable CORS middleware so the static frontend can communicate with the API.
- Activity 2.4: Register exception handlers for request validation, response validation, and unhandled backend errors.
- Activity 2.5: Serve the frontend pages and assets from the FastAPI application.

### 3. Research Collection and Evidence Acquisition

- Activity 3.1: Accept a research topic, paper limit, and detail level from the frontend.
- Activity 3.2: Query DuckDuckGo, Serper, Tavily, and optional academic providers in parallel.
- Activity 3.3: Filter blocked domains and remove weak sources such as social media, entertainment pages, and non-academic results.
- Activity 3.4: Deduplicate papers using normalized title or URL fingerprints.
- Activity 3.5: Rank papers based on academic relevance, full-text availability, abstract quality, and citation count.

### 4. PDF Extraction, Enrichment and Live Signals

- Activity 4.1: Attempt PDF discovery using direct URLs, Semantic Scholar, Unpaywall DOI lookup, and arXiv.
- Activity 4.2: Download open-access PDFs and parse text using PyMuPDF.
- Activity 4.3: Use Tavily extraction as a fallback when PDF text is unavailable.
- Activity 4.4: Use TinyFish or Tavily to enrich papers that still lack readable content.
- Activity 4.5: Collect live topic signals from DuckDuckGo, Serper, and Tavily for current trends, examples, and statistics.

### 5. Knowledge Building, Retrieval, Report Generation and Evidence Export

- Activity 5.1: Build merged topic knowledge from collected papers, keywords, summaries, top passages, and real-time signals.
- Activity 5.2: Chunk paper text into overlapping evidence passages.
- Activity 5.3: Generate embeddings using SentenceTransformers.
- Activity 5.4: Use FAISS similarity search to select the most relevant evidence chunks for final synthesis.
- Activity 5.5: Generate a structured JSON research report using Groq or Gemini.
- Activity 5.6: Apply fallback report generation if the LLM output is empty, malformed, or contains prompt leakage.
- Activity 5.7: Save topic and paper records into the SQLite database.
- Activity 5.8: Export `report.json` and `papers.json` into the topic evidence folder.
- Activity 5.9: Save merged topic knowledge as `merged_topic_knowledge.json`.
- Activity 5.10: Build a per-topic FAISS index from paper chunks.
- Activity 5.11: Persist vector-to-paper mappings and chunk metadata using `faiss.map.json` and `faiss.chunks.json`.

### 6. Frontend Validation and Backend Endpoint Verification

- Activity 6.1: End-to-End Frontend Workflow Validation
- Activity 6.2: Backend Endpoint Verification

## Sample Output Evidence

## Milestone-Wise Implementation and Code Screenshot References

This section highlights the most important implementation code blocks from the project. Instead of taking screenshots of full files, these focused snippets show the main logic and can be used directly for report screenshots.

## MILESTONE 1: Environment Setup and Dependency Configuration

This foundational milestone prepares the backend runtime, application settings, database paths, API keys, and model configuration required to run the Auto Research Assistant. It ensures that FastAPI, SQLite, FAISS, SentenceTransformers, Groq/Gemini, Tavily, and optional academic providers are configured before the research workflow begins.

### Activity 1.1: Backend Application Settings and Environment Configuration

The system centralizes all backend configuration in a Pydantic settings class. This includes the app host, port, SQLite database URL, evidence storage path, embedding model, maximum paper limit, API credentials, and LLM model rotation settings.

Figure 2: Backend Settings Configuration

```python
class Settings(BaseSettings):
    app_name: str = "Auto Research Assistant"
    app_host: str = "127.0.0.1"
    app_port: int = 8005
    database_url: str = "sqlite+aiosqlite:///./data/research.db"
    faiss_index_path: str = "./data/faiss.index"
    evidence_root: str = "./data/topics"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    max_papers: int = 15

    serper_api_key: str | None = None
    tavily_api_key: str | None = None
    tavily_search_api_key: str | None = None
    groq_api_key: str | None = None
    groq_api_keys: str | None = None
    groq_model: str = "llama-3.1-70b-versatile"
    groq_models: str | None = None
    gemini_api_key: str | None = None
    gemini_api_keys: str | None = None
    gemini_models: str | None = None

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")
```

### Activity 1.2: Data Directory Initialization

Before the database and evidence files are used, the backend creates the required data directories. This prevents runtime failures when saving SQLite files, FAISS indexes, JSON reports, or topic evidence exports.

Figure 3: Evidence Directory Setup

```python
def ensure_data_dir(self) -> None:
    Path("data").mkdir(parents=True, exist_ok=True)
    Path(self.evidence_root).mkdir(parents=True, exist_ok=True)
```

### Activity 1.3: LLM Candidate Rotation

The backend supports multiple Groq and Gemini keys/models. It builds a shuffled list of model candidates so the system can retry report generation or chat synthesis if one provider fails.

Figure 4: Groq and Gemini Model Rotation

```python
def llm_candidates(self) -> list[tuple[str, str, str]]:
    candidates: list[tuple[str, str, str]] = []
    for key in self.groq_key_list:
        for model in self.groq_model_list:
            candidates.append(("groq", key, model))
    for key in self.gemini_key_list:
        for model in self.gemini_model_list:
            candidates.append(("gemini", key, model))
    random.shuffle(candidates)
    return candidates
```

## MILESTONE 2: FastAPI Backend, Database Models and API Layer

This milestone implements the backend API service, database initialization, response validation, error handling, and route registration. It provides the communication bridge between the browser interface and the research intelligence pipeline.

### Activity 2.1: FastAPI Application Startup and Static Frontend Hosting

The backend initializes the SQLite database on startup, enables CORS for frontend communication, includes the API router, and serves static frontend pages from the same server.

Figure 5: FastAPI App Initialization

```python
app = FastAPI(title=settings.app_name, version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup() -> None:
    await init_db()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": settings.app_name}


app.include_router(router, prefix="/api")
```

### Activity 2.2: Async SQLite Database Initialization

SQLAlchemy creates the required database tables for topics, papers, and conversations. The app uses an async database engine so API calls can perform non-blocking database operations.

Figure 6: Async Database Setup

```python
settings.ensure_data_dir()
engine = create_async_engine(settings.database_url, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def init_db() -> None:
    from app.db import models

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
```

### Activity 2.3: Topic, Paper and Conversation Database Models

The database stores research topics, collected papers, extracted text, embeddings, metadata, and topic-specific conversation history.

Figure 7: Core Database Tables

```python
class TopicRecord(Base):
    __tablename__ = "topics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    topic: Mapped[str] = mapped_column(String(500), index=True)
    report_summary: Mapped[str | None] = mapped_column(Text)
    key_insights: Mapped[str | None] = mapped_column(Text)
    trends: Mapped[str | None] = mapped_column(Text)
    recommended_sources: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class PaperRecord(Base):
    __tablename__ = "papers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id"), index=True)
    title: Mapped[str] = mapped_column(String(1000), index=True)
    full_text: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    embedding_id: Mapped[int | None] = mapped_column(Integer, index=True)
```

### Activity 2.4: Research Report API Endpoint

The `/api/research` endpoint receives a topic request, runs the full LangGraph research workflow, and returns a structured report. If no papers are found, it returns a clear error response.

Figure 8: Research Generation Endpoint

```python
@router.post("/research", response_model=ResearchReport)
async def run_research(request: ResearchRequest) -> ResearchReport:
    report = await workflow.run(
        request.topic,
        request.max_papers,
        request.detail_level,
    )
    if not report.papers:
        raise HTTPException(
            status_code=404,
            detail="No papers were found. Check API keys, network access, or try another topic.",
        )
    return report
```

## MILESTONE 3: Research Collection and Evidence Acquisition Pipeline

This milestone implements the core paper discovery process. It collects research papers from multiple providers, filters non-academic results, ranks stronger evidence, downloads PDFs, extracts text, and enriches missing content with external search/extraction services.

### Activity 3.1: Multi-Provider Parallel Paper Collection

The collector queries all configured providers in parallel, merges their results, removes duplicates, filters blocked sources, and returns the strongest academic papers for the topic.

Figure 9: Parallel Research Collector

```python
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

        ranked = sorted(merged.values(), key=_paper_score, reverse=True)
        return ranked[:max_papers]
```

### Activity 3.2: Default Provider Registry

The backend supports several sources for research discovery. These providers can be enabled or disabled depending on installed dependencies and available API keys.

Figure 10: Research Provider List

```python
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
```

### Activity 3.3: PDF Discovery and Parsing Pipeline

For each paper, the system attempts to locate an open-access PDF using direct URLs, Semantic Scholar, Unpaywall, and arXiv. If a PDF is downloaded successfully, PyMuPDF parses the paper text.

Figure 11: PDF Download and Full-Text Extraction

```python
async def download_one(self, paper: Paper, topic_id: int, topic: str) -> Paper:
    if paper.full_text and len(paper.full_text.strip()) > 500:
        return paper

    pdf_path = _pdf_dir(topic_id, topic) / f"{_safe_filename(paper.title)}.pdf"
    pdf_url: Optional[str] = None

    if _is_pdf_url(paper.url or ""):
        pdf_url = paper.url
    elif _is_pdf_url(paper.pdf_url or ""):
        pdf_url = paper.pdf_url

    if not pdf_url:
        pdf_url = await _semantic_scholar_pdf_url(paper.title)

    if not pdf_url:
        doi = _extract_doi(paper)
        if doi:
            pdf_url = await _unpaywall_pdf_url(doi)

    if not pdf_url:
        pdf_url = await _arxiv_pdf_url(paper.title)

    if pdf_url:
        paper.pdf_url = pdf_url
        downloaded = await _download_pdf(pdf_url, pdf_path)
        if downloaded:
            text = await asyncio.to_thread(_parse_pdf, pdf_path)
            if text and len(text.strip()) > 200:
                paper.full_text = text[:50000]
                return paper

    return paper
```

### Activity 3.4: Tavily and TinyFish Enrichment

If a paper does not have full text after PDF extraction, the enrichment service attempts to fetch readable page text or search-based content.

Figure 12: Full-Text Enrichment Logic

```python
async def enrich(self, paper: Paper) -> Paper:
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
```

## MILESTONE 4: LangGraph Workflow, Knowledge Building and LLM Synthesis

This milestone implements the full research automation graph. It connects paper collection, PDF extraction, enrichment, real-time signals, local knowledge building, FAISS retrieval, LLM report generation, persistence, and embedding into one repeatable workflow.

### Activity 4.1: LangGraph Research Workflow Structure

The ResearchWorkflow defines each processing step as a graph node and connects them in the exact order required for final report generation.

Figure 13: LangGraph Research Pipeline

```python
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
```

### Activity 4.2: Topic Knowledge Builder

The knowledge builder extracts keywords, summaries, paper payloads, top passages, and live signals. This creates a compact topic knowledge object before final LLM synthesis.

Figure 14: Local Topic Knowledge Generation

```python
def build(
    self,
    topic: str,
    papers: list[Paper],
    real_time_signals: list[dict[str, Any]] | None = None,
    max_passages: int = 14,
) -> dict[str, Any]:
    topic_terms = set(_words(topic))
    global_counter: Counter[str] = Counter()
    paper_payloads: list[dict[str, Any]] = []
    passage_candidates: list[dict[str, Any]] = []

    for index, paper in enumerate(papers, start=1):
        text = " ".join([
            paper.title,
            paper.abstract or "",
            paper.description or "",
            paper.full_text or "",
        ])
        words = _words(text)
        local_counter = Counter(words)
        global_counter.update(local_counter)
        keywords = [word for word, _ in local_counter.most_common(12)]
        summary = self._extractive_summary(text, topic_terms, keywords)
        paper.summary = summary or paper.abstract or paper.description or "No readable summary was available."
        paper.insights = keywords[:5]
```

### Activity 4.3: LLM Report Generation Prompt and JSON Output

The report generator asks the LLM to return strict JSON containing the research summary, dynamic report sections, source notes, insights, trends, case studies, causes, impacts, solutions, conclusion, and recommended sources.

Figure 15: Structured LLM Report Generation

```python
async def generate_report(
    self,
    topic: str,
    papers: list[Paper],
    evidence_chunks: list[dict] | None = None,
    real_time_signals: list[dict] | None = None,
    detail_level: str = "beginner",
    merged_knowledge: dict | None = None,
) -> dict:
    topic_context = json.dumps(merged_knowledge, ensure_ascii=True)[:14000]

    prompt = (
        "Create a structured research report from the provided papers and evidence.\n"
        "Return only one valid JSON object. Do not include markdown, code fences, explanations, or prose outside JSON.\n"
        f"Topic: {topic}\n"
        f"Audience level: {detail_level}.\n"
        "Return strict JSON with keys: summary, report_sections, source_notes, basic_information, key_insights, trends, "
        "real_world_scenarios, case_studies, causes, impacts, solutions, conclusion, recommended_sources.\n\n"
        f"Merged topic knowledge JSON:\n{topic_context}"
    )
    response = await self._complete(prompt, json_mode=True)
    parsed = self._parse_json(response)
```

### Activity 4.4: Groq API Integration

The Groq integration sends compact prompts to the selected Groq model and supports JSON mode for structured report output.

Figure 16: Groq Completion Call

```python
async def _complete_groq(
    self,
    prompt: str,
    api_key: str,
    model: str,
    json_mode: bool = False,
) -> str:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": self._compact_prompt(prompt)}],
        "temperature": 0.2,
        "max_tokens": GROQ_MAX_OUTPUT_TOKENS,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=90) as client:
        response = await client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers=headers,
            json=payload,
        )
        response.raise_for_status()
        data = response.json()
    return str(data["choices"][0]["message"]["content"] or "")
```

## MILESTONE 5: Persistence, FAISS Vector Indexing and Evidence-Grounded Chat

This milestone saves reports, papers, evidence files, vector indexes, search mappings, and conversation memory. It enables semantic search and chatbot answers grounded in the selected topic's saved evidence.

### Activity 5.1: Saving Reports and Papers to SQLite

The repository stores the generated topic report and all collected papers in the database. This enables topic listing, paper browsing, and future search operations.

Figure 17: Report Persistence Logic

```python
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

        for paper in papers:
            record = PaperRecord(
                topic_id=topic_record.id,
                title=paper.title,
                abstract=paper.abstract,
                url=paper.url,
                pdf_url=paper.pdf_url,
                source=paper.source,
                full_text=paper.full_text,
                summary=paper.summary,
            )
            session.add(record)

        await session.commit()
```

### Activity 5.2: Topic-Wise JSON Evidence Export

The evidence store writes generated reports, papers, merged knowledge, conversations, and topic memory to the file system. This makes the research output portable and auditable.

Figure 18: Evidence Export Files

```python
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
```

### Activity 5.3: Embedding Service and Text Chunking

The system uses SentenceTransformers to convert text chunks into normalized vectors. Long paper text is split into overlapping chunks for better semantic retrieval.

Figure 19: Embedding and Chunking Logic

```python
class EmbeddingService:
    def __init__(self) -> None:
        self._model = None

    def _load_model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(settings.embedding_model)
        return self._model

    def encode(self, texts: list[str]) -> np.ndarray:
        model = self._load_model()
        vectors = model.encode(texts, normalize_embeddings=True)
        return np.array(vectors, dtype="float32")


def chunk_research_text(text: str, max_chars: int = 1800, overlap: int = 220) -> list[str]:
    compact = re.sub(r"\s+", " ", text or "").strip()
    if not compact:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(compact):
        end = min(start + max_chars, len(compact))
        chunks.append(compact[start:end].strip())
        if end >= len(compact):
            break
        start = max(0, end - overlap)
    return chunks
```

### Activity 5.4: FAISS Vector Search

The FAISS vector store loads or creates a topic-specific index and returns the most relevant paper IDs for a user query.

Figure 20: FAISS Search Function

```python
def search(self, vector: np.ndarray, limit: int) -> list[tuple[int, float]]:
    self._load(vector.shape[1])
    if self._index.ntotal == 0:
        return []

    scores, indexes = self._index.search(vector, limit)
    results: list[tuple[int, float]] = []
    for idx, score in zip(indexes[0], scores[0]):
        if idx < 0 or idx >= len(self._paper_ids):
            continue
        results.append((self._paper_ids[idx], float(score)))
    return results
```

### Activity 5.5: Evidence-Grounded Chat Endpoint

The chat endpoint embeds the user question, retrieves relevant evidence from FAISS, builds paper context, generates an LLM answer, saves the conversation, and updates topic memory.

Figure 21: Topic Chat and Memory Pipeline

```python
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
    answer = await llm.answer_topic_question(topic, request.message, context)

    await repository.add_conversation_message(topic_id, "user", request.message)
    assistant_message = await repository.add_conversation_message(
        topic_id,
        "assistant",
        answer,
        evidence,
    )
    messages = await repository.conversation_for_topic(topic_id)
    evidence_store.save_conversation(topic_id, topic, messages)
    memory_summary = await llm.summarize_conversation_memory(topic, messages)
```

## MILESTONE 6: Frontend Validation and Backend Endpoint Verification

This milestone validates the complete user-facing workflow and confirms that backend endpoints are functioning correctly. It checks report generation, saved topics, paper browsing, insights visualization, semantic search, and evidence-grounded chat.

### Activity 6.1: End-to-End Frontend Workflow Validation

This activity validates the browser workflow from report generation to topic browsing, insights visualization, PDF export, and evidence-grounded chat. The screenshots below are grouped under the frontend flow because they show how the user interacts with the completed application.

Figure 40: Research Page Input and Report Generation Panel

![Figure 40: Research Page Input and Report Generation Panel](<C:/Users/Vinay Kumar/Pictures/Screenshots/Screenshot 2026-05-16 235036.png>)

- Represents the main research screen where the user enters the topic "Diffusion Model", selects the paper limit, chooses the advanced understanding level, and starts report generation.
- Validates that the frontend connects to the backend successfully, shown by the API online status, and that the Research page can generate a report from user input.

Figure 41: Generated AI Research Notebook Summary and Case Study Relationship Graph

![Figure 41: Generated AI Research Notebook Summary and Case Study Relationship Graph](<C:/Users/Vinay Kumar/Pictures/Screenshots/Screenshot 2026-05-16 235050.png>)

- Represents the generated report overview for "Diffusion Model", including the topic summary, number of papers, detail level, and synthesis source.
- Represents the visual case-study map that links a research case to cause, solution, impact, scenario, and supporting evidence.
- Validates that the backend response is rendered properly and that generated report fields are transformed into structured visual relationships for easier interpretation.

Figure 42: Professional Report and Source Quality Panel

![Figure 42: Professional Report and Source Quality Panel](<C:/Users/Vinay Kumar/Pictures/Screenshots/Screenshot 2026-05-16 235105.png>)

- Represents the detailed professional report sections and source quality metrics such as full-text papers, academic sources, secondary sources, and live web signals.
- Validates that the application can display both synthesized report content and evidence quality information in a readable dashboard layout.

Figure 43: PDF Export Preview

![Figure 43: PDF Export Preview](<C:/Users/Vinay Kumar/Pictures/Screenshots/Screenshot 2026-05-16 235138.png>)

- Represents the browser print/export screen where the generated research report is prepared for saving as a PDF.
- Validates that the report export feature works and that the report layout is printable in landscape format.

Figure 44: Saved Topics and Paper Evidence Page

![Figure 44: Saved Topics and Paper Evidence Page](<C:/Users/Vinay Kumar/Pictures/Screenshots/Screenshot 2026-05-16 235156.png>)

- Represents the Topics page where saved research spaces are listed and the selected topic displays its collected paper evidence set.
- Validates that saved topics and paper metadata are persisted correctly and can be retrieved from the backend.

Figure 45: Topic Intelligence Dashboard Overview

![Figure 45: Topic Intelligence Dashboard Overview](<C:/Users/Vinay Kumar/Pictures/Screenshots/Screenshot 2026-05-16 235213.png>)

- Represents the Insights page showing chart groups, paper count, full-text source count, live signal count, and graph statistics for the selected topic.
- Validates that saved report analytics are loaded from the backend and rendered as a topic intelligence dashboard.

Figure 46: Evidence Details Section

![Figure 46: Evidence Details Section](<C:/Users/Vinay Kumar/Pictures/Screenshots/Screenshot 2026-05-16 235232.png>)

- Represents the detailed evidence cards that explain the strongest evidence themes and their supporting sources.
- Validates that the frontend can expand graph statistics into evidence-level explanations with source, year, and contribution details.

Figure 47: Evidence-Grounded Chat and Topic Memory

![Figure 47: Evidence-Grounded Chat and Topic Memory](<C:/Users/Vinay Kumar/Pictures/Screenshots/Screenshot 2026-05-16 235340.png>)

- Represents the Chat page where the user asks a research question and receives a structured answer with a topic memory summary.
- Validates that the chatbot uses the selected topic context, retrieves evidence, generates a response, and updates durable memory.

### Activity 6.2: Backend Endpoint Verification

The backend endpoint verification confirms that the FastAPI server receives frontend requests and returns successful responses for saved topics, papers, reports, conversations, memory, and chat.

Figure 48: Backend Endpoint Verification in Terminal

![Figure 48: Backend Endpoint Verification in Terminal](<C:/Users/Vinay Kumar/Pictures/Screenshots/Screenshot 2026-05-16 235353.png>)

- Represents the terminal server logs showing multiple successful `200 OK` responses for endpoints such as `/api/topics/2/papers`, `/api/topics`, `/api/topics/2/report`, `/api/topics/2/conversation`, `/api/topics/2/memory`, and `/api/topics/2/chat`.
- Validates that the backend endpoints are working correctly during frontend usage and that both `GET` and `POST` requests complete without server-side errors.

The current project already contains saved topic exports for:

- Reinforcement Learning
- Diffusion Model

Each saved topic includes structured report data, collected paper records, merged topic knowledge, FAISS indexes, chunk metadata, and conversation files. These examples demonstrate that the system can create reusable research workspaces instead of producing one-time answers.

## Conclusion

Auto Research Assistant is a complete AI-powered research intelligence platform that automates literature discovery, evidence extraction, report synthesis, semantic search, and topic-specific chat. Its combination of FastAPI, LangGraph, FAISS, SentenceTransformers, SQLite, Groq/Gemini LLMs, and a browser-based frontend makes it suitable for students, researchers, analysts, and teams that need fast, organized, and evidence-backed research workflows.
