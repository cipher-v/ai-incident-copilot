from __future__ import annotations

from dataclasses import asdict

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import Settings
from .models import (
    EvaluationSummary,
    HealthResponse,
    IncidentAnalysisResponse,
    IncidentHistoryEntry,
    IncidentRequest,
    KnowledgeDocumentCreate,
    KnowledgeDocumentIngestionResponse,
    KnowledgeDocumentResponse,
    SampleIncident,
)
from .services.analyzer import IncidentAnalysisService
from .services.evaluation import EvaluationService
from .services.data_loader import load_documents, load_sample_incidents
from .services.ingestion import KnowledgeIngestionService
from .services.knowledge_base import KnowledgeBaseService
from .services.llm import create_llm_client
from .services.persistence import PersistenceService
from .services.retrieval import HybridRetriever


def create_app() -> FastAPI:
    settings = Settings.from_env()
    persistence = PersistenceService(settings.database_url)
    seed_documents = load_documents()
    persisted_documents = persistence.list_persisted_documents()
    sample_incidents = load_sample_incidents()
    retriever = HybridRetriever(
        [*seed_documents, *persisted_documents],
        enable_vector_retrieval=settings.enable_vector_retrieval,
        embedding_model_name=settings.embedding_model_name,
    )
    knowledge_base = KnowledgeBaseService(
        seed_documents=seed_documents,
        persisted_documents=persisted_documents,
        retriever=retriever,
    )
    analyzer = IncidentAnalysisService(
        retriever=retriever,
        llm_client=create_llm_client(
            provider=settings.llm_provider,
            api_key=settings.openai_api_key,
            model=settings.openai_model,
            ollama_base_url=settings.ollama_base_url,
            ollama_model=settings.ollama_model,
            ollama_timeout_seconds=settings.ollama_timeout_seconds,
            azure_endpoint=settings.azure_openai_endpoint,
            azure_api_key=settings.azure_openai_api_key,
            azure_api_version=settings.azure_openai_api_version,
            azure_deployment=settings.azure_openai_deployment,
        ),
    )
    evaluation_service = EvaluationService(analyzer)
    ingestion_service = KnowledgeIngestionService()

    app = FastAPI(title=settings.app_name, version=settings.app_version)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health", response_model=HealthResponse)
    def healthcheck() -> HealthResponse:
        return HealthResponse.model_validate({
            "status": "ok",
            "app": settings.app_name,
            "version": settings.app_version,
            "retrieval_mode": retriever.mode,
            "llm_mode": analyzer.llm_client.mode,
            "configured_llm_provider": analyzer.llm_client.configured_provider,
            "llm_ready": analyzer.llm_client.ready,
            "llm_status": analyzer.llm_client.status_message,
            "vector_error": retriever.vector_error,
            "database_backend": persistence.backend_label,
            "knowledge_document_count": knowledge_base.document_count,
            "persisted_document_count": knowledge_base.persisted_count,
            "analysis_count": persistence.count_analyses(),
        })

    @app.get("/api/sample-incidents", response_model=list[SampleIncident])
    def get_sample_incidents() -> list[SampleIncident]:
        return [SampleIncident.model_validate(asdict(record)) for record in sample_incidents]

    @app.get("/api/knowledge/documents", response_model=list[KnowledgeDocumentResponse])
    def list_knowledge_documents(limit: int = 25) -> list[KnowledgeDocumentResponse]:
        documents = knowledge_base.list_documents(limit=limit)
        return [
            KnowledgeDocumentResponse.model_validate(
                {
                    "doc_id": document.doc_id,
                    "title": document.title,
                    "source_type": document.source_type,
                    "service": document.service,
                    "severity": document.severity,
                    "tags": document.tags,
                    "content": document.content,
                    "persisted": document.persisted,
                    "created_at": document.created_at,
                }
            )
            for document in documents
        ]

    @app.post("/api/knowledge/documents", response_model=KnowledgeDocumentIngestionResponse, status_code=201)
    def create_knowledge_document(payload: KnowledgeDocumentCreate) -> KnowledgeDocumentIngestionResponse:
        drafts = ingestion_service.prepare_documents(
            title=payload.title,
            source_type=payload.source_type,
            service=payload.service,
            severity=payload.severity,
            tags=payload.tags,
            content=payload.content,
        )
        documents = persistence.add_knowledge_documents(
            documents=[
                {
                    "title": draft.title,
                    "source_type": draft.source_type,
                    "service": draft.service,
                    "severity": draft.severity,
                    "tags": draft.tags,
                    "content": draft.content,
                }
                for draft in drafts
            ]
        )
        knowledge_base.add_persisted_documents(documents)
        analyzer.retriever = knowledge_base.retriever
        return KnowledgeDocumentIngestionResponse.model_validate(
            {
                "stored_count": len(documents),
                "chunked": len(documents) > 1,
                "titles": [document.title for document in documents],
                "doc_ids": [document.doc_id for document in documents],
            }
        )

    @app.get("/api/incidents/history", response_model=list[IncidentHistoryEntry])
    def get_incident_history(limit: int = 20) -> list[IncidentHistoryEntry]:
        history = persistence.list_analysis_history(limit=limit)
        return [
            IncidentHistoryEntry.model_validate(
                {
                    "analysis_id": record.analysis_id,
                    "query": record.query,
                    "service_hint": record.service_hint,
                    "root_cause": record.root_cause,
                    "confidence": record.confidence,
                    "impacted_services": record.impacted_services,
                    "retrieval_mode": record.retrieval_mode,
                    "llm_mode": record.llm_mode,
                    "created_at": record.created_at,
                }
            )
            for record in history
        ]

    @app.get("/api/evaluate/samples", response_model=EvaluationSummary)
    def evaluate_sample_incidents(top_k: int | None = None) -> EvaluationSummary:
        summary = evaluation_service.evaluate_samples(
            sample_incidents=sample_incidents,
            top_k=top_k or settings.top_k,
        )
        return EvaluationSummary.model_validate(summary)

    @app.post("/api/analyze", response_model=IncidentAnalysisResponse)
    def analyze_incident(payload: IncidentRequest) -> IncidentAnalysisResponse:
        analysis = analyzer.analyze(
            query=payload.query,
            logs=payload.logs,
            service_hint=payload.service_hint,
            top_k=payload.top_k or settings.top_k,
        )
        record = persistence.save_analysis(
            query=payload.query,
            service_hint=payload.service_hint,
            logs=payload.logs,
            analysis=analysis,
        )
        analysis["analysis_id"] = record.analysis_id
        analysis["created_at"] = record.created_at
        return IncidentAnalysisResponse.model_validate(analysis)

    return app


app = create_app()
