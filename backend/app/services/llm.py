import asyncio
import json
import logging
import re
from urllib.parse import urlparse

import httpx

from app.core.config import settings
from app.models.schemas import ConversationMessage, Paper

logger = logging.getLogger(__name__)

GROQ_PROMPT_CHAR_LIMIT = 7200
CHAT_CONTEXT_CHAR_LIMIT = 5600
MEMORY_TRANSCRIPT_CHAR_LIMIT = 5200
GROQ_MAX_OUTPUT_TOKENS = 1400
MAX_EVIDENCE_YEAR = 2027


class GroqResearchLLM:
    async def summarize_papers(self, topic: str, papers: list[Paper]) -> list[Paper]:
        limiter = asyncio.Semaphore(2)

        async def _summarize_with_limit(paper: Paper) -> Paper:
            async with limiter:
                return await self.summarize_paper(topic, paper)

        tasks = [_summarize_with_limit(paper) for paper in papers]
        return await asyncio.gather(*tasks)

    async def summarize_paper(self, topic: str, paper: Paper) -> Paper:
        content = paper.full_text or paper.abstract or paper.description or ""
        if not content:
            paper.summary = "No abstract or readable content was available."
            paper.insights = []
            return paper

        prompt = (
            "Summarize this research paper for a research assistant.\n"
            f"Topic: {topic}\n"
            f"Title: {paper.title}\n"
            "Return compact JSON with keys summary and insights, where insights is a list of 3 strings.\n\n"
            f"Content:\n{content[:9000]}"
        )
        response = await self._complete(prompt, json_mode=True)
        parsed = self._parse_json(response)
        paper.summary = self._text_value(parsed.get("summary") or response[:1000], 1000)
        paper.insights = self._string_list(parsed.get("insights") or [], max_items=3)
        return paper

    async def generate_report(
        self,
        topic: str,
        papers: list[Paper],
        evidence_chunks: list[dict] | None = None,
        real_time_signals: list[dict] | None = None,
        detail_level: str = "beginner",
        merged_knowledge: dict | None = None,
    ) -> dict:
        if merged_knowledge:
            topic_context = json.dumps(merged_knowledge, ensure_ascii=True)[:14000]
        else:
            paper_notes = "\n\n".join(
                f"Title: {paper.title}\nSummary: {paper.summary}\nInsights: {paper.insights}"
                for paper in papers
            )
            chunk_notes = "\n\n".join(
                (
                    f"Selected passage from {item.get('title')} "
                    f"(score {float(item.get('score', 0.0)):.3f}):\n{item.get('text', '')}"
                )
                for item in (evidence_chunks or [])
            )
            topic_context = (
                f"Selected paper passages:\n{chunk_notes[:9000]}\n\n"
                f"Paper summaries:\n{paper_notes[:5000]}"
            )

        signal_notes = "\n".join(
            f"- [{item.get('source')}] {item.get('title')}: {item.get('snippet')} ({item.get('url')})"
            for item in (real_time_signals or [])
        )

        # Extract forward-looking trend signals from snippets
        trend_signals = self._extract_trend_signals(real_time_signals or [], merged_knowledge or {})

        # Build grounded paper list for case study anchoring
        paper_titles_block = "\n".join(
            f"{i+1}. Title: {p.title} | Source: {p.source} | URL: {p.url or 'N/A'} | Evidence: {self._clean_fallback_text(p.summary or p.abstract or p.description or '')[:260]}"
            for i, p in enumerate(papers)
        )

        level_rules = self._detail_level_rules(detail_level)
        prompt = (
            "Create a structured research report from the provided papers and evidence.\n"
            "Return only one valid JSON object. Do not include markdown, code fences, explanations, or prose outside JSON.\n"
            f"Topic: {topic}\n"
            f"Audience level: {detail_level}.\n"
            f"{level_rules}\n"
            "The selected audience level must visibly change vocabulary, depth, examples, and use of formulas. "
            "Keep the same JSON keys at every level, but change the writing style and technical depth strongly.\n"
            "Use the selected paper passages first. Use real-time signals only as external context "
            "and do not invent exact numbers that are not present in the source material.\n\n"
            "CASE STUDY GROUNDING RULE (MANDATORY): case_studies must ONLY reference "
            "papers, products, or organizations that are EXPLICITLY named in the evidence passages or "
            "paper titles listed below. Do NOT invent model names, metrics, or organizations that are not "
            "in the provided text. Write each case study as a clean 2-3 sentence application summary. "
            "Do not paste raw titles, author lists, arXiv metadata, website navigation text, citation widgets, "
            "submission history, checkboxes, comments, or page chrome. If fewer than 2 grounded case studies exist, return fewer items.\n\n"
            f"Available paper titles (use ONLY these for case studies):\n{paper_titles_block}\n\n"
            "TRENDS RULE: The trends list must reflect direction-of-change information from the "
            "provided evidence and signals. Use the trend signals section below. "
            "If the evidence contains forward-looking statements, extract them as trend items. "
            "Never return an empty trends list if trend signals are provided.\n\n"
            "Return strict JSON with keys: summary, report_sections, source_notes, basic_information, key_insights, trends, "
            "real_world_scenarios, case_studies, causes, impacts, solutions, conclusion, "
            "recommended_sources. basic_information, key_insights, trends, real_world_scenarios, case_studies, causes, impacts, solutions, and recommended_sources must be lists of strings. "
            "report_sections must be a list of 5-7 objects with title and body fields. Titles must be dynamic for the topic, not fixed template labels. "
            "Each body must be a readable professional paragraph of 120-180 words grounded in the evidence, with no raw scraped navigation text. "
            "One report_sections item must be titled Mathematical Formulation or Technical Notation when the topic has a known mathematical basis. "
            "That section must include 1-3 LaTeX equations using display delimiters like \\[ ... \\] and explain each symbol in plain language. "
            "For SVM, include the margin optimization objective and decision function when evidence supports SVM. For transformer topics, include self-attention when relevant. "
            "source_notes must be a list of objects with title, source, contribution, insight, limitation, and url fields. "
            "Explain what each source contributes in plain language instead of dumping raw text. Remove page UI, author-list boilerplate, "
            "submission metadata, comments, checkboxes, and citation-widget text from source_notes.\n"
            "Every list item must be self-contained and specific; avoid generic one-line labels.\n"
            "Section uniqueness rules: do not copy the same idea across Basic Information, Causes, "
            "Impacts, Solutions, Scenarios, Case Studies, Key Insights, and Trends. Each section must "
            "answer its own purpose.\n\n"
            f"Merged topic knowledge JSON:\n{topic_context}\n\n"
            f"Trend signals from web:\n{trend_signals[:3000]}\n\n"
            f"Real-time web signals:\n{signal_notes[:3000]}"
        )
        response = await self._complete(prompt, json_mode=True)
        parsed = self._parse_json(response)
        fallback_report = self._normalize_report_shape(self._evidence_fallback_report(
            topic,
            papers,
            evidence_chunks or [],
            real_time_signals or [],
            detail_level,
            merged_knowledge or {},
        ))
        report = {
            "summary": parsed.get("summary") or "Report could not be generated.",
            "report_sections": parsed.get("report_sections") or [],
            "source_notes": parsed.get("source_notes") or [],
            "basic_information": parsed.get("basic_information") or [],
            "key_insights": parsed.get("key_insights") or [],
            "trends": parsed.get("trends") or [],
            "real_world_scenarios": parsed.get("real_world_scenarios") or [],
            "case_studies": parsed.get("case_studies") or [],
            "causes": parsed.get("causes") or [],
            "impacts": parsed.get("impacts") or [],
            "solutions": parsed.get("solutions") or [],
            "conclusion": parsed.get("conclusion") or "",
            "recommended_sources": parsed.get("recommended_sources") or [],
        }
        report = self._normalize_report_shape(report)
        if self._report_is_empty(report) or self._report_has_prompt_leak(report):
            logger.warning("Final synthesis returned empty or malformed JSON; using evidence fallback for %s", topic)
            report = fallback_report
            report["synthesis_source"] = "fallback"
        else:
            report["synthesis_source"] = "groq_json"
            for key, value in fallback_report.items():
                if key in {"summary", "conclusion"}:
                    if not report.get(key) or report[key] == "Report could not be generated.":
                        report[key] = value
                elif not report.get(key):
                    report[key] = value
        report = self._normalize_report_shape(report)
        report["report_sections"] = self._clean_report_sections(report.get("report_sections") or [])
        if self._looks_like_page_chrome(str(report.get("summary") or "")):
            report["summary"] = fallback_report["summary"]
        if not report.get("report_sections"):
            report["report_sections"] = self._build_report_sections(topic, report, papers, real_time_signals or [], detail_level)
        report["report_sections"] = self._ensure_math_section(topic, report["report_sections"], detail_level)
        report["source_notes"] = self._build_source_notes(topic, papers, real_time_signals or [])
        return self._dedupe_report_lists(report)

    def _report_is_empty(self, report: dict) -> bool:
        list_keys = [
            "basic_information",
            "key_insights",
            "trends",
            "real_world_scenarios",
            "case_studies",
            "causes",
            "impacts",
            "solutions",
            "recommended_sources",
        ]
        return (
            report.get("summary") == "Report could not be generated."
            and not report.get("conclusion")
            and not any(report.get(key) for key in list_keys)
        )

    def _report_has_prompt_leak(self, report: dict) -> bool:
        candidates = [
            str(report.get("summary") or ""),
            str(report.get("conclusion") or ""),
            " ".join(str(item.get("body") or "") for item in report.get("report_sections") or [] if isinstance(item, dict)),
        ]
        return any(self._looks_like_prompt_text(value) for value in candidates)

    def _evidence_fallback_report(
        self,
        topic: str,
        papers: list[Paper],
        evidence_chunks: list[dict],
        real_time_signals: list[dict],
        detail_level: str,
        merged_knowledge: dict,
    ) -> dict:
        evidence_sentences = self._fallback_sentences(topic, papers, evidence_chunks, merged_knowledge)
        primary = evidence_sentences[0] if evidence_sentences else f"{topic} is described by the collected evidence as a research topic with available paper-level support."
        secondary = evidence_sentences[1] if len(evidence_sentences) > 1 else primary
        tertiary = evidence_sentences[2] if len(evidence_sentences) > 2 else secondary
        paper_titles = [paper.title for paper in papers if paper.title]
        source_titles = [item.get("title") for item in real_time_signals if item.get("title")]
        source_urls = []
        for paper in papers:
            if paper.url:
                source_urls.append(f"{paper.title}: {paper.url}")
        for signal in real_time_signals:
            if signal.get("url"):
                source_urls.append(f"{signal.get('title', 'Web signal')}: {signal['url']}")

        if detail_level == "advanced":
            mechanism_prefix = "At an advanced level, the evidence indicates"
        elif detail_level == "intermediate":
            mechanism_prefix = "Mechanistically, the evidence indicates"
        else:
            mechanism_prefix = "In simple terms, the evidence indicates"

        return {
            "summary": f"{topic}: {primary}",
            "report_sections": [],
            "source_notes": [],
            "basic_information": [
                f"{topic} is grounded in {len(papers)} collected paper result{'s' if len(papers) != 1 else ''}; the strongest retrieved passage says: {primary}",
                f"The retrieved material emphasizes this central mechanism or finding: {secondary}",
                f"The report is based on paper text plus {len(real_time_signals)} live web signal{'s' if len(real_time_signals) != 1 else ''}, so graph statistics and references remain evidence-backed even when model JSON parsing fails.",
            ],
            "key_insights": [
                f"{mechanism_prefix} that {primary}",
                f"A second evidence point is that {secondary}",
                f"For practical interpretation, {tertiary}",
            ],
            "trends": self._fallback_trends(topic, real_time_signals, evidence_sentences),
            "real_world_scenarios": [
                f"Use {topic} when the application has the same problem structure described in the evidence: {primary}",
                f"Operational teams should validate it on held-out data because the retrieved evidence focuses on learning behavior and evaluation rather than universal deployment guarantees.",
            ],
            "case_studies": [
                f"{paper_titles[0]} is the primary grounded case: {primary}",
                f"{paper_titles[1] if len(paper_titles) > 1 else paper_titles[0] if paper_titles else topic} provides supporting context: {secondary}",
            ],
            "causes": [
                f"The motivating cause in the evidence is the data or modeling condition described here: {primary}",
                f"The supporting papers repeatedly point to uneven evidence distribution, hard examples, or evaluation pressure as reasons the method matters.",
            ],
            "impacts": [
                f"The main impact is that model behavior changes around the difficult cases highlighted by the evidence: {secondary}",
                f"The graph statistics show the synthesis is backed by {len(papers)} paper result{'s' if len(papers) != 1 else ''} and {len(real_time_signals)} live signal{'s' if len(real_time_signals) != 1 else ''}, so the report should be read as evidence-grounded rather than purely generated text.",
            ],
            "solutions": [
                f"The solution pattern extracted from the evidence is to apply the method or design choice described here: {primary}",
                f"Implementation should pair the method with validation metrics, sensitivity checks, and comparison against simpler baselines because the evidence emphasizes measured performance rather than assumptions.",
            ],
            "conclusion": f"The collected evidence supports a useful report on {topic}: {primary} The safest next step is to inspect the cited papers and validate the method against the user's target data distribution.",
            "recommended_sources": source_urls[:6] or source_titles[:6] or paper_titles[:6],
        }

    def _build_report_sections(
        self,
        topic: str,
        report: dict,
        papers: list[Paper],
        real_time_signals: list[dict],
        detail_level: str,
    ) -> list[dict]:
        source_count = len(papers) + len(real_time_signals)
        sections = [
            {
                "title": f"{topic}: Evidence-Based Overview",
                "body": " ".join([
                    self._clean_fallback_text(str(report.get("summary") or ""), 900),
                    "The synthesis is built from collected papers, extracted full text, and live web signals rather than a fixed report template.",
                    f"In this run, {len(papers)} paper source{'s' if len(papers) != 1 else ''} and {len(real_time_signals)} live signal{'s' if len(real_time_signals) != 1 else ''} were available.",
                ]),
            },
            {
                "title": "Main Findings From The Evidence",
                "body": " ".join(str(item) for item in (report.get("key_insights") or report.get("basic_information") or [])[:3]),
            },
            {
                "title": "Drivers, Impacts, And Practical Meaning",
                "body": " ".join(str(item) for item in [
                    *(report.get("causes") or [])[:2],
                    *(report.get("impacts") or [])[:2],
                    *(report.get("solutions") or [])[:2],
                ]),
            },
            {
                "title": "Current Market And Research Signals",
                "body": " ".join(str(item) for item in (report.get("trends") or [])[:4])
                or f"Live evidence was collected from {source_count} source items, but no explicit trend language was exposed.",
            },
            {
                "title": "Evidence Limits And Validation Needs",
                "body": (
                    f"The {detail_level} report should be read with the evidence boundaries in mind. "
                    "Provider metadata can omit years, scraped pages can include page chrome, and live web sources may be less authoritative than peer-reviewed papers. "
                    "The best next step is to validate the strongest claims against the linked full text and compare findings across independent sources."
                ),
            },
        ]
        cleaned = []
        for item in sections:
            body = self._clean_fallback_text(item["body"], 1200)
            if body and not self._looks_like_page_chrome(body):
                cleaned.append({"title": item["title"], "body": body})
        return cleaned

    def _ensure_math_section(self, topic: str, sections: list[dict], detail_level: str) -> list[dict]:
        if detail_level not in {"intermediate", "advanced"}:
            return sections
        section = self._default_math_section(topic)
        if section:
            non_math_sections = [
                item
                for item in sections
                if not self._is_math_section_title(item.get("title", ""))
            ]
            insert_at = min(1, len(non_math_sections))
            return [*non_math_sections[:insert_at], section, *non_math_sections[insert_at:]][:7]
        if any(self._has_math(section.get("body", "")) for section in sections):
            return sections
        return sections

    def _is_math_section_title(self, value: str) -> bool:
        title = str(value or "").lower()
        return any(term in title for term in ("math", "formula", "notation", "objective", "optimization"))

    def _has_math(self, value: str) -> bool:
        text = str(value or "")
        return bool(re.search(r"(\\\[|\\\(|\$\$).+?(\\\]|\\\)|\$\$)", text, flags=re.S))

    def _default_math_section(self, topic: str) -> dict | None:
        normalized = topic.lower()
        if "svm" in normalized or "support vector" in normalized:
            return {
                "title": "Mathematical Formulation",
                "body": (
                    "A support vector machine searches for a separating hyperplane with the largest margin. "
                    "For a linear soft-margin SVM, the training problem is:\n"
                    "\\[\n"
                    "\\min_{w,b,\\xi} \\frac{1}{2}\\lVert w\\rVert^2 + C\\sum_i \\xi_i "
                    "\\quad \\text{s.t.}\\quad y_i(w^T x_i + b) \\ge 1 - \\xi_i,\\; \\xi_i \\ge 0\n"
                    "\\]\n"
                    "Here, \\(w\\) is the hyperplane weight vector, \\(b\\) is the bias, \\(\\xi_i\\) are slack variables, and \\(C\\) controls the tradeoff between margin size and classification errors. "
                    "Prediction is made with the decision function:\n"
                    "\\[\n"
                    "f(x)=\\operatorname{sign}\\left(\\sum_i \\alpha_i y_i K(x_i,x)+b\\right)\n"
                    "\\]\n"
                    "The kernel \\(K(x_i,x)\\) lets the model create nonlinear decision boundaries without explicitly constructing the higher-dimensional feature space."
                ),
            }
        if "transformer" in normalized or "attention" in normalized:
            return {
                "title": "Mathematical Formulation",
                "body": (
                    "Transformer models rely on scaled dot-product attention to route information between tokens. "
                    "Given query, key, and value matrices \\(Q\\), \\(K\\), and \\(V\\), attention is computed as:\n"
                    "\\[\n"
                    "\\operatorname{Attention}(Q,K,V)=\\operatorname{softmax}\\left(\\frac{QK^T}{\\sqrt{d_k}}\\right)V\n"
                    "\\]\n"
                    "The term \\(QK^T\\) scores token-to-token relevance, \\(d_k\\) stabilizes the scale of the dot products, and the softmax converts scores into weights over value vectors."
                ),
            }
        if "knn" in normalized or "k-nearest" in normalized or "nearest neighbor" in normalized:
            return {
                "title": "Mathematical Formulation",
                "body": (
                    "K-nearest neighbors predicts from local similarity: a query point is compared with stored training points, and the nearest examples vote or are averaged. "
                    "With Euclidean distance, the distance between query \\(x\\) and training point \\(x_i\\) is:\n"
                    "\\[\n"
                    "d(x,x_i)=\\sqrt{\\sum_{j=1}^{p}(x_j-x_{ij})^2}\n"
                    "\\]\n"
                    "For classification, KNN assigns the majority class among the neighbor set \\(N_k(x)\\):\n"
                    "\\[\n"
                    "\\hat{y}=\\operatorname{mode}\\{y_i: x_i\\in N_k(x)\\}\n"
                    "\\]\n"
                    "For regression, it commonly averages neighbor targets, \\(\\hat{y}=\\frac{1}{k}\\sum_{x_i\\in N_k(x)}y_i\\). "
                    "The main technical tradeoff is that small \\(k\\) can be noisy while large \\(k\\) can oversmooth local structure."
                ),
            }
        return None

    def _build_source_notes(self, topic: str, papers: list[Paper], signals: list[dict]) -> list[dict]:
        notes: list[dict] = []
        for paper in papers[:8]:
            contribution, insight = self._source_contribution(topic, paper)
            year = self._valid_year(paper.year) or self._extract_year(" ".join([
                paper.title or "",
                paper.summary or "",
                paper.abstract or "",
                paper.description or "",
                paper.url or "",
            ]))
            insight = self._first_good_sentence(" ".join([
                paper.summary or "",
                paper.abstract or "",
                paper.description or "",
            ])) or insight
            notes.append({
                "title": paper.title,
                "source": paper.source,
                "url": paper.url,
                "year": year,
                "kind": "paper",
                "contribution": contribution or "This source provides supporting evidence for the report topic.",
                "insight": insight or contribution or "Use this source to verify the report's evidence base.",
                "limitation": self._source_limitation(paper),
            })
        for signal in signals[:6]:
            text = self._clean_fallback_text(" ".join([str(signal.get("title") or ""), str(signal.get("snippet") or "")]), 700)
            year = self._extract_year(" ".join([str(signal.get("title") or ""), str(signal.get("snippet") or ""), str(signal.get("url") or "")]))
            notes.append({
                "title": signal.get("title") or "Live web source",
                "source": signal.get("source") or "web",
                "url": signal.get("url"),
                "year": year,
                "kind": "live",
                "contribution": text if not self._looks_like_page_chrome(text) else "This live source adds current context.",
                "insight": text if text and not self._looks_like_page_chrome(text) else "Use as current web context rather than primary paper evidence.",
                "limitation": "Live web signals can change and should be cross-checked against primary sources.",
            })
        return notes

    def _clean_report_sections(self, sections: list) -> list[dict]:
        cleaned: list[dict] = []
        seen_titles: set[str] = set()
        for raw in sections:
            if not isinstance(raw, dict):
                continue
            title = self._clean_fallback_text(str(raw.get("title") or raw.get("heading") or ""), 120)
            body = self._clean_fallback_text(str(raw.get("body") or raw.get("content") or raw.get("text") or ""), 1400)
            if not title or not body or self._looks_like_page_chrome(body):
                continue
            title_key = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
            if title_key in seen_titles:
                continue
            seen_titles.add(title_key)
            cleaned.append({"title": title, "body": body})
        return cleaned[:7]

    def _source_contribution(self, topic: str, paper: Paper) -> tuple[str, str]:
        text = self._research_body(" ".join([
            paper.abstract or "",
            paper.description or "",
            paper.summary or "",
            (paper.full_text or "")[:9000],
        ]))
        text = self._prefer_abstract_text(text)
        sentences = self._rank_source_sentences(topic, text)
        contribution = " ".join(sentences[:2])[:900]
        insight = sentences[2] if len(sentences) > 2 else (sentences[1] if len(sentences) > 1 else "")
        return contribution, insight[:500]

    def _rank_source_sentences(self, topic: str, text: str) -> list[str]:
        topic_words = set(self._content_words(topic))
        candidates = []
        for sentence in self._split_sentences(text):
            cleaned = self._clean_fallback_text(sentence, 700)
            if len(cleaned) < 45 or self._looks_like_page_chrome(cleaned):
                continue
            lowered = cleaned.lower()
            if lowered in {"and", "doi", "https"} or len(lowered.split()) < 7 or self._looks_like_non_content(lowered):
                continue
            action_score = sum(
                4
                for term in [
                    "proposes", "introduces", "presents", "finds", "shows", "demonstrates",
                    "reviews", "surveys", "evaluates", "integrates", "compares", "improves",
                    "framework", "architecture", "benchmark", "dataset", "clinical", "deployment",
                ]
                if term in lowered
            )
            topic_score = sum(3 for word in topic_words if word in lowered)
            candidates.append((topic_score + action_score + min(len(cleaned.split()), 45), cleaned))
        candidates.sort(key=lambda item: item[0], reverse=True)
        result: list[str] = []
        seen: list[set[str]] = []
        for _, sentence in candidates:
            words = self._content_words(sentence)
            if any(self._similarity(words, previous) > 0.74 for previous in seen):
                continue
            seen.append(words)
            result.append(sentence)
            if len(result) >= 4:
                break
        return result

    def _prefer_abstract_text(self, value: str) -> str:
        text = value or ""
        match = re.search(
            r"\b(Abstract|Summary|Highlights?)\s*[:.\-]?\s+(.+?)(?=\b(Introduction|Keywords|Background|Methods|1\.|I\.)\b|$)",
            text,
            flags=re.I | re.S,
        )
        if match and len(match.group(2).strip()) > 80:
            return match.group(2)
        return value

    def _research_body(self, value: str) -> str:
        text = value or ""
        cut_markers = [
            "Accept all cookies",
            "Reject optional cookies",
            "Your privacy, your choice",
            "Home Specialties",
            "Cureus Collections",
            "Response to Reviewer",
            "Dear Reviewer",
            "Reviewer 1",
            "Reviewer 2",
            "Download full-size image",
            "Previous article in this issue",
            "Next article in this issue",
            "Submit your research",
            "Browse Gateways",
            "Powered and protected by",
            "Privacy Policy",
        ]
        for marker in cut_markers:
            index = text.lower().find(marker.lower())
            if index >= 0:
                before = text[:index]
                after = text[index + len(marker):]
                text = before if len(before.strip()) > 600 else after
        content_match = re.search(
            r"\b(Abstract|Review Methodology|Introduction|Background|Methods?|Results?)\b[\s:.-]+(.+)",
            text,
            flags=re.I | re.S,
        )
        if content_match and len(content_match.group(2).strip()) > 120:
            text = content_match.group(0)
        return text

    def _source_limitation(self, paper: Paper) -> str:
        host = self._host(paper.url)
        if not paper.full_text:
            return "Only abstract or snippet-level text was available, so detailed claims should be verified in the source."
        if host and not any(term in host for term in ["arxiv", "nature", "springer", "ieee", "acm", "nih", "sciencedirect", "frontiers", "mdpi"]):
            return "Full text was available, but the venue should be checked before treating it as high-authority evidence."
        return "Use the linked source to verify exact methods, datasets, and claims before formal citation."

    def _host(self, url: str | None) -> str:
        if not url:
            return ""
        try:
            return (urlparse(url).hostname or "").lower().removeprefix("www.")
        except Exception:
            return ""

    def _extract_year(self, value: str) -> int | None:
        arxiv_match = re.search(r"\b(?:arxiv:)?([0-9]{2})(0[1-9]|1[0-2])\.\d{4,5}", value or "", flags=re.I)
        if arxiv_match:
            year = 2000 + int(arxiv_match.group(1))
            if 1900 <= year <= MAX_EVIDENCE_YEAR:
                return year
        matches = re.findall(r"\b(19\d{2}|20\d{2})\b", value or "")
        if not matches:
            return None
        years = [int(match) for match in matches]
        reasonable = [year for year in years if 1900 <= year <= MAX_EVIDENCE_YEAR]
        return reasonable[0] if reasonable else None

    def _valid_year(self, value) -> int | None:
        try:
            year = int(value)
        except (TypeError, ValueError):
            return None
        return year if 1900 <= year <= MAX_EVIDENCE_YEAR else None

    def _first_good_sentence(self, value: str) -> str:
        for sentence in self._split_sentences(value):
            cleaned = self._clean_fallback_text(sentence, 420)
            if len(cleaned) >= 45 and not self._looks_like_page_chrome(cleaned) and len(cleaned.split()) > 6:
                return cleaned[:420]
        return ""

    def _fallback_sentences(
        self,
        topic: str,
        papers: list[Paper],
        evidence_chunks: list[dict],
        merged_knowledge: dict,
    ) -> list[str]:
        candidates: list[str] = []
        for item in evidence_chunks[:8]:
            candidates.extend(self._split_sentences(str(item.get("text") or "")))
        for item in (merged_knowledge.get("top_passages") or [])[:8]:
            candidates.extend(self._split_sentences(str(item.get("text") or "")))
        for paper in papers:
            candidates.extend(self._split_sentences(" ".join([
                paper.summary or "",
                paper.abstract or "",
                paper.description or "",
            ])))

        topic_words = set(self._content_words(topic))
        cleaned_candidates = [
            self._clean_fallback_text(sentence)
            for sentence in candidates
        ]
        ranked = sorted(
            cleaned_candidates,
            key=lambda sentence: (
                sum(3 for word in topic_words if word in sentence.lower()),
                int(any(word in sentence.lower() for word in topic_words)),
                self._fallback_sentence_bonus(sentence),
                len(set(self._content_words(sentence))),
            ),
            reverse=True,
        )
        clean: list[str] = []
        seen: list[set[str]] = []
        for item in ranked:
            if len(item) < 45 or self._looks_like_page_chrome(item):
                continue
            words = self._content_words(item)
            if not words or any(self._similarity(words, previous) >= 0.78 for previous in seen):
                continue
            seen.append(words)
            clean.append(item)
            if len(clean) >= 8:
                break
        return clean

    def _fallback_trends(self, topic: str, real_time_signals: list[dict], evidence_sentences: list[str]) -> list[str]:
        trends = []
        for signal in real_time_signals[:5]:
            text = self._clean_fallback_text(" ".join([str(signal.get("title") or ""), str(signal.get("snippet") or "")]), 700)
            if text:
                trends.append(f"Live source trend for {topic}: {text}")
        if not trends and evidence_sentences:
            trends.append(f"Evidence trend for {topic}: {evidence_sentences[0]}")
        return trends[:5]

    def _split_sentences(self, value: str) -> list[str]:
        compact = re.sub(r"\s+", " ", value or "").strip()
        if not compact:
            return []
        return [
            sentence.strip()
            for sentence in re.split(r"(?<=[.!?])\s+", compact)
            if len(sentence.strip()) > 35
        ]

    def _clean_fallback_text(self, value: str, limit: int = 520) -> str:
        text = re.sub(r"!\[[^\]]*]\([^)]+\)", " ", value or "")
        text = re.sub(r"\[([^\]]+)]\(([^)]+)\)", r"\1", text)
        text = re.sub(r"https?://\S+", " ", text)
        text = re.sub(r"Return only one valid JSON object\..*?(?=\b(The synthesis|Abstract|Introduction|Background|This paper|The paper|In this paper)\b|$)", " ", text, flags=re.I | re.S)
        text = re.sub(r"ADVANCED STYLE RULES:.*?(?=\b(The synthesis|Abstract|Introduction|Background|This paper|The paper|In this paper)\b|$)", " ", text, flags=re.I | re.S)
        text = re.sub(r"BEGINNER STYLE RULES:.*?(?=\b(The synthesis|Abstract|Introduction|Background|This paper|The paper|In this paper)\b|$)", " ", text, flags=re.I | re.S)
        text = re.sub(r"INTERMEDIATE STYLE RULES:.*?(?=\b(The synthesis|Abstract|Introduction|Background|This paper|The paper|In this paper)\b|$)", " ", text, flags=re.I | re.S)
        text = re.sub(r"\b\S*(?:trk=|public_post|session_redirect|signup/cold-join|login)\S*\b", " ", text, flags=re.I)
        text = re.sub(r"#[A-Za-z0-9_]+", " ", text)
        text = re.sub(r"^\s*(doi|article doi)\s*[:.]?\s*\S+\s*", " ", text, flags=re.I)
        text = re.sub(r"^(received|revised|accepted|publication history)\b.*?(?=\b(Abstract|This|The)\b)", " ", text, flags=re.I)
        text = re.sub(r"\b(Accept all cookies|Reject optional cookies|Your privacy, your choice|Home Specialties|Browse Articles Posters Abstracts|Cureus Collections|Download full-size image|Previous article in this issue|Next article in this issue|Submit your research|Browse Gateways|Powered and protected by Privacy|Link opens in a new tab|opens in new window|Welcome to Deloitte|Waiting for www\.sciencedirect\.com to respond|Reference number|IP Address|User Agent|Timestamp|Remote access|Contact and support|Terms and conditions|Cookie settings)\b", " ", text, flags=re.I)
        text = re.sub(r"\b(Response to Reviewer|Dear Reviewer|Reviewer [0-9]+)\b.*?(?=\b(Abstract|Introduction|Standard|Support|In this paper|This paper)\b|$)", " ", text, flags=re.I)
        text = text.replace("[...]", " ")
        text = re.sub(r"\s+", " ", text).strip(" -")
        content_match = re.search(
            r"\b(Abstract|Review Methodology|Introduction|Background|Methods?|Results?)\b[\s:.-]+(.+)",
            text,
            flags=re.I | re.S,
        )
        if content_match and len(content_match.group(2).strip()) > 80:
            text = content_match.group(0)
        text = self._prefer_abstract_text(text)
        return text[:limit]

    def _looks_like_non_content(self, text: str) -> bool:
        bad_terms = [
            "accept all cookies",
            "reject optional cookies",
            "your privacy",
            "home specialties",
            "cureus collections",
            "response to reviewer",
            "dear reviewer",
            "thank you for your",
            "download full-size image",
            "previous article in this issue",
            "next article in this issue",
            "submit your research",
            "browse gateways",
            "powered and protected by privacy",
            "confusion matrix",
            "roc curve analysis",
            "added table",
            "strengthened demographic",
        ]
        if any(term in text for term in bad_terms):
            return True
        if len(re.findall(r"\b(the|and|https|com|www)\b", text)) >= 4 and len(text.split()) < 30:
            return True
        return False

    def _fallback_sentence_bonus(self, value: str) -> int:
        text = value.lower()
        score = 0
        if "essential idea" in text:
            score += 12
        if "propose" in text or "proposed" in text:
            score += 8
        if "algorithm" in text:
            score += 6
        if "method can" in text or "approach improves" in text:
            score += 5
        if "mechanism" in text:
            score += 3
        return score

    def _looks_like_page_chrome(self, value: str) -> bool:
        text = value.lower()
        chrome_terms = [
            "return only one valid json object",
            "advanced style rules",
            "beginner style rules",
            "intermediate style rules",
            "audience level:",
            "accept all cookies",
            "reject optional cookies",
            "your privacy",
            "your choice",
            "home specialties",
            "browse articles",
            "posters abstracts",
            "cureus collections",
            "link opens in a new tab",
            "opens in new window",
            "welcome to deloitte",
            "waiting for www.sciencedirect.com to respond",
            "reference number",
            "ip address",
            "user agent",
            "timestamp",
            "cdn.",
            ".svg",
            "logo",
            "icon",
            "download the free app",
            "copyright",
            "popular topics",
            "share your feedback",
            "bookmark",
            "linkedin",
            "public_post",
            "sign in",
            "join now",
            "report this post",
            "posted on the topic",
            "to view or add a comment",
            "trk=",
            "corresponding author",
            "creative commons",
            "publication history",
            "received on",
            "revised on",
            "accepted on",
            "article doi",
            "find articles by",
            "advertisement",
            "response to reviewer",
            "dear reviewer",
            "download full-size image",
            "previous article in this issue",
            "next article in this issue",
            "submit your research",
            "browse gateways",
            "powered and protected by privacy",
        ]
        if any(term in text for term in chrome_terms):
            return True
        if len(re.findall(r"\b(and|doi|https?)\b", text)) == 1 and len(text.split()) <= 3:
            return True
        return text.count("http") > 1 or text.count("![") > 0

    def _looks_like_prompt_text(self, value: str) -> bool:
        text = value.lower()
        prompt_terms = [
            "return only one valid json object",
            "do not include markdown",
            "audience level:",
            "advanced style rules",
            "beginner style rules",
            "intermediate style rules",
            "case study grounding rule",
            "return strict json with keys",
            "merged topic knowledge json",
        ]
        return any(term in text for term in prompt_terms)

    def _extract_trend_signals(self, signals: list[dict], merged_knowledge: dict) -> str:
        """Pull forward-looking sentences from signals and knowledge snippets."""
        trend_keywords = {
            "future", "will", "expected", "trend", "emerging", "growing", "forecast",
            "projected", "increasingly", "adoption", "rise", "shift", "next",
            "by 20", "cagr", "billion", "million", "predict", "anticipat",
        }
        candidates: list[str] = []
        for signal in signals:
            snippet = signal.get("snippet") or ""
            title = signal.get("title") or ""
            text = f"{title}. {snippet}"
            words = text.lower()
            if any(kw in words for kw in trend_keywords):
                candidates.append(f"[{signal.get('source', 'web')}] {title}: {snippet}")

        # Also mine top_passages from merged_knowledge
        for passage in (merged_knowledge.get("top_passages") or [])[:8]:
            text = passage.get("text") or ""
            words = text.lower()
            if any(kw in words for kw in trend_keywords):
                candidates.append(f"[paper] {text[:400]}")

        return "\n".join(candidates[:12]) if candidates else "No explicit trend signals found in evidence."

    def _detail_level_rules(self, detail_level: str) -> str:
        rules = {
            "beginner": (
                "BEGINNER STYLE RULES:\n"
                "- Explain as if the reader is new to the topic.\n"
                "- Use simple words, short sentences, and concrete everyday analogies.\n"
                "- Avoid unexplained jargon; define every technical term in the same sentence.\n"
                "- Do not use formulas unless the topic cannot be explained without one; if used, explain each symbol plainly.\n"
                "- Each list item should be 1-2 clear sentences focused on meaning, use, and real-world intuition."
            ),
            "intermediate": (
                "INTERMEDIATE STYLE RULES:\n"
                "- Assume the reader knows basic technical terms but needs mechanisms connected to examples.\n"
                "- Include how the method works, why it matters, tradeoffs, and practical failure modes.\n"
                "- Use light formulas or pseudo-equations when they clarify the mechanism, then explain them in words.\n"
                "- Compare at least a few approaches or design choices where the evidence supports it.\n"
                "- Each list item should be 2-3 sentences with specific mechanisms, examples, and implications."
            ),
            "advanced": (
                "ADVANCED STYLE RULES:\n"
                "- Write for a research/engineering reader.\n"
                "- Use precise terminology, mechanisms, assumptions, limitations, metrics, datasets, and architecture details when present in evidence.\n"
                "- Include relevant formulas, notation, or algorithmic steps, and explain what they imply technically.\n"
                "- Emphasize unresolved research gaps, evaluation weaknesses, scaling concerns, ablations, and deployment constraints.\n"
                "- Each list item should be 3-4 dense sentences with evidence-grounded details, not generic summaries."
            ),
        }
        return rules.get(detail_level, rules["beginner"])

    def _dedupe_report_lists(self, report: dict) -> dict:
        report = self._normalize_report_shape(report)
        ordered_keys = [
            "basic_information",
            "causes",
            "impacts",
            "solutions",
            "real_world_scenarios",
            "case_studies",
            "key_insights",
            "trends",
            "recommended_sources",
            "report_sections",
            "source_notes",
        ]
        for key in ordered_keys:
            if key in {"report_sections", "source_notes"}:
                continue
            seen: list[set[str]] = []
            unique: list[str] = []
            for raw_item in report.get(key, []) or []:
                item = str(raw_item).strip()
                if not item:
                    continue
                words = self._content_words(item)
                if not words:
                    continue
                if any(self._similarity(words, previous) >= 0.72 for previous in seen):
                    continue
                seen.append(words)
                unique.append(item)
            report[key] = unique
        return report

    def _normalize_report_shape(self, report: dict) -> dict:
        normalized = dict(report or {})
        normalized["summary"] = self._text_value(
            normalized.get("summary") or "Report could not be generated.",
            1400,
        )
        normalized["conclusion"] = self._text_value(normalized.get("conclusion") or "", 1400)
        for key in [
            "basic_information",
            "key_insights",
            "trends",
            "real_world_scenarios",
            "case_studies",
            "causes",
            "impacts",
            "solutions",
            "recommended_sources",
        ]:
            normalized[key] = self._string_list(normalized.get(key) or [])
        normalized["report_sections"] = self._section_list(normalized.get("report_sections") or [])
        normalized["source_notes"] = self._source_note_list(normalized.get("source_notes") or [])
        return normalized

    def _text_value(self, value, limit: int | None = None) -> str:
        if value is None:
            return ""
        if isinstance(value, str):
            text = value
        elif isinstance(value, (int, float, bool)):
            text = str(value)
        elif isinstance(value, list):
            text = " ".join(self._text_value(item) for item in value if self._text_value(item))
        elif isinstance(value, dict):
            for key in ("text", "summary", "body", "content", "description", "title", "name", "insight", "contribution"):
                if value.get(key):
                    return self._text_value(value.get(key), limit)
            if value.get("url"):
                text = str(value["url"])
            else:
                text = json.dumps(value, ensure_ascii=True)
        else:
            text = str(value)
        text = re.sub(r"\s+", " ", text).strip()
        if limit and len(text) > limit:
            return text[:limit].strip()
        return text

    def _string_list(self, value, max_items: int | None = None) -> list[str]:
        items: list[str] = []
        raw_items = value if isinstance(value, list) else [value]
        for raw_item in raw_items:
            if raw_item is None:
                continue
            if isinstance(raw_item, list):
                items.extend(self._string_list(raw_item))
                continue
            if isinstance(raw_item, dict) and raw_item.get("url"):
                title = self._text_value(raw_item.get("title") or raw_item.get("source") or "Source")
                text = f"{title}: {raw_item['url']}"
            else:
                text = self._text_value(raw_item)
            if text:
                items.append(text)
        return items[:max_items] if max_items else items

    def _section_list(self, value) -> list[dict]:
        raw_items = value if isinstance(value, list) else [value]
        sections: list[dict] = []
        for index, item in enumerate(raw_items, start=1):
            if not item:
                continue
            if isinstance(item, dict):
                title = self._text_value(item.get("title") or item.get("heading") or item.get("name") or f"Section {index}", 160)
                body = self._text_value(item.get("body") or item.get("content") or item.get("text") or item.get("summary"), 2200)
            else:
                title = f"Section {index}"
                body = self._text_value(item, 2200)
            if title and body:
                sections.append({"title": title, "body": body})
        return sections

    def _source_note_list(self, value) -> list[dict]:
        raw_items = value if isinstance(value, list) else [value]
        notes: list[dict] = []
        for item in raw_items:
            if not item:
                continue
            if isinstance(item, dict):
                notes.append({
                    "title": self._text_value(item.get("title") or "Evidence source", 180),
                    "source": self._text_value(item.get("source") or "", 120),
                    "contribution": self._text_value(item.get("contribution") or item.get("summary") or "", 800),
                    "insight": self._text_value(item.get("insight") or "", 600),
                    "limitation": self._text_value(item.get("limitation") or "", 400),
                    "url": self._text_value(item.get("url") or "", 500),
                    "kind": self._text_value(item.get("kind") or "note", 40),
                    "year": item.get("year") or "",
                })
            else:
                text = self._text_value(item, 800)
                if text:
                    notes.append({
                        "title": "Evidence source",
                        "source": "",
                        "contribution": text,
                        "insight": "",
                        "limitation": "",
                        "url": "",
                        "kind": "note",
                        "year": "",
                    })
        return notes

    def _content_words(self, value: str) -> set[str]:
        stop_words = {
            "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "is",
            "it", "of", "on", "or", "that", "the", "this", "to", "with", "across", "into",
            "includes", "include", "designed", "benchmark", "system", "systems",
        }
        return {
            word
            for word in re.findall(r"[a-z0-9]{3,}", value.lower())
            if word not in stop_words
        }

    def _similarity(self, left: set[str], right: set[str]) -> float:
        if not left or not right:
            return 0.0
        return len(left & right) / max(1, min(len(left), len(right)))

    async def answer_topic_question(self, topic: str, question: str, context: str) -> str:
        prompt = (
            "You are a professional research assistant chatbot. "
            "Answer in a presentation-ready way with short titled sections, concise bullets, "
            "simple equations only when useful, and a brief conclusion. "
            "Use only the provided research evidence. If the evidence is not enough, "
            "clearly say what is missing and avoid inventing facts.\n"
            "Use this structure when possible: Overview, Key Mechanism, Meaning, Example, Limits, Conclusion.\n"
            f"Topic: {topic}\n"
            f"Question: {question}\n\n"
            f"Evidence:\n{self._compact_text(context, CHAT_CONTEXT_CHAR_LIMIT)}"
        )
        return await self._complete(prompt)

    async def summarize_conversation_memory(
        self, topic: str, messages: list[ConversationMessage]
    ) -> str:
        transcript = "\n".join(
            f"{message.role}: {self._compact_text(message.content, 700)}" for message in messages[-18:]
        )
        prompt = (
            "Summarize this topic-specific research chatbot conversation as durable memory. "
            "Use Groq for this memory summary. Preserve user goals, important facts, "
            "decisions, unanswered questions, and evidence references. Keep it under 180 words.\n"
            f"Topic: {topic}\n\n"
            f"Conversation:\n{self._compact_text(transcript, MEMORY_TRANSCRIPT_CHAR_LIMIT)}"
        )
        return await self._complete_groq_only(prompt)

    async def _complete(self, prompt: str, json_mode: bool = False) -> str:
        candidates = settings.llm_candidates()
        if not candidates:
            return self._fallback(prompt)

        for provider, api_key, model in candidates:
            try:
                if provider == "groq":
                    return await self._complete_groq(prompt, api_key, model, json_mode=json_mode)
                if provider == "gemini":
                    return await self._complete_gemini(prompt, api_key, model, json_mode=json_mode)
            except Exception as exc:  # pragma: no cover - external API failures
                logger.warning("%s model %s failed: %s", provider, model, exc)
                continue

        return self._fallback(prompt)

    async def _complete_groq_only(self, prompt: str) -> str:
        for api_key in settings.groq_key_list:
            for model in settings.groq_model_list:
                try:
                    return await self._complete_groq(prompt, api_key, model)
                except Exception as exc:  # pragma: no cover - external API failures
                    logger.warning("Groq memory model %s failed: %s", model, exc)
                    continue
        parsed = self._parse_json(self._fallback(prompt))
        return parsed.get("summary", "")

    async def _complete_groq(self, prompt: str, api_key: str, model: str, json_mode: bool = False) -> str:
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
        choices = data.get("choices") or []
        if not choices:
            raise ValueError("Groq response did not include choices")
        return str(choices[0].get("message", {}).get("content") or "")

    def _compact_prompt(self, prompt: str) -> str:
        return self._compact_text(prompt, GROQ_PROMPT_CHAR_LIMIT)

    def _compact_text(self, value: str, limit: int) -> str:
        value = re.sub(r"\s+", " ", value or "").strip()
        if len(value) <= limit:
            return value
        head = int(limit * 0.72)
        tail = max(0, limit - head - 90)
        return (
            f"{value[:head].rstrip()}\n\n"
            "[Context shortened to stay within provider token limits.]\n\n"
            f"{value[-tail:].lstrip()}"
        )

    async def _complete_gemini(self, prompt: str, api_key: str, model: str, json_mode: bool = False) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={api_key}"
        )
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt}],
                }
            ],
            "generationConfig": {
                "temperature": 0.2,
                **({"response_mime_type": "application/json"} if json_mode else {}),
            },
        }
        async with httpx.AsyncClient(timeout=45) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
        candidates = data.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        return "\n".join(part.get("text", "") for part in parts if part.get("text"))

    def _parse_json(self, value: str) -> dict:
        try:
            start = value.find("{")
            end = value.rfind("}")
            if start >= 0 and end >= start:
                return json.loads(value[start : end + 1])
        except json.JSONDecodeError:
            pass
        return {}

    def _fallback(self, prompt: str) -> str:
        return json.dumps(
            {
                "summary": "Report could not be generated.",
                "basic_information": [],
                "insights": [],
                "key_insights": [],
                "trends": [],
                "real_world_scenarios": [],
                "case_studies": [],
                "causes": [],
                "impacts": [],
                "solutions": [],
                "conclusion": "",
                "recommended_sources": [],
            }
        )
