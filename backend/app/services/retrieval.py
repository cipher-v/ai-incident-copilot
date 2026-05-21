from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Iterable

from .data_loader import KnowledgeDocument


TOKEN_PATTERN = re.compile(r"[a-zA-Z0-9_\-]+")
STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "in",
    "is",
    "of",
    "on",
    "or",
    "the",
    "to",
    "with",
}


@dataclass(frozen=True, slots=True)
class SearchHit:
    document: KnowledgeDocument
    score: float
    snippet: str


def tokenize(text: str) -> list[str]:
    return [
        token.lower()
        for token in TOKEN_PATTERN.findall(text)
        if token and token.lower() not in STOPWORDS
    ]


class HybridRetriever:
    def __init__(
        self,
        documents: list[KnowledgeDocument],
        *,
        enable_vector_retrieval: bool,
        embedding_model_name: str,
    ) -> None:
        self.documents: list[KnowledgeDocument] = []
        self.doc_tokens: dict[str, list[str]] = {}
        self.requested_vector_retrieval = enable_vector_retrieval
        self.embedding_model_name = embedding_model_name
        self.enable_vector_retrieval = False
        self.mode = "lexical"
        self.vector_error: str | None = None
        self._vector_documents: list[KnowledgeDocument] = []
        self._vector_index = None
        self._embedding_model = None
        self.set_documents(documents)

    def set_documents(self, documents: list[KnowledgeDocument]) -> None:
        self.documents = list(documents)
        self.doc_tokens = {doc.doc_id: tokenize(self._serialize(doc)) for doc in self.documents}
        self._vector_documents = []
        self._vector_index = None
        self.enable_vector_retrieval = False
        self.vector_error = None
        self.mode = "lexical"

        if self.requested_vector_retrieval and self.documents:
            try:
                self._setup_vector_index(self.embedding_model_name)
                self.enable_vector_retrieval = True
                self.mode = "hybrid"
            except Exception as exc:  # pragma: no cover
                self.vector_error = str(exc)
                self.mode = "lexical-fallback"

    def add_documents(self, documents: list[KnowledgeDocument]) -> None:
        self.set_documents([*self.documents, *documents])

    def _setup_vector_index(self, embedding_model_name: str) -> None:
        import numpy as np
        import faiss
        from sentence_transformers import SentenceTransformer

        self._embedding_model = SentenceTransformer(embedding_model_name)
        self._vector_documents = list(self.documents)
        serialized_docs = [self._serialize(doc) for doc in self._vector_documents]
        embeddings = self._embedding_model.encode(serialized_docs, normalize_embeddings=True)
        matrix = np.asarray(embeddings, dtype="float32")
        self._vector_index = faiss.IndexFlatIP(matrix.shape[1])
        self._vector_index.add(matrix)

    def search(self, query: str, *, service_hint: str | None = None, top_k: int = 4) -> list[SearchHit]:
        lexical_scores = self._score_lexically(query, service_hint=service_hint)
        merged_scores = dict(lexical_scores)

        if self.enable_vector_retrieval and self._vector_index is not None and self._embedding_model is not None:
            vector_scores = self._score_vector(query)
            for doc_id, score in vector_scores.items():
                merged_scores[doc_id] = max(
                    merged_scores.get(doc_id, 0.0),
                    score * 0.65 + lexical_scores.get(doc_id, 0.0) * 0.35,
                )

        ranked = sorted(
            (
                SearchHit(
                    document=doc,
                    score=merged_scores.get(doc.doc_id, 0.0),
                    snippet=self._make_snippet(doc.content, tokenize(query)),
                )
                for doc in self.documents
            ),
            key=lambda hit: hit.score,
            reverse=True,
        )
        return [hit for hit in ranked[:top_k] if hit.score > 0]

    def _score_lexically(self, query: str, *, service_hint: str | None = None) -> dict[str, float]:
        query_tokens = tokenize(query)
        query_token_set = set(query_tokens)
        scores: dict[str, float] = {}
        for doc in self.documents:
            doc_tokens = self.doc_tokens[doc.doc_id]
            overlap = sum(1 for token in doc_tokens if token in query_token_set)
            if overlap == 0:
                continue
            normalized = overlap / math.sqrt(len(doc_tokens) or 1)
            if service_hint and service_hint.lower() == doc.service.lower():
                normalized += 0.15
            if doc.source_type == "runbook":
                normalized += 0.05
            scores[doc.doc_id] = round(normalized, 4)
        return scores

    def _score_vector(self, query: str) -> dict[str, float]:
        import numpy as np

        query_embedding = self._embedding_model.encode([query], normalize_embeddings=True)
        distances, indices = self._vector_index.search(
            np.asarray(query_embedding, dtype="float32"),
            min(len(self._vector_documents), 8),
        )
        scores: dict[str, float] = {}
        for score, index in zip(distances[0], indices[0], strict=False):
            if index < 0:
                continue
            doc_id = self._vector_documents[index].doc_id
            scores[doc_id] = float(score)
        return scores

    def _serialize(self, doc: KnowledgeDocument) -> str:
        tag_text = " ".join(doc.tags)
        return f"{doc.title} {doc.service} {doc.source_type} {tag_text} {doc.content}"

    def _make_snippet(self, content: str, query_tokens: Iterable[str]) -> str:
        lower_content = content.lower()
        for token in query_tokens:
            position = lower_content.find(token.lower())
            if position >= 0:
                start = max(0, position - 90)
                end = min(len(content), position + 170)
                return content[start:end].strip()
        return content[:220].strip()
