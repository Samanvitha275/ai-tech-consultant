# DESIGN

## 1. The problem in my words
A tech consultancy can no longer charge for code; AI makes code cheap. What is still slow is **knowing the product, answering customers, and turning vague meetings into a scope**. Three people-heavy jobs, one common ingredient: product knowledge. So I built one knowledge service and two apps on top of it, not three chatbots.

## 2. How the three tasks connect
```mermaid
flowchart LR
  HC[Help center sitemap + screenshots] -->|daily incremental crawl| KB
  subgraph T1[Task 1 Python: Knowledge Brain]
    KB[Ingest > chunk > FTS5 + vectors > Claude answer w/ citations] --> ESC[Escalation queue]
  end
  EXP[Human expert] -->|approved answer, versioned, expirable| KB
  ESC --> EXP
  T2[Task 2 TypeScript: Inbox Agent] -->|HTTP POST /query| KB
  T3[Task 3 Python: Meeting to Scope] -->|HTTP POST /query| KB
  EM[Customer email] --> T2 --> H1[Human review] -->|edits + outcome| FB[(Feedback store)] -->|proposes rules, regression-tested| T2
  TR[Transcripts] --> T3 --> H2[Human approval] --> CL[Client]
```
Rule kept: Tasks 2 and 3 never import Task 1 code. Task 1 can serve any other business that points `SITEMAP_URL` at its own help center.

## 3. Features chosen, and why
**Task 1**
- *Polite, resumable crawl* (2 concurrent, 1s delay, backoff, robots.txt, per-page status in SQLite). Why: a full read must not hurt their server, and a crash must not restart from zero. Each page is written in one transaction, so a crash never leaves half an article.
- *Incremental daily update* via sitemap `lastmod` + content hash. Removed pages are deleted from the index in the same run, so they cannot appear in answers. Unchanged pages cost zero model calls.
- *Screenshots as evidence*: each image is described by a vision model (labels, buttons, paths; "unclear" instead of guessing) and stored as its own searchable chunk linked to the article section. Why: the brief says images carry answers.
- *Hybrid retrieval*: SQLite FTS5 (BM25) + local embeddings (bge-small via fastembed), merged with reciprocal-rank fusion. Why: keyword search nails setting names, vectors catch paraphrases. Anthropic has no embedding API, so embeddings are local and free; if the model is unavailable the system falls back to BM25 only.
- *Honest answers*: Claude must cite evidence ids; an "answered" reply with no valid citation is converted to "insufficient". Confidence is the model's self-rating (high/medium/low), **not** a calibrated probability, and the API says so.
- *Escalation loop*: insufficient → human task → expert answer stored as a separate, reviewer-named, optionally expiring record, shown as "Expert answer", and appended to the eval set. Why: an expert answer may be true for one customer only, so it has an owner and an expiry.

**Task 2**
- Pipeline: classify (cheap model, strict JSON) → ask Knowledge Brain → draft (stronger model, strict JSON) → deterministic guards → human.
- Guards the model cannot talk its way past: no money/date promises regex, every promise must be listed in `commitments`, every cited URL must have come from the KB, email is wrapped as untrusted data, injection suspicion flags the draft.
- *Autonomy rule*: "same kind" = same category with clean flags and KB status answered. "Without changing" = identical after lowercasing and stripping punctuation/whitespace (clicking Approve is not enough). 20 in a row → *eligible*; a human must still switch it on. Only `how_to` and `troubleshooting` can ever be eligible; refunds, quotes, projects, complaints, follow-ups never are. Once on, 20% of autonomous drafts are randomly held for human audit; any edit there, or <90% pass rate over the last 10 audits, switches it off.
- *Learning*: edits are stored (draft, final, reason, prompt version). `/api/learn` asks Claude for ≤5 general rules supported by ≥2 edits, saved as a **new inactive prompt version**. It can only be activated after `npm run eval -- --candidate vN` shows no regression on the frozen dev set; rollback = activate the older version.

**Task 3**
- Five roles, one job each: Transcript Analyst (per-section extraction, verbatim quotes) → Merger (project-level list with stable IDs) → Feasibility (Task 1 call) → Scope + Estimator → Proposal/Review. Code, not the model, checks totals, quote presence and proposal/scope consistency.
- *Long transcripts*: split into ~6k-char sections with 4-line overlap, extracted in parallel, merged. Every requirement carries verbatim quotes; quotes not found in the transcript flag the item and downgrade it to "unclear".
- *Cheaper-than-code check*: each requirement is classified existing configuration / limitation / custom / needs clarification. **No evidence ≠ custom work**: it becomes "needs clarification" and an expert task, and is not promised in the scope.
- *Follow-up*: compared against the **approved** baseline only (a follow-up is refused until the prior version is approved). Output: added, modified, removed (with quote), unchanged, date change, and added items flagged "quote extra". Only added/modified items are re-estimated; unchanged tasks are reused.
- *Approval gate*: `/send` returns 403 until a named reviewer approves. Hours are low/likely/high; price = hours × configurable rate and tax, labelled "estimate, not a quote".

## 4. Dropped, and why
Real email (IMAP/SMTP) and real sending: simulated outbox instead, clearly labelled. Reranker model: not enough time to prove it beats RRF. Auth/roles: one shared API key. Postgres/pgvector: SQLite is enough for hundreds of articles and keeps one-command setup. Fine-tuning: prompt rules are measurable and reversible; fine-tuning is neither. Live "Knowledge update ripples into proposals": proposals are re-run on demand, not automatically.

## 5. Model choices
Defaults: fast tier (Haiku) for classification, per-section extraction, image description, answering; strong tier (Sonnet) for merging, scope, estimation, proposal and email drafts. These are **hypotheses**: `make evals` runs both tiers on the same cases and EVALS.md reports measured quality, cost and latency. The final choice in each place is whatever those numbers justify, not this paragraph.

## 6. What breaks / known weaknesses
- Retrieval quality depends on the help-center HTML; the parser targets Freshdesk-style `.article-body` and falls back to `<article>/<main>`. Check 10 real pages before the full crawl.
- Vision descriptions can be wrong; they are marked as descriptions and "unclear" is allowed, but there is no OCR cross-check.
- Estimates are LLM guesses without a historic-hours table; they are labelled provisional when evidence is missing. No calibration against real project data.
- JSON state files in Tasks 2 and 3 are single-process; fine for a demo, not for concurrent reviewers.
- Edit-similarity is exact-match after normalisation, which is strict by design; a semantic comparison could unlock autonomy sooner but is harder to audit.
- Self-rated confidence is uncalibrated.

## 7. Next
Real mailbox connector, calibrated confidence from eval data, reranker A/B, estimate calibration from closed projects, automatic re-check of open proposals when KB articles change, multi-tenant Knowledge Brain.
