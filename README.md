# Moshi

Moshi is a local-first assistant for reviewing SRS, PRD, and Vision documents. It is advisory: a person reviews and approves every proposed change.

## Windows setup

Install Node.js 20 or newer and Python 3.12 or 3.13. Python 3.15 is not the supported backend setup interpreter yet because availability of compatible wheels across the dependency tree can vary. The setup script prefers Python 3.13, then 3.12, through the Windows `py` launcher.

Install Ollama from [ollama.com](https://ollama.com/download), start it, then install the default model:

```powershell
ollama pull qwen3:4b
```

From the repository root, run:

```powershell
npm.cmd run setup
npm.cmd run dev
```

PowerShell may block the `npm.ps1` shim; use `npm.cmd` for npm commands. The setup creates `backend\.venv` with Python 3.13 or 3.12, installs backend development dependencies, and installs root and frontend npm dependencies. The backend binds only to `127.0.0.1:8000`; Vite binds to `127.0.0.1:5173` and proxies `/api` requests.

The status panel reports backend, Ollama, and model availability. It lists installed models in a dropdown. Configuration can be set with `OLLAMA_URL`, `MOSHI_MODEL`, `MOSHI_HOST` (must remain `127.0.0.1`), `MOSHI_PORT`, `MOSHI_NUM_CTX`, `MOSHI_NUM_PREDICT`, `MOSHI_TEMPERATURE`, `MOSHI_OLLAMA_CONNECT_TIMEOUT`, and `MOSHI_OLLAMA_READ_TIMEOUT`.

## 8 GB RAM guidance

- Use CPU-only inference expectations; integrated graphics are not required.
- Keep context at 4096 tokens and generated output at 600 tokens or fewer.
- Set Ollama to one parallel request and one loaded model: `OLLAMA_NUM_PARALLEL=1` and `OLLAMA_MAX_LOADED_MODELS=1`.
- The 4B model uses roughly 2.6 GB for weights plus cache. Close other memory-heavy applications before long model work.

## Current scope

Implemented: local health/model status, safe upload and extraction, deterministic Fast analysis, Full mode with validated Ollama findings, background progress and cancellation, plus per-finding review decisions and an approved changes preview. Decisions remain separate from the document; nothing is applied in this phase. Full mode is CPU intensive: expect roughly 15–40 minutes for a 20-page document on the target 8 GB machine. Choose a smaller section, close heavy apps, and use Fast mode when Ollama is unavailable. The first model call may take longer while weights load. Scanned PDFs are not OCR-processed. Export is not implemented yet.

To try Full mode, start Ollama and the backend/UI with `npm.cmd run dev`, upload a document, choose an installed model, optionally uncheck sections or contradiction checking, then select **Analyze (Full)**. Progress and findings update while it runs; Cancel stops the current model request when possible. For the real-model smoke run (not part of automated checks), use `npm.cmd run smoke` while the app is running. Set `MOSHI_SMOKE_TIMEOUT_S` to change its 2400-second overall timeout.

## Tuning model windows

With Ollama running locally and the default sample available, compare window and finding limits in-process (no backend server is needed) with `npm.cmd run tune`. Options include `--configs "1000:3,1000:5,1500:4,2800:5"`, `--pairs`, `--show-titles`, `--doc`, `--model`, and `--timeout-s 2400`. Results are written under `backend/tools/out/`. Real-model tuning on the sample favored smaller windows: the defaults are `MOSHI_WINDOW_CHARS=1000` and `MOSHI_MAX_FINDINGS_PER_WINDOW=3`. You can override both, along with `MOSHI_NUM_PREDICT`, through the environment.

## Development checks

```powershell
backend\.venv\Scripts\python -m pytest backend -q
backend\.venv\Scripts\python -m ruff check backend
npm.cmd --prefix frontend run test -- --run
npm.cmd --prefix frontend run build
```
