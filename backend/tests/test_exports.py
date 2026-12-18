"""Export safety and approval-gate tests."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO

from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from app.export.files import (
    create_exports,
    findings_json,
    report_markdown,
    revised_docx,
    revised_text,
    sanitize_stem,
)
from app.export.models import ExportFindings
from app.review.store import apply_decision, approved_changes, sync_review


def make_session(blocks, findings, *, file_type="docx", name="Spec.docx"):
    document = {"display_name": name, "document_type": "SRS", "file_type": file_type, "sha256": "source-hash", "blocks": deepcopy(blocks)}
    session = {"document": document, "findings": findings, "analysis": {"stats": {"by_severity": {"medium": len(findings)}}}, "mode": "fast", "review": {}}
    sync_review(session, findings)
    return session


def finding(fid, block, proposal=None, title=None):
    return {"id": fid, "source": "rule", "rule_id": "R001", "category": "incompleteness", "severity": "medium", "title": title or fid, "location": {"section_path": block["section_path"], "excerpt_id": block["id"], "page": None}, "related_excerpt_ids": [], "evidence": block["text"], "issue": "Needs clarification", "impact": "Could vary", "question": "What applies?", "proposal": proposal or {"action": "replace", "text": f"replacement {fid}"}, "confidence": .8}


def set_decision(session, item, state, edited=None):
    apply_decision(session["review"], item, state, edited)


def docx_source(paragraphs):
    doc = Document()
    for text in paragraphs:
        doc.add_paragraph(text)
    stream = BytesIO(); doc.save(stream)
    return stream.getvalue()


def test_only_approved_changes_reach_revised_docx_and_edited_text_is_used(tmp_path):
    blocks = [{"id": f"E-{i+1:03}", "kind": "paragraph", "text": text, "section_path": "Body", "source_index": i} for i, text in enumerate(("Approved original", "Pending original", "Rejected original"))]
    items = [finding(f"F-{i+1:03}", block) for i, block in enumerate(blocks)]
    session = make_session(blocks, items)
    set_decision(session, items[0], "approved", {"action": "replace", "text": "Edited approved wording"})
    set_decision(session, items[1], "pending")
    set_decision(session, items[2], "rejected")
    output, applied, _ = revised_docx(docx_source([b["text"] for b in blocks]), session, approved_changes(session), True)
    text = "\n".join(p.text for p in Document(BytesIO(output)).paragraphs)
    assert "Edited approved wording" in text and "Pending original" in text and "Rejected original" in text
    assert "replacement F-002" not in text and "replacement F-003" not in text
    assert applied[0]["finding_id"] == "F-001"


def test_docx_replace_preserves_style_and_first_run_bold():
    source_doc = Document()
    paragraph = source_doc.add_paragraph(style="Heading 2")
    first = paragraph.add_run("Old "); first.bold = True
    paragraph.add_run("text")
    data = BytesIO(); source_doc.save(data)
    block = {"id": "E-001", "kind": "paragraph", "text": "Old text", "section_path": "Body", "source_index": 0}
    item = finding("F-001", block); session = make_session([block], [item]); set_decision(session, item, "approved")
    output, _, _ = revised_docx(data.getvalue(), session, approved_changes(session), False)
    paragraph = Document(BytesIO(output)).paragraphs[0]
    assert paragraph.text == "replacement F-001" and paragraph.style.name == "Heading 2" and paragraph.runs[0].bold is True


def test_docx_insert_after_adds_one_paragraph_with_reference_style():
    data = docx_source(["Original"])
    block = {"id": "E-001", "kind": "paragraph", "text": "Original", "section_path": "Body", "source_index": 0}
    item = finding("F-001", block, {"action": "insert_after", "text": "Added"})
    session = make_session([block], [item]); set_decision(session, item, "approved")
    output, applied, _ = revised_docx(data, session, approved_changes(session), False)
    paragraphs = Document(BytesIO(output)).paragraphs
    assert [p.text for p in paragraphs[:2]] == ["Original", "Added"] and paragraphs[1].style.name == paragraphs[0].style.name
    assert len(applied) == 1


def test_docx_highlight_can_be_enabled_or_disabled():
    block = {"id": "E-001", "kind": "paragraph", "text": "Original", "section_path": "Body", "source_index": 0}
    item = finding("F-001", block); session = make_session([block], [item]); set_decision(session, item, "approved")
    data = docx_source(["Original"])
    highlighted = Document(BytesIO(revised_docx(data, session, approved_changes(session), True)[0])).paragraphs[0].runs[0].font.highlight_color
    plain = Document(BytesIO(revised_docx(data, session, approved_changes(session), False)[0])).paragraphs[0].runs[0].font.highlight_color
    assert highlighted == WD_COLOR_INDEX.YELLOW and plain is None


def test_docx_mismatch_is_reported_in_appendix_not_applied():
    block = {"id": "E-001", "kind": "paragraph", "text": "Reviewed text", "section_path": "Body", "source_index": 0}
    item = finding("F-001", block); session = make_session([block], [item]); set_decision(session, item, "approved")
    output, applied, excluded = revised_docx(docx_source(["Changed source"]), session, approved_changes(session), True)
    text = "\n".join(p.text for p in Document(BytesIO(output)).paragraphs)
    assert not applied and "source text does not match" in excluded[0]["reason"] and "replacement F-001" in text


def test_docx_table_row_is_listed_as_not_applied():
    doc = Document(); doc.add_table(rows=1, cols=1).cell(0, 0).text = "Table content"
    data = BytesIO(); doc.save(data)
    block = {"id": "E-001", "kind": "table_row", "text": "Table content", "section_path": "Body", "source_index": 0}
    item = finding("F-001", block); session = make_session([block], [item]); set_decision(session, item, "approved")
    output, applied, excluded = revised_docx(data.getvalue(), session, approved_changes(session), False)
    assert not applied and "table rows" in excluded[0]["reason"]
    assert "Proposed changes not applied" in "\n".join(p.text for p in Document(BytesIO(output)).paragraphs)


def test_docx_tracked_change_paragraph_is_not_modified():
    doc = Document(); paragraph = doc.add_paragraph()
    run = paragraph.add_run("Original")
    insertion = OxmlElement("w:ins"); insertion.set(qn("w:id"), "1"); insertion.set(qn("w:author"), "Reviewer"); insertion.set(qn("w:date"), "2020-01-01T00:00:00Z")
    run._r.addprevious(insertion); insertion.append(run._r)
    data = BytesIO(); doc.save(data)
    block = {"id": "E-001", "kind": "paragraph", "text": "Original", "section_path": "Body", "source_index": 0}
    item = finding("F-001", block); session = make_session([block], [item]); set_decision(session, item, "approved")
    _output, applied, excluded = revised_docx(data.getvalue(), session, approved_changes(session), False)
    assert not applied and "tracked changes" in excluded[0]["reason"]


def test_docx_comment_anchor_paragraph_is_not_modified():
    doc = Document(); paragraph = doc.add_paragraph("Original")
    anchor = OxmlElement("w:commentRangeStart"); anchor.set(qn("w:id"), "1"); paragraph._p.append(anchor)
    data = BytesIO(); doc.save(data)
    block = {"id": "E-001", "kind": "paragraph", "text": "Original", "section_path": "Body", "source_index": 0}
    item = finding("F-001", block); session = make_session([block], [item]); set_decision(session, item, "approved")
    _, applied, excluded = revised_docx(data.getvalue(), session, approved_changes(session), False)
    assert not applied and "comment anchors" in excluded[0]["reason"]


def test_docx_textbox_paragraph_is_not_modified():
    doc = Document(); paragraph = doc.add_paragraph("Original")
    textbox = OxmlElement("w:txbxContent"); paragraph._p.append(textbox)
    data = BytesIO(); doc.save(data)
    block = {"id": "E-001", "kind": "paragraph", "text": "Original", "section_path": "Body", "source_index": 0}
    item = finding("F-001", block); session = make_session([block], [item]); set_decision(session, item, "approved")
    _, applied, excluded = revised_docx(data.getvalue(), session, approved_changes(session), False)
    assert not applied and "text-box content" in excluded[0]["reason"]


def test_docx_change_log_table_keeps_document_order():
    blocks = [{"id": f"E-{i+1:03}", "kind": "paragraph", "text": text, "section_path": "Body", "source_index": i} for i, text in enumerate(("First", "Second"))]
    items = [finding("F-002", blocks[1]), finding("F-001", blocks[0])]
    session = make_session(blocks, items)
    for item in items: set_decision(session, item, "approved")
    output, _, _ = revised_docx(docx_source(["First", "Second"]), session, approved_changes(session), False)
    result = Document(BytesIO(output))
    log = next(table for table in result.tables if table.rows[0].cells[1].text == "Finding ID")
    assert [row.cells[1].text for row in log.rows[1:]] == ["F-001", "F-002"]
    assert [row.cells[2].text for row in log.rows[1:]] == ["Body", "Body"]


def test_two_replacements_on_one_block_apply_neither():
    block = {"id": "E-001", "kind": "paragraph", "text": "Original", "section_path": "Body", "source_index": 0}
    items = [finding("F-001", block), finding("F-002", block, title="Second")]
    session = make_session([block], items)
    for item in items: set_decision(session, item, "approved")
    output, applied, excluded = revised_docx(docx_source(["Original"]), session, approved_changes(session), True)
    paragraphs = Document(BytesIO(output)).paragraphs
    assert not applied and len(excluded) == 2 and paragraphs[0].text == "Original"


def test_approved_no_change_is_listed_as_an_accepted_question():
    block = {"id": "E-001", "kind": "paragraph", "text": "A requirement", "section_path": "Body", "source_index": 0}
    item = finding("F-001", block, {"action": "no_change", "text": ""})
    session = make_session([block], [item]); set_decision(session, item, "approved")
    output = Document(BytesIO(revised_docx(docx_source(["A requirement"]), session, approved_changes(session), False)[0]))
    assert any("What applies?" in p.text for p in output.paragraphs)


def test_zero_approved_still_produces_valid_docx_with_appendix():
    block = {"id": "E-001", "kind": "paragraph", "text": "A requirement", "section_path": "Body", "source_index": 0}
    item = finding("F-001", block); session = make_session([block], [item])
    output, applied, _ = revised_docx(docx_source(["A requirement"]), session, approved_changes(session), False)
    result = Document(BytesIO(output))
    assert not applied and any("No changes were applied" in p.text for p in result.paragraphs)


def test_filename_sanitization_blocks_traversal_and_reserved_characters():
    assert sanitize_stem("../../<script>CON:bad?.docx") == "_script_CON_bad_"
    assert sanitize_stem("CON.docx") == "CON_"
    assert len(sanitize_stem("x" * 120 + ".txt")) <= 80


def test_exports_leave_source_bytes_and_hash_unchanged_and_revised_opens(tmp_path):
    data = docx_source(["Original"]); source = tmp_path / "source.docx"; source.write_bytes(data)
    digest = sha256(data).hexdigest()
    block = {"id": "E-001", "kind": "paragraph", "text": "Original", "section_path": "Body", "source_index": 0}
    item = finding("F-001", block); session = make_session([block], [item]); set_decision(session, item, "approved")
    result = create_exports(session, source, tmp_path / "exports", ["revised"])
    output = Document(tmp_path / "exports" / result["files"][0]["name"])
    assert output.paragraphs[0].text == "replacement F-001"
    assert source.read_bytes() == data and sha256(source.read_bytes()).hexdigest() == digest


def test_json_contains_every_finding_decision_and_exported_changes():
    block = {"id": "E-001", "kind": "paragraph", "text": "Original", "section_path": "Body", "source_index": 0}
    item = finding("F-001", block); session = make_session([block], [item]); set_decision(session, item, "approved")
    changes = approved_changes(session)
    payload = findings_json(session, changes, [], [{**changes[0], "applied": True}])
    assert payload["schema_version"] == "1.0" and payload["findings"][0]["decision"]["state"] == "approved"
    assert payload["changes"][0]["applied"] is True
    assert ExportFindings.model_validate(payload).changes


def test_json_changes_explain_pending_and_rejected_items():
    blocks = [{"id": f"E-{i+1:03}", "kind": "paragraph", "text": text, "section_path": "Body", "source_index": i} for i, text in enumerate(("Approved", "Pending", "Rejected"))]
    items = [finding(f"F-{i+1:03}", block) for i, block in enumerate(blocks)]
    session = make_session(blocks, items)
    set_decision(session, items[0], "approved")
    set_decision(session, items[1], "pending")
    set_decision(session, items[2], "rejected")
    changes = approved_changes(session)
    payload = findings_json(session, changes, [], [{**changes[0], "applied": True}])
    assert len(payload["changes"]) == 3
    assert payload["changes"][1]["reason"] == "finding is pending"
    assert payload["changes"][2]["reason"] == "finding was rejected"


def test_text_revision_verifies_line_and_appends_change_log_for_md_and_txt():
    for file_type, raw in (("md", b"# Original\n"), ("txt", b"Original\n")):
        block = {"id": "E-001", "kind": "paragraph", "text": "Original", "section_path": "Body", "source_index": 0}
        item = finding("F-001", block); session = make_session([block], [item], file_type=file_type)
        set_decision(session, item, "approved")
        output, applied, _ = revised_text(raw, session, approved_changes(session))
        assert output.decode().startswith(("# replacement F-001", "replacement F-001"))
        assert "Moshi change log" in output.decode() and len(applied) == 1


def test_text_revision_uses_nonempty_line_index_and_rejects_mismatch():
    block = {"id": "E-001", "kind": "paragraph", "text": "Expected", "section_path": "Body", "source_index": 0}
    item = finding("F-001", block); session = make_session([block], [item]); set_decision(session, item, "approved")
    output, applied, excluded = revised_text(b"\nExpected\n", session, approved_changes(session))
    assert output.decode().splitlines()[1] == "replacement F-001" and len(applied) == 1
    output, applied, excluded = revised_text(b"\nChanged\n", session, approved_changes(session))
    assert not applied and "source line does not match" in excluded[0]["reason"]


def test_pdf_reconstruction_has_explicit_formatting_label(tmp_path):
    block = {"id": "E-001", "kind": "paragraph", "text": "Original", "section_path": "Body", "source_index": 0}
    session = make_session([block], [], file_type="pdf", name="Scan.pdf")
    source = tmp_path / "source.pdf"; source.write_bytes(b"not parsed PDF bytes")
    result = create_exports(session, source, tmp_path / "exports", ["revised"])
    output = (tmp_path / "exports" / result["files"][0]["name"]).read_text(encoding="utf-8")
    assert output.startswith("# Reconstruction from extracted text") and "formatting is not preserved" in output


def test_report_escapes_document_markdown_html_and_truncates_evidence():
    block = {"id": "E-001", "kind": "paragraph", "text": "Original", "section_path": "<script>[x](url)", "source_index": 0}
    item = finding("F-001", block, title="<script> **title** [link](url)")
    item["evidence"] = "x" * 400
    session = make_session([block], [item], name="<script>.docx")
    report = report_markdown(session, [], [], [])
    assert "&lt;script&gt;" in report and "\\[link\\]" in report and "x" * 301 not in report
    assert "```" not in report and "[link](url)" not in report
