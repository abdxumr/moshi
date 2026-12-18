from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def pytest_configure(config):
    config.option.basetemp = str(Path(__file__).resolve().parents[1] / ".pytest_tmp")


@pytest.fixture
def make_client():
    def factory(handler, model="qwen3:4b"):
        transport = httpx.MockTransport(handler)
        settings = Settings(model=model)
        return TestClient(create_app(settings, transport=transport))

    return factory

