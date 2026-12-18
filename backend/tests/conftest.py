import os
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def pytest_configure(config):
    backend_dir = Path(__file__).resolve().parents[1]
    config.option.basetemp = str(backend_dir / f".pytest_tmp-run-{os.getpid()}-{uuid4().hex}")


@pytest.fixture
def make_client():
    def factory(handler, model="qwen3:4b"):
        transport = httpx.MockTransport(handler)
        settings = Settings(model=model)
        return TestClient(create_app(settings, transport=transport))

    return factory

