"""Intake and in-memory document store API."""
import os
import re
import shutil
import stat
import subprocess
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import mkdtemp
from threading import RLock
from typing import Annotated
from uuid import uuid4

import httpx
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

from app.analysis.rules import analyze
from app.export.files import create_exports, pdf_available
from app.export.models import ExportFindings
from app.intake.validation import read_limited, validate_extension, validate_signature
from app.jobs.runner import runner
from app.parsers.docx import parse_docx
from app.parsers.pdf import parse_pdf
from app.parsers.text import parse_text
from app.providers.base import ProviderError
from app.review.store import (
    applicable,
    apply_decision,
    decision_for,
    effective_proposal,
    sync_review,
)

router = APIRouter(prefix="/api")
_docs: dict[str, dict] = {}; _lock = RLock()


class ExportRequest(BaseModel):
    formats: list[str] = Field(min_length=1)
    highlight: bool = True

    @field_validator("formats")
    @classmethod
    def valid_formats(cls, value):
        if any(item not in {"report", "json", "revised", "pdf"} for item in value):
            raise ValueError("formats may include report, json, revised, and pdf")
        return list(dict.fromkeys(value))


@router.get("/schema/findings")
def findings_schema():
    return ExportFindings.model_json_schema()


@router.get("/export/capabilities")
def export_capabilities():
    return {"pdf_available": pdf_available() is not None, "pdf_reason": None if pdf_available() else "LibreOffice is not installed; PDF export is unavailable."}


@router.post("/documents/{document_id}/export")
def export_document(document_id: str, payload: ExportRequest):
    with _lock:
        try:
            value, findings, finalized = _review_findings(document_id)
        except HTTPException as exc:
            if exc.status_code == 404 and document_id in _docs:
                raise HTTPException(409, "Export is available after findings are finalized.") from exc
            raise
        if not finalized:
            raise HTTPException(409, "Export is available after analysis reaches a terminal state.")
        if "pdf" in payload.formats and not pdf_available():
            raise HTTPException(422, "LibreOffice is not installed; PDF export is unavailable.")
        session = {**value, "findings": findings, "analysis": value.get("analysis") or {"stats": {}}, "review": value["review"]}
        if value.get("latest_job"):
            job = runner.get(value["latest_job"])
            if job:
                session["model"] = job.get("model")
                session["mode"] = "full"
                session["analysis"] = {"stats": job.get("stats", {})}
        elif value.get("analysis"):
            session["mode"] = value["analysis"].get("mode", "fast")
        exports_dir = value["directory"] / "exports"
        source_path = value["directory"] / f"source.{value['document']['file_type']}"
        try:
            return create_exports(session, source_path, exports_dir, payload.formats, payload.highlight, session.get("model"))
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            raise HTTPException(422, "Could not generate exports safely.") from exc


@router.get("/documents/{document_id}/exports")
def list_exports(document_id: str):
    with _lock:
        value = _docs.get(document_id)
        if not value: raise HTTPException(404, "Document not found or expired.")
        folder = value["directory"] / "exports"
        return {"files": [{"name": file.name, "bytes": file.stat().st_size} for file in sorted(folder.iterdir()) if file.is_file()] if folder.is_dir() else {"files": []}}


@router.get("/documents/{document_id}/exports/{name}")
def download_export(document_id: str, name: str):
    if ".." in name or "/" in name or "\\" in name or Path(name).name != name:
        raise HTTPException(404, "Export not found.")
    with _lock:
        value = _docs.get(document_id)
        if not value: raise HTTPException(404, "Document not found or expired.")
        path = value["directory"] / "exports" / name
        if not path.is_file(): raise HTTPException(404, "Export not found.")
        response = FileResponse(path, media_type={".md": "text/markdown; charset=utf-8", ".json": "application/json", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".txt": "text/plain; charset=utf-8", ".pdf": "application/pdf"}.get(path.suffix, "application/octet-stream"), filename=name)
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

def _remove_directory(directory: Path) -> None:
    def retry_writable(function, path, _error):
        os.chmod(path, stat.S_IWRITE)
        function(path)
    shutil.rmtree(directory, onerror=retry_writable)

def _cleanup(ttl: int) -> None:
    cutoff = datetime.now(UTC).timestamp() - ttl
    with _lock:
        for key, value in list(_docs.items()):
            if value["created"] < cutoff:
                for job_id in value.get("jobs", []):
                    runner.cancel(job_id)
                runner.cleanup_document(key)
                try: _remove_directory(value["directory"])
                except OSError: pass
                del _docs[key]

def cleanup_all_documents() -> None:
    with _lock:
        for value in _docs.values():
            try: _remove_directory(value["directory"])
            except OSError: pass
        _docs.clear()

@router.get("/limits")
def limits(request: Request) -> dict:
    s = request.app.state.settings
    return {"max_upload_bytes": s.max_upload_bytes, "max_pdf_pages": s.max_pdf_pages, "max_text_chars": s.max_text_chars}

@router.post("/documents")
async def upload_document(request: Request, file: Annotated[UploadFile, File()], document_type: Annotated[str, Form()] = "UNKNOWN") -> dict:
    settings = request.app.state.settings; _cleanup(settings.document_ttl_seconds)
    if document_type not in {"SRS", "PRD", "VISION", "UNKNOWN"}: raise HTTPException(422, "Unsupported document type.")
    extension = validate_extension(file.filename)
    doc_id = uuid4().hex
    directory = Path(mkdtemp(prefix=f"moshi-{doc_id}-"))
    path = directory / f"source{extension}"
    try:
        size = await read_limited(file, path, settings.max_upload_bytes)
        if not size: raise HTTPException(422, "The uploaded file is empty.")
        path.chmod(stat.S_IREAD)
        validate_signature(path, extension)
        data = path.read_bytes()
        if extension == ".docx": doc = parse_docx(data, settings.max_text_chars)
        elif extension == ".pdf": doc = parse_pdf(data, settings.max_pdf_pages, settings.max_text_chars)
        else: doc = parse_text(data, settings.max_text_chars, markdown=extension == ".md")
        doc.document_id = doc_id
        name = Path(file.filename or "document").name
        doc.display_name = re.sub(r"[^\w. -]", "_", name).strip(" .") or "document"
        doc.file_type = extension[1:]; doc.sha256 = sha256(data).hexdigest(); doc.document_type = document_type
        with _lock: _docs[doc_id] = {"document": doc.to_dict(), "directory": directory, "created": datetime.now(UTC).timestamp(), "analysis": None, "jobs": [], "latest_job": None, "review": {"decisions": {}, "fingerprints": {}, "report": {"carried": 0, "dropped": 0, "new": 0}}, "review_synced_for": None, "analysis_revision": 0}
        return doc.to_dict()
    except HTTPException:
        shutil.rmtree(directory, ignore_errors=True); raise
    except (ValueError, OSError) as exc:
        shutil.rmtree(directory, ignore_errors=True)
        raise HTTPException(422, detail=str(exc) or "The uploaded file could not be read.") from exc

@router.get("/documents/{document_id}")
def get_document(request: Request, document_id: str) -> dict:
    _cleanup(request.app.state.settings.document_ttl_seconds)
    with _lock: value = _docs.get(document_id)
    if not value: raise HTTPException(404, "Document not found or expired.")
    return value["document"]

@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: str) -> None:
    with _lock: value = _docs.pop(document_id, None)
    if not value: raise HTTPException(404, "Document not found or expired.")
    for job_id in value.get("jobs", []): runner.cancel(job_id)
    runner.cleanup_document(document_id)
    try: _remove_directory(value["directory"])
    except OSError: pass

@router.post("/documents/{document_id}/analyze")
def analyze_document(document_id: str, payload: dict, request: Request) -> dict:
    if payload.get("mode") == "full":
        with _lock: value = _docs.get(document_id)
        if not value: raise HTTPException(404, "Document not found or expired.")
        from dataclasses import replace

        from app.parsers.models import NormalizedDocument
        from app.providers.ollama import OllamaProvider
        settings=request.app.state.settings
        model=payload.get("model") or settings.model
        try:
            installed=request.app.state.provider.list_models()
        except (httpx.HTTPError, ValueError, ProviderError):
            raise HTTPException(503,"Ollama is unreachable; rule findings remain available.")
        if model not in installed: raise HTTPException(422,"The selected model is not installed.")
        provider=OllamaProvider(replace(settings,model=model),transport=request.app.state.provider.transport)
        try: job_id=runner.start(NormalizedDocument.model_validate(value["document"]),provider,model,payload.get("sections"),payload.get("pairs",True),settings)
        except RuntimeError as exc: raise HTTPException(409,str(exc)) from exc
        except ValueError as exc: raise HTTPException(422,str(exc)) from exc
        value["jobs"].append(job_id)
        value["latest_job"] = job_id
        return {"job_id":job_id}
    if payload.get("mode") != "fast": raise HTTPException(422, "Mode must be fast or full.")
    with _lock: value = _docs.get(document_id)
    if not value: raise HTTPException(404, "Document not found or expired.")
    if value.get("latest_job"):
        job = runner.get(value["latest_job"])
        if job and (job["state"] in {"queued", "running"} or not job.get("finalized", True)):
            raise HTTPException(409, "Analysis is still running.")
    from app.parsers.models import NormalizedDocument
    result = analyze(NormalizedDocument.model_validate(value["document"]))
    data = result.model_dump()
    with _lock:
        value["analysis"] = data
        value["latest_job"] = None
        value["analysis_revision"] += 1
    return data


@router.get("/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    result=runner.get(job_id)
    if result is None: raise HTTPException(404,"Job not found or expired.")
    if result["state"] == "cancelled" and not result.get("finalized", True):
        result["state"] = "running"
        result["cancelling"] = True
    return result


@router.delete("/jobs/{job_id}")
def cancel_job(job_id: str) -> dict:
    if not runner.cancel(job_id): raise HTTPException(404,"Job not found or expired.")
    return {"state":"cancelling"}

@router.get("/documents/{document_id}/findings")
def get_findings(document_id: str) -> dict:
    with _lock: value = _docs.get(document_id)
    if not value: raise HTTPException(404, "Document not found or expired.")
    if value["analysis"] is None: raise HTTPException(404, "Document has not been analyzed.")
    return value["analysis"]


class EditProposal(BaseModel):
    action: str
    text: str = Field(max_length=2000)

    @field_validator("action")
    @classmethod
    def valid_action(cls, value):
        if value not in {"replace", "insert_after", "no_change"}:
            raise ValueError("action must be replace, insert_after, or no_change")
        return value

    @field_validator("text")
    @classmethod
    def required_change_text(cls, value, info):
        if info.data.get("action") in {"replace", "insert_after"} and not value.strip():
            raise ValueError("replace and insert_after require non-empty text")
        return value


class DecisionPatch(BaseModel):
    decision: str
    edited: EditProposal | None = None

    @field_validator("decision")
    @classmethod
    def valid_decision(cls, value):
        if value not in {"pending", "approved", "rejected"}:
            raise ValueError("decision must be pending, approved, or rejected")
        return value


class BulkDecision(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=200)
    decision: str

    @field_validator("decision")
    @classmethod
    def valid_decision(cls, value):
        if value not in {"pending", "approved", "rejected"}:
            raise ValueError("decision must be pending, approved, or rejected")
        return value


def _review_findings(document_id: str):
    value = _docs.get(document_id)
    if not value:
        raise HTTPException(404, "Document not found or expired.")
    if value.get("latest_job"):
        job = runner.get(value["latest_job"])
        if job is None:
            raise HTTPException(404, "Analysis job not found or expired.")
        if job["state"] in {"queued", "running"} or not job.get("finalized", True):
            return value, job["findings"], False
        findings = job["findings"]
    elif value.get("analysis") is not None:
        findings = value["analysis"]["findings"]
    else:
        raise HTTPException(404, "Document has not been analyzed.")
    token = value.get("latest_job") or f"fast:{value['analysis_revision']}"
    if value.get("review_synced_for") != token:
        sync_review(value, findings)
        value["review_synced_for"] = token
    return value, findings, True


@router.get("/documents/{document_id}/review")
def get_review(document_id: str):
    with _lock:
        value, findings, finalized = _review_findings(document_id)
        if not finalized:
            # Findings are available while running, but decisions remain unavailable.
            return {"findings": findings, "summary": {"pending": 0, "approved": 0, "rejected": 0, "applicable_approved": 0}, "carry_over": value["review"]["report"], "running": True}
        blocks = {block["id"]: block for block in value["document"]["blocks"]}
        items = []
        for finding in findings:
            decision = decision_for(value["review"], finding)
            can_apply, reason = applicable(finding, decision, blocks)
            items.append({**finding, "decision": decision, "effective_proposal": effective_proposal(decision), "applicable": can_apply, "applicability_reason": reason})
        counts = {state: sum(item["decision"]["state"] == state for item in items) for state in ("pending", "approved", "rejected")}
        counts["applicable_approved"] = sum(item["decision"]["state"] == "approved" and item["applicable"] for item in items)
        return {"findings": items, "summary": counts, "carry_over": value["review"]["report"], "running": False}


@router.patch("/documents/{document_id}/findings/{finding_id}")
def patch_finding(document_id: str, finding_id: str, payload: DecisionPatch):
    with _lock:
        value, findings, finalized = _review_findings(document_id)
        if not finalized:
            raise HTTPException(409, "Decisions are available after analysis reaches a terminal state.")
        finding = next((item for item in findings if item["id"] == finding_id), None)
        if finding is None:
            raise HTTPException(404, "Finding not found.")
        edited = payload.edited.model_dump() if payload.edited is not None else None
        return {"decision": apply_decision(value["review"], finding, payload.decision, edited)}


@router.post("/documents/{document_id}/findings/bulk")
def bulk_findings(document_id: str, payload: BulkDecision):
    with _lock:
        value, findings, finalized = _review_findings(document_id)
        if not finalized:
            raise HTTPException(409, "Decisions are available after analysis reaches a terminal state.")
        by_id = {item["id"]: item for item in findings}
        if any(item not in by_id for item in payload.ids):
            raise HTTPException(422, "Every finding ID must exist; no decisions were changed.")
        for finding_id in payload.ids:
            apply_decision(value["review"], by_id[finding_id], payload.decision, None)
        return {"updated": len(payload.ids)}


@router.get("/documents/{document_id}/review/preview")
def get_review_preview(document_id: str):
    with _lock:
        value, findings, finalized = _review_findings(document_id)
        if not finalized:
            raise HTTPException(409, "Preview is available after analysis reaches a terminal state.")
        blocks = {block["id"]: block for block in value["document"]["blocks"]}
        changes, excluded = [], []
        for finding in findings:
            decision = decision_for(value["review"], finding)
            if decision["state"] != "approved":
                continue
            ok, reason = applicable(finding, decision, blocks)
            if not ok:
                excluded.append({"finding_id": finding["id"], "title": finding["title"], "reason": reason})
                continue
            block = blocks[finding["location"]["excerpt_id"]]
            proposal = effective_proposal(decision)
            changes.append({"finding_id": finding["id"], "excerpt_id": block["id"], "source_index": block["source_index"], "action": proposal["action"], "before": block["text"], "after": proposal["text"]})
        changes.sort(key=lambda item: (item["source_index"], item["finding_id"]))
        return {"changes": changes, "not_applicable": excluded}
