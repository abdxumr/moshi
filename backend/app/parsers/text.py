"""Plain text and Markdown extraction without HTML interpretation."""
import re

from app.parsers.models import NormalizedDocument

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
NUMBERED_HEADING = re.compile(r"^(\d+(?:\.\d+)*)\s+(.{1,100})$")
LIST_ITEM = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)(.+)$")

def decode_text(data: bytes) -> tuple[str, list[str]]:
    try: return data.decode("utf-8-sig"), []
    except UnicodeDecodeError:
        try: return data.decode("cp1252"), ["Text was decoded using Windows-1252 after UTF-8 decoding failed."]
        except UnicodeDecodeError as exc: raise ValueError("Text file is not valid UTF-8 or Windows-1252.") from exc

def parse_text(data: bytes, max_chars: int, markdown: bool = True) -> NormalizedDocument:
    text, warnings = decode_text(data); doc = NormalizedDocument()
    for warning in warnings: doc.warn(warning)
    sections: list[str] = []; levels: list[int] = []; source_index = 0
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para: continue
        lines = para.splitlines()
        for raw in lines:
            line = raw.strip()
            if not line: continue
            source_line = source_index
            source_index += 1
            hm = HEADING.match(line) if markdown else None
            numbered = NUMBERED_HEADING.match(line) if not markdown else None
            if hm or numbered:
                level = len(hm.group(1)) if hm else numbered.group(1).count(".")+1
                title = hm.group(2).strip() if hm else line
                while levels and levels[-1] >= level: levels.pop(); sections.pop()
                levels.append(level); sections.append(title); doc.add_block("heading", title, sections, source_index=source_line, level=level)
            else:
                lm = LIST_ITEM.match(line)
                if lm:
                    doc.add_block("list_item", lm.group(1), sections, source_index=source_line)
                else:
                    doc.add_block("paragraph", line, sections, source_index=source_line)
    if not doc.blocks: doc.warn("No readable text was found."); doc.extraction_confidence = 0.25
    elif warnings: doc.extraction_confidence = 0.7
    doc.finalize(max_chars); return doc
