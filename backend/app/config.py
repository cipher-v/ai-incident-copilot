from __future__ import annotations

import os
from dataclasses import dataclass, field


def _parse_bool(raw_value: str | None, default: bool = False) -> bool:
    if raw_value is None:
        return default
    return raw_value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_csv(raw_value: str | None, default: list[str]) -> list[str]:
    if not raw_value:
        return default
    return [item.strip() for item in raw_value.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    app_name: str = "AI Incident Copilot"
    app_version: str = "0.1.0"
    top_k: int = 4
    database_url: str = "sqlite+pysqlite:///:memory:"
    enable_vector_retrieval: bool = False
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    cors_origins: list[str] = field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    llm_provider: str = "auto"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2:3b"
    ollama_timeout_seconds: float = 60.0
    openai_model: str = "gpt-4o-mini"
    openai_api_key: str | None = None
    azure_openai_endpoint: str | None = None
    azure_openai_api_key: str | None = None
    azure_openai_api_version: str = "2024-10-21"
    azure_openai_deployment: str | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            app_name=os.getenv("APP_NAME", cls.app_name),
            app_version=os.getenv("APP_VERSION", cls.app_version),
            top_k=int(os.getenv("TOP_K", str(cls.top_k))),
            database_url=os.getenv("DATABASE_URL", cls.database_url),
            enable_vector_retrieval=_parse_bool(
                os.getenv("ENABLE_VECTOR_RETRIEVAL"),
                default=cls.enable_vector_retrieval,
            ),
            embedding_model_name=os.getenv(
                "EMBEDDING_MODEL_NAME",
                cls.embedding_model_name,
            ),
            cors_origins=_parse_csv(
                os.getenv("CORS_ORIGINS"),
                ["http://localhost:5173", "http://127.0.0.1:5173"],
            ),
            llm_provider=os.getenv("LLM_PROVIDER", cls.llm_provider),
            ollama_base_url=os.getenv("OLLAMA_BASE_URL", cls.ollama_base_url),
            ollama_model=os.getenv("OLLAMA_MODEL", cls.ollama_model),
            ollama_timeout_seconds=float(
                os.getenv("OLLAMA_TIMEOUT_SECONDS", str(cls.ollama_timeout_seconds))
            ),
            openai_model=os.getenv("OPENAI_MODEL", cls.openai_model),
            openai_api_key=os.getenv("OPENAI_API_KEY"),
            azure_openai_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
            azure_openai_api_key=os.getenv("AZURE_OPENAI_API_KEY"),
            azure_openai_api_version=os.getenv(
                "AZURE_OPENAI_API_VERSION",
                cls.azure_openai_api_version,
            ),
            azure_openai_deployment=os.getenv("AZURE_OPENAI_DEPLOYMENT"),
        )
