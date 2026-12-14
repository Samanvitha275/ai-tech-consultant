import asyncio, json, os, time, uuid
from contextlib import asynccontextmanager
from typing import Literal
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from . import db, ingest, rag
from .embed import embed

API_KEY = os.getenv("KB_API_KEY")


def auth(x_api_key: str | None = Header(default=None)):
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(401, "invalid or missing X-API-Key")


@asynccontextmanager
async def lifespan(app: FastAPI):
    sched = None
    try:
        from apscheduler.schedulers.asyncio import AsyncIOScheduler
        sched = AsyncIOScheduler()
        sched.add_job(ingest.safe_run, "cron", hour=int(os.getenv("INGEST_HOUR", "3")), id="daily-ingest")
        sched.start()
    except Exception:
        pass
    yield
    if sched:
        sched.shutdown(wait=False)


app = FastAPI(title="Knowledge Brain API", version="1.0", lifespan=lifespan,
              description="Grounded Q&A over a help center. Send X-API-Key if KB_API_KEY is set. Optional X-Request-Id is echoed back.")


class QueryReq(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    context: str | None = Field(default=None, max_length=4000, description="Optional customer/project context (not used for retrieval)")
    model: str | None = Field(default=None, description="Override answer model (used by evals)")
    escalate: bool = Field(default=True, description="Create a human task when the answer is insufficient")


class Source(BaseModel):
    title: str
    url: str
    section: str | None = None
    images: list[str] = []


class QueryResp(BaseModel):
    status: Literal["answered", "insufficient"]
    answer: str
    sources: list[Source]
    confidence: Literal["high", "medium", "low"] | None = Field(None, description="Model self-rating, NOT calibrated probability")
    needs_human: bool
    escalation_id: int | None = None
    caveats: str | None = None
    usage: dict
    prompt_version: str
    request_id: str


@app.get("/health")
def health():
    c = db.conn()
    return {"ok": True, "active_chunks": c.execute("SELECT count(*) FROM chunks").fetchone()[0],
            "embeddings": bool(embed(["x"]))}


@app.post("/query", response_model=QueryResp, dependencies=[Depends(auth)])
async def query(req: QueryReq, x_request_id: str | None = Header(default=None)):
    try:
        res = await asyncio.wait_for(rag.answer(req.question, req.context, req.model, req.escalate), 90)
    except asyncio.TimeoutError:
        raise HTTPException(504, "answer generation timed out")
    return {**res, "request_id": x_request_id or uuid.uuid4().hex[:12]}


@app.post("/ingestion/run", dependencies=[Depends(auth)])
async def run(limit: int | None = None, force: bool = False):
    if ingest.STATE["running"]:
        raise HTTPException(409, "ingestion already running")
    asyncio.create_task(ingest.safe_run(limit, force))
    return {"started": True, "limit": limit, "force": force}


@app.get("/ingestion/status", dependencies=[Depends(auth)])
def status():
    c = db.conn()
    counts = {r["status"]: r["n"] for r in c.execute("SELECT status, count(*) n FROM pages GROUP BY status")}
    last = c.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    return {"running": ingest.STATE["running"], "progress": ingest.STATE, "pages_by_status": counts, "last_run": dict(last) if last else None}


class ResolveReq(BaseModel):
    answer: str = Field(min_length=5, max_length=5000)
    reviewer: str = Field(min_length=1)
    expires: str | None = Field(default=None, description="YYYY-MM-DD; after this date the answer stops being used")


@app.get("/escalations", dependencies=[Depends(auth)])
def list_escalations(status: str = "open"):
    return [dict(r) for r in db.conn().execute("SELECT * FROM escalations WHERE status=? ORDER BY id DESC", (status,))]


@app.post("/escalations/{eid}/resolve", dependencies=[Depends(auth)])
def resolve(eid: int, body: ResolveReq):
    c = db.conn()
    r = c.execute("SELECT * FROM escalations WHERE id=?", (eid,)).fetchone()
    if not r:
        raise HTTPException(404, "escalation not found")
    if r["status"] != "open":
        raise HTTPException(409, f"escalation is {r['status']}")
    vecs = embed([r["question"]])
    db.add_chunk(c, f"expert://{eid}", "Expert answer", r["question"], f"Question: {r['question']}\nExpert answer: {body.answer}",
                 kind="expert", vec=vecs[0] if vecs else None)
    c.execute("UPDATE escalations SET status='resolved', answer=?, reviewer=?, expires=?, resolved=? WHERE id=?",
              (body.answer, body.reviewer, body.expires, time.time(), eid))
    c.commit()
    os.makedirs("evaluation", exist_ok=True)
    with open("evaluation/escalated_cases.jsonl", "a") as f:
        f.write(json.dumps({"question": r["question"], "expert_answer": body.answer}) + "\n")
    return {"resolved": True, "indexed_as": f"expert://{eid}"}


@app.get("/")
def root():
    return RedirectResponse("/ui/index.html")


app.mount("/ui", StaticFiles(directory="static"), name="ui")
