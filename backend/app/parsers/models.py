"""Normalized document models shared by parsers and the preview API."""

from dataclasses import asdict, dataclass, field
from typing import Literal

BlockKind = Literal["heading", "paragraph", "list_item", "table_cell"]


@dataclass(slots=True)
class DocumentBlock:
    id: str
    kind: BlockKind
    text: str
    section_path: list[str]
    page: int | None
    source_index: int | None


@dataclass(slots=True)
class NormalizedDocument:
    blocks: list[DocumentBlock] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: dict[str, int] = field(default_factory=dict)
    extraction_confidence: Literal["high", "medium", "low"] = "high"

    def to_dict(self) -> dict:
        return {
            "blocks": [asdict(block) for block in self.blocks],
            "warnings": self.warnings,
            "stats": self.stats,
            "extraction_confidence": self.extraction_confidence,
        }

    def add_block(
        self,
        kind: BlockKind,
        text: str,
        section_path: list[str],
        *,
        page: int | None = None,
        source_index: int | None = None,
    ) -> None:
        text = " ".join(text.split())
        if not text:
            return
        self.blocks.append(
            DocumentBlock(
                id=f"E-{len(self.blocks) + 1:03d}",
                kind=kind,
                text=text,
                section_path=list(section_path),
                page=page,
                source_index=source_index,
            )
        )

    def finalize(self, max_chars: int) -> None:
        char_count = sum(len(block.text) for block in self.blocks)
        if char_count > max_chars:
            raise ValueError("Extracted text exceeds the configured character limit.")
        self.stats = {
            "block_count": len(self.blocks),
            "character_count": char_count,
            "page_count": max((block.page or 0 for block in self.blocks), default=0),
        }
