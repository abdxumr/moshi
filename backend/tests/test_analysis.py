from app.analysis.rules import analyze
from app.parsers.models import NormalizedDocument


def document(texts, kinds=None, doc_type="SRS"):
    doc = NormalizedDocument(document_id="doc", document_type=doc_type)
    block_kinds = kinds or ["paragraph"] * len(texts)
    for i, text in enumerate(texts):
        doc.add_block(block_kinds[i], text, "Section", level=1 if block_kinds[i] == "heading" else None)
    return doc


def test_analysis_is_deterministic_and_evidence_is_from_block():
    doc = document(["FR-1 Password shall be at least 8 characters.", "FR-3 Password shall be at least 12 characters."])
    first, second = analyze(doc).model_dump(), analyze(doc).model_dump()
    assert first == second
    assert any(f["rule_id"] == "R008" and f["location"]["excerpt_id"] == "E-002" for f in first["findings"])
    for finding in first["findings"]:
        block = next(b for b in doc.blocks if b.id == finding["location"]["excerpt_id"])
        assert finding["evidence"] in block.text


def test_empty_section_parent_with_child_is_not_empty_and_measurable_vague_word_is_skipped():
    doc = document(["Parent", "Child", "The service responds within 2 seconds."], ["heading", "heading", "paragraph"])
    doc.blocks[1].level = 2
    findings = analyze(doc).findings
    assert not any(f.rule_id == "R002" for f in findings)
    assert not any(f.rule_id == "R003" for f in findings)


def test_fast_analysis_api_and_mode_errors(make_client):
    from io import BytesIO

    from docx import Document

    memory = BytesIO()
    word = Document(); word.add_paragraph("TBD")
    word.save(memory)
    client = make_client(lambda request: __import__("httpx").Response(200, json={"models": []}))
    upload = client.post("/api/documents", files={"file": ("spec.docx", memory.getvalue())}, data={"document_type": "SRS"})
    assert upload.status_code == 200
    doc_id = upload.json()["document_id"]
    assert client.post(f"/api/documents/{doc_id}/analyze", json={"mode": "full"}).status_code == 422
    result = client.post(f"/api/documents/{doc_id}/analyze", json={"mode": "fast"})
    assert result.status_code == 200 and result.json()["findings"]
    assert client.get(f"/api/documents/{doc_id}/findings").json() == result.json()
    assert client.post("/api/documents/missing/analyze", json={"mode": "fast"}).status_code == 404


def test_findings_api_returns_404_for_missing_or_unanalyzed_documents(make_client):
    from io import BytesIO

    import httpx
    from docx import Document

    memory = BytesIO(); Document().save(memory)
    client = make_client(lambda _request: httpx.Response(200, json={"models": []}))
    assert client.get("/api/documents/unknown/findings").status_code == 404
    upload = client.post("/api/documents", files={"file": ("empty.docx", memory.getvalue())})
    assert upload.status_code == 200
    assert client.get(f"/api/documents/{upload.json()['document_id']}/findings").status_code == 404
