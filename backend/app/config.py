"""Environment-backed application settings without a settings dependency."""

import os
from dataclasses import dataclass


def _env_float(name: str, default: float) -> float:
    try:
        value = float(os.getenv(name, str(default)))
    except ValueError as exc:
        raise ValueError(f"{name} must be a number") from exc
    if value <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return value


def _env_int(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if value <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return value


def _env_host() -> str:
    value = os.getenv("MOSHI_HOST", "127.0.0.1")
    if value != "127.0.0.1":
        raise ValueError("MOSHI_HOST must be 127.0.0.1 to keep the backend loopback-only")
    return value


def _env_temperature() -> float:
    try:
        value = float(os.getenv("MOSHI_TEMPERATURE", "0"))
    except ValueError as exc:
        raise ValueError("MOSHI_TEMPERATURE must be a number") from exc
    if value < 0:
        raise ValueError("MOSHI_TEMPERATURE must be zero or greater")
    return value


@dataclass(frozen=True, slots=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8000
    ollama_url: str = "http://127.0.0.1:11434"
    model: str = "qwen3:4b"
    num_ctx: int = 4096
    num_predict: int = 600
    window_chars: int = 1500
    max_findings_per_window: int = 4
    temperature: float = 0.0
    max_upload_bytes: int = 2 * 1024 * 1024
    max_pdf_pages: int = 30
    max_text_chars: int = 150_000
    document_ttl_seconds: int = 3600
    connect_timeout: float = 3.0
    read_timeout: float = 180.0

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            host=_env_host(),
            port=_env_int("MOSHI_PORT", 8000),
            ollama_url=os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/"),
            model=os.getenv("MOSHI_MODEL", "qwen3:4b"),
            num_ctx=_env_int("MOSHI_NUM_CTX", 4096),
            num_predict=_env_int("MOSHI_NUM_PREDICT", 600),
            window_chars=_env_int("MOSHI_WINDOW_CHARS", 1500),
            max_findings_per_window=_env_int("MOSHI_MAX_FINDINGS_PER_WINDOW", 4),
            temperature=_env_temperature(),
            max_upload_bytes=_env_int("MOSHI_MAX_UPLOAD_BYTES", 2 * 1024 * 1024),
            max_pdf_pages=_env_int("MOSHI_MAX_PDF_PAGES", 30),
            max_text_chars=_env_int("MOSHI_MAX_TEXT_CHARS", 150_000),
            document_ttl_seconds=_env_int("MOSHI_DOCUMENT_TTL_SECONDS", 3600),
            connect_timeout=_env_float("MOSHI_OLLAMA_CONNECT_TIMEOUT", 3.0),
            read_timeout=_env_float("MOSHI_OLLAMA_READ_TIMEOUT", 180.0),
        )
