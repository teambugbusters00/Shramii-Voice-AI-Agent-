# Shramii Voice AI Agent | Vijay Ramdev

A consent-safe, three-agent repair-visit confirmation and dispatch system with **ShiftRelay Voice Agent Studio**, a hosted bilingual voice and API integration workspace. The assignment accepts text simulation; no real customers are contacted. The scenario has 10 booked visits, 3 technicians and 4 mock waitlist customers. All sample personal details and fares are fictional.

## Reviewer quick start

- **[Open ShiftRelay Voice Agent Studio](https://shramii-shiftrelay-vijay.onrender.com)** — hosted reviewer workspace.
- **[Final recorded pitch / walkthrough](https://drive.google.com/open?id=13oK9Q0vL_fJKKNSm2mFEs2XGsn3yuWSZ)**.
- **[Technical pitch deck (PDF)](https://drive.google.com/open?id=1bejwvbe0nDmG2HDj6izvaXuXFz8Noesj)** — architecture, complete assignment flow, evidence, reviewer instructions and limitations.
- **[Latest verified runtime commit](https://github.com/teambugbusters00/Shramii-Voice-AI-Agent-/commit/f12f93ad125102901173778412cfaa4dab6b1ee2)** · **[passing CI run](https://github.com/teambugbusters00/Shramii-Voice-AI-Agent-/actions/runs/52810082162)** · 31/31 earlier regression tests; [38/38 updated backend tests and all 10 scenario checks](https://github.com/teambugbusters00/Shramii-Voice-AI-Agent-/actions/runs/52835031898/job/163554085337). Updated browser checks are separately verified by CI.

- **[Successful LangSmith trace (V01 confirmation)](https://aws.smith.langchain.com/public/536b79cb-034c-42d2-8ad0-60be58685614/r)** · **[Failed LangSmith trace (intentional V99 unknown visit)](https://aws.smith.langchain.com/public/fe3030da-c43d-4899-b56b-26d49b0890a8/r)** · [Verified hosted trace CI](https://github.com/teambugbusters00/Shramii-Voice-AI-Agent-/actions/runs/52833687951). Both are complete graph roots using fictional data.

The dashboard includes a responsive connected workflow and scaling graph, a dedicated **Voice Cloning** model page, and **Observability** with the verified public LangSmith traces. The workflow map reports recorded input-token estimates rather than fabricated billed usage. Mobile uses a vertical diagram so all nodes fit the viewport.

Both hosted services are on free Render instances and may sleep. Before testing, open the [main service health check](https://shramii-shiftrelay-vijay.onrender.com/health) and [voice engine health check](https://shramii-shiftrelay-voice-engine.onrender.com/health), wait until both report healthy, and then open the main application.

1. Enter **Voice Playground**, select a fictional open visit and English.
2. Confirm the microphone/transcription consent checkbox. Choose **Start voice conversation** and allow microphone access in the browser. Speak when **Listening** appears; use **Finish speaking** to send immediately, or **Talk to agent** to resume after a pause.
3. Speak a choice (confirm, cancel, reschedule), then provide an appliance issue, nearby landmark and available preferred slot, for example: “Fridge not cooling, near Clock Tower, nine AM.”
4. Observe the transcript, voice response, terminal outcome, human-review queue or dispatch schedule. When ordinary details are incomplete, the agent asks one targeted follow-up before safely escalating; ambiguous, urgent or conflicting details still route to human review. Try an off-topic request to see bounded recovery. Use typed input if microphone permission is unavailable.
5. The developer panel exposes authenticated integration examples and a signed mock webhook. No third-party key is needed for the isolated public evaluator session.

**Important:** the browser microphone path and hosted voice engine are working, but this is not a zero-latency or production calling claim. The optional Twilio trial rejected the outbound call with error 21219; do not treat it as verified phone delivery. Reviewers can use the browser without a phone call or owner-issued access code. Fast mode waits up to eight seconds for initial cloned audio before using labeled device speech; optional Wait for cloned voice permits longer startup. Captions reveal progressively during playback (approximate timing, not word-level alignment). Hosted recognition submits after a detected pause; browser recognition can show interim text.

## Hosted voice architecture and measured limitations

```mermaid
flowchart TD
    MIC["Consented browser microphone"] --> ASR["Groq Whisper speech recognition"]
    ASR --> POLICY["Bounded LangGraph conversation policy"]
    POLICY -->|"Missing explicit details"| CLARIFY["One bounded clarification"]
    CLARIFY --> MIC
    POLICY --> MODEL["Groq or Gemini structured extraction"]
    MODEL --> VALIDATE["Schema validation and deterministic safety gate"]
    MODEL -->|"Provider unavailable or invalid output"| FALLBACK["Deterministic fallback"]
    FALLBACK --> VALIDATE
    VALIDATE --> DECISION{"Validated decision"}
    DECISION -->|"Confirm or safely allocate"| SQL["Relational booking and dispatch data"]
    DECISION -->|"Missing, ambiguous or urgent"| REVIEW["Human review queue"]
    DECISION -->|"Cancel or postpone"| SQL
    SQL --> LOG["SQL outbox and MongoDB decision logs"]
    REVIEW --> LOG
    LOG --> RESPONSE["Eligible agent response"]
    RESPONSE -->|"Fixed English prompt"| CACHE["Cached AI-synthesized audio"]
    RESPONSE -->|"Eligible dynamic English reply"| VOICE["Authenticated Render voice engine: ZipVoice INT8"]
    VOICE --> STREAM["Streamed audio segments"]
    CACHE --> PLAY["Browser playback"]
    STREAM --> PLAY
    RESPONSE -->|"Hindi, custom or unsupported"| DEVICE["Device speech fallback"]
    DEVICE --> PLAY
```

The original [assignment graph](docs/graph.mmd) is retained as a separate Mermaid source.

- Six cached English prompts are local Chatterbox-cloned, AI-synthesized recordings. Live dynamic English synthesis is provided by a separate free CPU service running **ZipVoice INT8**, conditioned on an approved AI-generated clip derived from Vijay's original Chatterbox clone. The interface discloses AI synthesis; raw original recording, model conditionings/speaker embeddings and credentials are not published.
- Dynamic audio is restricted to the authenticated workspace's eligible latest agent reply, with finite synthesis budgets. No unrestricted text-to-cloned-voice API is exposed. Hindi/custom configuration and errors fall back to device speech where supported. Fixed audio avoids model startup for common prompts.
- On the measured free CPU streaming test, first audio arrived at **27.44 s**; five audio segments completed in **59.32 s** total for **4.89 s** of generated audio. The prior nonstreaming run took **60.6 s**. These are measured examples, not a latency guarantee; streaming permits earlier playback, but free CPU is slow. The free voice service admits only one synthesis at a time plus one waiting request (maximum 12-second wait). Additional or timed-out requests receive a 429 and fall back to device speech, rather than starting another model or consuming paid compute. Health reports active and queued counts; multiple independent browser workspaces remain supported. 
- The voice engine does not require a paid service for this deployment. Free-tier availability and cold-start times can vary. The voice engine binds HTTP before model loading; its health response reports whether the model has loaded, and the first eligible authenticated dynamic reply loads it under the single-inference gate. Clear the microphone consent checkbox to disable automatic speech submission. Only use fictional or explicitly consented audio.
- API routes require a workspace bearer key; service-to-service voice requests use a separate server-held token. The browser never receives the provider API keys. Session and retry budgets prevent an unbounded conversation. See [developer integration](docs/integration-api.md), [fixed voice provenance](docs/fixed-voice.md), [Twilio trial notes](docs/twilio-trial.md) and [local voice guide](docs/voice.md).

### Hosted environment configuration

Configure secrets on the host, not in client code or the repository. Names only:

| Service | Environment variables |
|---|---|
| Main agent | `GROQ_API_KEY`, `GROQ_MODEL` (optional), `GEMINI_API_KEY`, `GEMINI_MODEL` (optional), `SHIFTRELAY_VOICE_SERVICE_URL`, `SHIFTRELAY_VOICE_SERVICE_TOKEN` |
| Separate voice engine | `SHIFTRELAY_VOICE_SERVICE_TOKEN`, `PORT` (platform assigned) |
| Local authenticated API | `AGENT_API_TOKEN`, `TTS_MODEL_DIR`, `ASR_MODEL_DIR` |
| Real database adapter testing | `POSTGRES_DSN`, `MONGODB_URI` (isolated fixtures only) |

The original offline/local voice mode, real PostgreSQL + MongoDB integration proof, diagrams, test data, traces and research below remain part of the submission.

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
- `LANGSMITH_API_KEY`, `LANGSMITH_TRACING=true`, `LANGSMITH_PROJECT=shramii-voice-agent`: enables hosted trace upload with the real LangSmith SDK. Run `python trace_demo.py` to get actual successful and intentionally failed graph trace URLs. The dedicated **LangSmith synthetic trace verification** GitHub Actions workflow tests only fictional data and verifies both successful and failed hosted traces by reading the run back. Configure repository secrets `LANGSMITH_API_KEY` and, if needed, `LANGSMITH_WORKSPACE_ID` (Settings → General in LangSmith), and optionally repository variable `LANGSMITH_ENDPOINT` if a different LangSmith cloud is used. This assignment's configured account is on AWS US, so the dedicated verifier targets `https://aws.api.smith.langchain.com` by default. The original 403 was resolved using AWS US; [AWS hosted read-back passed](https://github.com/teambugbusters00/Shramii-Voice-AI-Agent-/actions/runs/52833266704). The reviewer verifier explicitly selects the complete graph root for each fixture, verifies its outcome remotely, and shares only the two predefined fictional traces. Both full-graph reviewer links above were shared and read back successfully from LangSmith. No reviewer conversations are traced by this workflow.

Default quick start uses actual LangGraph + LangChain, SQLite for SQL storage and mongomock for Mongo-like storage. The alternate database adapters passed real PostgreSQL 16 and MongoDB 7 service integration in [GitHub Actions run 52778799570](https://github.com/teambugbusters00/Shramii-Voice-AI-Agent-/actions/runs/52778799570). Hosted synthetic trace evidence is verified; real phone delivery is not verified. The hosted evaluator voice path is documented above.

## Three agents
- Calling: simulated prompt, DTMF choices, wrong key, no answer, opt-out; exhaustive event logging.
- Detail: Hindi/English -> validated JSON; deterministic fallback with optional model; precision-first lexical retrieval over four mock FAQ documents with IDs, grounded answers; unknown total repair quote escalates. The explicit [mock service price list](docs/price-list.md) is also shown in the Knowledge Base dashboard.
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

**Local measured result:** 8/8 required scenarios plus 2 normal cases matched expected outcomes; 7 core pytest regression tests passed (11 total with shift guard/API extension), including duplicate event replay, unique slot, alternate slot, Mongo failure recovery and rollback. This is historical test-fixture correctness, not model accuracy. The later runtime release has 27/27 local regression tests passing. Three dispatch-ready visits; seven held for manual review; two accepted waitlist fills. Inspect [observed run log](results/run.log) and [actual JSON](results/demo.json).

## Submission items
- [Workflow diagram](docs/graph.mmd) (generated from actual graph) and [integration design](docs/integration.md).
- [PostgreSQL schema](schema.sql), [SQL query](docs/queries.sql), [MongoDB queries](docs/mongo_queries.js); see saved documents in demo JSON.
- [Ten bilingual JSONL examples](data/training_examples.jsonl), manually specified illustrative targets; no training claimed.
- [Success trace](results/trace_successful.json), [failed trace](results/trace_failed.json): local graph callback capture; see the verified public hosted trace links above.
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
`python render_start.py` serves public, isolated fictional-data sessions (bounded and expiring). It executes the same actual graph and coverage engine but never connects to production databases. The current reviewer mode supports consented Groq Whisper microphone transcription, six cached English AI-synthesized prompts and restricted streamed dynamic voice synthesis, alongside device speech fallback. Genuine local Piper/Vosk voice inference remains in the separately tested local mode. No successful real outbound call is claimed. Session isolation is covered by the regression suite.

## Live reviewer console and intent training
[Live application](https://shramii-shiftrelay-vijay.onrender.com) · [Verified live tests](results/live_host_check.json) · [Passed desktop/mobile Chromium and real DB CI](https://github.com/teambugbusters00/Shramii-Voice-AI-Agent-/actions/runs/52782993758). Public sessions are isolated mock data. The latest hosted browser voice path and device fallback are explained in the reviewer quick start above; genuine offline Piper/Vosk local mode remains documented separately.

New independent supervised [intent training](docs/intent-training.md): official CLINC150 crowdsourced English corpus, 15,000 training rows, 4,500 official held-out rows, 90.53% top-1, 90.43% macro F1, 98.46% accepted precision at 72.04% coverage, 4.50% OOS false acceptance. Test is general English NLU, not Shramii-specific phone-call accuracy. Optional local classifier is advisory only; scheduling remains deterministic. [Measured report](results/intent_metrics.json).

## Bounded conversation and fallback
[Session-control design and negative local LLM check](docs/session-control.md). The multi-turn API stops on terminal decisions, timeout, retry/estimated-token exhaustion, or repeated off-topic questions; known FAQs answer and redirect, no unbounded history. 15 local regression tests passed. Real local Qwen 0.5B smoke run yielded 0/3 strict schema-valid proposals; this negative result is retained and the unsafe model is not enabled for scheduling. The trained CLINC advisory classifier and deterministic workflow remain separate.

## ShiftRelay Voice Agent Studio (v2)

[Open the hosted reviewer workspace](https://shramii-shiftrelay-vijay.onrender.com). The new console includes agent configuration, bilingual voice/text playground, bounded multi-turn sessions, workspace FAQ, call history, human review, dispatch and workforce coverage, a signed webhook and a developer integration panel. Each fictional hosted workspace has a separate session identifier and bearer key. Existing conversations retain their starting configuration.

[Developer API reference and Python integration](docs/integration-api.md). The authenticated OpenAPI document and webhook test are available in the developer panel. Configure `GROQ_API_KEY` and/or `GEMINI_API_KEY` on the server (never expose keys to clients). `GEMINI_MODEL` selects the Gemini model; actual provider availability and extraction mode are reported separately. If a provider fails, deterministic extraction and the safety gate remain active. The public sandbox is bounded and does not use live customer data. A separate optional, consent-gated Twilio trial integration exists, but carrier delivery was rejected (21219) and is not represented as a working live-call path. Local offline speech adapters and real-database integration remain available separately.
