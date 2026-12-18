"""Text-based PDF extraction with page provenance and warnings."""

from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.parsers.models import NormalizedDocument
from app.parsers.text import HEADING, LIST_ITEM


def parse_pdf(data: bytes, max_pages: int, max_chars: int) -> NormalizedDocument:
    try:
        reader = PdfReader(BytesIO(data), strict=True)
        if reader.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported.")
        page_count = len(reader.pages)
    except (PdfReadError, OSError) as exc:
        raise ValueError("PDF is malformed or unreadable.") from exc
    if page_count > max_pages:
        raise ValueError(f"PDF exceeds the configured page limit of {max_pages}.")

    result = NormalizedDocument()
    empty_pages = 0
    for page_number, page in enumerate(reader.pages, start=1):
        try:
            page_text = page.extract_text()
        except (PdfReadError, OSError, ValueError) as exc:
            raise ValueError("PDF page content is malformed or unreadable.") from exc
        if not page_text or not page_text.strip():
            empty_pages += 1
            continue
        section_path: list[str] = []
        for raw in page_text.splitlines():
            line = raw.strip()
            if not line:
                continue
            heading = HEADING.match(line)
            list_item = LIST_ITEM.match(line)
            if heading:
                section_path = [heading.group(2).strip()]
                result.add_block("heading", section_path[-1], section_path, page=page_number)
            elif list_item:
                result.add_block("list_item", list_item.group(1), section_path, page=page_number)
            else:
                result.add_block("paragraph", line, section_path, page=page_number)
    if empty_pages:
        result.warnings.append(f"No extractable text was found on {empty_pages} PDF page(s); scanned pages are not OCR-processed.")
    if not result.blocks:
        result.warnings.append("No readable text was found in the PDF. Scanned PDFs are not OCR-processed.")
        result.extraction_confidence = "low"
    elif empty_pages:
        result.extraction_confidence = "medium"
    result.finalize(max_chars)
    result.stats["page_count"] = page_count
    return result
