from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class IncidentRequest(BaseModel):
    query: str = Field(..., min_length=8, description="Short description of the incident.")
    logs: list[str] = Field(default_factory=list, description="Log lines tied to the incident.")
    service_hint: str | None = Field(default=None, description="Optional suspected service.")
    top_k: int | None = Field(default=None, ge=1, le=10)


class Citation(BaseModel):
    doc_id: str
    title: str
    source_type: str
    service: str
    score: float
    snippet: str


class IncidentAnalysisResponse(BaseModel):
    query: str
    root_cause: str
    impacted_services: list[str]
    confidence: Literal["low", "medium", "high"]
    reasoning_summary: str
    remediation_steps: list[str]
    evidence: list[Citation]
    retrieval_mode: str
    llm_mode: str
    analysis_id: str | None = None
    created_at: datetime | None = None


class SampleIncident(BaseModel):
    incident_id: str
    title: str
    service_hint: str | None = None
    query: str
    logs: list[str]
    expected_root_cause: str


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    retrieval_mode: str
    llm_mode: str
    configured_llm_provider: str
    llm_ready: bool
    llm_status: str
    vector_error: str | None = None
    database_backend: str
    knowledge_document_count: int
    persisted_document_count: int
    analysis_count: int


class KnowledgeDocumentCreate(BaseModel):
    title: str = Field(..., min_length=4, max_length=160)
    source_type: Literal["log", "runbook", "incident_report", "architecture_note", "uploaded_note"]
    service: str = Field(..., min_length=2, max_length=80)
    severity: str | None = Field(default=None, max_length=24)
    tags: list[str] = Field(default_factory=list)
    content: str = Field(..., min_length=20)


class KnowledgeDocumentResponse(BaseModel):
    doc_id: str
    title: str
    source_type: str
    service: str
    severity: str | None = None
    tags: list[str]
    content: str
    persisted: bool
    created_at: datetime | None = None


class KnowledgeDocumentIngestionResponse(BaseModel):
    stored_count: int
    chunked: bool
    titles: list[str]
    doc_ids: list[str]


class IncidentHistoryEntry(BaseModel):
    analysis_id: str
    query: str
    service_hint: str | None = None
    root_cause: str
    confidence: Literal["low", "medium", "high"]
    impacted_services: list[str]
    retrieval_mode: str
    llm_mode: str
    created_at: datetime


class EvaluationCaseResult(BaseModel):
    incident_id: str
    title: str
    expected_root_cause: str
    predicted_root_cause: str
    confidence: Literal["low", "medium", "high"]
    match: bool
    llm_mode: str
    retrieval_mode: str


class EvaluationSummary(BaseModel):
    total_cases: int
    exact_matches: int
    accuracy: float
    confidence_breakdown: dict[str, int]
    results: list[EvaluationCaseResult]
