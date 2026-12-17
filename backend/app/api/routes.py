"""Health and model discovery routes."""

from typing import Any

from fastapi import APIRouter, Request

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
    except Exception:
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
    }


@router.get("/models")
def models(request: Request) -> dict[str, list[str]]:
    try:
        installed = get_provider(request).list_models()
    except Exception:
        installed = []
    return {"installed_models": installed}
