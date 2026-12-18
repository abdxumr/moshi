"""DOCX paragraph and table text extraction."""

from io import BytesIO
from zipfile import BadZipFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml.exceptions import InvalidXmlError

from app.parsers.models import NormalizedDocument


def parse_docx(data: bytes, max_chars: int) -> NormalizedDocument:
    try:
        source = Document(BytesIO(data))
    except (BadZipFile, InvalidXmlError, PackageNotFoundError, KeyError, ValueError) as exc:
        raise ValueError("DOCX is malformed or unreadable.") from exc
    result = NormalizedDocument()
    section_path: list[str] = []
    heading_levels: list[int] = []
    for source_index, paragraph in enumerate(source.paragraphs):
        text = paragraph.text.strip()
        if not text:
            continue
        style_name = paragraph.style.name if paragraph.style else ""
        if style_name.lower().startswith("heading "):
            try:
                level = int(style_name.split()[-1])
            except ValueError:
                level = 1
            while heading_levels and heading_levels[-1] >= level:
                heading_levels.pop()
                section_path.pop()
            heading_levels.append(level)
            section_path.append(text)
            result.add_block("heading", text, section_path, source_index=source_index)
        else:
            kind = "list_item" if "list" in style_name.lower() else "paragraph"
            result.add_block(kind, text, section_path, source_index=source_index)
    if source.tables:
        result.warnings.append("Table text was extracted as cells; source paragraph mapping is unavailable for these blocks.")
        result.extraction_confidence = "medium"
        for table in source.tables:
            for row in table.rows:
                for cell in row.cells:
                    result.add_block("table_cell", cell.text, section_path)
    if not result.blocks:
        result.warnings.append("No readable text was found in the DOCX.")
        result.extraction_confidence = "low"
    result.finalize(max_chars)
    return result
