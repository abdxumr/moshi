"""Ollama HTTP provider."""

import json
import threading
from typing import Any

import httpx

from app.config import Settings
from app.providers.base import ModelProvider, ProviderError


class OllamaProvider(ModelProvider):
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self.timeout = httpx.Timeout(
            connect=settings.connect_timeout,
            read=settings.read_timeout,
            write=settings.read_timeout,
            pool=settings.connect_timeout,
        )
        self.transport = transport
        self._client_lock = threading.Lock()
        self._active_client: httpx.Client | None = None

    def cancel_current(self) -> None:
        """Close the active request's client so httpx aborts an in-flight call."""
        with self._client_lock:
            client = self._active_client
        if client is not None:
            client.close()

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        with httpx.Client(
            base_url=self.settings.ollama_url,
            timeout=self.timeout,
            transport=self.transport,
        ) as client:
            response = client.request(method, path, **kwargs)
            response.raise_for_status()
            return response

    def list_models(self) -> list[str]:
        payload = self._request("GET", "/api/tags").json()
        if not isinstance(payload, dict) or not isinstance(payload.get("models", []), list):
            raise ProviderError("Ollama returned an invalid model list")
        model_names = []
        for model in payload.get("models", []):
            if not isinstance(model, dict):
                raise ProviderError("Ollama returned an invalid model entry")
            name = model.get("name")
            if not isinstance(name, str):
                raise ProviderError("Ollama returned a model without a name")
            model_names.append(name)
        return model_names

    def health(self) -> bool:
        try:
            self._request("GET", "/api/tags")
            return True
        except (httpx.HTTPError, ValueError):
            return False

    def chat_json(
        self,
        messages: list[dict[str, Any]],
        json_schema: dict[str, Any],
        options: dict[str, Any],
    ) -> dict[str, Any]:
        with httpx.Client(base_url=self.settings.ollama_url, timeout=self.timeout, transport=self.transport) as client:
            with self._client_lock:
                self._active_client = client
            try:
                response = client.post(
                    "/api/chat",
                    json={
                "model": self.settings.model,
                "messages": messages,
                "stream": False,
                "think": False,
                "format": json_schema,
                "options": {
                    "temperature": self.settings.temperature,
                    **options,
                    "num_ctx": self.settings.num_ctx,
                    "num_predict": options.get("num_predict", self.settings.num_predict),
                },
                "keep_alive": "5m",
                    },
                )
                response.raise_for_status()
                payload = response.json()
            finally:
                with self._client_lock:
                    if self._active_client is client:
                        self._active_client = None
        message = payload.get("message", {})
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise TypeError("Ollama response did not contain message.content")
        from app.analysis.validate import clean_json
        decoded = json.loads(clean_json(content))
        if not isinstance(decoded, dict):
            raise TypeError("Ollama JSON response must be an object")
        return decoded
