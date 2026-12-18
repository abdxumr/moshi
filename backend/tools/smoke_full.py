"""Manual real-Ollama smoke test. Never run as part of automated checks."""
import os
import sys
import time
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8000"
SAMPLE_IDS = {"E-026", "E-022", "E-024"}


def run_smoke(client, fixture: Path, timeout_s: float = 2400, poll_s: float = 2) -> int:
    with fixture.open("rb") as source:
        uploaded = client.post(BASE + "/api/documents", files={"file": (fixture.name, source)}, data={"document_type": "SRS"})
    uploaded.raise_for_status()
    document = uploaded.json()
    response = client.post(f"{BASE}/api/documents/{document['document_id']}/analyze", json={"mode": "full", "pairs": True})
    response.raise_for_status()
    job_id = response.json()["job_id"]
    started = time.monotonic()
    previous = None
    while True:
        if time.monotonic() - started >= timeout_s:
            client.delete(f"{BASE}/api/jobs/{job_id}")
            partial = client.get(f"{BASE}/api/jobs/{job_id}").json()
            ids = sorted({f["location"]["excerpt_id"] for f in partial.get("findings", [])})
            print(f"Timed out after {timeout_s:g}s; cancellation requested. Findings: {len(ids)} excerpt IDs: {', '.join(ids)}")
            return 1
        job = client.get(f"{BASE}/api/jobs/{job_id}").json()
        progress = job.get("progress", {})
        state = job.get("state")
        marker = tuple(progress.get(key) for key in ("windows_done", "windows_total", "pairs_done", "pairs_total"))
        if marker != previous and state in {"queued", "running"}:
            print(f"Progress: windows {marker[0]}/{marker[1]}, pairs {marker[2]}/{marker[3]}.")
            previous = marker
        if state in {"done", "failed", "cancelled"}:
            break
        time.sleep(poll_s)
    if state == "failed":
        print(f"Failed: {job.get('error', 'analysis failed')}")
        print(f"Findings so far: {len(job.get('findings', []))}; excerpt IDs: " + ", ".join(sorted({f['location']['excerpt_id'] for f in job.get('findings', [])})))
        return 1
    findings = job.get("findings", [])
    counts = {"rule": 0, "llm": 0}
    for finding in findings:
        counts[finding["source"]] = counts.get(finding["source"], 0) + 1
    hits = sorted({f["location"]["excerpt_id"] for f in findings if f["source"] == "llm" and f["location"]["excerpt_id"] in SAMPLE_IDS})
    print({"state": state, "elapsed_s": round(time.monotonic() - started, 1), "windows": progress.get("windows_done", 0), "pairs": progress.get("pairs_done", 0), "rule_findings": counts["rule"], "model_findings": counts["llm"], "dropped_invalid": job.get("stats", {}).get("dropped_invalid", 0), "windows_failed": job.get("stats", {}).get("windows_failed", 0), "sample_blocks_with_model_findings": hits})
    return 0 if state == "done" else 1


def main() -> int:
    fixture = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "CampusBook-SRS-sample.docx"
    try:
        with httpx.Client(timeout=30) as client:
            return run_smoke(client, fixture, float(os.getenv("MOSHI_SMOKE_TIMEOUT_S", "2400")))
    except (httpx.HTTPError, ValueError, OSError) as exc:
        print(f"Smoke test failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
