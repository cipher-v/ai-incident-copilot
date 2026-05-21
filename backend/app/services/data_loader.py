from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@dataclass(frozen=True, slots=True)
class KnowledgeDocument:
    doc_id: str
    title: str
    source_type: str
    service: str
    severity: str | None
    tags: list[str]
    content: str
    persisted: bool = False
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class SampleIncidentRecord:
    incident_id: str
    title: str
    service_hint: str | None
    query: str
    logs: list[str]
    expected_root_cause: str


def _load_json(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_documents() -> list[KnowledgeDocument]:
    raw_documents = _load_json(DATA_DIR / "documents.json")
    return [
        KnowledgeDocument(
            doc_id=item["doc_id"],
            title=item["title"],
            source_type=item["source_type"],
            service=item["service"],
            severity=item.get("severity"),
            tags=item.get("tags", []),
            content=item["content"],
            persisted=False,
        )
        for item in raw_documents
    ]


def load_sample_incidents() -> list[SampleIncidentRecord]:
    raw_incidents = _load_json(DATA_DIR / "incidents.json")
    return [
        SampleIncidentRecord(
            incident_id=item["incident_id"],
            title=item["title"],
            service_hint=item.get("service_hint"),
            query=item["query"],
            logs=item["logs"],
            expected_root_cause=item["expected_root_cause"],
        )
        for item in raw_incidents
    ]
