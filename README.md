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

Default quick start uses actual LangGraph + LangChain, SQLite for SQL storage and mongomock for Mongo-like storage. The alternate database adapters passed real PostgreSQL 16 and MongoDB 7 service integration in [GitHub Actions run 52778799570](https://github.com/teambugbusters00/Shramii-Voice-AI-Agent-/actions/runs/52778799570). No unverified hosted trace, model or production telephony claim.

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

**Local measured result:** 8/8 required scenarios plus 2 normal cases matched expected outcomes; 7 core pytest regression tests passed (11 total with shift guard/API extension), including duplicate event replay, unique slot, alternate slot, Mongo failure recovery and rollback. This is test-fixture correctness, not model accuracy. Three dispatch-ready visits; seven held for manual review; two accepted waitlist fills. Inspect [observed run log](results/run.log) and [actual JSON](results/demo.json).

## Submission items
- [Workflow diagram](docs/graph.mmd) (generated from actual graph) and [integration design](docs/integration.md).
- [PostgreSQL schema](schema.sql), [SQL query](docs/queries.sql), [MongoDB queries](docs/mongo_queries.js); see saved documents in demo JSON.
- [Ten bilingual JSONL examples](data/training_examples.jsonl), manually specified illustrative targets; no training claimed.
- [Success trace](results/trace_successful.json), [failed trace](results/trace_failed.json): local graph callback capture; hosted LangSmith URLs require a configured key.
- [Tests](tests/test_agent.py), [CI](.github/workflows/test.yml).
- Real database CI evidence: [verified 10-case output](results/real_database_demo.json), original CI archive SHA256 `e3b36cff1a3d5558e288281ef382dd1b639ae8312812ec4bc3b05a5ef9213601` (first passing run). The final [second run](https://github.com/teambugbusters00/Shramii-Voice-AI-Agent-/actions/runs/52781042036) added explicit real SQL collision rejection, all 10 outbox deliveries, 10 actual MongoDB documents and 8 human-review query rows. [Artifact provenance](results/ci_evidence.json).

## Why two databases?
Relational bookings and technicians need referential integrity, unique slot constraints, transactions and SQL querying. Transcripts/structured extraction/variable agent logs suit document storage. SQL outbox makes Mongo failures retryable; a replay checks the event fingerprint and never reallocates a slot twice. The demo serializes schedule mutations; production should adopt per-row locks/versioning and retry conflict handling. Use actual consent, authentication and privacy controls before connecting a real service.

## Review
The state graph routes calling -> detail or decision -> human handoff or persistence. Model output is never used to override explicit safety flags or slots; values remain missing rather than inferred. Fuzzy intent, missing data, unavailable price and full slots go to human. This demo's lexical rules and small FAQ are intentionally bounded, not a general conversational model.

## Beyond the assignment: ShiftRelay
Company-specific research and safe reliever allocation: [public-source research and results](docs/company-research.md). The strict matching allocator covered 738/1,800 synthetic unfilled posts versus 707 for a safe greedy baseline, with zero measured eligibility violations. This is a stress fixture, not Shramii's internal data or an official integration.

## Local operations console
Set `AGENT_API_TOKEN` (local secret) and start `python serve.py`. Open http://127.0.0.1:8000. The console calls authenticated FastAPI endpoints and actual LangGraph operations, including idempotent call events, separate dispatch-ready/hold listings, human queue and scenario comparison. For voice, install optional requirements and download checkpoints as in [voice guide](docs/voice.md), then set `TTS_MODEL_DIR=tts_models` and `ASR_MODEL_DIR=asr_models`. The UI can play actual Hindi/English voice prompts and transcribe a user-consented file. Use mock data only; a production deployment still requires tenancy, consent, provider authentication and monitoring.

### Additional verification
- [Actual offline voice API route tests](results/http_e2e.json) and [reproducible verifier](verify_audio_api.py). Actual ASGI requests produced audio and transcript, then invoked the LangGraph decision path, replay, schedule and shift research. Local browser executable/download was unavailable; a separate GitHub browser regression is included.
- [Three-minute submission walkthrough](media/Shramii-Voice-AI-Agent-Demo.mp4) (AI narration, measured outputs and company extension; no personal voice recording).

### Hosted evaluator mode
`python render_start.py` serves public, isolated fictional-data sessions (bounded and expiring). It executes the same actual graph and coverage engine but never connects to production databases. System/browser TTS is optional; genuine local Piper/Vosk voice inference remains in the separately tested local mode. No real phone calls or private voice recordings. Session isolation regression added (12 total local tests passed).

## Live reviewer console and intent training
[Live application](https://shramii-shiftrelay-vijay.onrender.com) · [Verified live tests](results/live_host_check.json) · [Passed desktop/mobile Chromium and real DB CI](https://github.com/teambugbusters00/Shramii-Voice-AI-Agent-/actions/runs/52782993758). Public sessions are isolated mock data; system voice depends on device; genuine offline Piper/Vosk local mode is documented separately.

New independent supervised [intent training](docs/intent-training.md): official CLINC150 crowdsourced English corpus, 15,000 training rows, 4,500 official held-out rows, 90.53% top-1, 90.43% macro F1, 98.46% accepted precision at 72.04% coverage, 4.50% OOS false acceptance. Test is general English NLU, not Shramii-specific phone-call accuracy. Optional local classifier is advisory only; scheduling remains deterministic. [Measured report](results/intent_metrics.json).

## Bounded conversation and fallback
[Session-control design and negative local LLM check](docs/session-control.md). The multi-turn API stops on terminal decisions, timeout, retry/estimated-token exhaustion, or repeated off-topic questions; known FAQs answer and redirect, no unbounded history. 15 local regression tests passed. Real local Qwen 0.5B smoke run yielded 0/3 strict schema-valid proposals; this negative result is retained and the unsafe model is not enabled for scheduling. The trained CLINC advisory classifier and deterministic workflow remain separate.

## ShiftRelay Voice Agent Studio (v2)

[Open the hosted reviewer workspace](https://shramii-shiftrelay-vijay.onrender.com). The new console includes agent configuration, bilingual voice/text playground, bounded multi-turn sessions, workspace FAQ, call history, human review, dispatch and workforce coverage, a signed webhook and a developer integration panel. Each fictional hosted workspace has a separate session identifier and bearer key. Existing conversations retain their starting configuration.

[Developer API reference and Python integration](docs/integration-api.md). The authenticated OpenAPI document and webhook test are available in the developer panel. Configure `GROQ_API_KEY` and/or `GEMINI_API_KEY` on the server (never expose keys to clients). `GEMINI_MODEL` selects the Gemini model; actual provider availability and extraction mode are reported separately. If a provider fails, deterministic extraction and the safety gate remain active. The public sandbox is bounded and does not use live customer data or connect to a phone carrier. Local offline speech adapters and real-database integration remain available separately.
