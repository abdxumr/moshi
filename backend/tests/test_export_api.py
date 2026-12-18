from pathlib import Path

import pytest

from app.api.intake_routes import _docs


@pytest.fixture
def export_review_doc(make_client):
    import httpx

    client = make_client(lambda request: httpx.Response(200, json={"models": []}))
    response = client.post("/api/documents", files={"file": ("spec.txt", b"The system shall retain the account name.", "text/plain")}, data={"document_type": "SRS"})
    doc = response.json()
    block = doc["blocks"][0]
    finding = {"id": "F-001", "source": "rule", "rule_id": "R001", "title": "Review item", "category": "incompleteness", "severity": "medium", "location": {"section_path": block["section_path"], "excerpt_id": block["id"]}, "related_excerpt_ids": [], "evidence": "retain the account name", "issue": "An item needs review.", "impact": "It could be unclear.", "question": "What should apply?", "proposal": {"action": "replace", "text": "The system shall retain the account name."}, "confidence": .8}
    _docs[doc["document_id"]]["analysis"] = {"findings": [finding], "stats": {"by_severity": {}}}
    yield client, doc, finding
    client.delete(f"/api/documents/{doc['document_id']}")


def test_export_api_returns_new_files_and_downloads_only_document_exports(export_review_doc):
    client, doc, _ = export_review_doc
    client.get(f"/api/documents/{doc['document_id']}/review")
    client.patch(f"/api/documents/{doc['document_id']}/findings/F-001", json={"decision": "approved"})
    response = client.post(f"/api/documents/{doc['document_id']}/export", json={"formats": ["report", "json", "revised"]})
    assert response.status_code == 200 and len(response.json()["files"]) == 3
    name = next(item["name"] for item in response.json()["files"] if item["kind"] == "revised")
    download = client.get(f"/api/documents/{doc['document_id']}/exports/{name}")
    assert download.status_code == 200 and download.headers["x-content-type-options"] == "nosniff"
    assert client.get(f"/api/documents/unknown/exports/{name}").status_code == 404


def test_export_download_does_not_cross_document_boundaries(export_review_doc, make_client):
    client, doc, _ = export_review_doc
    client.get(f"/api/documents/{doc['document_id']}/review")
    response = client.post(f"/api/documents/{doc['document_id']}/export", json={"formats": ["report"]})
    name = response.json()["files"][0]["name"]
    other_client = make_client(lambda request: __import__("httpx").Response(200, json={"models": []}))
    other = other_client.post("/api/documents", files={"file": ("other.txt", b"Another readable document.", "text/plain")}, data={"document_type": "SRS"}).json()
    assert other_client.get(f"/api/documents/{other['document_id']}/exports/{name}").status_code == 404
    other_client.delete(f"/api/documents/{other['document_id']}")


def test_export_api_rejects_traversal_and_unknown_format(export_review_doc):
    client, doc, _ = export_review_doc
    assert client.get(f"/api/documents/{doc['document_id']}/exports/..%5Csource.txt").status_code == 404
    assert client.post(f"/api/documents/{doc['document_id']}/export", json={"formats": ["exe"]}).status_code == 422


def test_export_api_returns_conflict_for_unfinalized_findings(export_review_doc):
    client, doc, finding = export_review_doc
    from app.jobs.runner import runner

    runner.jobs["export-running"] = {"state": "running", "findings": [finding], "progress": {}, "stats": {}}
    _docs[doc["document_id"]]["latest_job"] = "export-running"
    try:
        assert client.post(f"/api/documents/{doc['document_id']}/export", json={"formats": ["json"]}).status_code == 409
    finally:
        runner.jobs.pop("export-running", None)


def test_export_api_returns_conflict_when_analysis_is_missing(make_client):
    import httpx

    client = make_client(lambda request: httpx.Response(200, json={"models": []}))
    uploaded = client.post("/api/documents", files={"file": ("spec.txt", b"A readable document body.", "text/plain")}, data={"document_type": "SRS"}).json()
    assert client.post(f"/api/documents/{uploaded['document_id']}/export", json={"formats": ["json"]}).status_code == 409
    client.delete(f"/api/documents/{uploaded['document_id']}")


def test_exports_are_removed_when_the_document_is_deleted(export_review_doc):
    client, doc, _ = export_review_doc
    client.get(f"/api/documents/{doc['document_id']}/review")
    client.post(f"/api/documents/{doc['document_id']}/export", json={"formats": ["report"]})
    directory = _docs[doc["document_id"]]["directory"]
    assert (directory / "exports").exists()
    assert client.delete(f"/api/documents/{doc['document_id']}").status_code == 204
    assert not directory.exists()


def test_findings_schema_is_publicly_available(make_client):
    import httpx

    client = make_client(lambda request: httpx.Response(200, json={"models": []}))
    response = client.get("/api/schema/findings")
    assert response.status_code == 200 and "findings" in response.json()["properties"]


def test_pdf_is_disabled_when_libreoffice_is_missing(export_review_doc, monkeypatch):
    from pathlib import Path

    from app.export import files

    client, doc, _ = export_review_doc
    monkeypatch.setattr(files.shutil, "which", lambda _: None)
    monkeypatch.setattr(Path, "is_file", lambda _: False)
    assert client.get("/api/export/capabilities").json()["pdf_available"] is False
    assert client.post(f"/api/documents/{doc['document_id']}/export", json={"formats": ["pdf"]}).status_code == 422


def test_pdf_export_uses_argument_list_timeout_and_no_shell(export_review_doc, monkeypatch, tmp_path):
    import app.api.intake_routes as routes
    from app.export import files

    client, doc, _ = export_review_doc
    monkeypatch.setattr(routes, "pdf_available", lambda: "mock-soffice")
    monkeypatch.setattr(files, "pdf_available", lambda: "mock-soffice")
    calls = []

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        outdir = Path(args[args.index("--outdir") + 1])
        (outdir / "spec.moshi-revised.pdf").write_bytes(b"%PDF-mock")

    from pathlib import Path
    monkeypatch.setattr(files.subprocess, "run", fake_run)
    response = client.post(f"/api/documents/{doc['document_id']}/export", json={"formats": ["pdf"]})
    assert response.status_code == 200 and response.json()["files"][0]["kind"] == "pdf"
    args, kwargs = calls[0]
    assert isinstance(args, list) and "--headless" in args and kwargs["timeout"] == 120 and kwargs["shell"] is False


def test_campusbook_approval_to_export_integration(make_client):
    from io import BytesIO

    import httpx
    from docx import Document

    client = make_client(lambda request: httpx.Response(200, json={"models": []}))
    fixture = Path(__file__).parent / "fixtures" / "CampusBook-SRS-sample.docx"
    uploaded = client.post("/api/documents", files={"file": (fixture.name, fixture.read_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}, data={"document_type": "SRS"}).json()
    eligible = [block for block in uploaded["blocks"] if block["kind"] in {"paragraph", "heading", "list_item"}][:5]
    proposals = [("replace", "CampusBook approved replacement one."), ("replace", "CampusBook approved replacement two."), ("insert_after", "CampusBook approved insertion."), ("replace", "CAMPUSBOOK_REJECTED_MARKER"), ("replace", "CAMPUSBOOK_PENDING_MARKER")]
    findings = []
    for index, (block, (action, text)) in enumerate(zip(eligible, proposals), 1):
        findings.append({"id": f"F-{index:03}", "source": "rule", "rule_id": "R001", "title": f"Sample finding {index}", "category": "ambiguity", "severity": "medium", "location": {"section_path": block["section_path"], "excerpt_id": block["id"]}, "related_excerpt_ids": [], "evidence": block["text"], "issue": "Clarify this text.", "impact": "Could vary.", "question": "What applies?", "proposal": {"action": action, "text": text}, "confidence": .8})
    _docs[uploaded["document_id"]]["analysis"] = {"findings": findings, "stats": {"by_severity": {"medium": 5}}}
    base = f"/api/documents/{uploaded['document_id']}/findings"
    for index in (1, 2):
        client.patch(f"{base}/F-{index:03}", json={"decision": "approved"})
    client.patch(f"{base}/F-003", json={"decision": "approved"})
    client.patch(f"{base}/F-004", json={"decision": "rejected"})
    response = client.post(f"/api/documents/{uploaded['document_id']}/export", json={"formats": ["revised"]})
    result = response.json()
    assert response.status_code == 200 and result["summary"]["applied"] == 3 and result["summary"]["pending"] == 1 and result["summary"]["rejected"] == 1
    name = result["files"][0]["name"]
    revised = Document(BytesIO(client.get(f"/api/documents/{uploaded['document_id']}/exports/{name}").content))
    all_text = "\n".join([*(p.text for p in revised.paragraphs), *(cell.text for table in revised.tables for row in table.rows for cell in row.cells)])
    assert "CampusBook approved replacement one." in all_text and "CampusBook approved replacement two." in all_text and "CampusBook approved insertion." in all_text
    assert "CAMPUSBOOK_REJECTED_MARKER" not in all_text and "CAMPUSBOOK_PENDING_MARKER" not in all_text
    changelog = next(table for table in revised.tables if table.rows and table.rows[0].cells[1].text == "Finding ID")
    assert [row.cells[1].text for row in changelog.rows[1:]] == ["F-001", "F-002", "F-003"]
