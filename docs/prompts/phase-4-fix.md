# Phase 4 fix: prompt crash, worker robustness, missing tests

Branch: phase-4-llm (stay on it). Read AGENTS.md and docs/prompts/phase-4-llm.md (the original spec). Do not ask questions; state assumptions. Use backend\.venv and npm.cmd. No real model calls (sandbox cannot reach Ollama). No new dependencies.

## Defects found in manual testing (must fix first)
1. **Prompt formatting crash.** `SYSTEM.format(doc_type=...)` in backend/app/analysis/llm.py raises `KeyError: '"findings"'` because the prompt text contains literal JSON braces. Fix by building prompts without str.format on text containing braces (use `.replace("{doc_type}", value)` or string concatenation). Audit EVERY prompt template in prompts.py (window system prompt, few-shot messages, pair-judge prompt, repair prompt) for the same hazard.
2. **Worker has no top-level error handling.** An exception in the job thread left the job "running" forever and the polling client looping. Wrap the whole job in try/except/finally: any unexpected exception -> job state `failed` with a short generic message ("internal error, see server log"); log only the exception type, message and traceback, NEVER document text or model output; rule findings found so far stay available; the global call lock and the single-active-job slot are always released in `finally`. Provider errors (unreachable, model missing, timeout) -> `failed` with a specific message, same cleanup. Per-window validation problems stay counted in windows_failed and do not stop the job.
3. **Smoke script robustness** (backend/tools/smoke_full.py): stop polling when state is done, failed or cancelled; print the error message on failed and exit non-zero; overall timeout from env `MOSHI_SMOKE_TIMEOUT_S` (default 2400) after which it cancels the job via DELETE and prints what it has; print a progress line only when the progress values change (not every poll); print only counts and excerpt IDs, never document text.
4. **Cancel must abort the in-flight request.** Use a per-job httpx client (or a cancellable request) that the cancel path closes, so a cancelled job returns within a few seconds even during a slow model call. State becomes `cancelled`; locks released.

## Tests that must exist (one scenario per test function; mock provider only)
Prompt path (this is what was missed):
- Build the REAL window messages (system, few-shot pair, user) via the production function with a mock provider that records the messages; assert no exception, system text contains the JSON-schema hint braces intact and the document type, user message wraps blocks in `<blocks>`.
- Same for the pair-judge call and the repair retry message.
- A test that renders every template with a document type containing braces and quotes (e.g. `SRS{x}`) without error.
Job lifecycle:
- Unexpected exception inside the worker -> state `failed`, rule findings still returned, locks released, a second job can start afterwards.
- Provider unreachable mid-job -> `failed`, findings kept.
- Progress fields and incremental findings across polls.
- Cancel mid-run -> `cancelled` quickly, in-flight call aborted (use a mock provider that blocks until its client is closed).
- Second job while one is active -> 409.
- Cache hit makes zero provider calls on re-run.
- ETA calculation.
- Job and cache cleanup when the document is deleted or expires.
Validation and merging (spec section 7 of phase-4-llm.md): schema failure -> one repair retry -> drop; hallucinated evidence dropped; fuzzy evidence repair; `<think>` stripping; invented numbers in proposals downgraded to no_change; empty-text replace -> no_change; confidence computed not copied; LLM-vs-rule dedupe with `also_found_by`; pair judge confirm path and deny path (confidence lowered, rule finding kept).
Injection: document containing "ignore all previous instructions" -> the text appears only inside `<blocks>` after the system message, and a mock model that "obeys" it by returning no findings leaves all rule findings intact.
Smoke script: unit-test its polling loop against a fake client (done, failed, timeout->cancel paths).
Frontend (Vitest): progress panel, cancel button, streaming findings, failed state shows the message and keeps findings, done summary.

## Finish
Run ruff, backend pytest -q, frontend tests and build; report real counts. In your final reply give a table: scenario -> test function name, with no MISSING rows. Report any additional bug the new tests expose. Commit on phase-4-llm. Do NOT run the smoke script yourself.
