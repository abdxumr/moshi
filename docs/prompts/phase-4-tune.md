# Phase 4 tuning: configurable windows, findings cap, tuning tool, pair prompt

Branch: phase-4-llm (stay on it). Read AGENTS.md and docs/prompts/phase-4-llm.md. Do not ask questions; state assumptions. Use backend\.venv and npm.cmd. No new dependencies. Your sandbox cannot reach Ollama: tests use the mock provider and you must NOT run the tuning tool against a real model.

## Why
Real-model runs on the sample: 12 tiny windows -> 16 model findings (caught E-022 and E-026) in 499 s; after window packing, 2 big windows -> 5 findings, no model-only catches, 217 s. The "max 3 findings per window" cap plus long windows hurts recall on a 4B model. We need measurable settings.

## 1. Make the knobs configurable
- Env/config: `MOSHI_WINDOW_CHARS` (tuned default 1000), `MOSHI_MAX_FINDINGS_PER_WINDOW` (tuned default 3), `MOSHI_NUM_PREDICT` already exists.
- The max findings number must flow into the system prompt text AND the JSON Schema (`maxItems`) AND the validator. Substitute it with `.replace(...)` (never str.format on prompt text). Include it in the cache key together with the window size and PROMPT_VERSION; bump PROMPT_VERSION to "2".
- Window packing keeps the Phase 4 packing rules (fill to the limit, break at a heading only when >60% full, never leave a heading as the last block of a window, 1-block overlap).
- Expose the effective values in GET /api/health or a new GET /api/settings (read-only, no secrets).

## 2. Pair-judge prompt improvement
Rewrite the pair-judge system prompt so it explicitly says: two statements conflict when they set different values or limits for the same subject, the same actor and the same period, even if one number is "more restrictive", unless one explicitly refers to a different case. Add ONE generic few-shot example with invented text (e.g. "Orders ship within 3 days." vs "Orders ship within 5 days." -> conflict true; "Admins may export 5 reports per day." vs "Guests may export 1 report per day." -> conflict false because different actors). Never reuse sample-document text. Keep schema `{conflict: bool, reason: <=30 words}`. Bump PROMPT_VERSION as above. Add tests that the real messages contain the example and keep braces intact.

## 3. Tuning tool (backend/tools/tune.py), runs IN-PROCESS, no server
- Imports the app modules directly (parser -> windows -> analyze with the real OllamaProvider), so editing code afterwards cannot disturb a running tune. Do not start or call the dev server.
- Usage: `backend\.venv\Scripts\python backend\tools\tune.py [--doc path] [--model name] [--configs "1000:3,1000:5,1500:4,2800:5"] [--pairs] [--show-titles] [--timeout-s 2400]`. Default doc: backend/tests/fixtures/CampusBook-SRS-sample.docx. Config format is `window_chars:max_findings`.
- For each config, with the cache disabled: run the window pass only (pairs only when `--pairs`), and print one summary line: config, windows, seconds, model findings, dropped_invalid, windows_failed, distinct blocks cited, how many duplicate a rule finding (same block and category family), how many are novel, and whether the model cited each target block E-022 and E-026 (these are "model-only targets" from docs/CampusBook-SRS-answer-key.md: rules cannot catch them). Add the target list as a constant with a comment pointing to the answer key.
- With `--show-titles` print per novel finding: excerpt ID, category, severity, title (model-written, short). Without it print only counts and IDs. Never print evidence or document text.
- With `--pairs` also print for each candidate pair: the two excerpt IDs and the model verdict (conflict true/false) and seconds.
- Write a JSON results file `backend/tools/out/tune-<timestamp>.json` (git-ignored) with the same data, and a final ranking line: configs sorted by (targets hit desc, novel findings desc, seconds asc).
- Honor the global timeout; on Ctrl+C print what was collected so far. Exit non-zero if the provider is unreachable, with a clear message.
- Add `npm run tune` (PowerShell-friendly) that runs it with defaults.

## 4. Tests (mock provider; no real model)
Config plumbing (env -> windows size, max findings in prompt text, schema maxItems and validator), cache key changes when window size or max findings change, window packing at 1000/1500/2800 on a synthetic long document, `maxItems` enforcement (extra findings dropped and counted), tune.py scoring helpers (target hit detection, duplicate-vs-novel classification, ranking, JSON output, timeout/Ctrl+C path with a fake provider), pair-judge prompt content test, settings endpoint.

## 5. Finish
Run ruff, backend pytest -q, frontend tests and build; report real counts. Update README with the tuning steps. Commit on phase-4-llm. Final reply: changed files, results, table scenario -> test function (no MISSING), and the exact command I should run for tuning.
