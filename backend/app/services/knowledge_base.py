from __future__ import annotations

from .data_loader import KnowledgeDocument
from .retrieval import HybridRetriever


class KnowledgeBaseService:
    def __init__(
        self,
        *,
        seed_documents: list[KnowledgeDocument],
        persisted_documents: list[KnowledgeDocument],
        retriever: HybridRetriever,
    ) -> None:
        self.seed_documents = list(seed_documents)
        self.persisted_documents = list(persisted_documents)
        self.retriever = retriever
        self.retriever.set_documents(self.list_documents())

    def list_documents(self, limit: int | None = None) -> list[KnowledgeDocument]:
        documents = [*self.persisted_documents, *self.seed_documents]
        if limit is not None:
            return documents[:limit]
        return documents

    def add_persisted_document(self, document: KnowledgeDocument) -> None:
        self.persisted_documents.insert(0, document)
        self.retriever.set_documents(self.list_documents())

    def add_persisted_documents(self, documents: list[KnowledgeDocument]) -> None:
        self.persisted_documents = [*documents, *self.persisted_documents]
        self.retriever.set_documents(self.list_documents())

    @property
    def document_count(self) -> int:
        return len(self.seed_documents) + len(self.persisted_documents)

    @property
    def persisted_count(self) -> int:
        return len(self.persisted_documents)
