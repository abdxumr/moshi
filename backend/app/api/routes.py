"""Health and model discovery routes."""

from typing import Any

import httpx
from fastapi import APIRouter, Request

from app.providers.base import ProviderError

router = APIRouter(prefix="/api")


def get_provider(request: Request) -> Any:
    return request.app.state.provider


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    provider = get_provider(request)
    try:
        installed = provider.list_models()
        reachable = True
    except (httpx.HTTPError, ValueError, ProviderError):
        installed = []
        reachable = False

    if not reachable:
        status = "default_model_missing"
        ollama_status = "unreachable"
    elif not installed:
        status = "no_models"
        ollama_status = "ok"
    elif settings.model not in installed:
        status = "default_model_missing"
        ollama_status = "ok"
    else:
        status = "ok"
        ollama_status = "ok"

    return {
        "backend": "ok",
        "ollama": ollama_status,
        "model_status": status,
        "default_model": settings.model,
        "installed_models": installed,
        "window_chars": settings.window_chars,
        "max_findings_per_window": settings.max_findings_per_window,
        "num_predict": settings.num_predict,
    }


@router.get("/models")
def models(request: Request) -> dict[str, list[str]]:
    try:
        installed = get_provider(request).list_models()
    except (httpx.HTTPError, ValueError, ProviderError):
        installed = []
    return {"installed_models": installed}
