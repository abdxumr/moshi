# Phase 5: review and approval gate

Branch: create `phase-5-review` from phase-4-llm (after the window-packing fix is committed). Read AGENTS.md, docs/BLUEPRINT.md section 5, and the Phase 3/4 prompt files for the Finding model and job API. Do not ask questions; state assumptions. Use backend\.venv and npm.cmd. No new dependencies. No model calls. Do NOT build exports (Phase 6): no file is produced from approved changes in this phase.

Core guarantee: **nothing is ever applied to any document or file in this phase.** Decisions are data. A later phase reads only approved decisions.

## 1. Data model (backend/app/review/)
- `Decision` per finding: state `pending|approved|rejected`, `original_proposal` (immutable copy of the finding's proposal at analysis time), `edited` (optional: action replace|insert_after|no_change + text), `decided_at`, `decided_by` ("user"). Never overwrite `original_proposal`.
- `applicable` (computed per finding): true only if the finding's block still exists, `proposal action` (effective, after user edit) is replace/insert_after with non-empty text, and the block kind is heading/paragraph/list_item with a known `source_index`. False for table_row blocks, missing source_index or no_change. Include a short reason string when false (e.g. "table rows are listed in the report, not edited automatically").
- Effective proposal = user edit if present, else original proposal.
- All decisions for a document live in its in-memory session and are deleted with it.

## 2. Stable IDs and re-analysis
- Finding IDs (F-001...) are assigned once when an analysis reaches a terminal state (done, cancelled or failed). Decisions are only allowed on a finalized findings set; while a job is running, decision endpoints return 409.
- Fingerprint = sha256(source + rule_id + excerpt_id + normalized evidence). On re-analysis, decisions carry over to findings with the same fingerprint (including edited text); findings that no longer exist are dropped from the review; new findings start pending. Report the counts (carried, dropped, new) in the response.
- Analysis completion NEVER changes any decision: all new findings are pending.

## 3. API
- `GET /api/documents/{id}/review` -> findings with decision, effective proposal, applicable (+reason), plus summary counts (pending/approved/rejected, applicable approved) and the carry-over report.
- `PATCH /api/documents/{id}/findings/{finding_id}` body `{decision: approved|rejected|pending, edited?: {action, text} | null}`. Validate: text length <= 2000; action in the allowed set; replace/insert_after require non-empty text; approving with an edit stores both original and edit. Setting `pending` clears nothing except state (keeps the edit).
- `POST /api/documents/{id}/findings/bulk` body `{ids: [...], decision: approved|rejected|pending}`. `ids` must be an explicit non-empty list of known IDs (max 200). No "all" shortcut on the server. Unknown id -> 422 and nothing changes (atomic).
- `GET /api/documents/{id}/review/preview` -> list of approved applicable changes in document order with `before` (block text), `after` (effective text; for insert_after, the new paragraph), finding id, and a separate list of approved-but-not-applicable items with reasons. This is a preview only; it changes nothing.
- A single function `approved_changes(session)` is the ONLY way later phases may obtain changes; it returns only approved + applicable items with effective text. Add a docstring saying so.
- No endpoint modifies the uploaded file or the NormalizedDocument. 404 for unknown document/finding. Never log document text.

## 4. Frontend
- Review controls on each finding card: Approve, Reject, Edit. Edit opens an inline editor with an action select (replace / insert after / no change) and a textarea prefilled with the original proposal (empty for no_change); "Save and approve" and "Cancel". Show the original proposal read-only beside the edit. Status badge (pending/approved/rejected). A pending/approved/rejected filter and a "Group by block" toggle (findings under their excerpt, collapsible) to reduce clutter.
- Checkboxes plus "Approve selected" / "Reject selected": disabled with nothing selected; a confirmation dialog states the count ("Approve 5 findings?"). No "approve all" button.
- Progress: "N of M reviewed". Controls disabled with an explanation while a job is running.
- "Approved changes preview" panel using the preview endpoint: before/after text per change, plus a separate list of approved items that will not be applied automatically, with reasons.
- A permanent notice: "Nothing in your document has been changed. Approved changes will only be applied when you export a new copy." Do not add export buttons yet.
- Keep Fast mode and Full mode working; decisions survive polling refreshes.

## 5. Tests (one scenario per test function)
Backend:
- New analysis leaves every finding pending (also after job completion, cancel and failure).
- Rejected and pending findings never appear in `approved_changes`.
- Approved unedited uses the original proposal text; approved edited uses the user's text; original_proposal stays unchanged after an edit.
- Edit validation: empty text for replace -> 422; too long -> 422; bad action -> 422.
- `applicable` false for table_row, no_change, missing source_index, and when the block is gone; reasons present.
- Bulk: empty list -> 422, unknown id -> 422 with no partial change, valid list -> all updated; max size.
- Decisions rejected with 409 while a job is running.
- Re-analysis carry-over: same fingerprint keeps decision and edit; changed finding resets; counts reported.
- Preview returns correct before/after in document order; insert_after shown as an addition; non-applicable listed separately.
- The uploaded file bytes and the NormalizedDocument are byte-identical before and after any number of decisions.
- Cleanup: decisions are removed with the document.
Frontend (Vitest): approve/reject/edit flows, edit-then-approve shows the user's text in the preview, bulk selection needs a selection and a confirmation, controls disabled while running, notice is visible, grouping toggle, filters.

## 6. Finish
Run ruff, backend pytest -q, frontend tests and build; report real counts. Give a table: scenario -> test function name, with no MISSING rows. Commit on phase-5-review. Final reply: changed files, results, assumptions, known gaps, and what I should click to verify manually (upload the CampusBook sample, run Fast, approve one finding with an edit, reject one, open the preview).
