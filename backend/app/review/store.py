"""In-memory review decisions for one document analysis session."""

from copy import deepcopy
from datetime import UTC, datetime
from hashlib import sha256

from app.review.models import Decision


def fingerprint(finding: dict) -> str:
    """Return a stable identity for carrying decisions across re-analysis."""
    evidence = " ".join(finding.get("evidence", "").split())
    value = "\0".join((finding.get("source", ""), finding.get("rule_id", ""), finding.get("location", {}).get("excerpt_id", ""), evidence))
    return sha256(value.encode("utf-8")).hexdigest()


def effective_proposal(decision: dict) -> dict:
    return deepcopy(decision["edited"] or decision["original_proposal"])


def applicable(finding: dict, decision: dict, blocks: dict[str, dict]) -> tuple[bool, str | None]:
    block = blocks.get(finding.get("location", {}).get("excerpt_id"))
    if block is None:
        return False, "the cited block no longer exists"
    if block.get("kind") == "table_row":
        return False, "table rows are listed in the report, not edited automatically"
    if block.get("kind") not in {"heading", "paragraph", "list_item"}:
        return False, "this block type is not edited automatically"
    if block.get("source_index") is None:
        return False, "the source position is unknown"
    proposal = effective_proposal(decision)
    if proposal.get("action") == "no_change":
        return False, "the proposal does not change document text"
    if proposal.get("action") not in {"replace", "insert_after"} or not proposal.get("text", "").strip():
        return False, "the proposal has no applicable replacement text"
    return True, None


def sync_review(document: dict, findings: list[dict]) -> dict:
    """Finalize findings and carry decisions forward by stable fingerprint."""
    document["findings"] = findings
    review = document.setdefault("review", {"decisions": {}, "fingerprints": {}, "report": {"carried": 0, "dropped": 0, "new": 0}})
    review.setdefault("decisions", {})
    review.setdefault("fingerprints", {})
    review.setdefault("report", {"carried": 0, "dropped": 0, "new": 0})
    previous = review["decisions"]
    current: dict[str, dict] = {}
    fingerprints: dict[str, str] = {}
    carried = 0
    for finding in findings:
        key = fingerprint(finding)
        fingerprints[finding["id"]] = key
        if key in previous:
            current[key] = previous[key]
            carried += 1
        else:
            current[key] = Decision(original_proposal=deepcopy(finding.get("proposal", {"action": "no_change", "text": ""}))).model_dump(mode="json")
    dropped = len(set(previous) - set(current))
    review["decisions"] = current
    review["fingerprints"] = fingerprints
    review["report"] = {"carried": carried, "dropped": dropped, "new": len(current) - carried}
    return review


def decision_for(review: dict, finding: dict) -> dict:
    key = review["fingerprints"][finding["id"]]
    return review["decisions"][key]


def apply_decision(review: dict, finding: dict, state: str, edited: dict | None) -> dict:
    """Record a user decision without changing the source proposal."""
    decision = decision_for(review, finding)
    if edited is not None:
        decision["edited"] = deepcopy(edited)
    decision["state"] = state
    decision["decided_at"] = datetime.now(UTC).isoformat()
    decision["decided_by"] = "user"
    review["decisions"][review["fingerprints"][finding["id"]]] = Decision.model_validate(decision).model_dump(mode="json")
    return decision_for(review, finding)


def approved_changes(session: dict) -> list[dict]:
    """The ONLY way later phases may obtain changes: approved and applicable items only."""
    changes = []
    findings = session.get("findings", session.get("analysis", {}).get("findings", []))
    blocks = {block["id"]: block for block in session["document"]["blocks"]}
    review = session["review"]
    for finding in findings:
        decision = decision_for(review, finding)
        ok, _ = applicable(finding, decision, blocks)
        if decision["state"] == "approved" and ok:
            block = blocks[finding["location"]["excerpt_id"]]
            changes.append({"finding_id": finding["id"], "excerpt_id": block["id"], "source_index": block["source_index"], "action": effective_proposal(decision)["action"], "before": block["text"], "after": effective_proposal(decision)["text"]})
    return sorted(changes, key=lambda item: (item["source_index"], item["finding_id"]))
