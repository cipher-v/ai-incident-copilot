from __future__ import annotations

import unittest

from app.services.analyzer import IncidentAnalysisService
from app.services.data_loader import load_documents
from app.services.llm import MockLLMClient
from app.services.retrieval import HybridRetriever


class IncidentAnalyzerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        documents = load_documents()
        retriever = HybridRetriever(
            documents,
            enable_vector_retrieval=False,
            embedding_model_name="unused",
        )
        cls.service = IncidentAnalysisService(retriever=retriever, llm_client=MockLLMClient())

    def test_redis_incident_detects_cache_outage(self) -> None:
        result = self.service.analyze(
            query="Checkout failures after Redis connection refused errors",
            logs=[
                "ERROR payment-service Redis connection refused",
                "WARNING checkout-api requests timing out while waiting for payment-service",
            ],
            service_hint="payment-service",
            top_k=4,
        )
        self.assertIn("Redis", result["root_cause"])
        self.assertEqual(result["confidence"], "high")

    def test_auth_incident_returns_gateway_or_auth_service(self) -> None:
        result = self.service.analyze(
            query="API gateway is rejecting tokens after key rotation",
            logs=[
                "ERROR api-gateway token validation failed invalid signature",
                "WARNING api-gateway cached JWKS expired",
            ],
            service_hint="api-gateway",
            top_k=4,
        )
        self.assertIn("Authentication token validation", result["root_cause"])
        self.assertIn("api-gateway", result["impacted_services"])

    def test_crashloop_incident_detects_deployment_misconfiguration(self) -> None:
        result = self.service.analyze(
            query="Payment-service pods entered CrashLoopBackOff after a deployment",
            logs=[
                "Warning BackOff restarting failed container payment-service",
                "Error missing env PAYMENT_GATEWAY_KEY from secret payment-gateway-secrets",
            ],
            service_hint="payment-service",
            top_k=4,
        )
        self.assertEqual(result["root_cause"], "Application deployment misconfiguration")

    def test_provider_outage_detects_downstream_dependency_issue(self) -> None:
        result = self.service.analyze(
            query="Payment-service is seeing upstream provider 503 errors and checkout is slowing down",
            logs=[
                "ERROR payment-service upstream provider returned 503 Service Unavailable",
                "WARNING payment-service retries exceeded for charge initiation",
            ],
            service_hint="payment-service",
            top_k=4,
        )
        self.assertEqual(result["root_cause"], "Downstream dependency outage or high latency")


if __name__ == "__main__":
    unittest.main()
