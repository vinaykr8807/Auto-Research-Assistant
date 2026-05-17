# Auto Research Assistant Backend

FastAPI backend for collecting research papers from multiple sources in parallel, downloading and parsing open-access PDFs, enriching with Tavily, summarizing with Groq/Gemini rotation, and storing topic-wise evidence with SQLite + FAISS.

## Setup

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Fill in API keys in `.env`:

```env
SERPER_API_KEY=...
TAVILY_API_KEY=...
GROQ_API_KEY=...
GROQ_API_KEYS=...
GROQ_MODELS=llama-3.1-8b-instant,llama-3.3-70b-versatile,openai/gpt-oss-20b,openai/gpt-oss-120b,qwen/qwen3-32b
GEMINI_API_KEY=...
GEMINI_API_KEYS=...
GEMINI_MODELS=gemini-2.5-flash,gemini-2.0-flash,gemini-2.5-flash-lite-preview-09-2025
```

## Run

```bash
python run.py
```

App and API docs:

```text
http://127.0.0.1:8005
http://127.0.0.1:8005/docs
```

## Main Endpoints

- `POST /api/research` - run a full research workflow for a topic
- `GET /api/topics` - list researched topics
- `GET /api/topics/{topic_id}/papers` - get saved papers for a topic
- `POST /api/topics/{topic_id}/search` - semantic search over one topic's saved papers
- `POST /api/topics/{topic_id}/chat` - ask questions against one topic's paper evidence
- `GET /api/topics/{topic_id}/conversation` - get saved topic conversation
- `GET /api/topics/{topic_id}/memory` - get Groq-summarized topic conversation memory
- `GET /health` - health check

## Research Pipeline (7 steps)

```text
collect → pdf_download → enrich → signals → summarize → retrieve → report → save → embed
```

| Step | What happens |
|---|---|
| collect | Queries Serper Scholar, Tavily, and optional academic providers in parallel |
| **pdf_download** | **NEW** — Tries Semantic Scholar, Unpaywall (DOI), arXiv, and direct URL to find & download open-access PDFs; parses full text with PyMuPDF |
| enrich | Tavily gap-fill: extracts text for any papers that still lack full text after the PDF step |
| signals | Collects 8 live Tavily+Serper signals for trends/stats |
| summarize | Builds merged keyword+passage JSON locally (no LLM call per paper) |
| retrieve | Chunks all text, embeds with SentenceTransformers, selects top-10 FAISS passages |
| report | Single Groq/Gemini call with full evidence, grounded case study rules, and explicit trend signals |
| save | Saves to SQLite; relocates staging PDFs to the correct topic folder |
| embed | Rebuilds per-topic FAISS index and persists chunk metadata |

## PDF Storage Layout

Downloaded PDFs are stored alongside the other evidence files:

```text
data/topics/0001-multimodal-ai/
  pdfs/
    multimodal-ai-the-future-of-integrated-intelligence.pdf
    top-8-most-influential-arxiv-papers-on-multimodal-ai.pdf
  papers.json
  report.json
  faiss.index
  faiss.chunks.json
  conversation.json
  conversation_memory.json
  merged_topic_knowledge.json
```

## Optional Academic Providers

The default install avoids Windows build failures from packages such as `findpapers`, which depends on `edlib`.

To enable extra providers after installing Microsoft C++ Build Tools:

```bash
pip install -r requirements-optional-academic.txt
```

Then set the provider flags in `.env`, for example:

```env
SCHOLARLY_ENABLED=true
FINDPAPERS_ENABLED=true
LITSTUDY_ENABLED=true
```

