# Optional Twilio inbound trial

The default reviewer sandbox requires no Twilio account. This optional bridge accepts an inbound call only from up to five explicitly authorized and Twilio-verified callers, validates Twilio's signed form webhook and account/number, and handles a fictional repair visit using bounded DTMF and speech turns. It never records audio, connects to a real work order, or contacts real customers. Optional outbound test calls are explicitly consented, one-shot, and owner-gated. Each call uses an isolated ephemeral mock store; terminal outcomes are spoken and not mixed into reviewer workspaces. It uses offline deterministic extraction to keep webhook response time bounded.

Set server-side environment variables in Render (do not commit or put the Auth Token in the browser client):
- `TWILIO_AUTH_TOKEN`: Twilio account Auth Token for inbound signature verification
- `TWILIO_ACCOUNT_SID`: account identifier
- `TWILIO_PHONE_NUMBER`: the trial number, E.164
- `TWILIO_ALLOWED_CALLER`: comma-separated consenting verified test phone numbers in E.164, at most five
- `TWILIO_WEBHOOK_BASE`: deployed HTTPS origin, without a trailing slash

Configure the number's incoming **Voice** webhook as POST `https://<host>/twilio/voice`. The app returns TwiML for Gather and Hangup; it validates the exact signed external URL including the step query. Check `/twilio/status` for configuration availability. This does not establish successful carrier connectivity; carrier-side calls still require verified recipient restrictions, available trial credit, and regional routing. Never upgrade or incur charges without approval. A US number may incur international calling charges on your personal carrier; do not call it without checking your plan. Trial limitations may prevent certain custom audio activities. No real phone call was made by the automated tests.

Official references: https://www.twilio.com/docs/voice/twiml/gather and https://www.twilio.com/docs/usage/webhooks/webhooks-security.

## Optional owner-issued outbound trial code

Set a random 32+ character `TWILIO_TEST_TRIGGER` and an absolute Unix-seconds `TWILIO_TEST_EXPIRY` at most 15 minutes in the future. The Voice Playground accepts a verified number, explicit consent and the code. The phone test endpoint only dials an allowlisted number with a 90-second limit, and consumes the code before attempting the request. No automatic retry on errors or timeouts. Remove the trigger after use; never disclose it publicly. No outbound call can start when the code is absent or expired, and the carrier also enforces trial restrictions.


## Voice playback
The signed trial bridge uses the pre-approved public AI-cloned greeting, details and known outcome audio via TwiML `Play`; it discloses synthetic speech and the fictional scenario. Unsupported/dynamic replies use Twilio `Say` (not cloned voice), avoiding synchronous free-CPU inference inside Twilio's webhook deadline. Speech input and DTMF use bounded `Gather`. This is verified through local signed TwiML tests; no live phone delivery is claimed and trial recipient restrictions still apply. No call is placed without verified caller, explicit consent and owner-issued one-use authorization.
