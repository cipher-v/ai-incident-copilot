from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from app.services.llm import MockLLMClient, OllamaClient, create_llm_client


class _FakeHttpResponse:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return json.dumps(self._payload).encode("utf-8")

    def __enter__(self) -> "_FakeHttpResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False


class LLMClientTests(unittest.TestCase):
    def test_ollama_probe_succeeds_when_requested_model_exists(self) -> None:
        with patch(
            "app.services.llm.urllib_request.urlopen",
            return_value=_FakeHttpResponse(
                {"models": [{"name": "llama3.2:3b"}, {"name": "mistral:7b"}]}
            ),
        ):
            available, status = OllamaClient.probe(
                base_url="http://127.0.0.1:11434",
                model="llama3.2:3b",
                timeout_seconds=1,
            )

        self.assertTrue(available)
        self.assertIn("llama3.2:3b", status)

    def test_create_llm_client_falls_back_when_ollama_is_unavailable(self) -> None:
        with patch(
            "app.services.llm.OllamaClient.probe",
            return_value=(False, "Ollama is not reachable."),
        ):
            client = create_llm_client(
                provider="ollama",
                api_key=None,
                model="gpt-4o-mini",
                ollama_base_url="http://127.0.0.1:11434",
                ollama_model="llama3.2:3b",
                ollama_timeout_seconds=1,
            )

        self.assertIsInstance(client, MockLLMClient)
        self.assertFalse(client.ready)
        self.assertIn("Ollama", client.status_message)

    def test_create_llm_client_uses_ollama_in_auto_mode_when_available(self) -> None:
        with patch(
            "app.services.llm.OllamaClient.probe",
            return_value=(True, "Using local Ollama model llama3.2:3b."),
        ):
            client = create_llm_client(
                provider="auto",
                api_key=None,
                model="gpt-4o-mini",
                ollama_base_url="http://127.0.0.1:11434",
                ollama_model="llama3.2:3b",
                ollama_timeout_seconds=1,
            )

        self.assertIsInstance(client, OllamaClient)
        self.assertEqual(client.mode, "ollama")


if __name__ == "__main__":
    unittest.main()
