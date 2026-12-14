# Before you submit (not part of the deliverables - delete after)
1. `.env` with key → `docker compose up` → `make ingest LIMIT=20` → open 10 ingested articles' data; fix `ARTICLE_FILTER`/parser selectors if empty → `make ingest` (full).
2. `make test`, then `make evals`; paste real tables into EVALS.md; fix at least 3 failures and log them. Run Task 2 `--split test` last.
3. Replace the 3 DRAFT transcripts in `task3-meeting-to-scope/transcripts/` with your own role-played recordings (consent!). Keep C as a follow-up to A.
4. Write 20 consecutive unchanged approvals demo (or lower `STREAK_TARGET` ONLY for a recorded demo and say so).
5. Commit in small pieces across the 4 days (`git log` is judged). Fill AI_LOG.md with the real tool/chat history. Record the 10-min video incl. one failure (e.g. KB stopped → "Knowledge service unavailable").
6. Be ready to explain every file live: ingest.py (diff/resume), rag.py (abstention), autonomy.ts, pipeline.py (diff/approval).
