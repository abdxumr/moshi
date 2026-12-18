from typing import Literal

from pydantic import BaseModel, Field

Category = Literal["ambiguity", "incompleteness", "contradiction", "untestable", "risk", "terminology", "other"]
Severity = Literal["low", "medium", "high", "critical"]


class Finding(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    id: str
    source: Literal["rule"] = "rule"
    rule_id: str
    category: Category
    severity: Severity
    title: str
    location: dict
    related_excerpt_ids: list[str] = Field(default_factory=list)
    evidence: str
    issue: str
    impact: str
    question: str
    proposal: dict
    assumptions: list[str] = Field(default_factory=list)
    confidence: float
    status: Literal["pending"] = "pending"


class AnalysisResult(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    document_id: str
    document_type: str
    mode: Literal["fast"] = "fast"
    findings: list[Finding]
    stats: dict
