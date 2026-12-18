"""DOCX extraction preserving paragraphs and tables in body order."""
from io import BytesIO
from zipfile import BadZipFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml.exceptions import InvalidXmlError
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.parsers.models import NormalizedDocument


def parse_docx(data: bytes, max_chars: int) -> NormalizedDocument:
    try: source = Document(BytesIO(data))
    except (BadZipFile, InvalidXmlError, PackageNotFoundError, KeyError, ValueError, AttributeError) as exc:
        raise ValueError("DOCX is malformed or unreadable.") from exc
    result = NormalizedDocument(); sections: list[str] = []; levels: list[int] = []
    body = source.element.body
    for source_index, child in enumerate(body.iterchildren()):
        if child.tag == qn("w:p"):
            paragraph = Paragraph(child, source)
            text = paragraph.text.strip()
            if not text: continue
            style = paragraph.style.name if paragraph.style else ""
            match = __import__("re").match(r"Heading (\d+)", style, __import__("re").I)
            is_title = style.lower() == "title"
            if match or is_title:
                level = int(match.group(1)) if match else 1
                while levels and levels[-1] >= level: levels.pop(); sections.pop()
                levels.append(level); sections.append(text)
                result.add_block("heading", text, sections, source_index=source_index, level=level)
            else:
                is_list = "list" in style.lower() or child.find(".//" + qn("w:numPr")) is not None
                result.add_block("list_item" if is_list else "paragraph", text, sections, source_index=source_index)
        elif child.tag == qn("w:tbl"):
            table = Table(child, source)
            if table.rows: result.warn("Tables were extracted as row blocks and are not auto-editable.")
            for row_num, row in enumerate(table.rows):
                vals = [" ".join(cell.text.split()) for cell in row.cells]
                header = row_num == 0 and (
                    "header" in (row._tr.trPr.xml.lower() if row._tr.trPr is not None else "")
                    or "table header" in (table.style.name.lower() if table.style else "")
                    or all(run.bold for cell in row.cells for para in cell.paragraphs for run in para.runs)
                )
                result.add_block("table_row", " | ".join(vals), sections, source_index=source_index, is_header=header)
    xml = data
    for tag, msg in [(b"<w:ins", "Tracked insertions are present and may affect extraction."), (b"<w:del", "Tracked deletions are present and may affect extraction."), (b"<w:comment", "Comments are present and ignored."), (b"<w:txbxContent", "Text boxes are present and may be partially extracted.")]:
        if tag in xml: result.warn(msg)
    try:
        from zipfile import ZipFile
        with ZipFile(BytesIO(data)) as archive:
            document_xml = archive.read("word/document.xml")
            if "word/comments.xml" in archive.namelist():
                result.warn("Comments are present and ignored.")
            images = len([n for n in archive.namelist() if n.startswith("word/media/")])
            if images: result.warn(f"{images} image(s) were not OCR-processed.")
            if any(n.startswith(("word/header", "word/footer")) for n in archive.namelist()): result.warn("Headers and footers are ignored.")
            for tag, msg in [(b"<w:ins", "Tracked insertions are present and may affect extraction."), (b"<w:del", "Tracked deletions are present and may affect extraction."), (b"<w:comment", "Comments are present and ignored."), (b"<w:txbxContent", "Text boxes are present and may be partially extracted.")]:
                if tag in document_xml: result.warn(msg)
    except (BadZipFile, KeyError): pass
    if not result.blocks: result.warn("No readable text was found in the DOCX."); result.extraction_confidence = 0.25
    result.finalize(max_chars); return result
