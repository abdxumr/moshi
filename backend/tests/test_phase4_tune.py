from types import SimpleNamespace

import pytest
from backend.tools import tune

from app.analysis.llm import analyze_window
from app.analysis.prompts import PROMPT_VERSION, render_pair_messages, render_window_messages
from app.analysis.validate import parse_findings, schema_for_max
from app.analysis.windows import build_windows
from app.config import Settings
from app.parsers.models import NormalizedDocument


def test_settings_env_configures_window_and_finding_caps(monkeypatch):
    monkeypatch.setenv("MOSHI_WINDOW_CHARS", "1000")
    monkeypatch.setenv("MOSHI_MAX_FINDINGS_PER_WINDOW", "5")
    settings = Settings.from_env()
    assert (settings.window_chars, settings.max_findings_per_window) == (1000, 5)
    assert "at most 5 findings" in render_window_messages("SRS", "A", "text", 5)[0]["content"]
    assert schema_for_max(5)["properties"]["findings"]["maxItems"] == 5


def test_settings_defaults_use_tuned_window_and_finding_caps(monkeypatch):
    monkeypatch.delenv("MOSHI_WINDOW_CHARS", raising=False)
    monkeypatch.delenv("MOSHI_MAX_FINDINGS_PER_WINDOW", raising=False)
    settings = Settings.from_env()
    assert (settings.window_chars, settings.max_findings_per_window) == (1000, 3)


def test_findings_limit_drops_and_counts_extras():
    doc = NormalizedDocument()
    doc.add_block("paragraph", "The system shall provide a measurable function for this service.", "A")
    block = doc.blocks[0]
    item = {"category": "risk", "severity": "low", "title": "Concern", "excerpt_id": block.id, "evidence": "provide a measurable function", "issue": "Issue", "impact": "Impact", "question": "Why?", "proposal": {"action": "no_change", "text": ""}, "assumptions": []}
    findings, dropped = parse_findings({"findings": [item] * 5}, {block.id: block}, 4)
    assert len(findings) == 4 and dropped == 1


@pytest.mark.parametrize("limit", [1000, 1500, 2800])
def test_window_packing_respects_configured_sizes(limit):
    doc = NormalizedDocument()
    for i in range(8):
        section = f"Heading {i}"
        doc.add_block("heading", section, section, level=1)
        doc.add_block("paragraph", f"REQ-{i} " + "A measurable requirement describes system behavior. " * 8, section)
    windows, _ = build_windows(doc, limit=limit)
    assert len(windows) > 1
    assert all(len(window["text"]) <= limit for window in windows)
    assert all(window["blocks"][-1]["block"].kind != "heading" for window in windows)


def test_cache_key_varies_with_window_and_finding_settings():
    class Provider:
        calls = 0

        def chat_json(self, *args):
            self.calls += 1
            return {"findings": []}

    doc = NormalizedDocument(document_type="SRS")
    doc.add_block("paragraph", "A statement with enough words to inspect carefully.", "A")
    block = doc.blocks[0]
    window = {"blocks": [{"block": block, "context": False}], "section_path": "A", "text": f"[{block.id}] {block.text}"}
    provider, cache = Provider(), {}
    analyze_window(provider, doc, window, "mock", cache, lambda: False, 1000, 3)
    analyze_window(provider, doc, window, "mock", cache, lambda: False, 1500, 3)
    analyze_window(provider, doc, window, "mock", cache, lambda: False, 1000, 4)
    assert provider.calls == 3 and PROMPT_VERSION == "3"


def test_cache_key_varies_with_prompt_version(monkeypatch):
    import app.analysis.llm as module

    class Provider:
        calls = 0

        def chat_json(self, *args):
            self.calls += 1
            return {"findings": []}

    doc = NormalizedDocument(document_type="SRS")
    doc.add_block("paragraph", "A statement with enough words to inspect carefully.", "A")
    block = doc.blocks[0]
    window = {"blocks": [{"block": block, "context": False}], "section_path": "A", "text": f"[{block.id}] {block.text}"}
    provider, cache = Provider(), {}
    analyze_window(provider, doc, window, "mock", cache, lambda: False)
    monkeypatch.setattr(module, "PROMPT_VERSION", "cache-test-version")
    analyze_window(provider, doc, window, "mock", cache, lambda: False)
    assert provider.calls == 2


def test_prompt_v3_rules_and_literal_braces():
    from app.analysis.prompts import render_system

    rendered = render_system("SRS")
    assert "Do not report conflicts between different statements" in rendered
    assert "Never say something is missing, undefined or not specified" in rendered
    assert '{"findings": []}' in rendered
    assert PROMPT_VERSION == "3"


def test_pair_prompt_has_generic_example_and_json_braces():
    content = render_pair_messages("statement a", "statement b")[0]["content"]
    assert "Orders ship within 3 days." in content and '"conflict": true' in content
    assert "Admins may export 5 reports per day." in content and '"conflict": false' in content
    assert "same actor and the same period" in content


def test_tuning_scoring_ranking_and_json_output(tmp_path):
    rules = [SimpleNamespace(location=SimpleNamespace(excerpt_id="E-1"), category="risk")]
    model = [{"location": {"excerpt_id": "E-1"}, "category": "risk"}, {"location": {"excerpt_id": "E-2"}, "category": "risk"}]
    novel, duplicate = tune.classify_findings(model, rules)
    assert len(novel) == 1 and duplicate == 1
    ordered = tune.rank_results([{"targets_hit": 0, "novel_findings": 99, "seconds": 1, "config": "a"}, {"targets_hit": 1, "novel_findings": 0, "seconds": 5, "config": "b"}])
    assert [row["config"] for row in ordered] == ["b", "a"]
    assert tune.target_hit_map({"E-022"}) == {"E-022": True, "E-026": False}
    path = tune.write_results([{"config": "a"}], tmp_path)
    assert path.read_text(encoding="utf-8") == '[\n  {\n    "config": "a"\n  }\n]'


def test_tune_ctrl_c_writes_partial_results(monkeypatch, tmp_path):
    class FakeProvider:
        calls = 0

        def list_models(self):
            return ["qwen3:4b"]

        def chat_json(self, *args):
            self.calls += 1
            if self.calls > 1:
                raise KeyboardInterrupt
            return {"findings": []}

    writes = []
    monkeypatch.setattr(tune, "write_results", lambda results: writes.extend(results) or tmp_path / "partial.json")
    args = SimpleNamespace(doc=None, model=None, configs=[(1000, 3)], pairs=False, show_titles=False, timeout_s=20)
    tune.run(args, FakeProvider())
    assert writes and writes[0]["config"] == "1000:3"


def test_tune_global_timeout_skips_model_calls(monkeypatch, tmp_path):
    class FakeProvider:
        calls = 0

        def list_models(self):
            return ["qwen3:4b"]

        def chat_json(self, *args):
            self.calls += 1
            return {"findings": []}

    provider = FakeProvider()
    monkeypatch.setattr(tune, "write_results", lambda results: tmp_path / "timed-out.json")
    args = SimpleNamespace(doc=None, model=None, configs=[(1000, 3)], pairs=False, show_titles=False, timeout_s=0)
    assert tune.run(args, provider) == []
    assert provider.calls == 0


def test_health_exposes_effective_settings(make_client):
    import httpx

    client = make_client(lambda request: httpx.Response(200, json={"models": []}))
    response = client.get("/api/health").json()
    assert response["window_chars"] == 1000
    assert response["max_findings_per_window"] == 3
