from __future__ import annotations

import unittest
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_health_endpoint(self) -> None:
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertIn("retrieval_mode", response.json())
        self.assertIn("database_backend", response.json())

    def test_sample_incidents_endpoint(self) -> None:
        response = self.client.get("/api/sample-incidents")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertGreaterEqual(len(payload), 5)

    def test_knowledge_document_ingestion(self) -> None:
        title = f"Custom runbook {uuid4().hex[:8]}"
        response = self.client.post(
            "/api/knowledge/documents",
            json={
                "title": title,
                "source_type": "runbook",
                "service": "payment-service",
                "severity": "medium",
                "tags": ["custom", "runbook"],
                "content": "If the payment-service becomes unhealthy after a config change, compare the last successful deployment and verify secrets, probes, and dependency health.",
            },
        )
        self.assertEqual(response.status_code, 201)
        payload = response.json()
        self.assertEqual(payload["stored_count"], 1)
        self.assertFalse(payload["chunked"])
        self.assertEqual(len(payload["doc_ids"]), 1)

    def test_large_log_ingestion_is_chunked(self) -> None:
        large_log = "\n".join(
            [
                f"2026-03-10T10:15:{index:02d}Z ERROR payment-service retry {index} failed to reach redis cache backend"
                for index in range(180)
            ]
        )
        response = self.client.post(
            "/api/knowledge/documents",
            json={
                "title": f"Large payment log {uuid4().hex[:8]}",
                "source_type": "log",
                "service": "payment-service",
                "severity": "high",
                "tags": ["bulk", "logs"],
                "content": large_log,
            },
        )
        self.assertEqual(response.status_code, 201)
        payload = response.json()
        self.assertTrue(payload["chunked"])
        self.assertGreater(payload["stored_count"], 1)

    def test_analyze_persists_history(self) -> None:
        response = self.client.post(
            "/api/analyze",
            json={
                "query": "Payment-service is throwing upstream provider 503 errors and checkout is slowing down.",
                "service_hint": "payment-service",
                "logs": [
                    "ERROR payment-service upstream provider returned 503 Service Unavailable",
                    "WARNING payment-service retries exceeded for charge initiation",
                ],
            },
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("analysis_id", payload)

        history = self.client.get("/api/incidents/history")
        self.assertEqual(history.status_code, 200)
        self.assertGreaterEqual(len(history.json()), 1)

    def test_sample_evaluation_endpoint(self) -> None:
        response = self.client.get("/api/evaluate/samples")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertGreaterEqual(payload["total_cases"], 5)
        self.assertIn("accuracy", payload)


if __name__ == "__main__":
    unittest.main()
