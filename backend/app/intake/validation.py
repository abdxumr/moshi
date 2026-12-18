"""Upload type, signature, and size validation."""

from pathlib import Path
from zipfile import BadZipFile, ZipFile

from fastapi import HTTPException, UploadFile

ALLOWED_EXTENSIONS = {".docx", ".pdf", ".md", ".txt"}
CHUNK_SIZE = 64 * 1024
DOCX_MEMBERS = {"[Content_Types].xml", "word/document.xml"}
MAX_DOCX_EXPANDED_BYTES = 16 * 1024 * 1024


def validate_extension(filename: str | None) -> str:
    extension = Path(filename or "").suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Supported formats are DOCX, PDF, Markdown, and TXT.")
    return extension


async def read_limited(upload: UploadFile, destination: Path, max_bytes: int) -> int:
    total = 0
    with destination.open("wb") as output:
        while chunk := await upload.read(CHUNK_SIZE):
            total += len(chunk)
            if total > max_bytes:
                raise HTTPException(status_code=413, detail="Upload exceeds the configured size limit.")
            output.write(chunk)
    return total


def validate_signature(path: Path, extension: str) -> None:
    with path.open("rb") as source:
        signature = source.read(8)
    if extension == ".pdf":
        valid = signature.startswith(b"%PDF-")
    elif extension == ".docx":
        try:
            with ZipFile(path) as archive:
                names = set(archive.namelist())
                valid = signature.startswith(b"PK") and DOCX_MEMBERS.issubset(names)
                if valid:
                    expanded_size = sum(entry.file_size for entry in archive.infolist())
                    valid = expanded_size <= MAX_DOCX_EXPANDED_BYTES and archive.testzip() is None
        except BadZipFile:
            valid = False
    else:
        try:
            path.read_bytes().decode("utf-8-sig")
            valid = True
        except UnicodeDecodeError:
            try:
                path.read_bytes().decode("cp1252")
                valid = True
            except UnicodeDecodeError:
                valid = False
    if not valid:
        raise HTTPException(status_code=415, detail="File contents do not match the selected file type.")
