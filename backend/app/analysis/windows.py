"""Small sequential analysis windows with one block of overlap."""
from app.parsers.models import NormalizedDocument


def _rendered_size(blocks: list, context=None) -> int:
    rendered = ([context] if context is not None else []) + blocks
    return sum(len(f"[{block.id}] {block.text}") for block in rendered) + max(0, len(rendered) - 1)


def _section_units(blocks: list) -> list[list]:
    """Keep each heading run with its first following non-heading block."""
    units = []
    pending_headings = []
    for block in blocks:
        if block.kind == "heading":
            pending_headings.append(block)
        else:
            units.append([*pending_headings, block])
            pending_headings = []
    if pending_headings:
        units.append(pending_headings)
    return units


def build_windows(doc: NormalizedDocument, sections: list[str] | None = None, limit: int = 1500) -> tuple[list[dict], int]:
    sections = sections or None
    selected = [b for b in doc.blocks if sections is None or any(b.section_path == s or b.section_path.startswith(s + " > ") for s in sections)]
    groups: list[list] = []
    current: list = []
    previous = None

    for unit in _section_units(selected):
        current_size = _rendered_size(current, previous)
        projected_size = _rendered_size([*current, *unit], previous)
        at_heading = unit[0].kind == "heading"
        break_here = bool(current) and (
            at_heading and current_size > limit * 0.6 or projected_size > limit
        )
        if break_here:
            groups.append(current)
            previous = current[-1]
            current = []
        current.extend(unit)

    if current:
        groups.append(current)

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
