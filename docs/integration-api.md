# ShiftRelay API v2

The hosted reviewer service uses fictional visits with disposable, isolated workspaces. No actual telephone calls, outbound webhook delivery, or production customer database access occurs. Connect a carrier or CRM through your own authenticated adapter only after adding production consent, durable tenancy, credential rotation, queueing, and operational controls.

## Quick start (Python)

```python
import requests, time, uuid, json, hmac, hashlib
origin = "https://shramii-shiftrelay-vijay.onrender.com"
workspace = requests.post(origin + "/sandbox/new", timeout=60).json()
base = origin + workspace["base_path"]
headers = {"Authorization": "Bearer " + workspace["api_key"]}
def request(method, path, **kwargs):
    response = requests.request(method, base + path, headers=headers, timeout=45, **kwargs)
    response.raise_for_status()
    return response.json()
print(request("GET", "/v1/agent"))
print(request("GET", "/v1/visits"))
session = request("POST", "/v1/conversation/start", json={"visit_id":"V01"})
sid = session["session_id"]
print(request("POST", f"/v1/conversation/{sid}/turn", json={"text":"1"}))
print(request("POST", f"/v1/conversation/{sid}/turn", json={"text":"Fridge not cooling, landmark: Clock Tower, 09:00"}))
print(request("GET", "/v1/metrics"))
```

The session ID in the API path is not the bearer secret. Keep both credentials and the signing key server-side. Workspaces expire after 20 minutes of inactivity and capacity is limited. For a local deployment use your own `AGENT_API_TOKEN` and base URL, without the `/sandbox/{session_id}` prefix.

## Events from a provider or CRM

The webhook accepts a JSON event with unique event ID, fictional visit ID, choice and details. Sign the exact bytes, timestamp, and separator as shown. This is a provider-agnostic inbound callback, not a carrier integration.

```python
integration = request("GET", "/v1/integrations")
secret = integration["webhook"]["secret"].encode()
event = {"event_id": str(uuid.uuid4()), "visit_id":"V02",
         "choice":"2", "detail":""}
raw = json.dumps(event, separators=(",", ":")).encode()
timestamp = str(int(time.time()))
signature = hmac.new(secret, timestamp.encode()+b"."+raw, hashlib.sha256).hexdigest()
response = requests.post(base+"/v1/webhooks/inbound", data=raw, headers={
    "Content-Type":"application/json",
    "X-ShiftRelay-Timestamp":timestamp,
    "X-ShiftRelay-Signature":"sha256="+signature
}, timeout=45)
response.raise_for_status()
print(response.json())
print(request("GET", "/v1/webhooks/events"))
```

Timestamps must be within five minutes. Identical event replays are safe; conflicting event IDs are rejected. Poll the event feed for actual resulting decisions. Never send real customer information to the public sandbox.

## API surfaces

- Agent config, provider status, metrics and visits: `/v1/agent`, `/v1/metrics`, `/v1/visits`.
- Conversation session: `/v1/conversation/start`, `/v1/conversation/{id}/turn`, `/v1/conversation/{id}/end`, `/v1/conversations`.
- Calls, dispatch, human review: `/v1/calls`, `/v1/schedule`, `/v1/human-review`.
- Scoped FAQ CRUD/search: `/v1/knowledge`, `/v1/knowledge/search`.
- Integrations/schema: `/v1/integrations`, `/v1/openapi`, `/v1/webhooks/inbound`, `/v1/webhooks/events`.

Voice playground uses device speech recognition/synthesis when supported; offline Piper/Vosk are optional local adapters. Agent settings govern new sessions, with urgency, opt-out, uncertain availability and duplicate-slot safety rules always enforced. Groq/Gemini server-side structured proposals are optional; the deterministic fallback remains active. Public model usage has a per-process request budget (not a provider billing guarantee).

## Hosted microphone transcription

The Voice Playground offers press-to-record/stop via MediaRecorder in compatible HTTPS browsers. It captures at most 15 seconds, asks explicit consent before uploading, and sends supported audio to the configured Groq Whisper transcription endpoint. Review the transcript before submitting it as a conversation turn. Server audio uploads are capped at 2 MB, four cloud transcriptions per workspace and 20 per process. No recording is persisted in ShiftRelay. If permission, provider configuration or quota fails, type the response; the existing local Vosk mode remains available. Provider quotas/billing are governed by your Groq plan. The mock-provider regression proves request handling and consent, not real-world speech accuracy.

Official source: https://console.groq.com/docs/speech-to-text
