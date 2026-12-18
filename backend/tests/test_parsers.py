from io import BytesIO

from docx import Document
from pypdf import PdfWriter

from app.parsers.docx import parse_docx
from app.parsers.pdf import parse_pdf
from app.parsers.text import parse_text


def make_docx() -> bytes:
    document = Document()
    document.add_heading("Overview", level=1)
    document.add_paragraph("The system is available.")
    document.add_paragraph("First item", style="List Bullet")
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "A cell value"
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def make_pdf(page_count: int = 1) -> bytes:
    writer = PdfWriter()
    for _ in range(page_count):
        writer.add_blank_page(width=612, height=792)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_markdown_sections_lists_and_source_lines_are_normalized():
    document = parse_text(b"# Overview\nA paragraph.\n- A list item\n", 150_000)
    assert [(block.id, block.kind, block.source_index) for block in document.blocks] == [
        ("E-001", "heading", 0),
        ("E-002", "paragraph", 1),
        ("E-003", "list_item", 2),
    ]
    assert document.blocks[1].section_path == ["Overview"]
    assert document.stats["block_count"] == 3
    assert document.stats["character_count"] == len("OverviewA paragraph.A list item")


def test_text_falls_back_to_cp1252_with_warning():
    document = parse_text(b"caf\xe9", 150_000)
    assert document.blocks[0].text == "café"
    assert any("Windows-1252" in warning for warning in document.warnings)
    assert document.extraction_confidence == "medium"


def test_utf8_bom_is_removed_without_warning():
    document = parse_text(b"\xef\xbb\xbfHello", 150_000)
    assert document.blocks[0].text == "Hello"
    assert document.warnings == []


def test_docx_preserves_heading_and_paragraph_indices_and_warns_for_table_mapping():
    document = parse_docx(make_docx(), 150_000)
    assert [(block.kind, block.source_index) for block in document.blocks] == [
        ("heading", 0),
        ("paragraph", 1),
        ("list_item", 2),
        ("table_cell", None),
    ]
    assert document.blocks[1].section_path == ["Overview"]
    assert any("Table text" in warning for warning in document.warnings)


def test_blank_pdf_warns_that_scanned_pages_are_not_ocr_processed():
    document = parse_pdf(make_pdf(), 30, 150_000)
    assert document.blocks == []
    assert document.stats["page_count"] == 1
    assert document.extraction_confidence == "low"
    assert any("Scanned PDFs are not OCR-processed" in warning for warning in document.warnings)


def test_pdf_page_limit_is_enforced():
    try:
        parse_pdf(make_pdf(2), 1, 150_000)
    except ValueError as error:
        assert "page limit" in str(error)
    else:
        raise AssertionError("expected PDF page limit rejection")


def test_extracted_character_limit_is_enforced():
    try:
        parse_text(b"four", 3)
    except ValueError as error:
        assert "character limit" in str(error)
    else:
        raise AssertionError("expected extracted character limit rejection")
