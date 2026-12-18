import json
from copy import deepcopy

import pytest

from app.api.intake_routes import _docs
from app.review.store import applicable, approved_changes, fingerprint, sync_review


def upload_review_doc(make_client):
    import httpx

    client = make_client(lambda request: httpx.Response(200, json={"models": []}))
    response = client.post("/api/documents", files={"file": ("spec.txt", b"The system shall retain the account name.", "text/plain")}, data={"document_type": "SRS"})
    assert response.status_code == 200
    document = response.json()
    block = document["blocks"][0]
    finding = {"id": "F-001", "source": "rule", "rule_id": "R001", "title": "Review item", "category": "incompleteness", "severity": "medium", "location": {"section_path": block["section_path"], "excerpt_id": block["id"]}, "related_excerpt_ids": [], "evidence": "retain the account name", "issue": "An item needs review.", "impact": "It could be unclear.", "question": "What should apply?", "proposal": {"action": "replace", "text": "The system shall retain the account name."}, "confidence": 0.8}
    _docs[document["document_id"]]["analysis"] = {"findings": [finding], "stats": {"by_severity": {}}}
    return client, document, finding


@pytest.fixture
def review_doc(make_client):
    client, document, finding = upload_review_doc(make_client)
    yield client, document, finding
    client.delete(f"/api/documents/{document['document_id']}")


def test_new_analysis_findings_are_pending_after_every_terminal_job_state(review_doc):
    client, doc, finding = review_doc
    value = _docs[doc["document_id"]]
    for index, state in enumerate(("done", "cancelled", "failed")):
        job_id = f"terminal-{index}"
        from app.jobs.runner import runner
        runner.jobs[job_id] = {"state": state, "findings": [dict(finding)], "progress": {}, "stats": {}}
        value["latest_job"] = job_id
        value["review_synced_for"] = None
        result = client.get(f"/api/documents/{doc['document_id']}/review").json()
        assert result["findings"][0]["decision"]["state"] == "pending"
        runner.jobs.pop(job_id)


def test_rejected_and_pending_findings_are_excluded_from_approved_changes(review_doc):
    client, doc, _ = review_doc
    initial = client.get(f"/api/documents/{doc['document_id']}/review").json()
    assert initial["summary"]["pending"] == 1
    assert approved_changes(_docs[doc["document_id"]]) == []
    client.patch(f"/api/documents/{doc['document_id']}/findings/F-001", json={"decision": "rejected"})
    session = _docs[doc["document_id"]]
    assert approved_changes(session) == []
    assert client.get(f"/api/documents/{doc['document_id']}/review").json()["summary"]["rejected"] == 1


def test_approved_uses_original_proposal_and_edit_preserves_original(review_doc):
    client, doc, finding = review_doc
    base = f"/api/documents/{doc['document_id']}/findings/F-001"
    client.patch(base, json={"decision": "approved"})
    changes = approved_changes(_docs[doc["document_id"]])
    assert changes[0]["after"] == finding["proposal"]["text"]
    client.patch(base, json={"decision": "approved", "edited": {"action": "insert_after", "text": "A clarifying sentence."}})
    decision = _docs[doc["document_id"]]["review"]["decisions"][fingerprint(finding)]
    assert decision["original_proposal"] == finding["proposal"]
    assert approved_changes(_docs[doc["document_id"]])[0]["after"] == "A clarifying sentence."


def test_returning_to_pending_keeps_the_saved_edit(review_doc):
    client, doc, _ = review_doc
    base = f"/api/documents/{doc['document_id']}/findings/F-001"
    client.get(f"/api/documents/{doc['document_id']}/review")
    client.patch(base, json={"decision": "approved", "edited": {"action": "replace", "text": "Keep this edit."}})
    client.patch(base, json={"decision": "pending"})
    result = client.get(f"/api/documents/{doc['document_id']}/review").json()
    assert result["findings"][0]["decision"]["state"] == "pending"
    assert result["findings"][0]["decision"]["edited"]["text"] == "Keep this edit."


@pytest.mark.parametrize("edited", [{"action": "replace", "text": ""}, {"action": "replace", "text": "x" * 2001}, {"action": "bad", "text": "x"}])
def test_edit_validation_rejects_invalid_edits(review_doc, edited):
    client, doc, _ = review_doc
    response = client.patch(f"/api/documents/{doc['document_id']}/findings/F-001", json={"decision": "approved", "edited": edited})
    assert response.status_code == 422


def test_applicability_rejects_table_rows(review_doc):
    _, _, finding = review_doc
    decision = {"original_proposal": finding["proposal"], "edited": None}
    ok, reason = applicable(finding, decision, {finding["location"]["excerpt_id"]: {"kind": "table_row", "source_index": 1}})
    assert not ok and "table rows" in reason


def test_applicability_rejects_no_change(review_doc):
    _, _, finding = review_doc
    decision = {"original_proposal": {"action": "no_change", "text": ""}, "edited": None}
    ok, reason = applicable(finding, decision, {finding["location"]["excerpt_id"]: {"kind": "paragraph", "source_index": 1}})
    assert not ok and reason


def test_applicability_rejects_missing_source_index(review_doc):
    _, _, finding = review_doc
    decision = {"original_proposal": finding["proposal"], "edited": None}
    ok, reason = applicable(finding, decision, {finding["location"]["excerpt_id"]: {"kind": "paragraph", "source_index": None}})
    assert not ok and reason


def test_applicability_rejects_deleted_block(review_doc):
    _, _, finding = review_doc
    ok, reason = applicable(finding, {"original_proposal": finding["proposal"], "edited": None}, {})
    assert not ok and "no longer exists" in reason


def test_applicable_paragraph_change_is_available(review_doc):
    _, _, finding = review_doc
    ok, reason = applicable(finding, {"original_proposal": finding["proposal"], "edited": None}, {finding["location"]["excerpt_id"]: {"kind": "paragraph", "source_index": 0}})
    assert ok and reason is None


def test_bulk_empty_list_is_rejected(review_doc):
    client, doc, _ = review_doc
    assert client.post(f"/api/documents/{doc['document_id']}/findings/bulk", json={"ids": [], "decision": "approved"}).status_code == 422


def test_bulk_unknown_id_is_atomic(review_doc):
    client, doc, _ = review_doc
    url = f"/api/documents/{doc['document_id']}/findings/bulk"
    assert client.post(url, json={"ids": ["F-001", "F-999"], "decision": "approved"}).status_code == 422
    assert client.get(f"/api/documents/{doc['document_id']}/review").json()["summary"]["pending"] == 1


def test_bulk_valid_ids_update_all_and_cap_at_two_hundred(review_doc):
    client, doc, finding = review_doc
    value = _docs[doc["document_id"]]
    value["analysis"]["findings"] = [dict(finding, id=f"F-{i:03d}") for i in range(1, 202)]
    url = f"/api/documents/{doc['document_id']}/findings/bulk"
    assert client.post(url, json={"ids": [f"F-{i:03d}" for i in range(1, 202)], "decision": "approved"}).status_code == 422
    assert client.post(url, json={"ids": [f"F-{i:03d}" for i in range(1, 4)], "decision": "approved"}).json() == {"updated": 3}


def test_decisions_return_conflict_while_full_job_is_running(review_doc):
    client, doc, finding = review_doc
    from app.jobs.runner import runner
    runner.jobs["currently-running"] = {"state": "running", "findings": [finding], "progress": {}, "stats": {}}
    _docs[doc["document_id"]]["latest_job"] = "currently-running"
    response = client.patch(f"/api/documents/{doc['document_id']}/findings/F-001", json={"decision": "approved"})
    assert response.status_code == 409
    runner.jobs.pop("currently-running")


def test_reanalysis_carries_matching_decision_and_drops_changed_finding():
    previous = {"review": {}}
    original = {"id": "F-001", "source": "rule", "rule_id": "R1", "location": {"excerpt_id": "E-1"}, "evidence": "same text", "proposal": {"action": "no_change", "text": ""}}
    review = sync_review(previous, [original])
    review["decisions"][fingerprint(original)]["state"] = "approved"
    review["decisions"][fingerprint(original)]["edited"] = {"action": "replace", "text": "edited"}
    carried = sync_review(previous, [dict(original, id="F-099")])
    assert carried["decisions"][fingerprint(original)]["edited"]["text"] == "edited"
    assert carried["report"] == {"carried": 1, "dropped": 0, "new": 0}
    changed = sync_review(previous, [dict(original, id="F-002", evidence="different")])
    assert changed["decisions"][fingerprint(dict(original, evidence="different"))]["state"] == "pending"
    assert changed["report"] == {"carried": 0, "dropped": 1, "new": 1}


def test_review_response_reports_reanalysis_carry_over_counts(review_doc):
    client, doc, _finding = review_doc
    url = f"/api/documents/{doc['document_id']}/review"
    decision_url = f"/api/documents/{doc['document_id']}/findings/F-001"
    client.get(url)
    client.patch(decision_url, json={"decision": "approved", "edited": {"action": "replace", "text": "Carried edit."}})
    session = _docs[doc["document_id"]]
    session["analysis_revision"] += 1
    same = client.get(url).json()
    assert same["carry_over"] == {"carried": 1, "dropped": 0, "new": 0}
    assert same["findings"][0]["decision"]["edited"]["text"] == "Carried edit."
    session["analysis"]["findings"][0]["evidence"] = "different evidence"
    session["analysis_revision"] += 1
    changed = client.get(url).json()
    assert changed["carry_over"] == {"carried": 0, "dropped": 1, "new": 1}
    assert changed["findings"][0]["decision"]["state"] == "pending"


def test_preview_orders_changes_and_lists_non_applicable_separately(review_doc):
    client, doc, finding = review_doc
    value = _docs[doc["document_id"]]
    second = dict(finding, id="F-002", evidence="shall retain", proposal={"action": "insert_after", "text": "Extra paragraph."})
    value["analysis"]["findings"].append(second)
    client.get(f"/api/documents/{doc['document_id']}/review")
    client.patch(f"/api/documents/{doc['document_id']}/findings/F-001", json={"decision": "approved"})
    client.patch(f"/api/documents/{doc['document_id']}/findings/F-002", json={"decision": "approved", "edited": {"action": "insert_after", "text": "Extra paragraph."}})
    value["document"]["blocks"][0]["kind"] = "table_row"
    preview = client.get(f"/api/documents/{doc['document_id']}/review/preview").json()
    assert preview["changes"] == []
    assert len(preview["not_applicable"]) == 2


def test_decisions_leave_uploaded_bytes_and_normalized_document_unchanged(review_doc):
    client, doc, _ = review_doc
    value = _docs[doc["document_id"]]
    source_before = (value["directory"] / "source.txt").read_bytes()
    document_before = deepcopy(value["document"])
    normalized_before = json.dumps(value["document"], sort_keys=True, separators=(",", ":")).encode()
    client.get(f"/api/documents/{doc['document_id']}/review")
    for state in ("approved", "rejected", "pending"):
        client.patch(f"/api/documents/{doc['document_id']}/findings/F-001", json={"decision": state})
    client.post(f"/api/documents/{doc['document_id']}/findings/bulk", json={"ids": ["F-001"], "decision": "approved"})
    assert (value["directory"] / "source.txt").read_bytes() == source_before
    assert value["document"] == document_before
    assert json.dumps(value["document"], sort_keys=True, separators=(",", ":")).encode() == normalized_before
    assert client.get(f"/api/documents/{doc['document_id']}").json() == document_before


def test_deleting_document_removes_its_review_decisions(review_doc):
    client, doc, _ = review_doc
    client.get(f"/api/documents/{doc['document_id']}/review")
    client.patch(f"/api/documents/{doc['document_id']}/findings/F-001", json={"decision": "approved"})
    assert doc["document_id"] in _docs
    assert client.delete(f"/api/documents/{doc['document_id']}").status_code == 204
    assert doc["document_id"] not in _docs


def test_review_endpoints_return_not_found_for_unknown_document_or_finding(review_doc):
    client, doc, _ = review_doc
    assert client.get("/api/documents/unknown/review").status_code == 404
    assert client.patch(f"/api/documents/{doc['document_id']}/findings/F-999", json={"decision": "approved"}).status_code == 404


def test_bulk_unknown_ids_and_empty_ids_do_not_modify_decisions(review_doc):
    client, doc, _ = review_doc
    base = f"/api/documents/{doc['document_id']}/findings/bulk"
    client.get(f"/api/documents/{doc['document_id']}/review")
    assert client.post(base, json={"ids": ["F-999"], "decision": "approved"}).status_code == 422
    assert _docs[doc["document_id"]]["review"]["report"]["new"] == 1


def test_effective_proposal_text_is_taken_from_user_edit(review_doc):
    client, doc, _ = review_doc
    client.get(f"/api/documents/{doc['document_id']}/review")
    client.patch(f"/api/documents/{doc['document_id']}/findings/F-001", json={"decision": "approved", "edited": {"action": "replace", "text": "Edited text."}})
    result = client.get(f"/api/documents/{doc['document_id']}/review").json()
    assert result["findings"][0]["effective_proposal"]["text"] == "Edited text."


def test_preview_marks_insert_after_as_addition_and_returns_document_order(review_doc):
    client, doc, finding = review_doc
    value = _docs[doc["document_id"]]
    extra = deepcopy(finding); extra.update(id="F-002", evidence="the account name", proposal={"action": "insert_after", "text": "Add this line."})
    value["analysis"]["findings"].append(extra)
    # Give the second block a later source position and distinct citation.
    block = deepcopy(value["document"]["blocks"][0]); block.update(id="E-002", source_index=-1, text="Another paragraph with a second citation.")
    value["document"]["blocks"].append(block)
    extra["location"]["excerpt_id"] = "E-002"; extra["evidence"] = "second citation"
    client.get(f"/api/documents/{doc['document_id']}/review")
    client.patch(f"/api/documents/{doc['document_id']}/findings/F-001", json={"decision": "approved"})
    client.patch(f"/api/documents/{doc['document_id']}/findings/F-002", json={"decision": "approved", "edited": {"action": "insert_after", "text": "Add this line."}})
    preview = client.get(f"/api/documents/{doc['document_id']}/review/preview").json()
    assert [change["finding_id"] for change in preview["changes"]] == ["F-002", "F-001"]
    assert preview["changes"][0]["action"] == "insert_after"
    assert preview["changes"][0]["after"] == "Add this line."
    assert preview["changes"][0]["before"] == "Another paragraph with a second citation."

