# Phase 6: exports (new files only)

Branch: create `phase-6-export` from phase-5-review (after Step 2 has been merged into it). Read AGENTS.md, docs/BLUEPRINT.md section 6, and the Phase 5 code (review store, `approved_changes`, preview). Do not ask questions; state assumptions. Use backend\.venv and npm.cmd. No new dependencies (python-docx and the standard library only). No model calls.

Core guarantees: (1) the uploaded source file is never modified (its bytes and sha256 are identical afterwards); (2) outputs are always NEW files with generated names; (3) only changes returned by `approved_changes(session)` can ever appear in a revised document; pending and rejected findings never do; (4) if a change cannot be placed safely, it is NOT guessed: it goes to an appendix and the user is told.

## 1. Outputs (backend/app/export/)
All files go to a per-document `exports/` temp dir (cleaned with the document). Names: `<sanitized-stem>.moshi-report.md`, `<stem>.moshi-findings.json`, `<stem>.moshi-revised.docx|md|txt`. Sanitize with a strict allowlist (letters, digits, space, `. _ -`), max 80 chars; never reuse the upload's stored name.

**review-report.md**: title, document name/type/sha256/date, analysis mode and model used, counts (by severity, source rule/model, decision), then findings grouped by severity: ID, title, category, rule/source, location (section path, excerpt ID, page if known), evidence (as a quoted code span, truncated to 300 chars), issue, impact, question, original proposal, user's edited text if any, decision, also_found_by, model_note. Then two sections: "Applied changes" and "Approved but not applied" with reasons, and a "Pending" list. End with a limitations note (advisory suggestions, model can be wrong, formatting may not be perfectly preserved). Treat all document text as untrusted: escape Markdown/HTML special characters, no raw HTML, no links generated from document text, strip control characters.

**findings.json**: `schema_version "1.0"`, document metadata, analysis stats, every finding with its decision (original proposal, edit, effective proposal, applicable, reason), and a `changes` array (finding id, block id, section, before, after, decided_at, source, applied true/false, reason). Also expose the JSON Schema at `GET /api/schema/findings`.

**revised.docx** (DOCX sources only):
- Work on a COPY of the original bytes. For each approved applicable change in document order, locate the body element by `source_index`, and verify the paragraph's current text equals the stored block text (whitespace-normalized). Mismatch -> do not apply, add to appendix with reason.
- `replace`: keep the paragraph, its style and numbering; put the new text in the first run (preserving that run's formatting) and remove the other runs. `insert_after`: add a new paragraph after it with the same style (including list style); never insert inside a table.
- Not applied (appendix with reason): table rows, paragraphs containing tracked changes (w:ins/w:del) or comments anchors, text-box content, two replace edits on the same block (apply none of them), text mismatch, missing source_index.
- Option `highlight` (default true): applied/new text gets a yellow highlight.
- Append a final section after a page break: "Moshi change log" (table: #, finding ID, section, before, after, approved at, source rule/model) and "Proposed changes not applied" (finding ID, reason, proposed text) and "Accepted questions for the document owner" (approved no_change findings with their question). Style these simply; they are clearly separated from the original content.
- Zero approved changes still produces a valid DOCX copy plus an appendix saying no changes were applied (or skip the docx and say so; choose one, document it).

**Other sources**: MD/TXT -> revised `.md`/`.txt` built by applying edits to a copy of the text by line index with the same verify-before-apply rule and a change log appended. PDF -> no revised PDF; offer `revised.md` as a clearly labeled "reconstruction from extracted text, formatting not preserved" with the same change log.

**Optional PDF**: detect LibreOffice (`soffice`/`soffice.exe` on PATH or standard Windows locations). If found, convert the revised DOCX to PDF with a subprocess (no shell, argument list, timeout 120 s, output in the exports dir). If not found, the PDF option is disabled with a clear explanation. Never required.

## 2. API
- `POST /api/documents/{id}/export` body `{formats: ["report","json","revised","pdf"], highlight?: bool}` -> 200 with `{files:[{name, kind, bytes, sha256}], summary:{applied, not_applied:[{finding_id, reason}], pending, rejected, approved_questions}}`. 409 if the findings set is not final or a job is running. 422 for unknown formats.
- `GET /api/documents/{id}/exports` -> list; `GET /api/documents/{id}/exports/{name}` -> download with `Content-Disposition: attachment`, correct MIME, `X-Content-Type-Options: nosniff`. `{name}` must match an existing file in THAT document's exports dir (404 otherwise; no path separators, no `..`).
- Re-export overwrites files of the same generated name inside the exports dir only.
- Never log document text.

## 3. Frontend
- "Export" panel under the review area. Before enabling: show counts "N applied, M will not be applied (reasons), P still pending, R rejected". A confirmation dialog repeats the counts and says "A new copy will be created; your original file is never changed."
- Format checkboxes: Markdown report, JSON, Revised copy (DOCX/MD/TXT per source), PDF (disabled with reason if LibreOffice missing), Highlight toggle.
- Result list with download links and a clear section for "not applied" items with reasons. Keep the permanent notice about nothing being changed until export.
- Warn (non-blocking) when pending findings exist.

## 4. Tests (one scenario per test function)
Backend: only approved items applied (pending and rejected strings absent from the output docx text); edited text used; source bytes/sha256 unchanged after export; output opens with python-docx; replace keeps style and first-run bold; insert_after adds exactly one paragraph with the reference style; highlight on/off; mismatch -> appendix, not applied; table row -> appendix; tracked-change paragraph -> appendix; two replaces on one block -> neither applied; change log table content and ordering; approved no_change appears under accepted questions; zero approved behavior; MD and TXT revised with line verification; PDF-source reconstruction label; report escapes `<script>` and Markdown/link syntax from document text and truncates long evidence; JSON validates against the exported schema and contains `changes`; filename sanitization (path traversal and reserved characters in the display name); download path traversal -> 404; download of another document's file -> 404; 409 while a job runs or findings not final; 422 unknown format; LibreOffice absent -> pdf disabled (mock `which`); present -> subprocess called with an argument list and timeout (mock); exports removed with the document; sample integration: CampusBook sample, approve two replace edits and one insert_after, reject one, leave one pending, export, then verify the output docx text and the change log.
Frontend (Vitest): export panel counts, confirmation dialog, format toggles, disabled PDF with reason, results and not-applied list, pending warning.

## 5. Finish
Run ruff, backend pytest -q, frontend tests and build; report real counts. Final reply: changed files, results, scenario -> test function table with no MISSING rows, assumptions (e.g. the zero-approved decision), known gaps, and what I should click to verify manually (upload sample, run Fast, approve two edited findings and one insert-after, reject one, export, open the DOCX in Word and read the change log).
