"""Small sequential analysis windows with one block of overlap."""
from app.parsers.models import NormalizedDocument


def build_windows(doc: NormalizedDocument, sections: list[str] | None = None, limit: int = 2800) -> tuple[list[dict], int]:
    selected = [b for b in doc.blocks if sections is None or any(b.section_path == s or b.section_path.startswith(s + " > ") for s in sections)]
    groups: list[list] = []
    current: list = []
    size = 0
    for block in selected:
        cost = len(block.text) + len(block.id) + 3
        if current and (size + cost > limit or block.kind == "heading"):
            groups.append(current)
            current, size = [], 0
        current.append(block); size += cost
    if current: groups.append(current)
    windows = []
    skipped = 0
    previous = None
    for group in groups:
        rendered = ([{"block": previous, "context": True}] if previous else []) + [{"block": b, "context": False} for b in group]
        if not any(b.kind in {"paragraph", "list_item", "table_row"} and len(b.text.split()) >= 5 for b in group):
            skipped += 1
        else:
            windows.append({"blocks": rendered, "section_path": group[0].section_path, "text": "\n".join(f"[{x['block'].id}] {x['block'].text}" for x in rendered)})
        previous = group[-1]
    return windows, skipped
