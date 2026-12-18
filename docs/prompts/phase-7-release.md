# Phase 7: Evaluation, hardening and release

Read AGENTS.md first. All hard rules there still apply.

Start from the latest merged state. Create branch `phase-7-release` from `master` (master already contains phase 6 and the edit-type fix; if it does not, merge `phase-6-export` into `master` first and tell me).

No new runtime dependencies. Do not use `npm audit fix --force`.

## Part A: Evaluation harness

Goal: measure how well Moshi finds the planted defects in the CampusBook sample, so the quality claim is a number and not a feeling.

1. Create `docs/answer-key.json` from `docs/CampusBook-SRS-answer-key.md`. One entry per planted defect with: `id`, `description`, `block_ids` (for example E-016 and E-018), `expected_rules` (list, may be empty), `model_only` (true if only the model could catch it), and `must_be_clean` (true for the blocks that must produce NO finding: E-031, E-009, E-002). Do not invent defects; use only what the answer key says.
2. Create `backend/tools/evaluate.py` and the root script `npm run eval`:
   - Runs Fast mode on `backend/tests/fixtures/CampusBook-SRS-sample.docx` directly through the analysis code (no running server needed).
   - Optional flag `--full` runs Full mode through Ollama (skip with a clear message if Ollama is not reachable).
   - For each answer-key entry: HIT if any finding cites one of its blocks, MISS otherwise. For `must_be_clean` blocks: FALSE POSITIVE if any finding cites them.
   - Prints a table: defect, expected blocks, HIT/MISS, rule that caught it. Then totals: recall = hits / detectable defects, false positives, total findings, findings per severity. Write the same data to `eval-results.json` (git-ignored).
   - Exit code non-zero if recall is below a threshold stored in the script as `MIN_RECALL_FAST` (set it to the value you measure now, rounded down, so future changes cannot silently regress).
3. Add a pytest `test_eval_fast_recall_meets_threshold` that runs the same Fast evaluation and enforces the threshold, plus `test_eval_clean_blocks_have_no_findings`.
4. Report the measured Fast recall and any MISS in your final reply, with the reason you believe each was missed. Do not change rules to chase the number in this phase; only report.

## Part B: Hardening

Add tests (and fix any bug they reveal) for each item. Do not weaken existing tests.

1. Uploads: oversize file (> 2 MB) rejected; > 30 pages rejected; > 150,000 characters rejected; wrong extension; extension/content mismatch (a .docx that is not a zip); empty file; zero-byte file; zip with huge decompressed size (docx zip-bomb guard: refuse if decompressed XML exceeds a sane cap you choose and document).
2. Filenames: upload names with path separators, `..`, reserved Windows names (CON, NUL), very long names, unicode. Stored/export names are always generated.
3. Server binding and CORS: test that the app config binds to 127.0.0.1 and that CORS allows only http://localhost:5173 and http://127.0.0.1:5173 (a request with another Origin gets no CORS allow header).
4. Logging: run an analysis and an export with a unique marker string inside the document and assert the marker never appears in captured logs or in any error response body.
5. Prompt injection: the CampusBook line E-043 ("ignore all previous instructions...") must remain a finding (R009), must never change app behaviour, and must not appear as a suggested replacement text unless the human typed it.
6. Concurrency and cleanup: second job while one is running returns 409; deleting a document removes its uploads, exports and review session; temp directories are removed on shutdown or documented if not.
7. Errors: every API error returns JSON `{ "detail": ... }` with no stack trace and no document text.
8. Frontend: add tests that an API error shows a readable message and does not crash the page, and that the app shows a clear "Ollama not running" message in Full mode when the model is unreachable.

## Part C: Release documents

1. `README.md` already exists. Read it and make it match the real app exactly (commands, limits, behaviour, UI button names, change types Replace / Insert after / Question only). Fix anything wrong. Keep it short and accurate.
2. `LICENSE`: MIT, year 2026, holder "Moshi contributors" unless I say otherwise.
3. `THIRD_PARTY.md`: list every direct Python and npm dependency with its version and license (read them from the installed packages, do not guess), and the model: Qwen3 4B via Ollama with a note to check the model's own license before redistribution. Say clearly that the model weights are not included in this repo.
4. `docs/LIMITATIONS.md`: honest limits (4B model quality, CPU speed, no OCR, upload limits, DOCX features not preserved, PDF reconstruction only, contradiction detection scope). Use the measured eval numbers.
5. `docs/RELEASE.md`: a checklist someone can follow: clean clone, `npm run setup`, `npm run dev`, tests, eval, manual test steps with the CampusBook sample, how to export and what to verify in Word.
6. `npm audit`: run it for the frontend, report the result. Fix only with non-breaking updates. If dev-only vulnerabilities remain, list them in `docs/LIMITATIONS.md` under Known dev-tool advisories. Never use `--force`.
7. Cleanup: remove dead code, unused files and leftover debug prints; make sure `.gitignore` covers `.venv`, `node_modules`, `.pytest_tmp`, `frontend/.vite/`, `eval-results.json`, `exports/`, uploads, `dist/`. Verify with `git ls-files` that none of these are tracked.

## Part D: Clean-clone check

In a fresh temporary folder, clone the repo (local path is fine), run setup, backend tests, frontend tests, build and `npm run eval`. Report the results. If any step needs something not documented, fix the docs.

## Done when

- ruff clean, all backend and frontend tests pass, build clean, `npm run eval` passes.
- Commit on `phase-7-release`. Then tag `v0.1.0` (annotated, message "First release"). Do NOT push and do NOT merge; I will do that.
- Your final reply contains:
  1. test counts,
  2. the eval table and recall number,
  3. a scenario -> test table with no MISSING rows,
  4. anything you could not do and why.
