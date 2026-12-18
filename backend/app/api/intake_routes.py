"""Intake and in-memory document store API."""
import os
import re
import shutil
import stat
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import mkdtemp
from threading import RLock
from typing import Annotated
from uuid import uuid4

import httpx
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from app.analysis.rules import analyze
from app.intake.validation import read_limited, validate_extension, validate_signature
from app.jobs.runner import runner
from app.parsers.docx import parse_docx
from app.parsers.pdf import parse_pdf
from app.parsers.text import parse_text
from app.providers.base import ProviderError

router = APIRouter(prefix="/api")
_docs: dict[str, dict] = {}; _lock = RLock()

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
        with _lock: _docs[doc_id] = {"document": doc.to_dict(), "directory": directory, "created": datetime.now(UTC).timestamp(), "analysis": None, "jobs": []}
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
        return {"job_id":job_id}
    if payload.get("mode") != "fast": raise HTTPException(422, "Mode must be fast or full.")
    with _lock: value = _docs.get(document_id)
    if not value: raise HTTPException(404, "Document not found or expired.")
    from app.parsers.models import NormalizedDocument
    result = analyze(NormalizedDocument.model_validate(value["document"]))
    data = result.model_dump()
    with _lock: value["analysis"] = data
    return data


@router.get("/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    result=runner.get(job_id)
    if result is None: raise HTTPException(404,"Job not found or expired.")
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
