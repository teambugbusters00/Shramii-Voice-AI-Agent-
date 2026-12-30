# Shramii Voice AI Agent | Vijay Ramdev

A consent-safe, three-agent repair-visit confirmation and dispatch system. The assignment accepts text simulation; no real customers are contacted. The scenario has 10 booked visits, 3 technicians and 4 mock waitlist customers. All sample personal details and fares are fictional.

## Quick start

Python 3.12. In a clean environment:
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-lock.txt
python -m pytest -q
python agent.py
python trace_demo.py
```
Windows: use `.venv\\Scripts\\activate` instead of source. Outputs: `results/demo.json` (case outcomes, 10 call records, all logs, hold vs dispatch schedule), `results/trace_successful.json` and `results/trace_failed.json` (actual graph callback runs).

### Real databases and optional model
Set the following environment variables in a local terminal, never commit secrets:
- `POSTGRES_DSN`: **fresh isolated demo PostgreSQL database**. Schema uses FK, unique technician/day/slot and outbox.
- `MONGODB_URI`: **fresh isolated MongoDB instance**. The demo uses database `shramii_demo` and `decision_logs`. Never use a production server.
- `GROQ_API_KEY`: enables LangChain ChatGroq structured output with Pydantic. `GROQ_MODEL` optional. Without this, the LangChain RunnableLambda uses a transparent bilingual deterministic parser. Its limitations are explicit; no hosted model run is claimed.
- `LANGSMITH_API_KEY`, `LANGSMITH_TRACING=true`, `LANGSMITH_PROJECT=shramii-voice-agent`: enables hosted trace upload with the real LangSmith SDK. Run `python trace_demo.py` to get actual successful and intentionally failed graph trace URLs. Without the key the shipped local trace captures are **not hosted LangSmith links**.

Default quick start uses actual LangGraph + LangChain, SQLite for SQL storage and mongomock for Mongo-like storage. The alternate database adapters are exercised by GitHub CI with real PostgreSQL and MongoDB services. No unverified hosted trace, model or production telephony claim.

## Three agents
- Calling: simulated prompt, DTMF choices, wrong key, no answer, opt-out; exhaustive event logging.
- Detail: Hindi/English -> validated JSON; deterministic fallback with optional model; precision-first lexical retrieval over four mock FAQ documents with IDs, grounded answers; unknown total repair quote escalates.
- Decision: explicit cancellation/availability/urgency/uncertainty checks; schedule holds for human review, safe available slot allocation, FIFO accepted waitlist replacement. No double bookings. Human branch records a review case.
- Persistence: Postgres schema, Mongo documents, transactional SQL outbox, unique event IDs, retry-safe replay; the workflow does not mark unconfirmed reservations as dispatch-ready.

## Results
| Required case | Observed result |
|---|---|
| 7 | human_invalid_key |
| No answer | human_no_answer |
| Confirm then not home | human_unavailable; old slot replaced |
| After lunch maybe | human_unclear |
| Full slot | human_slot_full |
| Burning smell | human_urgent |
| Unknown repair cost | human_unknown_question, no fabricated amount |
| Do not call | human_opt_out, DNC persisted |
| Hindi valid confirmation (additional) | confirmed |
| Cancellation (additional) | cancelled, replacement from accepted waiting list |

**Local measured result:** 8/8 required scenarios plus 2 normal cases matched expected outcomes; 7 pytest regression tests passed, including duplicate event replay, unique slot, alternate slot, Mongo failure recovery and rollback. This is test-fixture correctness, not model accuracy. Three dispatch-ready visits; seven held for manual review; two accepted waitlist fills. Inspect [observed run log](results/run.log) and [actual JSON](results/demo.json).

## Submission items
- [Workflow diagram](docs/graph.mmd) (generated from actual graph) and [integration design](docs/integration.md).
- [PostgreSQL schema](schema.sql), [SQL query](docs/queries.sql), [MongoDB queries](docs/mongo_queries.js); see saved documents in demo JSON.
- [Ten bilingual JSONL examples](data/training_examples.jsonl), manually specified illustrative targets; no training claimed.
- [Success trace](results/trace_successful.json), [failed trace](results/trace_failed.json): local graph callback capture; hosted LangSmith URLs require a configured key.
- [Tests](tests/test_agent.py), [CI](.github/workflows/test.yml).

## Why two databases?
Relational bookings and technicians need referential integrity, unique slot constraints, transactions and SQL querying. Transcripts/structured extraction/variable agent logs suit document storage. SQL outbox makes Mongo failures retryable; a replay checks the event fingerprint and never reallocates a slot twice. The demo serializes schedule mutations; production should adopt per-row locks/versioning and retry conflict handling. Use actual consent, authentication and privacy controls before connecting a real service.

## Review
The state graph routes calling -> detail or decision -> human handoff or persistence. Model output is never used to override explicit safety flags or slots; values remain missing rather than inferred. Fuzzy intent, missing data, unavailable price and full slots go to human. This demo's lexical rules and small FAQ are intentionally bounded, not a general conversational model.
