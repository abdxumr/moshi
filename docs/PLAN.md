# Phase 0 Plan

## Repository inspection

The repository has no application scaffold yet. The tracked project inputs are `AGENTS.md` and `docs/BLUEPRINT.md`; there are no `backend/`, `frontend/`, root `package.json`, tests, README, or implementation files. The current branch before planning was `master`.

Environment observed:

- `python --version`: Python 3.15.3
- `node --version`: v26.15.0
- `npm.cmd --version`: the version command did not return before the command session ended; npm is available at `E:\\nodejs\\npm.cmd`.

Python 3.15 is a very new interpreter for this dependency set. Current package support is mixed and evolves quickly: Pydantic v2 has only recently added 3.15 support and depends on compiled `pydantic-core`; readiness data for transitive packages such as httpx and pytest dependencies is inconsistent. FastAPI, uvicorn, pypdf, python-docx, pytest, and ruff may have compatible releases, but that does not guarantee a pinned set or all transitive wheels will install cleanly on 3.15. Plan to use Python 3.12 or 3.13 for `backend\\.venv` unless installation is explicitly verified. On Windows with the Python launcher:

```powershell
py -3.12 -m venv backend\\.venv
.\\backend\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e 'backend[dev]'
```

Use `py -3.13` in place of `py -3.12` if 3.13 is preferred. If the launcher is unavailable, invoke the installed 3.12/3.13 interpreter by its full path to run `-m venv`. Do not install packages into the 3.15 global interpreter for this project.

## Proposed architecture and exact file tree

This lays out the Blueprint section 3 packages while adding the minimal project metadata, app entrypoint, frontend UI areas, tests, and a portable Node dev launcher. Empty Python package directories include `__init__.py`.

```text
backend/
  pyproject.toml
  app/
    __init__.py
    main.py
    api/
      __init__.py
      routes.py
      schemas.py
    intake/
      __init__.py
      validation.py
      storage.py
    parsers/
      __init__.py
      models.py
      docx.py
      pdf.py
      text.py
    analysis/
      __init__.py
      rules.py
      windows.py
      prompts.py
      llm.py
      validate.py
      dedupe.py
      pipeline.py
    providers/
      __init__.py
      base.py
      ollama.py
    review/
      __init__.py
      sessions.py
      decisions.py
    export/
      __init__.py
      markdown.py
      json_export.py
      docx_export.py
    jobs/
      __init__.py
      runner.py
      progress.py
      cancellation.py
  tests/
    conftest.py
    fixtures/
      seeded_defects.md
    test_health.py
    test_intake.py
    test_parsers.py
    test_rules.py
    test_analysis.py
    test_jobs.py
    test_review_gate.py
    test_exports.py
    test_security.py
    test_eval.py

frontend/
  package.json
  index.html
  tsconfig.json
  tsconfig.node.json
  vite.config.ts
  vitest.config.ts
  src/
    main.tsx
    App.tsx
    api/
      client.ts
      types.ts
    components/
      UploadForm.tsx
      ExtractionPreview.tsx
      FindingsList.tsx
      FindingCard.tsx
      ProgressPanel.tsx
      ReviewControls.tsx
      ExportPanel.tsx
    hooks/
      useReview.ts
      useJob.ts
    styles/
      app.css
    test/
      setup.ts
    App.test.tsx
    components/
      UploadForm.test.tsx
      ExtractionPreview.test.tsx
      FindingsList.test.tsx
      ReviewControls.test.tsx
      ExportPanel.test.tsx

scripts/
  dev.mjs
package.json
```

Root `package.json` should declare `concurrently` and delegate startup through Node so the right virtualenv executable is selected on Windows and POSIX. Proposed scripts:

```json
{
  "private": true,
  "scripts": {
    "dev": "concurrently -k -n backend,frontend \"npm:dev:backend\" \"npm:dev:frontend\"",
    "dev:backend": "node scripts/dev.mjs backend",
    "dev:frontend": "node scripts/dev.mjs frontend"
  },
  "devDependencies": {
    "concurrently": "^9.0.0"
  }
}
```

`scripts/dev.mjs` should use `process.platform` to select `backend/.venv/Scripts/python.exe` on Windows or `backend/.venv/bin/python` elsewhere, spawn `python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload` for the backend, and spawn `npm.cmd` on Windows (otherwise `npm`) with `--prefix frontend run dev -- --host 127.0.0.1 --port 5173` for Vite. It should forward termination and exit statuses. This gives `npm.cmd run dev` in PowerShell the requested two-server behavior while keeping the script portable. Document `npm.cmd` as the PowerShell invocation because `npm.ps1` may be blocked by execution policy.

## Blueprint ambiguities, risks, and planning assumptions

| Point | Issue | Assumption for implementation |
|---|---|---|
| Phase count | Section 0 says there are 8 phases (0–7), while Section 8 labels Phase 0 as context + plan and then 1–7 as implementation. | Phase 0 is this planning-only deliverable; implementation checklists below cover Phases 1–7. |
| Analysis finding cap | Section 4 says max 3 findings per window for pass A, then the product prompt says at most 5 findings without specifying scope. | Enforce the tighter per-window cap of 3 for each model pass; cap aggregate findings at 5 per model request/window until clarified. |
| Evidence matching | Hard rule says whitespace-normalized verbatim substring; Section 4 permits difflib similarity for punctuation differences. | Treat whitespace normalization as the sole acceptance rule. Do not accept fuzzy/punctuation substitutions in the MVP unless the hard rule is revised. |
| Session storage | In-memory sessions plus temp directories are specified, but TTL duration, concurrency handling, restart behavior, and cleanup timing are not. | Use a configurable TTL, a single-process in-memory store, cleanup on expiry and shutdown, and document that restart loses sessions. |
| Provider/config details | Ollama endpoint settings are called out but exact env names, health/status semantics, model discovery behavior, and timeout defaults are not. | Define documented `MOSHI_` settings with safe defaults; status reports reachable/unreachable and configured model, without blocking Fast mode. |
| Contradiction candidate bound | The pair pass says “at most N” but leaves N and pair ranking undefined. | Use a small configurable candidate-pair limit and deterministic ranking; expose limit in config and stats. Initial value to be set during Phase 4 implementation. |
| Requirement structure | Rules depend on requirement IDs, actors, SRS acceptance criteria, and empty sections without defining document-type-specific syntax. | Begin with documented heuristics and keep findings advisory; do not infer document facts from missing conventions. |
| PDF and page locations | Scanned PDFs/OCR are unsupported and page extraction fidelity is uncertain; headings/tables can complicate source mapping. | Warn when text extraction is sparse or mapping is uncertain; use `page: null` where unavailable and never guess. |
| DOCX reconstruction | Full formatting cannot be preserved for tables, text boxes, tracked changes, or unsafe mappings. | Apply only verified paragraph mappings; put unsafe approved edits in the appendix and mark reconstruction limitations. |
| File upload security | “Encrypted/malformed rejection” does not define signature checks by format, malformed thresholds, or upload cleanup on failure. | Validate extension and file signature, enforce byte/page limits before parsing where possible, and remove generated temp files on every failure path. |
| Ollama API versioning | `think:false` and JSON Schema `format` support vary by Ollama version/model. | Keep options configurable, test against the locally installed API, and fail gracefully to validated empty/error stats; Fast mode remains independent. |
| Node package versions | Blueprint requires Node 20+, but does not pin Node/npm or frontend package versions. | Use a lockfile and a supported Node LTS in project setup; current Node 26.15.0 exceeds the stated minimum but is not the baseline. |

## Phase 1–7 implementation checklists

### Phase 1 — Scaffold, health, and Ollama provider

Files: root `package.json`, `package-lock.json`, `scripts/dev.mjs`; `backend/pyproject.toml`; `backend/app/main.py`, `api/routes.py`, `api/schemas.py`, `providers/base.py`, `providers/ollama.py`; `backend/tests/conftest.py`, `test_health.py`; frontend Vite/React config and shell UI (`frontend/package.json`, lockfile, `index.html`, TypeScript configs, `vite.config.ts`, `vitest.config.ts`, `src/main.tsx`, `src/App.tsx`, `src/api/client.ts`, `src/api/types.ts`, `src/styles/app.css`, `src/test/setup.ts`, `src/App.test.tsx`).

Checks: health response and loopback-only startup; status distinguishes Ollama unavailable from backend unavailable and includes configured model; provider timeout/error/schema behavior; no hosted-provider path; `npm.cmd run dev` starts both processes; frontend build/test and backend test/lint commands.

### Phase 2 — Intake, parsing, and preview

Files: `backend/app/intake/{validation,storage}.py`, `backend/app/parsers/{models,docx,pdf,text}.py`, intake/preview routes and schemas; `backend/tests/test_intake.py`, `test_parsers.py`, upload fixtures; `frontend/src/components/{UploadForm,ExtractionPreview}.tsx`, related API types/client, component tests.

Checks: supported DOCX/PDF/MD/TXT; extension plus signature validation; 2 MB and 30-page caps; safe generated temp names and cleanup; normalized blocks retain IDs, section path, page/null, source index; warnings for sparse/scanned/unsupported structures; uploaded source remains unchanged; preview renders blocks/warnings.

### Phase 3 — Deterministic findings

Files: `backend/app/analysis/{rules,windows,pipeline}.py`, relevant schemas/routes; `backend/tests/test_rules.py`, rule fixtures and evidence/location tests; frontend finding components and tests.

Checks: each rule has a unit test (placeholders, vague/unquantified terms, actorless requirements, IDs, acceptance criteria, acronyms, empty sections); findings cite valid block IDs and verbatim evidence; deterministic confidence/status enrichment; Fast mode works without Ollama; UI displays evidence, rationale, severity, location and question/proposal.

### Phase 4 — LLM analysis and jobs

Files: `backend/app/analysis/{prompts,llm,validate,dedupe}.py`, provider extensions, `backend/app/jobs/{runner,progress,cancellation}.py`, job API schemas/routes; `backend/tests/test_analysis.py`, `test_jobs.py`, prompt-injection/evidence fixtures; frontend `ProgressPanel.tsx`, `useJob.ts`, job UI tests.

Checks: bounded windows and overlap; pass A plus bounded contradiction/terminology candidate calls; single model call at a time; schema validation, excerpt/evidence verification, one repair retry then drop; dedupe and computed confidence; progress polling and cancel between calls; prompt treats document as untrusted data and model has no tools; mock-provider tests avoid requiring Ollama.

### Phase 5 — Review gate

Files: `backend/app/review/{sessions,decisions}.py`, review API and schemas, `backend/tests/test_review_gate.py`; frontend `FindingsList.tsx`, `FindingCard.tsx`, `ReviewControls.tsx`, `hooks/useReview.ts`, related tests.

Checks: approve/reject/pending/edit and explicit-ID bulk decisions; preserve original proposal and edited text with timestamp; pending/rejected never selected for application; `no_change` approval is recorded as an accepted question; state is session-local and expires safely.

### Phase 6 — Exports

Files: `backend/app/export/{markdown,json_export,docx_export}.py`, export routes, `backend/tests/test_exports.py`; frontend `ExportPanel.tsx` and export tests.

Checks: report Markdown and full JSON include decisions; revised DOCX applies approved edits only after source-index and original-text verification; unsafe mappings become appendix items; reconstructed Markdown/TXT/PDF output is labeled; generated names use `.moshi-revised`; source is never overwritten; append auditable change log.

### Phase 7 — Evaluation, hardening, and release

Files: `backend/tests/fixtures/seeded_defects.md`, `backend/tests/test_eval.py`, `backend/tests/test_security.py`; README and user/developer documentation, license/attribution notices, configuration docs, cleanup hardening across intake/session/job code, CI config if adopted.

Checks: seeded-defect precision/recall or documented score thresholds; prompt-injection and malformed/encrypted input cases; no document text in logs; CORS limited to the two localhost origins; loopback bind; temp/session/job cleanup; resource/call bounds; license review for model and dependencies; all documented dev, lint, build, and test commands.
