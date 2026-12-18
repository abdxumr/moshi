"""Document upload and extraction preview API."""

from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Request, UploadFile

from app.intake.storage import temporary_upload
from app.intake.validation import read_limited, validate_extension, validate_signature
from app.parsers.docx import parse_docx
from app.parsers.pdf import parse_pdf
from app.parsers.text import parse_text

router = APIRouter(prefix="/api")


@router.post("/documents/preview")
async def preview_document(request: Request, file: Annotated[UploadFile, File()]) -> dict:
    settings = request.app.state.settings
    extension = validate_extension(file.filename)
    with temporary_upload(extension) as path:
        await read_limited(file, path, settings.max_upload_bytes)
        validate_signature(path, extension)
        try:
            data = path.read_bytes()
            if extension == ".docx":
                document = parse_docx(data, settings.max_text_chars)
            elif extension == ".pdf":
                document = parse_pdf(data, settings.max_pdf_pages, settings.max_text_chars)
            else:
                document = parse_text(data, settings.max_text_chars)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except OSError as exc:
            raise HTTPException(status_code=422, detail="The uploaded file could not be read.") from exc
    return document.to_dict()
