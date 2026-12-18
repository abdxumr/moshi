from io import BytesIO
from zipfile import ZipFile

import httpx
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from app.config import Settings
from app.main import create_app


def make_client(settings: Settings | None = None) -> TestClient:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"models": []}))
    return TestClient(create_app(settings or Settings(), transport=transport))


def make_docx() -> bytes:
    document = Document()
    document.add_heading("Requirements", level=1)
    document.add_paragraph("The service must respond.")
    result = BytesIO()
    document.save(result)
    return result.getvalue()


def make_pdf(pages: int = 1) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    result = BytesIO()
    writer.write(result)
    return result.getvalue()


def test_preview_accepts_utf8_text_and_returns_normalized_blocks():
    source = b"# Intro\nThe app responds.\n- Keep source safe\n"
    original = bytes(source)
    response = make_client().post(
        "/api/documents/preview",
        files={"file": ("spec.md", source, "text/markdown")},
    )
    assert response.status_code == 200
    result = response.json()
    assert [block["id"] for block in result["blocks"]] == ["E-001", "E-002", "E-003"]
    assert result["blocks"][0]["kind"] == "heading"
    assert result["blocks"][1]["section_path"] == ["Intro"]
    assert result["blocks"][2]["kind"] == "list_item"
    assert result["stats"]["block_count"] == 3
    assert source == original


def test_preview_accepts_docx_with_required_zip_members():
    response = make_client().post(
        "/api/documents/preview",
        files={"file": ("requirements.docx", make_docx(), "application/octet-stream")},
    )
    assert response.status_code == 200
    assert response.json()["blocks"][0]["text"] == "Requirements"


def test_preview_accepts_pdf_and_reports_page_number():
    response = make_client().post(
        "/api/documents/preview",
        files={"file": ("scan.pdf", make_pdf(), "application/pdf")},
    )
    assert response.status_code == 200
    assert response.json()["stats"]["page_count"] == 1
    assert response.json()["extraction_confidence"] == "low"


def test_rejects_unsupported_extension():
    response = make_client().post(
        "/api/documents/preview", files={"file": ("spec.exe", b"data", "application/octet-stream")}
    )
    assert response.status_code == 415


def test_rejects_file_with_mismatched_signature():
    response = make_client().post(
        "/api/documents/preview", files={"file": ("fake.pdf", b"not a pdf", "application/pdf")}
    )
    assert response.status_code == 415


def test_rejects_docx_zip_without_required_members():
    invalid = BytesIO()
    with ZipFile(invalid, "w") as archive:
        archive.writestr("random.txt", "not a document")
    response = make_client().post(
        "/api/documents/preview",
        files={"file": ("fake.docx", invalid.getvalue(), "application/octet-stream")},
    )
    assert response.status_code == 415


def test_upload_size_limit_is_checked_while_reading():
    settings = Settings(max_upload_bytes=5)
    response = make_client(settings).post(
        "/api/documents/preview", files={"file": ("spec.txt", b"123456", "text/plain")}
    )
    assert response.status_code == 413


def test_pdf_page_limit_from_settings_is_enforced():
    response = make_client(Settings(max_pdf_pages=1)).post(
        "/api/documents/preview", files={"file": ("pages.pdf", make_pdf(2), "application/pdf")}
    )
    assert response.status_code == 422
    assert "page limit" in response.json()["detail"]


def test_text_character_limit_from_settings_is_enforced():
    response = make_client(Settings(max_text_chars=3)).post(
        "/api/documents/preview", files={"file": ("long.txt", b"four", "text/plain")}
    )
    assert response.status_code == 422
    assert "character limit" in response.json()["detail"]
