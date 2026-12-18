"""Single-worker in-memory analysis jobs."""
import os
import threading
import time
from uuid import uuid4

import httpx

from app.analysis.llm import InvalidModelOutput, analyze_window, title_similarity
from app.analysis.pairs import candidate_pairs
from app.analysis.prompts import PAIR_SYSTEM
from app.analysis.rules import analyze
from app.analysis.windows import build_windows
from app.providers.base import ProviderError


class JobRunner:
    def __init__(self):
        self.lock = threading.RLock(); self.call_lock = threading.Lock(); self.jobs = {}; self.cache = {}; self.active = None

    def start(self, doc, provider, model=None, sections=None, pairs=True):
        with self.lock:
            if self.active and self.jobs.get(self.active, {}).get("state") in {"queued","running"}: raise RuntimeError("A full analysis job is already active.")
            job_id=uuid4().hex; model=model or "qwen3:4b"; rules=analyze(doc).findings; windows, skipped=build_windows(doc,sections)
            pair_list=candidate_pairs(doc)[:int(os.getenv("MOSHI_MAX_PAIRS","12"))] if pairs else []
            record={"state":"queued","cancel":threading.Event(),"started":time.time(),"findings":[f.model_dump() for f in rules],"progress":{"windows_done":0,"windows_total":len(windows),"windows_skipped":skipped,"pairs_done":0,"pairs_total":len(pair_list),"elapsed_s":0,"eta_s":None},"stats":{"dropped_invalid":0,"windows_failed":0}}
            self.jobs[job_id]=record; self.active=job_id
            threading.Thread(target=self._work,args=(job_id,doc,provider,model,windows,pair_list),daemon=True).start()
            return job_id

    def _work(self, job_id, doc, provider, model, windows, pair_list):
        job=self.jobs[job_id]; job["state"]="running"; times=[]
        try:
            for window in windows:
                if job["cancel"].is_set(): job["state"]="cancelled"; break
                start=time.time()
                try:
                    with self.call_lock: findings,dropped=analyze_window(provider,doc,window,model,self.cache,job["cancel"].is_set)
                except InvalidModelOutput:
                    job["stats"]["windows_failed"]+=1;job["progress"]["windows_done"]+=1
                    continue
                times.append(time.time()-start); job["stats"]["dropped_invalid"]+=dropped
                for f in findings:
                    key=(f["location"]["excerpt_id"],f["category"])
                    duplicate=next((r for r in job["findings"] if r["location"]["excerpt_id"]==key[0] and (r["category"]==key[1] or r["source"]=="rule" and r["category"]==key[1]) and title_similarity(r["title"],f["title"])>=.5),None)
                    if duplicate:
                        if duplicate["source"]=="rule": duplicate["also_found_by"]=["llm"]; duplicate["confidence"]=min(.95,duplicate["confidence"]+.1)
                        elif duplicate["source"]=="llm": duplicate["confidence"]=min(.85,duplicate["confidence"]+.1)
                        continue
                    related_rule=next((r for r in job["findings"] if r["source"]=="rule" and r["location"]["excerpt_id"]==f["location"]["excerpt_id"] and r["category"]==f["category"]),None)
                    if related_rule: f["confidence"]+=.15
                    if not f["question"].strip(): f["confidence"]-=.1
                    f["confidence"]=min(.85,max(.1,f["confidence"]))
                    f["id"]=f"F-{len(job['findings'])+1:03d}"; job["findings"].append(f)
                p=job["progress"]; p["windows_done"]+=1; p["elapsed_s"]=round(time.time()-job["started"],1); p["eta_s"]=round((sum(times)/len(times))*(p["windows_total"]-p["windows_done"]),1)
            if job["state"]!="cancelled":
                for a,b in pair_list:
                    if job["cancel"].is_set(): job["state"]="cancelled"; break
                    result=provider.chat_json([{"role":"system","content":PAIR_SYSTEM},{"role":"user","content":f"A: {a.text}\nB: {b.text}"}],{"type":"object","properties":{"conflict":{"type":"boolean"},"reason":{"type":"string"}},"required":["conflict","reason"],"additionalProperties":False},{"num_ctx":4096,"num_predict":100,"temperature":0})
                    finding=next((f for f in job["findings"] if f["rule_id"]=="R008" and f["location"]["excerpt_id"]==b.id and a.id in f["related_excerpt_ids"]),None)
                    if finding:
                        reason=str(result.get("reason", ""))[:300]
                        if result.get("conflict") is True: finding["also_found_by"]=["llm"];finding["model_note"]=reason
                        else: finding["confidence"]=max(0,finding["confidence"]-.2);finding["model_note"]="Model did not see a conflict: "+reason
                    job["progress"]["pairs_done"]+=1
                if job["state"] not in {"cancelled","failed"}: job["state"]="done"
        except (ProviderError, httpx.HTTPError, ValueError, TypeError):
            job["stats"]["windows_failed"]+=1; job["state"]="failed"; job["error"]="Model provider unavailable or analysis failed. Rule findings remain available."
        finally: job["progress"]["elapsed_s"]=round(time.time()-job["started"],1)

    def get(self, job_id):
        with self.lock:
            job=self.jobs.get(job_id)
            if not job: return None
            return {k:v for k,v in job.items() if k!="cancel"}

    def cancel(self, job_id):
        with self.lock:
            job=self.jobs.get(job_id)
            if not job: return False
            job["cancel"].set()
            if job["state"]=="queued": job["state"]="cancelled"
            return True

    def cleanup_document(self, document_id):
        self.cache.clear()


runner=JobRunner()
