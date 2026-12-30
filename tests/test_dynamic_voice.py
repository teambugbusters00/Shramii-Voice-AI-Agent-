from fastapi.testclient import TestClient
from serve import create_app
from agent import Store
import serve

def create():
    db=Store();db.seed();return TestClient(create_app(db,'test-key'))

def test_dynamic_voice_only_latest_original_agent_text(monkeypatch):
    monkeypatch.setenv('SHIFTRELAY_VOICE_SERVICE_URL','https://voice-engine.onrender.com');monkeypatch.setenv('SHIFTRELAY_VOICE_SERVICE_TOKEN','test-secret');calls=[]
    class Result:
        ok=True;headers={'Content-Type':'audio/wav'};content=b'RIFFtest'
    def post(url,**kw):
        assert url=='https://voice-engine.onrender.com/synthesize';assert kw['headers']['Authorization']=='Bearer test-secret';calls.append(kw['json']['text']);return Result()
    monkeypatch.setattr(serve.requests,'post',post)
    c=create();h={'Authorization':'Bearer test-key'}
    start=c.post('/v1/conversation/start',headers=h,json={'visit_id':'V01'}).json();sid=start['session_id'];path=f'/v1/conversation/{sid}/voice/latest'
    assert c.post(path).status_code==401
    assert c.post(path,json={'text':'arbitrary requested phrase'},headers=h).status_code==200
    assert calls==[start['prompt']]
    assert c.post(path,headers=h).status_code==409
    c.patch('/v1/agent',headers=h,json={'greeting_en':'Custom arbitrary prompt'});other=c.post('/v1/conversation/start',headers=h,json={'visit_id':'V02'}).json()
    assert c.post(f"/v1/conversation/{other['session_id']}/voice/latest",headers=h).status_code==403
    assert len(calls)==1
