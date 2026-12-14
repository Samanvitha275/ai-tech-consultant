up:        ; docker compose up
ingest:    ; curl -X POST "localhost:8001/ingestion/run?limit=$(or $(LIMIT),20)" -H "X-API-Key: dev-key"
test:      ; cd task1-knowledge-brain && pytest -q ; cd ../task2-inbox-agent && npm test --silent ; cd ../task3-meeting-to-scope && pytest -q
evals:     ; cd task1-knowledge-brain && python -m evaluation.generate_cases && python -m evaluation.run_eval ; cd ../task2-inbox-agent && npm run eval ; cd ../task3-meeting-to-scope && python -m evaluation.run_eval
