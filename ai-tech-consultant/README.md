# AI Tech Consultant
One shared **Knowledge Brain** (Python/FastAPI, help-center RAG with screenshot understanding) powering an **Inbox Agent** (TypeScript, drafts + learns from human edits) and a **Meeting→Scope** team (Python, transcript → scope, estimate, proposal, change report). Tasks 2 and 3 call Task 1 only over HTTP.

## Run (one command)
```bash
cp .env.example .env        # put your ANTHROPIC_API_KEY (+ optional PRICES_USD_PER_MTOK) in .env
docker compose up           # Task1 :8001  Task2 :8002  Task3 :8003
make ingest LIMIT=20        # first crawl: start small (polite: 2 concurrent, 1s delay, robots.txt, resumable)
make ingest                 # then the full sitemap (daily re-check runs automatically at 03:00)
```
UIs: Knowledge chat http://localhost:8001 · Inbox review http://localhost:8002 · Scope builder http://localhost:8003 · API docs http://localhost:8001/docs

No Docker? `pip install -r requirements.txt && uvicorn app.main:app --port 8001` in `task1-…`, `npm i && npm start` in `task2-…`, same as Task 1 on :8003 for `task3-…` (set `KB_URL`).

## Test & evaluate
`make test` (offline unit tests) · `make evals` (real model runs → `*/results/*.csv`, numbers go into EVALS.md)
Demo of Task 3: `cd task3-meeting-to-scope && python -m app.demo`

## What is simulated
Email delivery (writes to an outbox), proposal "send". Everything else is real.
Docs: DESIGN.md · EVALS.md · AI_LOG.md
