"""Schema for the user-facing findings export."""
from typing import Literal

from pydantic import BaseModel


class ExportFindings(BaseModel):
    schema_version: Literal["1.0"]
    document: dict
    analysis: dict
    findings: list[dict]
    changes: list[dict]
