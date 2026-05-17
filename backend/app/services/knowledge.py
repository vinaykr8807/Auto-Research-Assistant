import re
from collections import Counter
from typing import Any

from app.models.schemas import Paper
from app.services.vector_store import chunk_research_text


STOPWORDS = {
    "about", "after", "also", "among", "based", "because", "between", "could",
    "data", "from", "have", "into", "more", "most", "other", "paper", "research",
    "results", "should", "study", "such", "than", "that", "their", "there", "these",
    "this", "through", "using", "were", "when", "where", "which", "while", "with",
    "within", "would", "analysis", "approach", "effect", "effects", "method",
    "methods", "model", "models", "system", "systems",
}


def _words(value: str) -> list[str]:
    return [
        word
        for word in re.findall(r"[a-z][a-z0-9-]{2,}", value.lower())
        if word not in STOPWORDS and not word.isdigit()
    ]


def _sentences(value: str) -> list[str]:
    compact = re.sub(r"\s+", " ", value or "").strip()
    if not compact:
        return []
    return [
        sentence.strip()
        for sentence in re.split(r"(?<=[.!?])\s+", compact)
        if len(sentence.strip()) > 40
    ]


class TopicKnowledgeBuilder:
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
            text = " ".join(
                [
                    paper.title,
                    paper.abstract or "",
                    paper.description or "",
                    paper.full_text or "",
                ]
            )
            words = _words(text)
            local_counter = Counter(words)
            global_counter.update(local_counter)
            keywords = [word for word, _ in local_counter.most_common(12)]
            summary = self._extractive_summary(text, topic_terms, keywords)
            paper.summary = summary or paper.abstract or paper.description or "No readable summary was available."
            paper.insights = keywords[:5]
            paper_payloads.append(
                {
                    "paper_index": index,
                    "title": paper.title,
                    "source": paper.source,
                    "year": paper.year,
                    "citation_count": paper.citation_count,
                    "url": paper.url,
                    "keywords": keywords,
                    "summary": paper.summary[:900],
                }
            )

            for chunk_index, chunk in enumerate(chunk_research_text(text, max_chars=1200, overlap=120), start=1):
                score = self._score_text(chunk, topic_terms, keywords)
                if score <= 0:
                    continue
                passage_candidates.append(
                    {
                        "paper_index": index,
                        "chunk_index": chunk_index,
                        "title": paper.title,
                        "score": score,
                        "text": chunk[:1200],
                    }
                )

        merged_keywords = [word for word, _ in global_counter.most_common(35)]
        passage_candidates.sort(key=lambda item: item["score"], reverse=True)
        signals = [
            {
                "source": signal.get("source"),
                "title": signal.get("title"),
                "url": signal.get("url"),
                "snippet": signal.get("snippet"),
            }
            for signal in (real_time_signals or [])[:8]
        ]
        return {
            "topic": topic,
            "paper_count": len(papers),
            "merged_keywords": merged_keywords,
            "papers": paper_payloads,
            "top_passages": passage_candidates[:max_passages],
            "real_time_signals": signals,
        }

    def _extractive_summary(self, text: str, topic_terms: set[str], keywords: list[str]) -> str:
        keyword_set = set(keywords[:12])
        ranked = sorted(
            _sentences(text)[:250],
            key=lambda sentence: self._score_text(sentence, topic_terms, keyword_set),
            reverse=True,
        )
        selected = ranked[:3]
        return " ".join(selected)[:1200]

    def _score_text(self, text: str, topic_terms: set[str], keywords) -> int:
        words = _words(text)
        if not words:
            return 0
        word_set = set(words)
        return sum(3 for word in topic_terms if word in word_set) + sum(
            1 for word in keywords if word in word_set
        )
