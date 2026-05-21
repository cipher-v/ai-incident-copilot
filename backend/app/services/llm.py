from __future__ import annotations

import json
from dataclasses import dataclass
from urllib import error as urllib_error
from urllib import parse as urllib_parse
from urllib import request as urllib_request


@dataclass(frozen=True, slots=True)
class EvidenceItem:
    title: str
    source_type: str
    service: str
    score: float
    snippet: str


@dataclass(frozen=True, slots=True)
class DiagnosisDraft:
    root_cause: str
    impacted_services: list[str]
    confidence: str
    remediation_steps: list[str]
    reasoning_summary: str


@dataclass(frozen=True, slots=True)
class DiagnosisResult:
    root_cause: str
    impacted_services: list[str]
    confidence: str
    remediation_steps: list[str]
    reasoning_summary: str
    mode: str


class BaseLLMClient:
    mode = "mock"

    def __init__(
        self,
        *,
        configured_provider: str | None = None,
        ready: bool = True,
        status_message: str = "",
    ) -> None:
        self.configured_provider = configured_provider or self.mode
        self.ready = ready
        self.status_message = status_message or "Using configured diagnosis provider."

    def generate_diagnosis(
        self,
        *,
        query: str,
        logs: list[str],
        service_hint: str | None,
        evidence: list[EvidenceItem],
        draft: DiagnosisDraft,
    ) -> DiagnosisResult:
        raise NotImplementedError


class MockLLMClient(BaseLLMClient):
    mode = "mock"

    def __init__(
        self,
        *,
        configured_provider: str = "mock",
        ready: bool = True,
        status_message: str = "Using deterministic fallback diagnosis.",
    ) -> None:
        super().__init__(
            configured_provider=configured_provider,
            ready=ready,
            status_message=status_message,
        )

    def generate_diagnosis(
        self,
        *,
        query: str,
        logs: list[str],
        service_hint: str | None,
        evidence: list[EvidenceItem],
        draft: DiagnosisDraft,
    ) -> DiagnosisResult:
        evidence_titles = [item.title for item in evidence]
        services = ", ".join(draft.impacted_services) if draft.impacted_services else "the affected services"
        evidence_text = ", ".join(evidence_titles[:2]) if evidence_titles else "retrieved incident evidence"
        next_step = draft.remediation_steps[0] if draft.remediation_steps else "stabilize the affected dependency"
        summary = (
            f"The incident is most consistent with {draft.root_cause.lower()}, impacting {services}. "
            f"This diagnosis is grounded in {evidence_text}. "
            f"The highest-priority action is to {next_step.lower()}."
        )
        return DiagnosisResult(
            root_cause=draft.root_cause,
            impacted_services=draft.impacted_services,
            confidence=draft.confidence,
            remediation_steps=draft.remediation_steps,
            reasoning_summary=summary,
            mode=self.mode,
        )


class _JSONLLMClient(BaseLLMClient):
    def __init__(
        self,
        *,
        model: str,
        configured_provider: str,
        status_message: str,
    ) -> None:
        super().__init__(
            configured_provider=configured_provider,
            ready=True,
            status_message=status_message,
        )
        self._model = model

    def _create_completion(self, messages: list[dict]) -> str:
        raise NotImplementedError

    def generate_diagnosis(
        self,
        *,
        query: str,
        logs: list[str],
        service_hint: str | None,
        evidence: list[EvidenceItem],
        draft: DiagnosisDraft,
    ) -> DiagnosisResult:
        messages = self._build_messages(
            query=query,
            logs=logs,
            service_hint=service_hint,
            evidence=evidence,
            draft=draft,
        )
        try:
            raw_content = self._create_completion(messages)
            parsed = self._safe_load_json(raw_content)
            return self._normalize(parsed, draft)
        except Exception:
            return DiagnosisResult(
                root_cause=draft.root_cause,
                impacted_services=draft.impacted_services,
                confidence=draft.confidence,
                remediation_steps=draft.remediation_steps,
                reasoning_summary=draft.reasoning_summary,
                mode=f"{self.mode}-fallback",
            )

    def _build_messages(
        self,
        *,
        query: str,
        logs: list[str],
        service_hint: str | None,
        evidence: list[EvidenceItem],
        draft: DiagnosisDraft,
    ) -> list[dict]:
        payload = {
            "incident_query": query,
            "service_hint": service_hint,
            "logs": logs,
            "draft_diagnosis": {
                "root_cause": draft.root_cause,
                "impacted_services": draft.impacted_services,
                "confidence": draft.confidence,
                "remediation_steps": draft.remediation_steps,
                "reasoning_summary": draft.reasoning_summary,
            },
            "retrieved_evidence": [
                {
                    "title": item.title,
                    "source_type": item.source_type,
                    "service": item.service,
                    "score": item.score,
                    "snippet": item.snippet,
                }
                for item in evidence
            ],
        }
        return [
            {
                "role": "system",
                "content": (
                    "You are an incident commander assistant for a cloud-native platform. "
                    "Use only the provided incident logs and retrieved evidence. "
                    "Return a compact JSON object with keys: "
                    "root_cause, impacted_services, confidence, reasoning_summary, remediation_steps. "
                    "confidence must be one of low, medium, high. "
                    "Do not include markdown or extra prose."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(payload, ensure_ascii=True),
            },
        ]

    def _safe_load_json(self, raw_content: str) -> dict:
        cleaned = raw_content.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.startswith("json"):
                cleaned = cleaned[4:].strip()
        return json.loads(cleaned)

    def _normalize(self, parsed: dict, draft: DiagnosisDraft) -> DiagnosisResult:
        root_cause = str(parsed.get("root_cause") or draft.root_cause).strip()
        confidence = str(parsed.get("confidence") or draft.confidence).strip().lower()
        if confidence not in {"low", "medium", "high"}:
            confidence = draft.confidence

        impacted_services = parsed.get("impacted_services") or draft.impacted_services
        if not isinstance(impacted_services, list):
            impacted_services = draft.impacted_services
        impacted_services = [
            str(item).strip()
            for item in impacted_services
            if str(item).strip()
        ][:5] or draft.impacted_services

        remediation_steps = parsed.get("remediation_steps") or draft.remediation_steps
        if not isinstance(remediation_steps, list):
            remediation_steps = draft.remediation_steps
        remediation_steps = [
            str(item).strip()
            for item in remediation_steps
            if str(item).strip()
        ][:5] or draft.remediation_steps

        reasoning_summary = str(parsed.get("reasoning_summary") or draft.reasoning_summary).strip()
        return DiagnosisResult(
            root_cause=root_cause,
            impacted_services=impacted_services,
            confidence=confidence,
            remediation_steps=remediation_steps,
            reasoning_summary=reasoning_summary,
            mode=self.mode,
        )


class OpenAICompatibleClient(_JSONLLMClient):
    mode = "openai"

    def __init__(self, *, api_key: str, model: str) -> None:
        from openai import OpenAI

        super().__init__(
            model=model,
            configured_provider="openai",
            status_message=f"Using OpenAI model {model}.",
        )
        self._client = OpenAI(api_key=api_key)

    def _create_completion(self, messages: list[dict]) -> str:
        response = self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        return response.choices[0].message.content or "{}"


class AzureOpenAIClient(_JSONLLMClient):
    mode = "azure_openai"

    def __init__(
        self,
        *,
        api_key: str,
        azure_endpoint: str,
        api_version: str,
        deployment: str,
    ) -> None:
        from openai import AzureOpenAI

        super().__init__(
            model=deployment,
            configured_provider="azure_openai",
            status_message=f"Using Azure OpenAI deployment {deployment}.",
        )
        self._client = AzureOpenAI(
            api_key=api_key,
            azure_endpoint=azure_endpoint,
            api_version=api_version,
        )

    def _create_completion(self, messages: list[dict]) -> str:
        response = self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        return response.choices[0].message.content or "{}"


class OllamaClient(_JSONLLMClient):
    mode = "ollama"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout_seconds: float,
    ) -> None:
        super().__init__(
            model=model,
            configured_provider="ollama",
            status_message=f"Using local Ollama model {model}.",
        )
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds

    def _request_json(self, *, method: str, path: str, payload: dict | None = None) -> dict:
        body = None
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
        request = urllib_request.Request(
            urllib_parse.urljoin(f"{self._base_url}/", path.lstrip("/")),
            data=body,
            headers=headers,
            method=method,
        )
        with urllib_request.urlopen(request, timeout=self._timeout_seconds) as response:
            return json.loads(response.read().decode("utf-8"))

    def _create_completion(self, messages: list[dict]) -> str:
        payload = {
            "model": self._model,
            "messages": messages,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.2},
        }
        response = self._request_json(method="POST", path="/api/chat", payload=payload)
        message = response.get("message") or {}
        return str(message.get("content") or "{}")

    @classmethod
    def probe(
        cls,
        *,
        base_url: str,
        model: str,
        timeout_seconds: float,
    ) -> tuple[bool, str]:
        client = cls(
            base_url=base_url,
            model=model,
            timeout_seconds=timeout_seconds,
        )
        try:
            response = client._request_json(method="GET", path="/api/tags")
        except urllib_error.URLError:
            return False, (
                f"Ollama is not reachable at {base_url}. Start Ollama and run 'ollama serve'."
            )
        except Exception as exc:
            return False, f"Ollama probe failed: {exc}"

        available_models = [
            item.get("name") or item.get("model")
            for item in response.get("models", [])
            if isinstance(item, dict)
        ]
        if any(_matches_model_name(candidate, model) for candidate in available_models):
            return True, f"Using local Ollama model {model}."
        return (
            False,
            f"Ollama is running but model {model} is not available. Run 'ollama pull {model}'.",
        )


def _matches_model_name(candidate: str | None, requested_model: str) -> bool:
    if not candidate:
        return False
    normalized_candidate = candidate.strip().lower()
    normalized_requested = requested_model.strip().lower()
    if normalized_candidate == normalized_requested:
        return True
    requested_base = normalized_requested.split(":", maxsplit=1)[0]
    candidate_base = normalized_candidate.split(":", maxsplit=1)[0]
    return requested_base == candidate_base


def create_llm_client(
    *,
    provider: str,
    api_key: str | None,
    model: str,
    ollama_base_url: str,
    ollama_model: str,
    ollama_timeout_seconds: float,
    azure_endpoint: str | None = None,
    azure_api_key: str | None = None,
    azure_api_version: str | None = None,
    azure_deployment: str | None = None,
) -> BaseLLMClient:
    normalized = provider.lower().strip()
    ollama_status: str | None = None

    if normalized in {"auto", "ollama"}:
        available, ollama_status = OllamaClient.probe(
            base_url=ollama_base_url,
            model=ollama_model,
            timeout_seconds=ollama_timeout_seconds,
        )
        if available:
            return OllamaClient(
                base_url=ollama_base_url,
                model=ollama_model,
                timeout_seconds=ollama_timeout_seconds,
            )
        if normalized == "ollama":
            return MockLLMClient(
                configured_provider="ollama",
                ready=False,
                status_message=ollama_status or "Ollama is not available; using deterministic fallback.",
            )

    try:
        if normalized == "openai" and api_key:
            return OpenAICompatibleClient(api_key=api_key, model=model)
        if normalized == "auto" and api_key:
            return OpenAICompatibleClient(api_key=api_key, model=model)
        if (
            normalized == "azure_openai"
            and azure_api_key
            and azure_endpoint
            and azure_api_version
            and azure_deployment
        ):
            return AzureOpenAIClient(
                api_key=azure_api_key,
                azure_endpoint=azure_endpoint,
                api_version=azure_api_version,
                deployment=azure_deployment,
            )
        if (
            normalized == "auto"
            and azure_api_key
            and azure_endpoint
            and azure_api_version
            and azure_deployment
        ):
            return AzureOpenAIClient(
                api_key=azure_api_key,
                azure_endpoint=azure_endpoint,
                api_version=azure_api_version,
                deployment=azure_deployment,
            )
    except Exception:
        return MockLLMClient(
            configured_provider=normalized,
            ready=False,
            status_message=f"{normalized} initialization failed; using deterministic fallback.",
        )

    if normalized == "mock":
        return MockLLMClient()
    if normalized == "auto":
        return MockLLMClient(
            configured_provider="auto",
            ready=False,
            status_message=ollama_status or "No local or cloud LLM is configured; using deterministic fallback.",
        )
    return MockLLMClient(
        configured_provider=normalized,
        ready=False,
        status_message=f"{normalized} is not configured; using deterministic fallback.",
    )
