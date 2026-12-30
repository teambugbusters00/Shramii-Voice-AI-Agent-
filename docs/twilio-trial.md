# Optional Twilio inbound trial

The default reviewer sandbox requires no Twilio account. This optional bridge accepts an inbound call only from one explicitly authorized caller, validates Twilio's signed form webhook and account/number, and handles a fictional repair visit using bounded DTMF and speech turns. It never dials outbound, records audio, connects to a real work order, or contacts real customers. Each call uses an isolated ephemeral mock store; terminal outcomes are spoken and not mixed into reviewer workspaces. It uses offline deterministic extraction to keep webhook response time bounded.

Set server-side environment variables in Render (do not commit or put the Auth Token in the browser client):
- `TWILIO_AUTH_TOKEN`: Twilio account Auth Token for inbound signature verification
- `TWILIO_ACCOUNT_SID`: account identifier
- `TWILIO_PHONE_NUMBER`: the trial number, E.164
- `TWILIO_ALLOWED_CALLER`: your consenting verified test phone number, E.164
- `TWILIO_WEBHOOK_BASE`: deployed HTTPS origin, without a trailing slash

Configure the number's incoming **Voice** webhook as POST `https://<host>/twilio/voice`. The app returns TwiML for Gather and Hangup; it validates the exact signed external URL including the step query. Check `/twilio/status` for configuration availability. This does not establish successful carrier connectivity; carrier-side calls still require verified recipient restrictions, available trial credit, and regional routing. Never upgrade or incur charges without approval. A US number may incur international calling charges on your personal carrier; do not call it without checking your plan. Trial limitations may prevent certain custom audio activities. No real phone call was made by the automated tests.

Official references: https://www.twilio.com/docs/voice/twiml/gather and https://www.twilio.com/docs/usage/webhooks/webhooks-security.
