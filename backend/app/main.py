"""FastAPI application entrypoint."""

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.intake_routes import cleanup_all_documents
from app.api.intake_routes import router as intake_router
from app.api.routes import router
from app.config import Settings
from app.providers.ollama import OllamaProvider


def create_app(
    settings: Settings | None = None,
    *,
    transport: httpx.BaseTransport | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    application = FastAPI(title="Moshi API", version="0.1.0")
    application.state.settings = settings
    application.state.provider = OllamaProvider(settings, transport=transport)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["*"],
    )
    application.include_router(router)
    application.include_router(intake_router)
    application.router.on_shutdown.append(cleanup_all_documents)
    return application


app = create_app()
