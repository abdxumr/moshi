# Moshi: Requirements Document Review Agent

Moshi reads a requirements document (SRS, PRD or Vision document), finds problems in it, proposes changes, waits for a human to approve each one, and then exports a **new revised copy**. Your original file is never modified.

It is open source, uses no paid APIs, and runs entirely on your own computer with a small local model (Ollama, `qwen3:4b`).

---

## 1. What Moshi finds

| Problem type | Examples |
|---|---|
| Ambiguity | vague words such as "fast", "user-friendly", "as soon as possible", "and/or", "etc." |
| Incompleteness | "TBD" and other placeholders, empty sections, gaps in requirement numbering (FR-8 missing) |
| Contradictions | the same value stated two ways (password 8 vs 12 characters, 2 vs 4 hours, 30 vs 60 minutes) |
| Untestable statements | requirements with no measurable condition |
| Inconsistent terms | "user", "customer" and "client" used for the same thing |
| Risks | undefined acronyms, undocumented sensitive data (PII), weak modal verbs ("should" instead of "shall") |
| Suspicious text | lines that try to instruct the AI ("ignore all previous instructions") are flagged, never obeyed |

## 2. How it works

1. **Upload** a `.docx`, `.pdf`, `.md` or `.txt` file.
2. Moshi splits it into numbered blocks (E-001, E-002, ...) and shows an extraction preview.
3. **Analyze**:
   - **Fast mode**: ten rule checks (R001 to R010), results in seconds. These are the reliable findings.
   - **Full mode**: adds the local AI model, which reads the document in small windows and compares suspicious pairs of statements. This is slower (several minutes on a laptop CPU) and its findings are labelled **"model suggestion, verify"** because a 4B model can be wrong.
4. **Review** every finding. Each one starts as *pending*:
   - **Approve** to accept it.
   - **Reject** to discard it.
   - **Edit** to change the proposed text before approving.
   - Leave it untouched and it stays *pending*.
5. **Export** a new set of files. Only approved changes are used.

## 3. Safety rules (always on)

- Your uploaded file is never overwritten. Exports always have new names.
- **Nothing is applied without your approval.** Pending and rejected items never reach any output.
- The text of your document is treated as untrusted data. The AI model has no tools and cannot take actions.
- Every finding must quote evidence that exists word-for-word in the cited block; otherwise it is dropped.
- The AI never decides page or section numbers; Moshi works them out itself.
- Moshi does not invent requirements, numbers or page numbers.
- Document text is never written to logs.
- The server listens only on `127.0.0.1` (your own machine).

## 4. Requirements

- Windows, macOS or Linux (developed on a Windows laptop with 8 GB RAM, CPU only)
- Node.js (current LTS)
- Python 3.12 or 3.13
- [Ollama](https://ollama.com) with the model: `ollama pull qwen3:4b` (needed for Full mode only)
- Optional: LibreOffice, to export a PDF of the revised document

## 5. Install and run

```powershell
git clone https://github.com/abdxumr/moshi.git
cd moshi
npm.cmd run setup     # creates the Python venv, installs backend and frontend
npm.cmd run dev       # starts backend and frontend
```

Open **http://localhost:5173** in your browser. (On macOS/Linux use `npm` instead of `npm.cmd`.)

For Full mode, make sure Ollama is running (`ollama serve`, or the Ollama app) before you start an analysis.

## 6. Using the app

1. Click upload and choose your document. Limits: 30 pages, 2 MB, 150,000 characters.
2. Check the extraction preview. Each block shows its ID and section.
3. Choose **Fast** or **Full** and start the analysis. You can cancel a running analysis.
4. In the Findings panel, filter by status, severity, category or rule. Click a block ID such as E-007 to see its source text.
5. For each finding, click **Approve**, **Reject** or **Edit**. Select several cards and use **Approve selected** or **Reject selected** for bulk actions.
6. Open the export panel, check the counts (approved, rejected, pending), choose the formats and confirm.
7. Download your files.

### Types of proposed change

- **Replace**: rewrites the text of the cited paragraph.
- **Insert after**: adds a new paragraph directly below the cited one.
- **Question only**: no text change; the question is recorded for the document owner.

Rule findings are questions by default. Moshi will not make up replacement text, so the reviewer supplies the wording when a change is wanted.

## 7. What you get when you export

| File | Content |
|---|---|
| `<name>.moshi-report.md` | Summary counts, findings grouped by severity, what was applied and not applied, what is still pending, and a limitations note |
| `<name>.moshi-findings.json` | Every finding with its decision, for other tools. Schema at `/api/schema/findings` |
| `<name>.moshi-revised.docx` (or `.md` / `.txt`) | A copy of your document with approved changes applied, optionally highlighted in yellow, plus a **Moshi change log** at the end |
| optional PDF | Made through LibreOffice if installed |

Changes Moshi cannot apply safely are listed in an appendix instead of being guessed: table rows, paragraphs containing tracked changes or comments, text boxes, two edits to the same paragraph, and paragraphs whose text no longer matches. A PDF input produces a labelled reconstruction in Markdown, not a layout-preserving copy.

## 8. Known limits

- The local 4B model is a suggestion layer. In testing, only a small share of its findings added real value, and some were false claims ("not defined" for something that was defined). Always check them.
- Full mode is slow on a CPU-only machine.
- Scanned PDFs (images) are not supported; there is no OCR.
- Contradiction detection compares only candidate pairs found by rules, not every statement.
- Documents above the upload limits are rejected.

## 9. Project layout

```
backend/    FastAPI service: parsers, rules, model passes, review store, exports
frontend/   React + TypeScript + Vite interface
docs/       Blueprint, phase prompts, sample answer key
AGENTS.md   Rules the coding agent must follow
```

Sample test document: `backend/tests/fixtures/CampusBook-SRS-sample.docx`. Its planted defects are listed in `docs/CampusBook-SRS-answer-key.md`.

## 10. Development

```powershell
npm.cmd run smoke     # end-to-end check against a running dev server
npm.cmd run tune      # compare window sizes for Full mode
backend\.venv\Scripts\python -m pytest backend -q
backend\.venv\Scripts\python -m ruff check backend
cd frontend; npm.cmd test; npm.cmd run build
```

Settings (environment variables): `MOSHI_WINDOW_CHARS` (default 1000) and `MOSHI_MAX_FINDINGS_PER_WINDOW` (default 3).

## 11. Built with

FastAPI, Pydantic, python-docx, pypdf, React, Vite, Vitest, pytest, Ollama and Qwen3 4B. Built in phases with an AI coding agent, with every phase tested and reviewed.
