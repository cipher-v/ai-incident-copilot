from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .llm import BaseLLMClient, DiagnosisDraft, EvidenceItem
from .retrieval import HybridRetriever, SearchHit, tokenize


@dataclass(frozen=True, slots=True)
class IncidentPattern:
    name: str
    indicators: tuple[str, ...]
    root_cause: str
    impacted_services: tuple[str, ...]
    remediation_steps: tuple[str, ...]


PATTERNS: tuple[IncidentPattern, ...] = (
    IncidentPattern(
        name="redis_outage",
        indicators=("redis", "connection refused", "cache unavailable", "session store"),
        root_cause="Redis cache unavailable or unreachable",
        impacted_services=("payment-service", "checkout-api"),
        remediation_steps=(
            "Restart the Redis instance or container.",
            "Verify service discovery and network connectivity between the app tier and Redis.",
            "Flush stale connection pools after the cache service is healthy.",
        ),
    ),
    IncidentPattern(
        name="postgres_timeout",
        indicators=("postgres", "timeout", "too many connections", "connection pool"),
        root_cause="Postgres latency spike or connection pool exhaustion",
        impacted_services=("order-service", "payment-service"),
        remediation_steps=(
            "Inspect Postgres saturation metrics and clear blocked sessions.",
            "Increase or rebalance the application connection pool.",
            "Review the recent deployment or long-running queries tied to the incident window.",
        ),
    ),
    IncidentPattern(
        name="auth_token_failure",
        indicators=("jwt", "token", "invalid signature", "jwks", "issuer mismatch"),
        root_cause="Authentication token validation failed after an auth service or config change",
        impacted_services=("auth-service", "api-gateway"),
        remediation_steps=(
            "Validate JWT issuer, audience, and key rotation settings.",
            "Roll back the last auth configuration change if keys or issuer metadata changed.",
            "Refresh cached JWKS material across downstream services.",
        ),
    ),
    IncidentPattern(
        name="deployment_misconfiguration",
        indicators=("crashloopbackoff", "missing env", "configuration", "startup probe", "secret"),
        root_cause="Application deployment misconfiguration",
        impacted_services=("payment-service", "order-service", "worker-service"),
        remediation_steps=(
            "Compare deployment manifests against the last healthy release.",
            "Restore the missing secret or environment variable and redeploy.",
            "Check readiness and startup probe thresholds after the fix.",
        ),
    ),
    IncidentPattern(
        name="dependency_outage",
        indicators=("503", "upstream", "dependency", "gateway timeout", "provider"),
        root_cause="Downstream dependency outage or high latency",
        impacted_services=("api-gateway", "payment-service"),
        remediation_steps=(
            "Enable circuit breaker or fallback logic for the affected downstream call.",
            "Coordinate with the dependency owner and monitor error-rate recovery.",
            "Throttle retry traffic to avoid amplifying the outage.",
        ),
    ),
)


class IncidentAnalysisService:
    def __init__(self, *, retriever: HybridRetriever, llm_client: BaseLLMClient) -> None:
        self.retriever = retriever
        self.llm_client = llm_client

    def analyze(
        self,
        *,
        query: str,
        logs: list[str],
        service_hint: str | None,
        top_k: int,
    ) -> dict:
        combined_text = self._combine_query(query, logs)
        evidence = self.retriever.search(combined_text, service_hint=service_hint, top_k=top_k)
        pattern = self._match_pattern(combined_text, evidence)

        impacted_services = self._derive_impacted_services(pattern, evidence, service_hint)
        remediation_steps = list(pattern.remediation_steps) if pattern else self._default_remediation_steps(impacted_services)
        root_cause = pattern.root_cause if pattern else self._fallback_root_cause(evidence, service_hint)
        confidence = self._confidence(pattern, evidence)
        draft = DiagnosisDraft(
            root_cause=root_cause,
            impacted_services=impacted_services,
            confidence=confidence,
            remediation_steps=remediation_steps,
            reasoning_summary=self._draft_reasoning_summary(root_cause, impacted_services, remediation_steps, evidence),
        )
        llm_diagnosis = self.llm_client.generate_diagnosis(
            query=query,
            logs=logs,
            service_hint=service_hint,
            evidence=[
                EvidenceItem(
                    title=hit.document.title,
                    source_type=hit.document.source_type,
                    service=hit.document.service,
                    score=round(hit.score, 3),
                    snippet=hit.snippet,
                )
                for hit in evidence
            ],
            draft=draft,
        )

        return {
            "query": query,
            "root_cause": llm_diagnosis.root_cause,
            "impacted_services": llm_diagnosis.impacted_services,
            "confidence": llm_diagnosis.confidence,
            "reasoning_summary": llm_diagnosis.reasoning_summary,
            "remediation_steps": llm_diagnosis.remediation_steps,
            "evidence": [
                {
                    "doc_id": hit.document.doc_id,
                    "title": hit.document.title,
                    "source_type": hit.document.source_type,
                    "service": hit.document.service,
                    "score": round(hit.score, 3),
                    "snippet": hit.snippet,
                }
                for hit in evidence
            ],
            "retrieval_mode": self.retriever.mode,
            "llm_mode": llm_diagnosis.mode,
        }

    def _combine_query(self, query: str, logs: Iterable[str]) -> str:
        return "\n".join([query.strip(), *[line.strip() for line in logs if line.strip()]])

    def _match_pattern(self, combined_text: str, evidence: list[SearchHit]) -> IncidentPattern | None:
        primary_text = combined_text.lower()
        primary_tokens = set(tokenize(primary_text))
        evidence_text = " ".join(
            [
                *[hit.document.content.lower() for hit in evidence],
                *[hit.document.title.lower() for hit in evidence],
            ]
        )
        evidence_tokens = set(tokenize(evidence_text))
        best_match: tuple[int, IncidentPattern] | None = None
        for pattern in PATTERNS:
            score = 0
            for indicator in pattern.indicators:
                indicator_text = indicator.lower()
                indicator_tokens = tokenize(indicator_text)
                in_primary = indicator_text in primary_text or any(
                    token in primary_tokens for token in indicator_tokens
                )
                in_evidence = indicator_text in evidence_text or any(
                    token in evidence_tokens for token in indicator_tokens
                )
                if in_primary:
                    score += 2
                elif in_evidence:
                    score += 1
            if score == 0:
                continue
            if best_match is None or score > best_match[0]:
                best_match = (score, pattern)
        return best_match[1] if best_match else None

    def _derive_impacted_services(
        self,
        pattern: IncidentPattern | None,
        evidence: list[SearchHit],
        service_hint: str | None,
    ) -> list[str]:
        services: list[str] = []
        if service_hint:
            services.append(service_hint)
        if pattern:
            services.extend(pattern.impacted_services)
        services.extend(hit.document.service for hit in evidence if hit.document.service != "platform")
        deduped: list[str] = []
        for service in services:
            if service and service not in deduped:
                deduped.append(service)
        return deduped[:4] or ["platform"]

    def _fallback_root_cause(self, evidence: list[SearchHit], service_hint: str | None) -> str:
        if evidence:
            top_hit = evidence[0].document
            return f"Operational issue centered around {top_hit.service} based on retrieved {top_hit.source_type} evidence"
        if service_hint:
            return f"Operational issue centered around {service_hint}"
        return "Insufficient evidence to isolate a single root cause"

    def _default_remediation_steps(self, impacted_services: list[str]) -> list[str]:
        service_text = ", ".join(impacted_services)
        return [
            f"Inspect the latest logs and deployment changes for {service_text}.",
            "Validate the health of dependent services, caches, and databases in the incident window.",
            "Use the linked runbook or rollback procedure if the issue started after a deployment.",
        ]

    def _confidence(self, pattern: IncidentPattern | None, evidence: list[SearchHit]) -> str:
        top_score = evidence[0].score if evidence else 0.0
        if pattern and top_score >= 0.6:
            return "high"
        if pattern or top_score >= 0.35:
            return "medium"
        return "low"

    def _draft_reasoning_summary(
        self,
        root_cause: str,
        impacted_services: list[str],
        remediation_steps: list[str],
        evidence: list[SearchHit],
    ) -> str:
        service_text = ", ".join(impacted_services) if impacted_services else "the affected services"
        evidence_titles = ", ".join(hit.document.title for hit in evidence[:2]) or "retrieved incident evidence"
        first_step = remediation_steps[0] if remediation_steps else "stabilize the affected dependency"
        return (
            f"The strongest hypothesis is {root_cause.lower()}, affecting {service_text}. "
            f"This is supported by {evidence_titles}. "
            f"The first remediation step is to {first_step.lower()}."
        )
