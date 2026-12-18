"""Text extraction from PDF pages."""
import re
from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.parsers.models import NormalizedDocument
from app.parsers.text import HEADING, LIST_ITEM


def parse_pdf(data: bytes, max_pages: int, max_chars: int) -> NormalizedDocument:
    try:
        reader = PdfReader(BytesIO(data), strict=True)
        if reader.is_encrypted: raise ValueError("Encrypted PDFs are not supported.")
        count = len(reader.pages)
    except ValueError: raise
    except (PdfReadError, OSError) as exc: raise ValueError("PDF is malformed or unreadable.") from exc
    if count > max_pages: raise ValueError(f"PDF exceeds the configured page limit of {max_pages}.")
    doc = NormalizedDocument(); empty = 0; sections: list[str] = []; index = 0
    for number, page in enumerate(reader.pages, 1):
        try: content = page.extract_text() or ""
        except (PdfReadError, OSError, ValueError) as exc: raise ValueError("PDF page content is malformed or unreadable.") from exc
        if len(content.strip()) < 20: empty += 1
        for para in re.split(r"\n\s*\n", content):
            line = " ".join(part.strip() for part in para.splitlines()).strip()
            if not line: continue
            match = HEADING.match(line) or re.match(r"^(\d+(?:\.\d+)*\s+.{1,100})$", line)
            all_caps = len(line) <= 80 and any(char.isalpha() for char in line) and line == line.upper()
            if match or all_caps:
                title = match.group(2).strip() if HEADING.match(line) else line
                sections = [title]; doc.add_block("heading", title, sections, page=number, source_index=index, level=1)
            else:
                lm = LIST_ITEM.match(line); doc.add_block("list_item" if lm else "paragraph", lm.group(1) if lm else line, sections, page=number, source_index=index)
            index += 1
    if empty: doc.warn(f"{empty} PDF page(s) have almost no text; they may be scanned. OCR is not supported."); doc.extraction_confidence = 0.35 if empty == count else 0.65
    if doc.blocks: doc.warn("PDF columns and layout may be imperfect.", "info")
    if not doc.blocks: doc.warn("No readable text was found in the PDF."); doc.extraction_confidence = 0.2
    doc.finalize(max_chars, count); return doc
