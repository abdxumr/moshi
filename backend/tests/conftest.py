import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def make_client():
    def factory(handler, model="qwen3:4b"):
        transport = httpx.MockTransport(handler)
        settings = Settings(model=model)
        return TestClient(create_app(settings, transport=transport))

    return factory
