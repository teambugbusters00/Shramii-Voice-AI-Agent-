# Integration design (one page)
**Scope:** adapter design only; all demo data is fictional. Existing booking platform owns identity/consent; this agent owns confirmation/dispatch decisions.

```mermaid
flowchart LR
  A[Booking platform] -->|GET visits for tomorrow| B[Confirmation scheduler]
  B -->|consent + DNC guard| C[Telephony or text adapter]
  C -->|signed DTMF / ASR webhook| D[LangGraph state machine]
  D --> E[Calling agent]
  E -->|1 or 3| F[Detail agent: validated JSON + FAQ]
  E -->|2, invalid, no answer| G[Decision agent]
  F --> G
  G -->|transaction and uniqueness| H[(PostgreSQL schedule + outbox)]
  H -->|idempotent outbox consumer| I[(MongoDB audit documents)]
  G -->|unclear / urgent| J[Human review inbox]
  G -->|ready only| A
```

| Contract | Inputs / results / safeguards |
|---|---|
| GET /visits?date=YYYY-MM-DD | Upcoming visits and consent, authenticated service token, scoped fields |
| POST /confirmation/start | visit_id, idempotency_key; returns attempt id; mock adapter does not dial |
| POST /webhooks/call-result | signed provider event id, DTMF, status, transcript; timestamp/signature validation, retry same id |
| POST /schedule/commit | visit_id, slot, expected version; SQL transaction; 409 on conflict |
| GET /schedule?date=... | dispatch-ready rows, grouped by technician; pending holds explicitly separated |
| POST /human-review | redacted reason, case id, priority; delivery retries and SLA escalation |

**PostgreSQL:** customers/consent, technicians, visits, waiting list, call response, schedule (unique technician/date/slot), outbox. Lock schedule changes as a unit; on failure roll back. MongoDB: variable transcripts, detail JSON and reasons, unique event id. Outbox survives Mongo outage; retry upsert without duplicate booking. Production should use per-slot locks, authenticated role checks, encryption, retention/deletion, retry caps and monitoring. Only consented test numbers; no real calls in this submission.

**Failure policy:** no response or invalid key → human; explicit cancellation releases and offers an already-accepted mock waitlist slot; no ambiguous auto-book; full slot returns human review; urgent electrical concern is escalated; unknown FAQ cost does not invent a quote; opt-out suppresses future calls. The queue is demonstrated locally, not a live staffed service.
