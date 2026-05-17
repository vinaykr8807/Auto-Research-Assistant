# Auto Research Assistant

**Auto Research Assistant** is a full-stack AI research notebook that discovers academic papers, extracts readable evidence, retrieves relevant passages with FAISS, synthesizes structured reports with Groq/Gemini, and presents the result through a polished browser dashboard.

The goal is to help students, researchers, and technical learners move from scattered search results and raw PDFs to a clean, evidence-backed research report with case studies, citation cards, insight charts, topic memory, chat, and PDF export.

![Auto Research Assistant Architecture](docs/architecture.png)

## Project Objectives

- Convert a research topic into a structured, readable, evidence-grounded report.
- Collect papers and live research signals from multiple providers instead of relying on one search source.
- Extract full text from PDFs and academic sources whenever available.
- Use semantic retrieval so the final answer is grounded in the most relevant evidence chunks.
- Generate professional reports at beginner, intermediate, or advanced depth.
- Provide clean source notes, case studies, citation cards, and insight charts instead of raw scraped text.
- Save topics, papers, reports, conversations, FAISS indexes, and topic memory for later use.
- Allow users to chat with saved research evidence.
- Export a clean printable PDF report without raw debug references.

## Key Features

### AI Research Notebook

- Topic-based research report generation.
- Audience levels: beginner, intermediate, and advanced.
- Professional report sections generated dynamically for each topic.
- Technical notation and mathematical explanations when relevant.
- Clean summary, findings, applications, limitations, future work, and conclusion.

### Multi-Provider Paper Discovery

- DuckDuckGo research search.
- Serper Scholar / web search support.
- Tavily live search and raw content enrichment.
- Optional academic providers through `requirements-optional-academic.txt`.
- Deduplication and provider-aware source metadata.

### PDF and Full-Text Extraction

- Attempts direct PDF discovery.
- Uses arXiv, Semantic Scholar, Unpaywall-style DOI lookup, and direct URL strategies.
- Parses PDF text with PyMuPDF.
- Performs gap-fill extraction for sources without readable paper text.

### FAISS Evidence Retrieval

- Chunks extracted paper text.
- Embeds chunks with Sentence Transformers.
- Stores topic-specific FAISS indexes.
- Retrieves the strongest evidence passages before final synthesis.

### Groq / Gemini Synthesis

- Groq Llama 3.3 70B support for report generation.
- Gemini fallback support when configured.
- Generates structured JSON reports.
- Produces source notes, case studies, key insights, trends, causes, impacts, solutions, scenarios, and recommended sources.
- Uses Groq evidence review inside advanced diagnostics instead of raw first-line PDF text.

### Case Study Relationship Graph

- Shows each case study as a connected flow:
  - case
  - cause
  - solution
  - impact
  - scenario
  - supporting evidence
- Cleans raw page fragments and metadata before rendering.
- Helps users understand how examples connect to the evidence base.

### Citation Library

- Displays source title, year, type, source host, contribution, useful insight, and source link.
- Infers years from metadata, URLs, arXiv IDs, snippets, and full text when provider metadata is missing.
- Hides generic or repeated limitation text.
- Cleans page chrome, author metadata, arXiv boilerplate, and broken PDF text.

### Insights Dashboard

- Evidence themes.
- Publication insights.
- Evidence depth.
- Source quality breakdown.
- Chart detail cards with summarized explanation rather than raw snippet dumps.

### Topic Memory and Chat

- Saves researched topics.
- Stores papers, reports, and conversations in SQLite.
- Saves per-topic FAISS evidence.
- Supports follow-up chat against saved topic evidence.
- Uses summarized memory for topic conversations.

### PDF Export

- Exports rendered report through the browser print dialog.
- Hides raw diagnostics, raw evidence snippets, source action links, citation raw text, and debug traces in print mode.
- Keeps the polished report, case study graph, citation cards, and notebook content.

## Technology Stack

| Layer | Tools |
|---|---|
| Frontend | HTML, CSS, JavaScript, Lucide icons |
| Backend | FastAPI, Python, Uvicorn |
| Workflow | LangGraph-style research workflow orchestration |
| Database | SQLite with SQLAlchemy async sessions |
| Vector Search | FAISS |
| Embeddings | Sentence Transformers |
| PDF Parsing | PyMuPDF |
| LLM Synthesis | Groq Llama 3.3, optional Gemini |
| Search Providers | DuckDuckGo, Serper, Tavily, optional academic providers |
| Storage | `backend/data/research.db`, `backend/data/topics/*`, FAISS indexes, JSON evidence files |

## Architecture Overview

The system follows this flow:

1. The user enters a topic in the frontend dashboard.
2. The frontend sends a REST request to the FastAPI backend.
3. The backend discovers papers and live web signals.
4. PDF discovery and full-text extraction run for available sources.
5. Extracted text is chunked and embedded.
6. FAISS retrieves high-similarity evidence chunks.
7. Groq or Gemini synthesizes the final structured report.
8. SQLite and topic folders store the report, papers, evidence, and conversation memory.
9. The frontend renders the AI Research Notebook, case graph, citation library, insights, diagnostics, chat, and PDF export.

## Repository Structure

```text
.
├── backend/
│   ├── app/
│   │   ├── api/                 # FastAPI routes
│   │   ├── core/                # Settings and configuration
│   │   ├── db/                  # SQLAlchemy database models/session
│   │   ├── models/              # Pydantic schemas
│   │   ├── services/            # Providers, LLM, PDFs, FAISS, repository
│   │   └── workflows/           # Research workflow graph
│   ├── requirements.txt
│   ├── requirements-optional-academic.txt
│   └── run.py
├── frontend/
│   ├── index.html               # Research page
│   ├── topics.html              # Saved topics page
│   ├── insights.html            # Topic intelligence charts
│   ├── chat.html                # Topic chat
│   └── assets/
│       ├── app.js
│       └── styles.css
├── docs/
│   └── architecture.png
├── PROJECT_REPORT.md
├── project_report.docx
├── analyst.py
├── md_to_docx.py
├── .env.example
└── README.md
```

## Backend API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Health check |
| `POST` | `/api/research` | Run a complete research workflow |
| `GET` | `/api/topics` | List saved topics |
| `GET` | `/api/topics/{topic_id}/papers` | Get papers for a topic |
| `GET` | `/api/topics/{topic_id}/report` | Get saved report |
| `POST` | `/api/topics/{topic_id}/search` | Semantic evidence search |
| `POST` | `/api/topics/{topic_id}/chat` | Chat with topic evidence |
| `GET` | `/api/topics/{topic_id}/conversation` | Get saved conversation |
| `GET` | `/api/topics/{topic_id}/memory` | Get summarized topic memory |

## Setup Instructions

### 1. Clone the Repository

```bash
git clone https://github.com/vinaykr8807/Auto-Research-Assistant.git
cd Auto-Research-Assistant
```

### 2. Create a Python Virtual Environment

```bash
cd backend
python -m venv .venv
.\.venv\Scripts\activate
```

On macOS/Linux:

```bash
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

Optional academic providers can be installed separately:

```bash
pip install -r requirements-optional-academic.txt
```

Some optional academic packages may require Microsoft C++ Build Tools on Windows.

### 4. Configure Environment Variables

Copy the example file:

```bash
copy ..\.env.example .env
```

On macOS/Linux:

```bash
cp ../.env.example .env
```

Fill in the API keys you want to use:

```env
SERPER_API_KEY=your_serper_key
TAVILY_API_KEY=your_tavily_key
GROQ_API_KEY=your_groq_key
GROQ_MODEL=llama-3.3-70b-versatile
```

At minimum, configure a Groq key for high-quality AI synthesis. Search providers are recommended for richer evidence discovery.

### 5. Run the Backend

```bash
python run.py
```

The application runs at:

```text
http://127.0.0.1:8005
```

FastAPI docs:

```text
http://127.0.0.1:8005/docs
```

### 6. Open the Frontend

Open:

```text
http://127.0.0.1:8005/index.html
```

The frontend sidebar also lets you change the backend URL if needed.

## How to Use

1. Open the Research page.
2. Enter a topic, for example:
   - `MediaPipe`
   - `Gradient Descent`
   - `ADASYN`
   - `SVM`
   - `AI in Enterprise`
3. Choose the paper limit.
4. Select beginner, intermediate, or advanced.
5. Click **Generate report**.
6. Review the AI Research Notebook, case graph, citation cards, source quality, and diagnostics.
7. Open the Insights page to inspect evidence themes, publication insights, and evidence depth.
8. Use Chat for follow-up questions about saved topic evidence.
9. Use Export PDF to save a clean printable report.

## Runtime Data

Runtime files are created under:

```text
backend/data/
```

This includes:

- SQLite database
- downloaded PDFs
- FAISS indexes
- chunk metadata
- saved reports
- topic memory
- conversation files

These files are intentionally ignored by Git because they are generated locally and may contain large evidence files or private research history.

## Notes on PDF Export

The app hides raw diagnostics and raw evidence snippets during print export. If the browser still adds the date, page title, or URL at the top or bottom of each PDF page, disable **Headers and footers** in the browser print dialog.

## Future Improvements

- Add direct server-side PDF generation.
- Add user authentication and multi-user topic spaces.
- Add citation formats such as APA, MLA, IEEE, and BibTeX.
- Add document upload mode for user-provided PDFs.
- Add better source authority scoring.
- Add background jobs for long-running research tasks.
- Add deployed Docker configuration.

## Project Summary

Auto Research Assistant is a complete AI research workflow application. It combines paper discovery, PDF extraction, semantic retrieval, FAISS vector search, Groq synthesis, SQLite persistence, insight visualization, chat memory, and PDF export into one practical research notebook.

The main strength of the project is that it turns scattered academic sources into structured, readable, and evidence-backed research reports.

