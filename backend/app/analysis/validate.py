"""Strict model output parsing and evidence verification."""
import difflib
import re
from typing import Literal

from pydantic import BaseModel, Field

from app.analysis.models import Category, Severity


class Proposal(BaseModel):
    action: Literal["replace", "insert_after", "no_change"]
    text: str = ""


class ModelFinding(BaseModel):
    category: Category
    severity: Severity
    title: str
    excerpt_id: str
    evidence: str
    issue: str
    impact: str
    question: str
    proposal: Proposal
    assumptions: list[str] = Field(default_factory=list)


class FindingList(BaseModel):
    findings: list[ModelFinding] = Field(max_length=3)


SCHEMA = FindingList.model_json_schema()


def clean_json(content: str) -> str:
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
    return re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.IGNORECASE)


def parse_findings(payload: dict, blocks: dict[str, object]) -> tuple[list[ModelFinding], int]:
    model = FindingList.model_validate(payload)
    valid, dropped = [], 0
    for finding in model.findings:
        block = blocks.get(finding.excerpt_id)
        if block is None:
            dropped += 1; continue
        text = block.text
        norm = lambda s: " ".join(s.split())
        evidence = finding.evidence
        if norm(evidence) not in norm(text):
            repaired = None
            words = evidence.split()
            for span_size in range(max(1, len(words)-1), len(words)+2):
                for i in range(max(0, len(text.split())-span_size+1)):
                    span = " ".join(text.split()[i:i+span_size])
                    if difflib.SequenceMatcher(None, norm(evidence).lower(), norm(span).lower()).ratio() >= .92:
                        repaired = span; break
                if repaired: break
            if not repaired:
                dropped += 1; continue
            finding.evidence = repaired
        p = finding.proposal
        numbers = set(re.findall(r"\d+(?:\.\d+)?", text))
        proposed_numbers = set(re.findall(r"\d+(?:\.\d+)?", p.text))
        if (p.action in {"replace", "insert_after"} and not p.text.strip()) or len(p.text) > 500 or not proposed_numbers.issubset(numbers):
            finding.proposal = Proposal(action="no_change", text="")
        valid.append(finding)
    return valid, dropped
