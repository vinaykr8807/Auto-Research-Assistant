"""
analyst.py – Professional Analyst Agent Pipeline
Researcher → Analyst → Writer  (mirrors the sample script structure)
"""
import json, re, os
from langchain_groq import ChatGroq
from tools.web_tools import web_search_structured

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")


def _llm():
    return ChatGroq(model="llama-3.3-70b-versatile", temperature=0.2, api_key=GROQ_API_KEY)


# ── 1. Researcher Agent ──────────────────────────────────────
async def researcher_agent(query: str, mode: str = "market") -> dict:
    """Fetches live + structured data using Serper + Tavily."""
    search_result = web_search_structured(query)
    return search_result


# ── 2. Analyst Agent ────────────────────────────────────────
async def analyst_agent(topic: str, research_data: dict, context: str = "market") -> dict:
    """
    Parses research_data and generates structured analysis.
    Returns: quick_summary, analysis_text, chart_data, stats
    """
    sources_text = "\n".join(
        f"- [{r['source']}] {r['title']}: {r['snippet']}"
        for r in research_data.get("sources", [])[:8]
    )
    ai_summary_raw = research_data.get("ai_summary", "")

    prompt = f"""
You are an expert Indian Business Intelligence Analyst specializing in CRM, sales, and market research.

TOPIC: {topic}
CONTEXT TYPE: {context}  (market / sales / churn / marketing / deals)

LIVE RESEARCH DATA:
AI Summary: {ai_summary_raw}
Sources:
{sources_text}

YOUR TASK:
1. Provide a 2-3 sentence QUICK SUMMARY of the current status for a dashboard overview.
2. Write a detailed qualitative analysis covering financial health, market position, and CRM implications.
3. Generate 6-8 realistic numerical data points for a trend chart (e.g., monthly revenue, sentiment score, deal closures). These MUST be plausible numbers given the topic.
4. Extract or estimate key metrics (growth rate, market size, sentiment, risk level).

OUTPUT FORMAT – Return EXACTLY in this format (do NOT skip any section):

---QUICK_SUMMARY---
(Your 2-3 sentence summary here, concise and business-focused)

---ANALYSIS---
## Executive Summary
(2 paragraphs on overall situation)

## Market Position & Financial Health
(Detailed paragraph with specific numbers)

## Key Trends & Opportunities
(Bullet points with actionable insights)

## Risk Assessment
(Brief risk factors)

## CRM Recommendation
(Specific action for a CRM/sales team)

---METRICS---
{{
    "chart_data": [
        {{"label": "Jan", "value": 0}},
        {{"label": "Feb", "value": 0}},
        {{"label": "Mar", "value": 0}},
        {{"label": "Apr", "value": 0}},
        {{"label": "May", "value": 0}},
        {{"label": "Jun", "value": 0}},
        {{"label": "Jul", "value": 0}},
        {{"label": "Aug", "value": 0}}
    ],
    "stats": {{
        "growth_rate": "X%",
        "market_size": "₹X Cr",
        "sentiment": "Positive/Neutral/Negative",
        "risk_level": "Low/Medium/High",
        "confidence": "X%"
    }}
}}

IMPORTANT: Fill ALL numerical values in chart_data with realistic figures. Do not leave zeros.
"""

    llm = _llm()
    raw = llm.invoke(prompt).content

    try:
        parts = re.split(r'---QUICK_SUMMARY---|---ANALYSIS---|---METRICS---', raw)
        quick_summary  = parts[1].strip() if len(parts) > 1 else "Analysis complete."
        analysis_text  = parts[2].strip() if len(parts) > 2 else raw
        json_block     = parts[3].strip() if len(parts) > 3 else "{}"

        clean_json = re.sub(r'```json\n?|```', '', json_block).strip()
        data       = json.loads(clean_json)

        chart_data = data.get("chart_data", [])
        stats      = data.get("stats", {})

    except Exception as e:
        print(f"[Analyst] Parsing error: {e}")
        quick_summary = "Analysis complete."
        analysis_text = raw
        chart_data    = []
        stats         = {"growth_rate": "N/A", "market_size": "N/A",
                         "sentiment": "Neutral", "risk_level": "Medium", "confidence": "N/A"}

    return {
        "quick_summary": quick_summary,
        "analysis":      analysis_text,
        "chart_data":    chart_data,
        "stats":         stats,
    }


# ── 3. Writer Agent (Comprehensive Report) ─────────────────
async def writer_agent(topic: str, analysis_text: str, stats: dict, context: str = "market") -> str:
    """Generates a full markdown report tailored to context."""
    context_labels = {
        "market":    ("SENIOR MARKET INTELLIGENCE ANALYST", "Market Intelligence Report"),
        "sales":     ("SENIOR SALES STRATEGIST",           "Sales Performance Report"),
        "churn":     ("CUSTOMER SUCCESS DIRECTOR",         "Churn Risk Analysis Report"),
        "marketing": ("CHIEF MARKETING OFFICER",           "Campaign Intelligence Report"),
        "deals":     ("VP OF SALES",                       "Deal Pipeline Report"),
    }
    persona, report_type = context_labels.get(context, context_labels["market"])

    prompt = f"""
ACT AS A {persona}. Generate an exhaustive {report_type} on: {topic}

REFERENCE DATA:
- Growth Rate: {stats.get('growth_rate', 'N/A')}
- Market Size: {stats.get('market_size', 'N/A')}
- Sentiment: {stats.get('sentiment', 'N/A')}
- Risk Level: {stats.get('risk_level', 'N/A')}
- Analysis: {analysis_text[:2000]}

REQUIRED FORMAT – Use Level 2 Markdown Headers (##) for every section:

## Executive Summary
(2 strong paragraphs – include the market size, growth rate, and risk level in first paragraph)

## { 'Revenue & Market Dynamics' if context in ['market','sales'] else 'Customer Behavior & Patterns' } (2024–2026)
(Detailed with specific numbers from the data)

## Competitive Landscape & Positioning
(Paragraph on key players and differentiation)

## {"Campaign & Engagement Strategy" if context == "marketing" else "Risk Assessment (Macro & Micro)"}
(Specific risks or campaign tactics depending on context)

## Strategic Recommendations for Indian Market
1. (Specific, actionable point with INR figures or %)
2. (Second point)
3. (Third point)

## Conclusion
(2 sentences closing summary)

DO NOT BE BRIEF. Write like a senior professional analyst report. Use ₹ for currencies.
"""

    llm = _llm()
    return llm.invoke(prompt).content


# ── 4. Full Pipeline Orchestrator ───────────────────────────
async def run_full_analysis(query: str, context: str = "market") -> dict:
    """
    Runs the complete: Researcher → Analyst → Writer pipeline.
    Returns all data needed for the professional UI.
    """
    print(f"🔬 [Pipeline] Starting full analysis for '{query}' [{context}]")

    # Step 1: Research
    research = await researcher_agent(query, mode=context)

    # Step 2: Analyse
    analysis_result = await analyst_agent(query, research, context=context)

    # Step 3: Write comprehensive report
    full_report = await writer_agent(
        topic        = query,
        analysis_text= analysis_result["analysis"],
        stats        = analysis_result["stats"],
        context      = context
    )

    return {
        "query":         query,
        "context":       context,
        "quick_summary": analysis_result["quick_summary"],
        "analysis":      analysis_result["analysis"],
        "full_report":   full_report,
        "chart_data":    analysis_result["chart_data"],
        "stats":         analysis_result["stats"],
        "sources":       research.get("sources", []),
        "ai_summary":    research.get("ai_summary", ""),
    }
