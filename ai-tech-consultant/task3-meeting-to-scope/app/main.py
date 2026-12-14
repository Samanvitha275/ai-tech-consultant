import os, uuid
from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from . import pipeline as P, store
from .models import Requirement, Task

app = FastAPI(title="Meeting to Scope of Work", version="1.0")

class NewProject(BaseModel): name: str = Field(min_length=1, max_length=120); client: str = ""
class NewMeeting(BaseModel):
    title: str = Field(min_length=1, max_length=120); date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    transcript: str = Field(min_length=20, max_length=400_000)
class Approve(BaseModel): reviewer: str = Field(min_length=1)

def get(d, pid):
    p = d["projects"].get(pid)
    if not p: raise HTTPException(404, "project not found")
    return p

def baseline(p):
    ok = [v for v in p["versions"] if v["status"] in ("approved", "sent")]
    return ok[-1] if ok else None

@app.post("/projects")
def create(b: NewProject):
    d = store.load(); pid = uuid.uuid4().hex[:8]
    d["projects"][pid] = {"id": pid, "name": b.name, "client": b.client, "meetings": [], "versions": []}; store.save(d); return d["projects"][pid]

@app.get("/projects")
def list_(): return [{"id": p["id"], "name": p["name"], "versions": len(p["versions"])} for p in store.load()["projects"].values()]

@app.get("/projects/{pid}")
def read(pid: str): return get(store.load(), pid)

@app.post("/projects/{pid}/meetings")
async def add_meeting(pid: str, m: NewMeeting, model: str | None = None):
    d = store.load(); p = get(d, pid)
    base = baseline(p)
    if p["versions"] and not base:
        raise HTTPException(409, "Approve the current draft first: follow-ups are compared against an APPROVED baseline, never an unapproved AI draft.")
    mid = f"M{len(p['meetings'])+1}"
    p["meetings"].append({"id": mid, "title": m.title, "date": m.date, "transcript": m.transcript})
    store.save(d)  # original transcript is preserved before any AI work
    all_meetings = [(f"{x['title']} ({x['date']})", x["transcript"]) for x in p["meetings"]] if not base else [(f"{m.title} ({m.date})", m.transcript)]
    try:
        merged, usage = await P.analyse(all_meetings, base["requirements"] if base else None, model)
        await_all = await __import__("asyncio").gather(*(P.kb_check(r) for r in merged.requirements))
        for r, f in zip(merged.requirements, await_all): r.feasibility = f
        keep = []
        if base:
            unchanged = {r.id for r in merged.requirements if r.baseline_id and not r.changed_fields}
            keep = [Task(**t) for t in base["tasks"] if t["req_id"] in unchanged]
        scope, tasks, prop, u2 = await P.plan(merged.requirements, keep, model)
    except Exception as e:
        raise HTTPException(502, f"pipeline failed (meeting saved, nothing sent): {str(e)[:200]}")
    tot = P.totals(tasks)
    v = {"n": len(p["versions"]) + 1, "created": store.now(), "meeting_ids": [x["id"] for x in p["meetings"]], "requirements": [r.model_dump() for r in merged.requirements],
         "constraints": merged.constraints, "decisions": merged.decisions, "open_questions": merged.open_questions, "scope": scope,
         "tasks": [t.model_dump() for t in tasks], "totals": tot, "proposal_md": prop, "status": "draft", "usage": {k: u2.get(k) for k in ("in", "out", "cost_usd")},
         "review_issues": P.review_checks(merged.requirements, tasks, prop, tot),
         "diff": P.diff(base["requirements"], merged.requirements, merged.removed, base["constraints"], merged.constraints, tasks) if base else None}
    p["versions"].append(v); store.save(d); return v

@app.post("/projects/{pid}/versions/{n}/approve")
def approve(pid: str, n: int, b: Approve):
    d = store.load(); p = get(d, pid); v = next((x for x in p["versions"] if x["n"] == n), None)
    if not v: raise HTTPException(404, "version not found")
    v.update(status="approved", approved_by=b.reviewer, approved_at=store.now()); store.save(d); return v

@app.post("/projects/{pid}/versions/{n}/send")
def send(pid: str, n: int):
    d = store.load(); p = get(d, pid); v = next((x for x in p["versions"] if x["n"] == n), None)
    if not v: raise HTTPException(404, "version not found")
    if v["status"] not in ("approved", "sent"): raise HTTPException(403, "human approval required before anything reaches the client")
    v.update(status="sent", sent_at=store.now()); store.save(d)  # SIMULATED delivery
    return {"sent": True, "version": n, "approved_by": v["approved_by"]}

@app.get("/")
def root(): return RedirectResponse("/ui/index.html")
app.mount("/ui", StaticFiles(directory="static"), name="ui")
