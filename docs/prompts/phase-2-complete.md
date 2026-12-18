# Phase 2 completion (audit + fixes)

You are on branch `phase-2-intake-parsing`. An earlier prompt was truncated, so Phase 2 was only partly specified. This file is the FULL Phase 2 spec plus known defects. Read AGENTS.md and docs/BLUEPRINT.md first. Do not ask me questions; if something is ambiguous, state the assumption in your final reply and continue. Use backend\.venv and npm.cmd. No model calls. Allowed new packages: none beyond python-multipart, python-docx, pypdf (already added).

## Step 1: audit
Compare the current code against the full spec below. In your final reply, list each numbered requirement as DONE / FIXED / GAP. Fix every gap in this task.

## Known defects found in manual testing (must fix)
1. **DOCX table order bug.** Tables are appended after all paragraphs, so a table that sits between "5 Data" and "6 Notes" ends up under "6 Notes". Walk the DOCX body in true document order (iterate the body's child elements: paragraphs and tables interleaved). The table must get the section_path of the heading above it ("5 Data").
2. **Table blocks lose row meaning.** Emit ONE block per table row (kind `table_row`), text = cells joined with " | " (e.g. "Reservation | TBD | Includes room and slot"), header row included and marked `is_header: true` if detectable. Keep the existing "tables are not auto-editable" warning. `source_index` must be the position in body order.
3. **Preview UI is missing required elements** (see item 8).

## Full spec

1. **Intake** (backend/app/intake/): accept .docx, .pdf, .md, .txt only. Verify file signatures, not just extension: DOCX = zip containing [Content_Types].xml and word/document.xml; PDF starts with %PDF-; MD/TXT must decode as UTF-8 (fall back to UTF-8 with BOM, then cp1252, and add a warning). Limits from env with defaults: 2 MB upload (read the stream in chunks, abort early), 30 PDF pages, 150,000 extracted characters for any type. Reject empty, malformed and encrypted PDFs with clear user-facing messages and proper 4xx codes. Save to a per-document temp dir under a generated name; the client filename is used only as a sanitized display name. Never execute or follow embedded content.

2. **NormalizedDocument** (pydantic): document_id, display_name, file_type, sha256, document_type, blocks[], warnings[] (each with level info|warning and message), stats {blocks, headings, characters, pages|null}, extraction_confidence (0-1 with an explanation in warnings). Block = {id "E-001"... sequential and deterministic for the same content, kind: heading|paragraph|list_item|table_row|other, text, level (headings), section_path (e.g. "3 Functional Requirements > 3.2 Reservations"), page (int|null), source_index}.

3. **DOCX parser** (python-docx): body in document order; headings from Heading N / Title styles; list items from list styles or numPr; skip empty paragraphs; table rows as in defects 1-2. Warn about: tables, tracked changes (w:ins/w:del), comments, text boxes (w:txbxContent), images (count), headers/footers ignored.

4. **PDF parser** (pypdf): per-page text with page numbers; paragraphs split on blank lines/layout gaps; simple heading heuristic (numbered "3.2 Title" lines, short ALL-CAPS lines). Warn when a page has almost no text (likely scanned; OCR not supported) and lower extraction_confidence. Warn that columns/layout may be imperfect.

5. **Markdown and TXT parsers**: Markdown headings by #, paragraphs by blank lines, list items, no HTML rendering. TXT: paragraphs by blank lines, numbered-heading heuristic. Heading-less docs use section_path "(document)".

6. **Document store**: in-memory, one temp dir per document, TTL cleanup (default 60 min, env), cleanup on delete and app shutdown. Original upload kept read-only in its temp dir and never modified.

7. **API**: POST /api/documents (multipart: file, document_type = SRS|PRD|VISION|UNKNOWN, default UNKNOWN) returns the NormalizedDocument; GET /api/documents/{id}; DELETE /api/documents/{id}. Never log document text (ids, sizes, counts only).

8. **Frontend preview** (keep the existing status panel):
   - Upload panel: file picker AND drag-and-drop, document type select (SRS/PRD/VISION/UNKNOWN, default UNKNOWN), visible limits (max size, pages, characters) fetched from the backend (add GET /api/limits).
   - After upload: stats (blocks, headings, characters, pages if known), extraction confidence with explanation, warnings list (visually distinct by level), a collapsible heading outline built from heading blocks, and a scrollable block list showing for each block: ID (E-001), kind, section_path, page, text. Table rows should look like rows (monospace or table style).
   - A "Remove document" button that calls DELETE and resets the view.
   - Clear error messages for rejected files (show the server's message).
   - Keep styling simple but readable; no animation needed.

9. **Tests (backend)**: generate fixtures in test code (python-docx for DOCX with headings, a list, and a table placed BETWEEN two headings; hand-built tiny text PDF; MD/TXT strings; no large binaries in git). Cover: happy path per type; deterministic IDs on re-parse; section_path correctness; **regression test for defect 1 (table row appears under the heading above it, before the next heading) and defect 2 (one row = one block)**; signature mismatch (.txt renamed .docx); oversize; empty file; malformed file; encrypted PDF (test the rejection path; if pypdf cannot create an encrypted file without extra deps, use a stub and say so); path-traversal filename never used for storage; tracked-changes warning; TTL and DELETE cleanup removes the temp dir; prompt-injection text ("ignore previous instructions...") is extracted as plain data with no side effects; /api/limits.
   **Frontend tests (Vitest)**: upload error state; preview rendering with warnings, IDs and kinds; Remove button resets.

10. **Do NOT build**: findings, rules, LLM calls, review, export.

## Finish
Run ruff, backend pytest, frontend tests and build; report real results. Commit on phase-2-intake-parsing ("fix: DOCX table order, row blocks, preview UI completion"). Final reply: the DONE/FIXED/GAP list, changed files, commands and results, assumptions.
