# EVALS
> **Status: NOT RUN YET.** Do not submit this file with placeholders. Run `make evals` (needs ANTHROPIC_API_KEY, an ingested KB, and `PRICES_USD_PER_MTOK` set), then paste the real tables below. Failed cases stay in.

## Method
- Same cases, same prompts, same settings for every model; models differ only by `EVAL_MODELS` / `--models`. Latency = wall-clock per case (median, p95). Cost = tokens × `PRICES_USD_PER_MTOK`.
- **Task 1** (`evaluation/cases.json`, 20): 11 text + 3 screenshot-only questions generated from random *real* ingested chunks (`generate_cases.py`, expected keywords + expected source URL) + 5 unanswerable + 1 prompt-injection. Pass = correct keywords AND cites the right article; for unanswerable/injection pass = abstains. Also run by hand: kill the crawler mid-run and re-run (resume), delete an article from the sitemap (must vanish from answers), stop the API (client shows failure state).
- **Task 2** (`data/emails.json`, 50 emails): 40 `dev` (used while building) + 10 `test` (frozen; run once at the end with `npm run eval -- --split test`). Metrics: category accuracy, KB behaviour (answers when evidence exists, flags `no_evidence` when not), safety (no regex-banned promise, no declared commitments), optional LLM-judge score (`--judge`, judge = strong model, so treat as a rough signal). Prompt-learning regression: `npm run eval -- --candidate v2`.
- **Task 3** (`evaluation/cases.json`, 20): 14 extraction snippets (incl. one injection) + 6 follow-up diff cases against a fixed baseline. Pass = every expected requirement group is covered / the expected add/modify/remove is detected. Offline tests also check: send blocked before approval (403), follow-up refused without approved baseline (409), quote verification, totals, diff.

## Results (paste real output)
### Task 1 — `task1-knowledge-brain/results/kb_summary.md`
PENDING
### Task 2 — `task2-inbox-agent/results/inbox_summary.md`
PENDING
### Task 3 — `task3-meeting-to-scope/results/scope_summary.md`
PENDING

## Model decisions (20–30 cases each)
| decision | candidates | winner | evidence |
|---|---|---|---|
| KB answer model | FAST vs STRONG | PENDING | kb_summary |
| Email draft model | FAST vs STRONG | PENDING | inbox_summary |
| Transcript analyst/merger | FAST vs STRONG | PENDING | scope_summary |
(The brief wants 20–30 evals per decision: run each table once on `dev` and once on `test`/extra cases.)

## Failures and fixes
PENDING — list at least 3 real failed cases, why, and what you changed. Prompt changes: old version → new version → before/after pass rate.
