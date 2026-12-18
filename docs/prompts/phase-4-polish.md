# Phase 4 polish (prompt v3, noise filters, pytest temp dir) and merge into phase-5-review

Read AGENTS.md first. Do not ask questions; state assumptions. Use backend\.venv and npm.cmd. No new dependencies. No real model calls (sandbox cannot reach Ollama). Real-model tuning on the CampusBook sample showed the 4B model produces duplicates of the rule-based conflict findings and false "missing/not defined" claims, so these fixes target precision.

## Part A: on branch phase-4-llm (`git switch phase-4-llm` first)

1. **Prompt v3.** Set `PROMPT_VERSION = "3"` (it is still "2"). In the window system prompt add two rules: (a) "Do not report conflicts between different statements; a separate check handles that." (b) "Never say something is missing, undefined or not specified if the evidence you quote already states it; check the quote first." Do not use str.format on prompt text (literal JSON braces); keep the `.replace` approach. The cache key already includes PROMPT_VERSION.
2. **Post-filter `dropped_contradicted`.** Drop an LLM finding when its evidence quote contains a number with a unit (e.g. "60 minutes", "1 year") AND its title or issue says the same thing is "not defined", "not specified", "missing" or "not stated". Count them in job stats as `dropped_contradicted` (counts only, never text) and show the count in the done summary in the UI next to "discarded".
3. **Conflict dedupe.** If an LLM finding cites a block that belongs to a candidate conflict pair that already has an R008 finding, AND its title/issue mentions conflict/inconsistent/differs/contradict, merge it into the R008 finding (`also_found_by: ["llm"]`, keep the model's note in `model_note`) and do not keep a second finding.
4. **Confidence cap.** All LLM-sourced findings get confidence capped at 0.6 (after the existing computation). Rule findings are unchanged except the existing +0.1 bump when also found by the model (cap 0.95).
5. **Label.** In the findings UI, model findings show a small "model suggestion, verify" tag next to the source badge.
6. **pytest temp dir.** Add to the backend pytest config (pyproject.toml) `addopts = "--basetemp=.pytest_tmp -p no:cacheprovider"` with the temp folder under `backend/` and git-ignored (add `.pytest_tmp/` and any pytest cache dirs to .gitignore), so tests no longer depend on `C:\Users\<user>\AppData\Local\Temp\pytest-of-<user>` (which fails with PermissionError when a different Windows user created it). Make sure the path is resolved relative to the backend folder regardless of where pytest is started from. Verify with `backend\.venv\Scripts\python -m pytest backend -q`.
7. **Tests (mock provider only), one scenario per function:** the real system message contains both new rules with braces intact; PROMPT_VERSION is "3" and changes the cache key; post-filter drops a "not defined" claim whose quote has a number+unit and keeps one without; counts appear in stats; conflict dedupe merges into the R008 finding and leaves exactly one finding; a mention-less LLM finding on a pair block is kept; confidence cap 0.6; UI tag renders (Vitest).
8. Run ruff, backend pytest -q, frontend tests and build; report counts. Commit on phase-4-llm ("Prompt v3, precision filters, repo-local pytest tmp").

## Part B: merge into phase-5-review

1. `git switch phase-5-review` then `git merge phase-4-llm`. Resolve any conflicts carefully (intake_routes.py, runner.py and FindingsPanel.tsx were touched by both). Keep both sides' behavior; do not drop Phase 5 review features.
2. Run ruff, backend pytest -q, frontend tests and build again on phase-5-review; report counts. Commit the merge. Also `git add docs/prompts` and commit the prompt files.
3. Final reply: changed files, results for both branches, the scenario -> test table with no MISSING rows, any conflict you resolved and how.
