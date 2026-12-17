import json

import httpx

from app.config import Settings
from app.providers.ollama import OllamaProvider


def test_chat_json_sends_schema_options_and_disables_thinking():
    captured = {}

    def respond(request):
        captured["url"] = str(request.url)
        captured["payload"] = json.loads(request.content)
        return httpx.Response(200, json={"message": {"content": '{"findings": []}'}})

    schema = {"type": "object", "properties": {"findings": {"type": "array"}}}
    provider = OllamaProvider(Settings(num_ctx=4096, num_predict=600), transport=httpx.MockTransport(respond))
    assert provider.chat_json([{"role": "user", "content": "test"}], schema, {"temperature": 0}) == {
        "findings": []
    }
    payload = captured["payload"]
    assert captured["url"].endswith("/api/chat")
    assert payload["stream"] is False
    assert payload["think"] is False
    assert payload["format"] == schema
    assert payload["options"] == {"temperature": 0, "num_ctx": 4096, "num_predict": 600}


def test_list_models_uses_tags_endpoint():
    def respond(request):
        assert request.url.path == "/api/tags"
        return httpx.Response(200, json={"models": [{"name": "qwen3:4b"}]})

    provider = OllamaProvider(Settings(), transport=httpx.MockTransport(respond))
    assert provider.list_models() == ["qwen3:4b"]
