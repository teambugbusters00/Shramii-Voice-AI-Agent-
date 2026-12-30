from fastapi.testclient import TestClient
from serve import create_app
from agent import Store

def test_hosted_transcription_consent_and_provider(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY","test-only")
    import serve
    monkeypatch.setattr(serve,"_asr_requests",0)
    calls=[]
    class Result:
        status_code=200
        ok=True
        def json(self):return {"text":"Fridge is not cooling."}
    def post(url,**kw):
        assert url=="https://api.groq.com/openai/v1/audio/transcriptions"
        assert kw["data"]["language"]=="en" and "test-only" not in url
        calls.append(1);return Result()
    monkeypatch.setattr(serve.requests,"post",post)
    db=Store();db.seed();client=TestClient(create_app(db,"test"))
    h={"Authorization":"Bearer test","Content-Type":"audio/webm"}
    assert client.post("/v1/transcribe/en",content=b"audio",headers=h).status_code==403
    h["X-Audio-Consent"]="confirmed"
    response=client.post("/v1/transcribe/en",content=b"audio",headers=h)
    assert response.status_code==200 and response.json()["transcript"]=="Fridge is not cooling."
    for _ in range(7):assert client.post("/v1/transcribe/en",content=b"audio",headers=h).status_code==200
    assert client.post("/v1/transcribe/en",content=b"audio",headers=h).status_code==429
    assert len(calls)==8


def test_public_speech_budget_recovers_after_window(monkeypatch):
    import serve
    monkeypatch.setattr(serve,"_asr_requests",20)
    monkeypatch.setattr(serve,"_asr_window",serve.monotonic()-901)
    monkeypatch.setenv("GROQ_API_KEY","test-only")
    class Result:
        ok=True;status_code=200
        def json(self):return {"text":"Confirm."}
    monkeypatch.setattr(serve.requests,"post",lambda *a,**k:Result())
    assert serve.hosted_transcribe(b"audio","en","audio/webm")["transcript"]=="Confirm."
    assert serve._asr_requests==1
