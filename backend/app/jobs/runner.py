"""Single-worker in-memory analysis jobs."""
import logging
import os
import re
import threading
import time
import traceback
from uuid import uuid4

import httpx

from app.analysis.llm import InvalidModelOutput, analyze_window, title_similarity
from app.analysis.pairs import candidate_pairs
from app.analysis.prompts import render_pair_messages
from app.analysis.rules import analyze
from app.analysis.windows import build_windows
from app.providers.base import ProviderError

logger = logging.getLogger(__name__)
NUMBER_WITH_UNIT = re.compile(r"\b\d+(?:\.\d+)?\s*(?:%|minutes?|hours?|days?|weeks?|months?|years?|seconds?|ms|GB|MB)\b", re.IGNORECASE)
UNDEFINED_CLAIM = re.compile(r"\b(?:not defined|not specified|missing|not stated)\b", re.IGNORECASE)
CONFLICT_MENTION = re.compile(r"\b(?:conflict|inconsistent|differs|contradict)\b", re.IGNORECASE)


class JobRunner:
    def __init__(self):
        self.lock = threading.RLock(); self.call_lock = threading.Lock(); self.jobs = {}; self.cache = {}; self.active = None

    def start(self, doc, provider, model=None, sections=None, pairs=True, settings=None):
        with self.lock:
            if self.active is not None: raise RuntimeError("A full analysis job is already active.")
            sections = sections or None
            if sections and not any(
                block.section_path == section or block.section_path.startswith(section + " > ")
                for section in sections
                for block in doc.blocks
            ):
                raise ValueError("No document sections matched the selected filter.")
            from app.config import Settings
            settings = settings or Settings.from_env()
            job_id=uuid4().hex; model=model or settings.model; rules=analyze(doc).findings; windows, skipped=build_windows(doc,sections,settings.window_chars)
            pair_list=candidate_pairs(doc)[:int(os.getenv("MOSHI_MAX_PAIRS","12"))] if pairs else []
            record={"state":"queued","finalized":False,"cancel":threading.Event(),"provider":provider,"document_id":doc.document_id,"model":model,"started":time.time(),"findings":[f.model_dump() for f in rules],"progress":{"windows_done":0,"windows_total":len(windows),"windows_skipped":skipped,"pairs_done":0,"pairs_total":len(pair_list),"elapsed_s":0,"eta_s":None},"stats":{"dropped_invalid":0,"dropped_contradicted":0,"windows_failed":0}}
            self.jobs[job_id]=record; self.active=job_id
            threading.Thread(target=self._work,args=(job_id,doc,provider,model,windows,pair_list,settings),daemon=True).start()
            return job_id

    def _work(self, job_id, doc, provider, model, windows, pair_list, settings=None):
        from app.config import Settings
        settings = settings or Settings.from_env()
        job=self.jobs[job_id]; job["state"]="running"; times=[]
        try:
            for window in windows:
                if job["cancel"].is_set(): job["state"]="cancelled"; break
                start=time.time()
                try:
                    with self.call_lock: findings,dropped=analyze_window(provider,doc,window,model,self.cache,job["cancel"].is_set,settings.window_chars,settings.max_findings_per_window,settings.num_predict)
                except InvalidModelOutput:
                    job["stats"]["windows_failed"]+=1;job["progress"]["windows_done"]+=1
                    self._update_progress(job, times)
                    continue
                times.append(time.time()-start); job["stats"]["dropped_invalid"]+=dropped
                for f in findings:
                    claim = f"{f.get('title', '')} {f.get('issue', '')}"
                    if NUMBER_WITH_UNIT.search(f.get("evidence", "")) and UNDEFINED_CLAIM.search(claim):
                        job["stats"]["dropped_contradicted"] += 1
                        continue
                    f["confidence"] = min(.6, f["confidence"])
                    if CONFLICT_MENTION.search(claim):
                        r008 = next((r for r in job["findings"] if r["rule_id"] == "R008" and f["location"]["excerpt_id"] in [r["location"]["excerpt_id"], *r.get("related_excerpt_ids", [])]), None)
                        if r008:
                            r008["also_found_by"] = ["llm"]
                            r008["model_note"] = f.get("issue", "")
                            continue
                    key=(f["location"]["excerpt_id"],f["category"])
                    duplicate=next((r for r in job["findings"] if r["location"]["excerpt_id"]==key[0] and r["category"]==key[1] and (r["source"]=="rule" or title_similarity(r["title"],f["title"])>=.5)),None)
                    if duplicate:
                        if duplicate["source"]=="rule": duplicate["also_found_by"]=["llm"]; duplicate["confidence"]=min(.95,duplicate["confidence"]+.1)
                        elif duplicate["source"]=="llm": duplicate["confidence"]=min(.85,duplicate["confidence"]+.1)
                        continue
                    related_rule=next((r for r in job["findings"] if r["source"]=="rule" and r["location"]["excerpt_id"]==f["location"]["excerpt_id"] and r["category"]==f["category"]),None)
                    if related_rule: f["confidence"]+=.15
                    if not f["question"].strip(): f["confidence"]-=.1
                    f["confidence"]=min(.6,max(.1,f["confidence"]))
                    f["id"]=f"F-{len(job['findings'])+1:03d}"; job["findings"].append(f)
                job["progress"]["windows_done"]+=1
                self._update_progress(job, times)
            if job["state"]!="cancelled":
                for a,b in pair_list:
                    if job["cancel"].is_set(): job["state"]="cancelled"; break
                    result=provider.chat_json(render_pair_messages(a.text, b.text),{"type":"object","properties":{"conflict":{"type":"boolean"},"reason":{"type":"string"}},"required":["conflict","reason"],"additionalProperties":False},{"num_ctx":4096,"num_predict":100,"temperature":0})
                    finding=next((f for f in job["findings"] if f["rule_id"]=="R008" and f["location"]["excerpt_id"]==b.id and a.id in f["related_excerpt_ids"]),None)
                    if finding:
                        reason=str(result.get("reason", ""))[:300]
                        if result.get("conflict") is True: finding["also_found_by"]=["llm"];finding["model_note"]=reason
                        else: finding["confidence"]=max(0,finding["confidence"]-.2);finding["model_note"]="Model did not see a conflict: "+reason
                    job["progress"]["pairs_done"]+=1
                if job["state"] not in {"cancelled","failed"}: job["state"]="done"
        except (ProviderError, httpx.HTTPError) as exc:
            logger.warning("Full analysis provider failure (%s): %s", type(exc).__name__, exc, exc_info=True)
            if job["cancel"].is_set():
                job["state"]="cancelled"
            else:
                job["state"]="failed"; job["error"]="Model provider unavailable; rule findings remain available."
        except Exception as exc:  # noqa: BLE001 - worker boundary must fail the job for any exception
            logger.error("Full analysis internal error (%s): %s\n%s", type(exc).__name__, exc, traceback.format_exc())
            if job["cancel"].is_set():
                job["state"]="cancelled"
            else:
                job["state"]="failed"; job["error"]="internal error, see server log"
        finally:
            job["progress"]["elapsed_s"] = round(time.time() - job["started"], 1)
            job["finalized"] = True
            with self.lock:
                if self.active == job_id:
                    self.active = None

    def get(self, job_id):
        with self.lock:
            job=self.jobs.get(job_id)
            if not job: return None
            return {k:v for k,v in job.items() if k not in {"cancel", "provider", "document_id"}}

    @staticmethod
    def _update_progress(job, times):
        progress = job["progress"]
        progress["elapsed_s"] = round(time.time() - job["started"], 1)
        if times:
            progress["eta_s"] = round((sum(times) / len(times)) * (progress["windows_total"] - progress["windows_done"]), 1)

    def cancel(self, job_id):
        with self.lock:
            job=self.jobs.get(job_id)
            if not job: return False
            job["cancel"].set()
            if job["state"] in {"queued", "running"}:
                job["state"] = "cancelled"
            provider = job.get("provider")
            if provider is not None and hasattr(provider, "cancel_current"):
                provider.cancel_current()
            if job["state"]=="queued": job["state"]="cancelled"
            return True

    def cleanup_document(self, document_id):
        with self.lock:
            expired = [job_id for job_id, job in self.jobs.items() if job.get("document_id") == document_id]
            for job_id in expired:
                self.cancel(job_id)
                self.jobs.pop(job_id, None)
            self.cache.clear()


runner=JobRunner()

