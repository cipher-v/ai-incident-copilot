from __future__ import annotations

from .analyzer import IncidentAnalysisService
from .data_loader import SampleIncidentRecord


class EvaluationService:
    def __init__(self, analyzer: IncidentAnalysisService) -> None:
        self.analyzer = analyzer

    def evaluate_samples(self, sample_incidents: list[SampleIncidentRecord], top_k: int) -> dict:
        results: list[dict] = []
        exact_matches = 0
        confidence_breakdown = {"low": 0, "medium": 0, "high": 0}

        for sample in sample_incidents:
            analysis = self.analyzer.analyze(
                query=sample.query,
                logs=sample.logs,
                service_hint=sample.service_hint,
                top_k=top_k,
            )
            match = self._matches_expected(analysis["root_cause"], sample.expected_root_cause)
            if match:
                exact_matches += 1
            confidence_breakdown[analysis["confidence"]] += 1
            results.append(
                {
                    "incident_id": sample.incident_id,
                    "title": sample.title,
                    "expected_root_cause": sample.expected_root_cause,
                    "predicted_root_cause": analysis["root_cause"],
                    "confidence": analysis["confidence"],
                    "match": match,
                    "llm_mode": analysis["llm_mode"],
                    "retrieval_mode": analysis["retrieval_mode"],
                }
            )

        total_cases = len(sample_incidents)
        accuracy = round(exact_matches / total_cases, 3) if total_cases else 0.0
        return {
            "total_cases": total_cases,
            "exact_matches": exact_matches,
            "accuracy": accuracy,
            "confidence_breakdown": confidence_breakdown,
            "results": results,
        }

    def _matches_expected(self, predicted: str, expected: str) -> bool:
        normalized_predicted = predicted.strip().lower()
        normalized_expected = expected.strip().lower()
        return (
            normalized_predicted == normalized_expected
            or normalized_expected in normalized_predicted
            or normalized_predicted in normalized_expected
        )
