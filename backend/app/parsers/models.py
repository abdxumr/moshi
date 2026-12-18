"""Pydantic extraction models shared by parsers and the API."""
from typing import Literal

from pydantic import BaseModel, Field

BlockKind = Literal["heading", "paragraph", "list_item", "table_row", "other"]

class ExtractionWarning(BaseModel):
    level: Literal["info", "warning"]
    message: str

class DocumentBlock(BaseModel):
    id: str
    kind: BlockKind
    text: str
    level: int | None = None
    section_path: str
    page: int | None = None
    source_index: int
    is_header: bool = False

class NormalizedDocument(BaseModel):
    document_id: str = ""
    display_name: str = "document"
    file_type: str = "txt"
    sha256: str = ""
    document_type: str = "UNKNOWN"
    blocks: list[DocumentBlock] = Field(default_factory=list)
    warnings: list[ExtractionWarning] = Field(default_factory=list)
    stats: dict[str, int | None] = Field(default_factory=dict)
    extraction_confidence: float = 1.0

    def to_dict(self) -> dict:
        return self.model_dump()

    def warn(self, message: str, level: str = "warning") -> None:
        self.warnings.append(ExtractionWarning(level=level, message=message))

    def add_block(self, kind: BlockKind, text: str, section_path: list[str] | str,
                  *, page: int | None = None, source_index: int = 0,
                  level: int | None = None, is_header: bool = False) -> None:
        text = " ".join(text.split())
        if text:
            path = section_path if isinstance(section_path, str) else " > ".join(section_path)
            self.blocks.append(DocumentBlock(id=f"E-{len(self.blocks)+1:03d}", kind=kind,
                text=text, level=level, section_path=path or "(document)", page=page,
                source_index=source_index, is_header=is_header))

    def finalize(self, max_chars: int, pages: int | None = None) -> None:
        chars = sum(len(block.text) for block in self.blocks)
        if chars > max_chars:
            raise ValueError("Extracted text exceeds the configured character limit.")
        self.stats = {"blocks": len(self.blocks), "headings": sum(b.kind == "heading" for b in self.blocks),
                      "characters": chars, "pages": pages}
        if self.extraction_confidence >= 0.8:
            self.warn("Extraction confidence is high because the parser found readable text without a fallback encoding or scan warning.", "info")
