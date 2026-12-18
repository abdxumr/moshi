"""Review decision schema kept apart from source document data."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class Proposal(BaseModel):
    action: Literal["replace", "insert_after", "no_change"]
    text: str = Field(max_length=2000)


class Decision(BaseModel):
    state: Literal["pending", "approved", "rejected"] = "pending"
    original_proposal: Proposal
    edited: Proposal | None = None
    decided_at: datetime | None = None
    decided_by: Literal["user"] | None = None
