import httpx


def tags_response(request, models):
    return httpx.Response(200, json={"models": [{"name": name} for name in models]})


def test_health_ollama_reachable_with_default_model(make_client):
    client = make_client(lambda request: tags_response(request, ["qwen3:4b", "other:latest"]))
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "backend": "ok",
        "ollama": "ok",
        "model_status": "ok",
        "default_model": "qwen3:4b",
        "installed_models": ["qwen3:4b", "other:latest"],
        "window_chars": 1000,
        "max_findings_per_window": 3,
        "num_predict": 600,
    }


def test_health_ollama_reachable_without_models(make_client):
    client = make_client(lambda request: tags_response(request, []))
    result = client.get("/api/health").json()
    assert result["backend"] == "ok"
    assert result["ollama"] == "ok"
    assert result["model_status"] == "no_models"
    assert result["installed_models"] == []


def test_health_default_model_missing(make_client):
    client = make_client(lambda request: tags_response(request, ["qwen3:1.7b"]))
    result = client.get("/api/health").json()
    assert result["ollama"] == "ok"
    assert result["model_status"] == "default_model_missing"
    assert result["installed_models"] == ["qwen3:1.7b"]


def test_health_connection_refused_is_reported_not_raised(make_client):
    def refused(request):
        raise httpx.ConnectError("connection refused", request=request)

    client = make_client(refused)
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "backend": "ok",
        "ollama": "unreachable",
        "model_status": "default_model_missing",
        "default_model": "qwen3:4b",
        "installed_models": [],
        "window_chars": 1000,
        "max_findings_per_window": 3,
        "num_predict": 600,
    }


def test_models_returns_installed_model_names(make_client):
    client = make_client(lambda request: tags_response(request, ["qwen3:4b"]))
    assert client.get("/api/models").json() == {"installed_models": ["qwen3:4b"]}
