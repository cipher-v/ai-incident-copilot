from __future__ import annotations

import unittest

from app.services.ingestion import KnowledgeIngestionService


class KnowledgeIngestionTests(unittest.TestCase):
    def test_large_logs_are_split_into_multiple_chunks(self) -> None:
        content = "\n".join(
            [
                f"2026-03-10T10:15:{index:02d}Z ERROR payment-service retry {index} failed to reach redis cache backend"
                for index in range(220)
            ]
        )
        service = KnowledgeIngestionService(
            chunk_threshold_chars=500,
            chunk_threshold_lines=20,
            max_chunk_chars=400,
            max_chunk_lines=25,
            chunk_overlap_lines=4,
        )

        documents = service.prepare_documents(
            title="Payment-service raw log dump",
            source_type="log",
            service="payment-service",
            severity="high",
            tags=["logs", "payments"],
            content=content,
        )

        self.assertGreater(len(documents), 1)
        self.assertTrue(all("[part " in document.title for document in documents))
        self.assertTrue(all("chunked" in document.tags for document in documents))

    def test_small_document_is_not_chunked(self) -> None:
        service = KnowledgeIngestionService()

        documents = service.prepare_documents(
            title="Short runbook",
            source_type="runbook",
            service="payment-service",
            severity="medium",
            tags=["runbook"],
            content="Restart the payment-service and verify the dependency health before reopening traffic.",
        )

        self.assertEqual(len(documents), 1)
        self.assertEqual(documents[0].title, "Short runbook")


if __name__ == "__main__":
    unittest.main()
