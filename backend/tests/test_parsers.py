"""Parser unit tests and DOCX/PDF regression coverage."""
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from docx import Document
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.parsers.docx import parse_docx
from app.parsers.pdf import parse_pdf
from app.parsers.text import parse_text


def make_docx_with_table() -> bytes:
    document = Document()
    document.add_heading("5 Data", level=1)
    document.add_paragraph("Data requirement", style="List Bullet")
    table = document.add_table(rows=2, cols=3)
    for cell, value in zip(table.rows[0].cells, ["Item", "Status", "Details"]):
        cell.text = value
        for run in cell.paragraphs[0].runs:
            run.bold = True
    for cell, value in zip(table.rows[1].cells, ["Reservation", "TBD", "Includes room and slot"]):
        cell.text = value
    document.add_heading("6 Notes", level=1)
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def make_docx_with_tracked_change() -> bytes:
    source = make_docx_with_table()
    output = BytesIO()
    with ZipFile(BytesIO(source)) as original, ZipFile(output, "w", ZIP_DEFLATED) as changed:
        for item in original.infolist():
            data = original.read(item.filename)
            if item.filename == "word/document.xml":
                data = data.replace(
                    b"</w:body>",
                    b'<w:ins w:id="1" w:author="Test" w:date="2026-01-01T00:00:00Z"><w:r><w:t>changed</w:t></w:r></w:ins></w:body>',
                )
            changed.writestr(item, data)
    return output.getvalue()


def make_pdf(text: str | None = None, pages: int = 1) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        page = writer.add_blank_page(width=612, height=792)
        if text:
            font_object = DictionaryObject({
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            })
            font = writer._add_object(font_object)
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})
            })
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode())
            page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_markdown_sections_lists_and_source_lines_are_normalized():
    document = parse_text(b"# Overview\nA paragraph.\n- A list item\n", 150_000)
    assert [(block.id, block.kind, block.source_index) for block in document.blocks] == [
        ("E-001", "heading", 0), ("E-002", "paragraph", 1), ("E-003", "list_item", 2),
    ]
    assert document.blocks[1].section_path == "Overview"
    assert document.stats["blocks"] == 3
    assert document.stats["characters"] == len("OverviewA paragraph.A list item")


def test_text_falls_back_to_cp1252_with_warning():
    document = parse_text(b"caf\xe9", 150_000)
    assert document.blocks[0].text == "caf" + chr(0xE9)
    assert any("Windows-1252" in warning.message for warning in document.warnings)
    assert document.extraction_confidence < 1


def test_utf8_bom_is_removed_without_encoding_warning():
    document = parse_text(b"\xef\xbb\xbfHello", 150_000)
    assert document.blocks[0].text == "Hello"
    assert not any("decoded" in warning.message.lower() for warning in document.warnings)


def test_docx_heading_paragraph_list_and_indices():
    document = Document()
    document.add_heading("Overview", level=1)
    document.add_paragraph("The system is available.")
    document.add_paragraph("First item", style="List Bullet")
    output = BytesIO()
    document.save(output)
    parsed = parse_docx(output.getvalue(), 150_000)
    assert [(block.kind, block.source_index) for block in parsed.blocks] == [
        ("heading", 0), ("paragraph", 1), ("list_item", 2),
    ]
    assert parsed.blocks[1].section_path == "Overview"


def test_docx_table_warning_says_tables_are_not_auto_editable():
    parsed = parse_docx(make_docx_with_table(), 150_000)
    assert any("not auto-editable" in warning.message for warning in parsed.warnings)


def test_docx_table_row_is_under_preceding_heading_before_next_heading():
    parsed = parse_docx(make_docx_with_table(), 150_000)
    kinds_and_sections = [(block.kind, block.section_path) for block in parsed.blocks]
    assert kinds_and_sections == [
        ("heading", "5 Data"), ("list_item", "5 Data"),
        ("table_row", "5 Data"), ("table_row", "5 Data"), ("heading", "6 Notes"),
    ]


def test_each_docx_table_row_is_exactly_one_block_and_header_is_marked():
    parsed = parse_docx(make_docx_with_table(), 150_000)
    rows = [block for block in parsed.blocks if block.kind == "table_row"]
    assert len(rows) == 2
    assert rows[0].text == "Item | Status | Details" and rows[0].is_header is True
    assert rows[1].text == "Reservation | TBD | Includes room and slot"


def test_docx_warns_about_tracked_changes():
    parsed = parse_docx(make_docx_with_tracked_change(), 150_000)
    assert any("Tracked insertions" in warning.message for warning in parsed.warnings)


def test_blank_pdf_warns_that_scanned_page_is_not_ocr_processed():
    parsed = parse_pdf(make_pdf(), 30, 150_000)
    assert parsed.blocks == []
    assert parsed.stats["pages"] == 1
    assert parsed.extraction_confidence < 0.5
    assert any("OCR" in warning.message for warning in parsed.warnings)


def test_pdf_extracts_text_with_page_numbers():
    parsed = parse_pdf(make_pdf("Requirement text"), 30, 150_000)
    assert any(block.text == "Requirement text" and block.page == 1 for block in parsed.blocks)


def test_pdf_page_limit_is_enforced():
    try:
        parse_pdf(make_pdf(pages=2), 1, 150_000)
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
