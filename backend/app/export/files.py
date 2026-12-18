"""Build reports and revised document copies from finalized review sessions."""
import json
import re
import shutil
import subprocess
from copy import deepcopy
from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from app.export.models import ExportFindings
from app.review.store import applicable, approved_changes, decision_for, effective_proposal

SAFE_NAME = re.compile(r"[^A-Za-z0-9 ._-]+")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
MIME = {".md": "text/markdown; charset=utf-8", ".json": "application/json", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".txt": "text/plain; charset=utf-8", ".pdf": "application/pdf"}


def sanitize_stem(name: str) -> str:
    stem = Path(name).stem
    value = SAFE_NAME.sub("_", stem).strip(" .")[:80].rstrip(" .")
    if value.upper().split(".", 1)[0] in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
        value = f"{value}_"
    return value or "document"


def clean(value) -> str:
    return CONTROL.sub("", str(value or ""))


def md(value) -> str:
    value = clean(value).replace("\r", " ").replace("\n", " ")
    value = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"([\\`*_{}\[\]()#+.!|~-])", r"\\\1", value)


def _session_parts(session: dict):
    document = session["document"]
    findings = session.get("findings", session.get("analysis", {}).get("findings", []))
    review = session["review"]
    blocks = {block["id"]: block for block in document["blocks"]}
    approved = approved_changes(session)
    approved_ids = {change["finding_id"] for change in approved}
    excluded = []
    questions = []
    for finding in findings:
        decision = decision_for(review, finding)
        if decision["state"] != "approved":
            continue
        if effective_proposal(decision).get("action") == "no_change":
            questions.append(finding)
            continue
        ok, reason = applicable(finding, decision, blocks)
        if not ok:
            excluded.append({"finding_id": finding["id"], "reason": reason or "not applicable"})
    return document, findings, review, blocks, approved, approved_ids, excluded, questions


def report_markdown(session: dict, changes: list[dict], excluded: list[dict], questions: list[dict], model: str | None = None) -> str:
    document, findings, review, _, _, _, _, _ = _session_parts(session)
    source_counts = {source: sum(f.get("source") == source for f in findings) for source in ("rule", "llm")}
    states = {state: sum(decision_for(review, f)["state"] == state for f in findings) for state in ("approved", "rejected", "pending")}
    severity_counts = {severity: sum(f.get("severity") == severity for f in findings) for severity in ("critical", "high", "medium", "low")}
    lines = [f"# {md(document.get('display_name'))} review report", "", f"- Document type: {md(document.get('document_type'))}", f"- SHA-256: `{md(document.get('sha256'))}`", f"- Date: {datetime.now(UTC).isoformat()}", f"- Analysis mode: {md(session.get('mode', 'unknown'))}", f"- Model: {md(model or session.get('model') or 'not used')}", f"- Findings: {len(findings)}; rule: {source_counts['rule']}; model: {source_counts['llm']}", f"- Severity: {severity_counts}", f"- Decisions: approved {states['approved']}; rejected {states['rejected']}; pending {states['pending']}", ""]
    for severity in ("critical", "high", "medium", "low"):
        lines.extend([f"## {severity.title()}", ""])
        for finding in findings:
            if finding.get("severity") != severity:
                continue
            decision = decision_for(review, finding)
            loc = finding.get("location", {})
            evidence = " ".join(clean(finding.get("evidence", "")).split())[:300]
            evidence = evidence.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            code_fence = "`" * (max((len(run) for run in re.findall(r"`+", evidence)), default=0) + 1)
            source = "model" if finding.get("source") == "llm" else finding.get("source", "rule")
            lines.extend([f"### {md(finding.get('id'))}: {md(finding.get('title'))}", f"- Category: {md(finding.get('category'))}; source: {md(source)} ({md(finding.get('rule_id'))})", f"- Location: {md(loc.get('section_path'))}, {md(loc.get('excerpt_id'))}, page {md(loc.get('page') or 'unknown')}", f"- Evidence: {code_fence}{evidence}{code_fence}", f"- Issue: {md(finding.get('issue'))}", f"- Impact: {md(finding.get('impact'))}", f"- Question: {md(finding.get('question'))}", f"- Original proposal: {md(decision.get('original_proposal'))}"])
            if decision.get("edited"):
                lines.append(f"- User edit: {md(decision['edited'])}")
            lines.append(f"- Decision: {md(decision.get('state'))}")
            if finding.get("also_found_by"): lines.append(f"- Also found by: {md(', '.join(finding['also_found_by']))}")
            if finding.get("model_note"): lines.append(f"- Model note: {md(finding['model_note'])}")
            lines.append("")
    lines.extend(["## Applied changes", ""])
    lines.extend(f"- {md(c['finding_id'])}: {md(c['before'])} → {md(c['after'])}" for c in changes)
    if not changes: lines.append("- None.")
    lines.extend(["", "## Approved but not applied", ""])
    lines.extend(f"- {md(item['finding_id'])}: {md(item['reason'])}" for item in excluded)
    if not excluded: lines.append("- None.")
    lines.extend(["", "## Pending", ""])
    pending = [f for f in findings if decision_for(review, f)["state"] == "pending"]
    lines.extend(f"- {md(f['id'])}: {md(f['title'])}" for f in pending)
    if not pending: lines.append("- None.")
    lines.extend(["", "## Limitations", "", "Moshi provides advisory suggestions; the model can be wrong, and formatting may not be perfectly preserved.", ""])
    return "\n".join(lines)


def findings_json(session: dict, changes: list[dict], excluded: list[dict], applied: list[dict]) -> dict:
    document, findings, review, blocks, _, _, _, _ = _session_parts(session)
    statuses = {item["finding_id"]: {**item, "applied": True} for item in applied}
    statuses.update({item["finding_id"]: item for item in excluded})
    entries = []
    change_rows = []
    for finding in findings:
        decision = decision_for(review, finding)
        proposal = effective_proposal(decision)
        result = statuses.get(finding["id"])
        applicable_now, applicable_reason = applicable(finding, decision, {block["id"]: block for block in document["blocks"]})
        reason = result.get("reason") if result else applicable_reason
        entries.append({**finding, "decision": {"state": decision["state"], "original_proposal": decision["original_proposal"], "edit": decision.get("edited"), "effective_proposal": proposal, "applicable": bool(result and result.get("applied") or not result and applicable_now), "reason": reason}})
        change = next((c for c in changes if c["finding_id"] == finding["id"]), None)
        block_id = finding.get("location", {}).get("excerpt_id")
        block = blocks.get(block_id, {})
        change_reason = reason
        if decision["state"] == "pending": change_reason = "finding is pending"
        elif decision["state"] == "rejected": change_reason = "finding was rejected"
        change_rows.append({"finding_id": finding["id"], "block_id": block_id, "section": finding.get("location", {}).get("section_path"), "before": change.get("before") if change else block.get("text", ""), "after": change.get("after") if change else proposal.get("text", ""), "decided_at": decision.get("decided_at"), "source": finding.get("source"), "applied": bool(change and result and result.get("applied")), "reason": change_reason})
    payload = {"schema_version": "1.0", "document": {"name": document.get("display_name"), "type": document.get("document_type"), "sha256": document.get("sha256"), "file_type": document.get("file_type")}, "analysis": {"mode": session.get("mode", "unknown"), "model": session.get("model"), "stats": session.get("analysis", {}).get("stats", {})}, "findings": entries, "changes": change_rows}
    return ExportFindings.model_validate(payload).model_dump()


def _norm(text: str) -> str:
    return " ".join(clean(text).split())


def _unsafe_paragraph(paragraph: Paragraph) -> str | None:
    xml = paragraph._p.xml
    if any(tag in xml for tag in ("<w:ins", "<w:del", "<w:commentRangeStart", "<w:commentRangeEnd", "<w:commentReference")):
        return "paragraph contains tracked changes or comment anchors"
    if "<w:txbxContent" in xml:
        return "paragraph contains text-box content"
    return None


def _replace_paragraph(paragraph: Paragraph, text: str, highlight: bool) -> None:
    runs = paragraph.runs
    first = runs[0] if runs else paragraph.add_run()
    first.text = text
    if highlight: first.font.highlight_color = WD_COLOR_INDEX.YELLOW
    for run in runs[1:]:
        run._element.getparent().remove(run._element)


def _append_docx_appendix(doc: Document, changes: list[dict], applied: list[dict], excluded: list[dict], questions: list[dict], review: dict, highlight: bool) -> None:
    doc.add_page_break()
    doc.add_heading("Moshi change log", level=1)
    if changes:
        table = doc.add_table(rows=1, cols=7); table.style = "Table Grid"
        for cell, value in zip(table.rows[0].cells, ("#", "Finding ID", "Section", "Before", "After", "Approved at", "Source")): cell.text = value
        for index, change in enumerate(changes, 1):
            cells = table.add_row().cells
            vals = (str(index), change["finding_id"], change.get("section", ""), change["before"], change["after"], change.get("decided_at", ""), change.get("source", ""))
            for cell, value in zip(cells, vals): cell.text = clean(value)
            if highlight:
                for run in cells[4].paragraphs[0].runs: run.font.highlight_color = WD_COLOR_INDEX.YELLOW
    else: doc.add_paragraph("No changes were applied.")
    doc.add_heading("Proposed changes not applied", level=1)
    if excluded:
        for item in excluded: doc.add_paragraph(f"{item['finding_id']}: {item['reason']} — {item.get('text', '')}")
    else: doc.add_paragraph("None.")
    doc.add_heading("Accepted questions for the document owner", level=1)
    if questions:
        for finding in questions: doc.add_paragraph(f"{finding['id']}: {clean(finding.get('question'))}")
    else: doc.add_paragraph("None.")


def revised_docx(source: bytes, session: dict, changes: list[dict], highlight: bool) -> tuple[bytes, list[dict], list[dict]]:
    _, findings, review, blocks, _, _, excluded, questions = _session_parts(session)
    doc = Document(BytesIO(source))
    body = list(doc.element.body.iterchildren())
    findings_by_id = {finding["id"]: finding for finding in findings}
    replacements = {}
    for change in changes:
        if change["action"] == "replace": replacements.setdefault(change["source_index"], []).append(change)
    duplicate_indexes = {index for index, rows in replacements.items() if len(rows) > 1}
    applied, not_applied = [], list(excluded)
    for change in changes:
        finding = findings_by_id[change["finding_id"]]
        block = blocks[change["excerpt_id"]]
        reason = None
        index = change.get("source_index")
        if index is None: reason = "source index is missing"
        elif index >= len(body): reason = "source index no longer exists"
        elif block.get("kind") == "table_row": reason = "table rows are not edited automatically"
        elif index in duplicate_indexes: reason = "multiple replace edits target the same block; none were applied"
        elif not block.get("text"): reason = "stored source block is empty"
        elif not isinstance(body[index].tag, str) or body[index].tag != qn("w:p"): reason = "source position is not a paragraph; tables are not edited automatically"
        else:
            paragraph = Paragraph(body[index], doc)
            reason = _unsafe_paragraph(paragraph)
            if not reason and _norm(paragraph.text) != _norm(change["before"]): reason = "source text does not match the reviewed block"
        if reason:
            not_applied.append({"finding_id": change["finding_id"], "reason": reason, "text": change.get("after", "")})
            continue
        if change["action"] == "replace":
            _replace_paragraph(paragraph, change["after"], highlight)
        elif change["action"] == "insert_after":
            new_p = OxmlElement("w:p")
            if paragraph._p.pPr is not None:
                new_p.append(deepcopy(paragraph._p.pPr))
            paragraph._p.addnext(new_p)
            inserted = Paragraph(new_p, doc).add_run(change["after"])
            if highlight: inserted.font.highlight_color = WD_COLOR_INDEX.YELLOW
        decision = decision_for(review, finding)
        applied.append({**change, "section": finding.get("location", {}).get("section_path", ""), "source": "model" if finding.get("source") == "llm" else finding.get("source", "rule"), "decided_at": decision.get("decided_at")})
    _append_docx_appendix(doc, applied, applied, not_applied, questions, review, highlight)
    output = BytesIO(); doc.save(output)
    return output.getvalue(), applied, not_applied


def revised_text(source: bytes, session: dict, changes: list[dict], label: str | None = None) -> tuple[bytes, list[dict], list[dict]]:
    _, findings, review, _, _, _, excluded, questions = _session_parts(session)
    raw = source.decode("utf-8-sig", errors="replace")
    lines = raw.splitlines()
    positions = [index for index, line in enumerate(lines) if line.strip()]
    findings_by_id = {finding["id"]: finding for finding in findings}
    replacements = {}
    for change in changes:
        if change["action"] == "replace": replacements.setdefault(change["source_index"], []).append(change)
    duplicates = {index for index, rows in replacements.items() if len(rows) > 1}
    applied, not_applied, inserts = [], list(excluded), {}
    for change in changes:
        finding = findings_by_id[change["finding_id"]]
        index = change.get("source_index")
        reason = None
        if index is None or index >= len(positions): reason = "source line index is missing"
        elif index in duplicates: reason = "multiple replace edits target the same line; none were applied"
        else:
            line_position = positions[index]
            original = lines[line_position]
            candidate = re.sub(r"^\s*(?:#{1,6}\s+|[-*+]\s+|\d+[.)]\s+)", "", original)
            if _norm(candidate) != _norm(change["before"]): reason = "source line does not match the reviewed block"
        if reason:
            not_applied.append({"finding_id": change["finding_id"], "reason": reason, "text": change.get("after", "")}); continue
        if change["action"] == "replace":
            prefix = original[:len(original)-len(original.lstrip())]
            marker = re.match(r"\s*(?:#{1,6}\s+|[-*+]\s+|\d+[.)]\s+)", original)
            if marker: prefix = marker.group(0)
            lines[line_position] = prefix + change["after"]
        else: inserts.setdefault(line_position, []).append(change["after"])
        decision = decision_for(review, finding)
        applied.append({**change, "section": finding.get("location", {}).get("section_path", ""), "source": "model" if finding.get("source") == "llm" else finding.get("source", "rule"), "decided_at": decision.get("decided_at")})
    for index in sorted(inserts, reverse=True):
        for added in reversed(inserts[index]): lines.insert(index + 1, added)
    if label:
        prefix = ["# Reconstruction from extracted text", "", label, ""]
        appendix = ["", "# Moshi change log", ""]
    else:
        prefix = []
        appendix = ["", "# Moshi change log", ""]
    appendix.extend(f"- {item['finding_id']}: {item['before']} → {item['after']} (approved at {item.get('decided_at') or 'unknown'}, source {item.get('source', 'rule')})" for item in applied)
    if not applied: appendix.append("No changes were applied.")
    appendix.extend(["", "# Proposed changes not applied", ""])
    appendix.extend(f"- {item['finding_id']}: {item['reason']} — {item.get('text', '')}" for item in not_applied)
    appendix.extend(["", "# Accepted questions for the document owner", ""])
    appendix.extend(f"- {finding['id']}: {finding.get('question', '')}" for finding in questions)
    return ("\n".join([*prefix, *lines, *appendix]).rstrip() + "\n").encode("utf-8"), applied, not_applied


def pdf_available() -> str | None:
    executable = shutil.which("soffice") or shutil.which("soffice.exe")
    if executable: return executable
    for candidate in (Path(r"C:\Program Files\LibreOffice\program\soffice.exe"), Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe")):
        if candidate.is_file(): return str(candidate)
    return None


def create_exports(session: dict, source_path: Path, exports_dir: Path, formats: list[str], highlight: bool = True, model: str | None = None) -> dict:
    document, findings, review, _, changes, _, excluded, questions = _session_parts(session)
    exports_dir.mkdir(parents=True, exist_ok=True)
    stem = sanitize_stem(document.get("display_name", "document"))
    source = source_path.read_bytes()
    if document.get("file_type") == "pdf":
        indexed = [""] * (max((block.get("source_index", -1) for block in document["blocks"]), default=-1) + 1)
        for block in document["blocks"]:
            text = block["text"]
            if block.get("kind") == "heading": text = f"# {text}"
            elif block.get("kind") == "list_item": text = f"- {text}"
            indexed[block["source_index"]] = text
        source = "\n".join(indexed).encode("utf-8")
    applied, not_applied = [], list(excluded)
    revised_data = None
    revised_ext = {"docx": ".docx", "md": ".md", "txt": ".txt", "pdf": ".md"}.get(document.get("file_type"), ".md")
    if formats:
        if document.get("file_type") == "docx": revised_data, applied, not_applied = revised_docx(source, session, changes, highlight)
        else:
            label = "Reconstruction from extracted text; original PDF formatting is not preserved." if document.get("file_type") == "pdf" else None
            revised_data, applied, not_applied = revised_text(source, session, changes, label)
    if not {"revised", "pdf"}.intersection(formats):
        not_applied.extend({"finding_id": item["finding_id"], "reason": "a revised copy was not requested", "text": item.get("after", "")} for item in applied)
        applied = []
    outputs = []
    def save(name: str, kind: str, data: bytes):
        path = exports_dir / name
        path.write_bytes(data)
        outputs.append({"name": name, "kind": kind, "bytes": len(data), "sha256": sha256(data).hexdigest()})
    if "report" in formats:
        save(f"{stem}.moshi-report.md", "report", report_markdown(session, applied, not_applied, questions, model).encode("utf-8"))
    if "json" in formats:
        payload = findings_json(session, changes, not_applied, applied)
        save(f"{stem}.moshi-findings.json", "json", json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"))
    if "revised" in formats:
        save(f"{stem}.moshi-revised{revised_ext}", "revised", revised_data or source)
    if "pdf" in formats:
        executable = pdf_available()
        if executable:
            if document.get("file_type") == "docx": docx_data = revised_data
            else:
                docx_buffer = BytesIO(); temp_doc = Document()
                for line in (revised_data or b"").decode("utf-8", errors="replace").splitlines(): temp_doc.add_paragraph(line)
                temp_doc.save(docx_buffer); docx_data = docx_buffer.getvalue()
            temporary_input = not (document.get("file_type") == "docx" and "revised" in formats)
            docx_path = exports_dir / (f".pdf-input-{uuid4().hex}.docx" if temporary_input else f"{stem}.moshi-revised.docx")
            docx_path.write_bytes(docx_data)
            pdf_path = exports_dir / f"{stem}.moshi-revised.pdf"
            pdf_path.unlink(missing_ok=True)
            try:
                subprocess.run([executable, "--headless", "--convert-to", "pdf", "--outdir", str(exports_dir), str(docx_path)], check=True, timeout=120, capture_output=True, shell=False)
                if pdf_path.exists():
                    data = pdf_path.read_bytes(); outputs.append({"name": pdf_path.name, "kind": "pdf", "bytes": len(data), "sha256": sha256(data).hexdigest()})
                else:
                    raise RuntimeError("LibreOffice did not create the requested PDF.")
            finally:
                if temporary_input: docx_path.unlink(missing_ok=True)
    excluded_by_id = {item["finding_id"]: item for item in not_applied}
    applied_summary = [{"finding_id": item["finding_id"], "applied": True} for item in applied]
    summary = {"applied": len(applied), "not_applied": [{"finding_id": item["finding_id"], "reason": item["reason"]} for item in not_applied], "pending": sum(decision_for(review, f)["state"] == "pending" for f in findings), "rejected": sum(decision_for(review, f)["state"] == "rejected" for f in findings), "approved_questions": len(questions)}
    for finding in findings:
        if finding["id"] in excluded_by_id: applied_summary.append({"finding_id": finding["id"], "applied": False, "reason": excluded_by_id[finding["id"]]["reason"]})
    return {"files": outputs, "summary": summary}
