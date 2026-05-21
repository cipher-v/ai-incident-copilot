from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import JSON, DateTime, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

from .data_loader import KnowledgeDocument


@dataclass(frozen=True, slots=True)
class IncidentHistoryRecord:
    analysis_id: str
    query: str
    service_hint: str | None
    root_cause: str
    confidence: str
    impacted_services: list[str]
    retrieval_mode: str
    llm_mode: str
    created_at: datetime


class Base(DeclarativeBase):
    pass


class KnowledgeDocumentORM(Base):
    __tablename__ = "knowledge_documents"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    doc_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(160))
    source_type: Mapped[str] = mapped_column(String(64))
    service: Mapped[str] = mapped_column(String(80))
    severity: Mapped[str | None] = mapped_column(String(24), nullable=True)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class IncidentAnalysisORM(Base):
    __tablename__ = "incident_analyses"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    analysis_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    query: Mapped[str] = mapped_column(Text)
    service_hint: Mapped[str | None] = mapped_column(String(80), nullable=True)
    logs: Mapped[list[str]] = mapped_column(JSON, default=list)
    root_cause: Mapped[str] = mapped_column(Text)
    impacted_services: Mapped[list[str]] = mapped_column(JSON, default=list)
    confidence: Mapped[str] = mapped_column(String(16))
    reasoning_summary: Mapped[str] = mapped_column(Text)
    remediation_steps: Mapped[list[str]] = mapped_column(JSON, default=list)
    evidence: Mapped[list[dict]] = mapped_column(JSON, default=list)
    retrieval_mode: Mapped[str] = mapped_column(String(64))
    llm_mode: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PersistenceService:
    def __init__(self, database_url: str) -> None:
        if database_url.startswith("sqlite:///./"):
            relative_path = database_url.removeprefix("sqlite:///./")
            absolute_path = Path(__file__).resolve().parents[2] / relative_path
            absolute_path.parent.mkdir(parents=True, exist_ok=True)
            database_url = f"sqlite:///{absolute_path.as_posix()}"
        connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
        engine_kwargs = {
            "future": True,
            "connect_args": connect_args,
            "pool_pre_ping": not database_url.startswith("sqlite"),
        }
        if ":memory:" in database_url:
            engine_kwargs["poolclass"] = StaticPool
        self.engine = create_engine(database_url, **engine_kwargs)
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False, expire_on_commit=False)
        Base.metadata.create_all(self.engine)
        self.backend_label = self.engine.url.get_backend_name()

    def list_persisted_documents(self) -> list[KnowledgeDocument]:
        with self.SessionLocal() as session:
            records = session.scalars(
                select(KnowledgeDocumentORM).order_by(KnowledgeDocumentORM.created_at.desc())
            ).all()
            return [self._to_document(record) for record in records]

    def add_knowledge_document(
        self,
        *,
        title: str,
        source_type: str,
        service: str,
        severity: str | None,
        tags: list[str],
        content: str,
    ) -> KnowledgeDocument:
        return self.add_knowledge_documents(
            documents=[
                {
                    "title": title,
                    "source_type": source_type,
                    "service": service,
                    "severity": severity,
                    "tags": tags,
                    "content": content,
                }
            ]
        )[0]

    def add_knowledge_documents(self, *, documents: list[dict]) -> list[KnowledgeDocument]:
        now = datetime.now(timezone.utc)
        records = [
            KnowledgeDocumentORM(
                doc_id=f"custom-{uuid4().hex[:12]}",
                title=document["title"],
                source_type=document["source_type"],
                service=document["service"],
                severity=document.get("severity"),
                tags=document.get("tags", []),
                content=document["content"],
                created_at=now,
            )
            for document in documents
        ]
        if not records:
            return []
        with self.SessionLocal() as session:
            session.add_all(records)
            session.commit()
            for record in records:
                session.refresh(record)
            return [self._to_document(record) for record in records]

    def save_analysis(
        self,
        *,
        query: str,
        service_hint: str | None,
        logs: list[str],
        analysis: dict,
    ) -> IncidentHistoryRecord:
        now = datetime.now(timezone.utc)
        record = IncidentAnalysisORM(
            analysis_id=f"analysis-{uuid4().hex[:12]}",
            query=query,
            service_hint=service_hint,
            logs=logs,
            root_cause=analysis["root_cause"],
            impacted_services=analysis["impacted_services"],
            confidence=analysis["confidence"],
            reasoning_summary=analysis["reasoning_summary"],
            remediation_steps=analysis["remediation_steps"],
            evidence=analysis["evidence"],
            retrieval_mode=analysis["retrieval_mode"],
            llm_mode=analysis["llm_mode"],
            created_at=now,
        )
        with self.SessionLocal() as session:
            session.add(record)
            session.commit()
            session.refresh(record)
            return self._to_history(record)

    def list_analysis_history(self, limit: int = 20) -> list[IncidentHistoryRecord]:
        with self.SessionLocal() as session:
            records = session.scalars(
                select(IncidentAnalysisORM)
                .order_by(IncidentAnalysisORM.created_at.desc())
                .limit(limit)
            ).all()
            return [self._to_history(record) for record in records]

    def count_analyses(self) -> int:
        with self.SessionLocal() as session:
            return len(session.scalars(select(IncidentAnalysisORM.id)).all())

    def count_persisted_documents(self) -> int:
        with self.SessionLocal() as session:
            return len(session.scalars(select(KnowledgeDocumentORM.id)).all())

    def _to_document(self, record: KnowledgeDocumentORM) -> KnowledgeDocument:
        return KnowledgeDocument(
            doc_id=record.doc_id,
            title=record.title,
            source_type=record.source_type,
            service=record.service,
            severity=record.severity,
            tags=list(record.tags or []),
            content=record.content,
            persisted=True,
            created_at=record.created_at,
        )

    def _to_history(self, record: IncidentAnalysisORM) -> IncidentHistoryRecord:
        return IncidentHistoryRecord(
            analysis_id=record.analysis_id,
            query=record.query,
            service_hint=record.service_hint,
            root_cause=record.root_cause,
            confidence=record.confidence,
            impacted_services=list(record.impacted_services or []),
            retrieval_mode=record.retrieval_mode,
            llm_mode=record.llm_mode,
            created_at=record.created_at,
        )
