"""Manual real-Ollama smoke test. Never run as part of automated checks."""
import time

import httpx

BASE="http://127.0.0.1:8000"

with httpx.Client(timeout=30) as client:
    with open("backend/tests/fixtures/CampusBook-SRS-sample.docx","rb") as source:
        uploaded=client.post(BASE+"/api/documents",files={"file":("CampusBook-SRS-sample.docx",source)},data={"document_type":"SRS"})
    uploaded.raise_for_status(); document=uploaded.json(); started=time.time()
    response=client.post(f"{BASE}/api/documents/{document['document_id']}/analyze",json={"mode":"full","pairs":True});response.raise_for_status();job_id=response.json()["job_id"]
    while True:
        job=client.get(f"{BASE}/api/jobs/{job_id}").json()
        if job["state"] not in {"queued","running"}:break
        time.sleep(2)
    counts={"rule":0,"llm":0}
    for finding in job["findings"]:counts[finding["source"]]=counts.get(finding["source"],0)+1
    hits=sorted({f["location"]["excerpt_id"] for f in job["findings"] if f["source"]=="llm" and f["location"]["excerpt_id"] in {"E-026","E-022","E-024"}})
    print({"state":job["state"],"elapsed_s":round(time.time()-started,1),"windows":job["progress"]["windows_done"],"pairs":job["progress"]["pairs_done"],"rule_findings":counts["rule"],"model_findings":counts["llm"],"dropped_invalid":job["stats"]["dropped_invalid"],"windows_failed":job["stats"]["windows_failed"],"sample_blocks_with_model_findings":hits})
