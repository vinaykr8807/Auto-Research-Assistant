import json
import re
from pathlib import Path
from typing import Any

import faiss
import numpy as np

from app.core.config import settings
from app.services.evidence import EvidenceStore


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
        boundary = compact.rfind(". ", start, end)
        if boundary > start + max_chars // 2:
            end = boundary + 1
        chunks.append(compact[start:end].strip())
        if end >= len(compact):
            break
        start = max(0, end - overlap)
    return chunks


class EvidenceChunkSelector:
    def __init__(self, embeddings: EmbeddingService) -> None:
        self.embeddings = embeddings

    def select(self, topic: str, paper_payloads: list[dict[str, Any]], limit: int = 10) -> list[dict[str, Any]]:
        chunks: list[dict[str, Any]] = []
        for paper_index, paper in enumerate(paper_payloads, start=1):
            text = " ".join(
                [
                    paper.get("title") or "",
                    paper.get("abstract") or "",
                    paper.get("description") or "",
                    paper.get("summary") or "",
                    paper.get("full_text") or "",
                ]
            )
            for chunk_index, chunk in enumerate(chunk_research_text(text), start=1):
                chunks.append(
                    {
                        "paper_index": paper_index,
                        "chunk_index": chunk_index,
                        "title": paper.get("title") or "Untitled paper",
                        "url": paper.get("url"),
                        "source": paper.get("source"),
                        "text": chunk,
                    }
                )
        if not chunks:
            return []

        query = (
            f"{topic} basic information causes impact solutions real world case study "
            "statistics trends examples conclusion"
        )
        vectors = self.embeddings.encode([item["text"] for item in chunks])
        query_vector = self.embeddings.encode([query])
        index = faiss.IndexFlatIP(vectors.shape[1])
        index.add(vectors)
        scores, indexes = index.search(query_vector, min(limit, len(chunks)))
        selected: list[dict[str, Any]] = []
        for idx, score in zip(indexes[0], scores[0]):
            if idx < 0:
                continue
            item = dict(chunks[int(idx)])
            item["score"] = float(score)
            selected.append(item)
        return selected


class FaissVectorStore:
    def __init__(self, topic_id: int | None = None, topic: str | None = None) -> None:
        if topic_id is None:
            self.index_path = Path(settings.faiss_index_path)
        else:
            self.index_path = EvidenceStore().faiss_index_path(topic_id, topic)
        self.map_path = self.index_path.with_suffix(".map.json")
        self.chunk_map_path = self.index_path.with_suffix(".chunks.json")
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        self._index = None
        self._paper_ids: list[int] = []

    def _load(self, dimension: int) -> None:
        if self._index is not None:
            return
        if self.index_path.exists():
            self._index = faiss.read_index(str(self.index_path))
            if self.map_path.exists():
                self._paper_ids = json.loads(self.map_path.read_text(encoding="utf-8"))
            return
        self._index = faiss.IndexFlatIP(dimension)
        self._paper_ids = []

    def add(self, vectors: np.ndarray, paper_ids: list[int]) -> list[int]:
        if len(vectors) == 0:
            return []
        self._load(vectors.shape[1])
        start = len(self._paper_ids)
        self._index.add(vectors)
        self._paper_ids.extend(paper_ids)
        self._persist()
        return list(range(start, start + len(paper_ids)))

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

    def _persist(self) -> None:
        faiss.write_index(self._index, str(self.index_path))
        self.map_path.write_text(json.dumps(self._paper_ids), encoding="utf-8")

    def save_chunk_metadata(self, metadata: list[dict[str, Any]]) -> None:
        self.chunk_map_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=True), encoding="utf-8")
