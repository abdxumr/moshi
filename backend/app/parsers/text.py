"""Plain text and Markdown extraction."""

import re

from app.parsers.models import NormalizedDocument

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
LIST_ITEM = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)(.+)$")


def decode_text(data: bytes) -> tuple[str, list[str]]:
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig"), []
    try:
        return data.decode("utf-8"), []
    except UnicodeDecodeError:
        try:
            return data.decode("cp1252"), ["Text was decoded using Windows-1252 after UTF-8 decoding failed."]
        except UnicodeDecodeError as exc:
            raise ValueError("Text file is not valid UTF-8 or Windows-1252.") from exc


def parse_text(data: bytes, max_chars: int) -> NormalizedDocument:
    text, warnings = decode_text(data)
    document = NormalizedDocument(warnings=warnings)
    section_path: list[str] = []
    heading_levels: list[int] = []
    for source_index, raw in enumerate(text.splitlines()):
        line = raw.strip()
        if not line:
            continue
        heading_match = HEADING.match(line)
        if heading_match:
            level = len(heading_match.group(1))
            heading = heading_match.group(2).strip()
            while heading_levels and heading_levels[-1] >= level:
                heading_levels.pop()
                section_path.pop()
            heading_levels.append(level)
            section_path.append(heading)
            document.add_block("heading", heading, section_path, source_index=source_index)
            continue
        list_match = LIST_ITEM.match(line)
        if list_match:
            document.add_block("list_item", list_match.group(1), section_path, source_index=source_index)
        else:
            document.add_block("paragraph", line, section_path, source_index=source_index)
    if not document.blocks:
        document.warnings.append("No readable text was found.")
        document.extraction_confidence = "low"
    elif warnings:
        document.extraction_confidence = "medium"
    document.finalize(max_chars)
    return document
