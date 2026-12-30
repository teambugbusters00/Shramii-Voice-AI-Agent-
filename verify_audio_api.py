"""Optional genuine offline audio API integration check with pinned downloaded models."""
import json,tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from serve import create_app
from agent import Store
ROOT=Path(__file__).parent
db=Store();db.seed()
with TestClient(create_app(db,"local-test-only",ROOT/"tts_models",ROOT/"asr_models")) as c:
 h={"Authorization":"Bearer local-test-only"}
 assert c.get("/").status_code==200 and c.get("/v1/schedule").status_code==401
 health=c.get("/health").json();assert health["voice_enabled"] and health["transcription_enabled"]
 voice=c.post("/v1/voice",headers=h,json={"language":"hi","stage":"confirmation"});assert voice.status_code==200 and voice.content[:4]==b"RIFF"
 # Transcribe the actual synthesized English prompt; always requires confirmation.
 en=c.post("/v1/voice",headers=h,json={"language":"en","stage":"confirmation"});assert en.status_code==200
 asr=c.post("/v1/transcribe/en",headers={**h,"Content-Type":"audio/wav"},content=en.content);assert asr.status_code==200 and asr.json()["requires_transcript_confirmation"]
 event={"event_id":"http-test","visit_id":"V01","choice":"1","detail":"Fridge not cooling, landmark: Clock Tower, 09:00"}
 out=c.post("/v1/call-events",headers=h,json=event);assert out.status_code==200 and out.json()["result"]["decision"]=="confirmed"
 replay=c.post("/v1/call-events",headers=h,json=event);assert replay.json()["replayed"]
 schedule=c.get("/v1/schedule",headers=h).json();assert len(schedule["dispatch_ready"])==1
 q=c.get("/v1/shift-coverage/0",headers=h).json();assert q["safe_matching"]["unsafe"]==0
 result={"test_method":"Actual FastAPI ASGI TestClient route invocations, not browser rendering","health":health,"tts":{"status":voice.status_code,"bytes":len(voice.content),"wav_header":voice.content[:4].decode()},"asr":asr.json(),"event":out.json(),"replay":True,"dispatch_ready":schedule["dispatch_ready"],"coverage":{k:{"safe":x["safe_covered"],"unsafe":x["unsafe"]} for k,x in q.items()}}
 (ROOT/"results/http_e2e.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
 print("PASS: HTML route, auth, actual Hindi TTS, English ASR, LangGraph event, replay, schedule and shift coverage")
