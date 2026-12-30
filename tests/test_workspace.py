import hashlib,hmac,time,json,os
import pytest
from fastapi.testclient import TestClient
from agent import Store,extract,provider_status
from serve import create_app

def workspace():
    db=Store();db.seed();return db,TestClient(create_app(db,"workspace-test")),{"Authorization":"Bearer workspace-test"}

def test_agent_configuration_affects_session_and_invariants():
    db,c,h=workspace()
    assert c.get("/v1/agent").status_code==401
    old=c.get("/v1/agent",headers=h).json()
    assert old["config"]["max_turns"]==4
    assert c.patch("/v1/agent",headers=h,json={"max_turns":999}).status_code==422
    assert c.patch("/v1/agent",headers=h,json={"urgent_handoff":False}).status_code==422
    x=c.patch("/v1/agent",headers=h,json={"name":"Hindi Repair Assistant","language":"hi","max_turns":3,"off_topic_redirects":0,"model_provider":"offline"}).json()
    assert x["config"]["name"]=="Hindi Repair Assistant" and x["model_mode"]=="offline"
    r=c.post("/v1/conversation/start",headers=h,json={"visit_id":"V01"}).json()
    assert r["language"]=="hi" and r["max_turns"]==3 and "नमस्ते" in r["prompt"]
    sid=r["session_id"];u=f"/v1/conversation/{sid}/turn"
    assert c.post(u,headers=h,json={"text":"एक"}).json()["action"]=="ask_details"
    r=c.post(u,headers=h,json={"text":"फ्रिज खराब है, पास मंदिर, सुबह नौ"}).json()
    assert r["graph_result"]["decision"]=="confirmed"
    s=c.get(f"/v1/conversation/{sid}",headers=h).json()
    assert s["status"]=="completed" and len(s["history"])>=4
    m=c.get("/v1/metrics",headers=h).json()
    assert m["confirmed"]==1 and m["calls"]==1 and m["completed_sessions"]==1
    doc=c.get("/v1/calls",headers=h).json()["items"][0]
    assert doc["conversation_history"] and doc["session_context"]["language"]=="hi"

def test_hmac_webhook_replay_invalid_stale():
    db,c,h=workspace()
    x=c.get("/v1/integrations",headers=h).json()
    secret=x["webhook"]["secret"]
    p={"event_id":"provider-1","visit_id":"V02","choice":"2","detail":""}
    raw=json.dumps(p,separators=(",",":")).encode()
    def sign(raw,ts):
        return {"Content-Type":"application/json","X-ShiftRelay-Timestamp":ts,"X-ShiftRelay-Signature":"sha256="+hmac.new(secret.encode(),ts.encode()+b"."+raw,hashlib.sha256).hexdigest()}
    ts=str(int(time.time()))
    assert c.post("/v1/webhooks/inbound",content=raw).status_code==401
    headers=sign(raw,ts)
    assert c.post("/v1/webhooks/inbound",content=raw+b" ",headers=headers).status_code==401
    assert c.post("/v1/webhooks/inbound",content=raw,headers=sign(raw,str(int(time.time())-400))).status_code==401
    r=c.post("/v1/webhooks/inbound",content=raw,headers=headers)
    assert r.status_code==200 and r.json()["result"]["decision"]=="cancel"
    assert c.post("/v1/webhooks/inbound",content=raw,headers=headers).json()["replayed"]
    assert c.get("/v1/metrics",headers=h).json()["calls"]==1
    feed=c.get("/v1/webhooks/events",headers=h).json()
    assert len(feed["items"])==1 and feed["items"][0]["data"]["decision"]=="cancel"
    modified=json.dumps({**p,"choice":"1"}).encode()
    assert c.post("/v1/webhooks/inbound",content=modified,headers=sign(modified,ts)).status_code==409
    schema=c.get("/v1/openapi",headers=h).json()
    assert "/v1/webhooks/inbound" in schema["paths"] and "bearerAuth" in schema["components"]["securitySchemes"]

def test_knowledge_scoped_to_workspace():
    _,a,h=workspace();_,b,h2=workspace()
    item=a.post("/v1/knowledge",headers=h,json={"keywords":["holiday availability"],"answer":"Mock visits are closed on that holiday."}).json()
    assert a.post("/v1/knowledge/search",headers=h,json={"text":"holiday availability"}).json()["faq_id"]==item["id"]
    assert b.post("/v1/knowledge/search",headers=h2,json={"text":"holiday availability"}).json()["faq_id"] is None
    r=a.post("/v1/conversation/start",headers=h,json={"visit_id":"V03"}).json()
    v=a.post(f'/v1/conversation/{r["session_id"]}/turn',headers=h,json={"text":"holiday availability?"}).json()
    assert v["action"]=="faq_return_to_task" and v["faq_id"]==item["id"]
    assert a.delete("/v1/knowledge/"+item["id"],headers=h).json()["deleted"]
    assert a.delete("/v1/knowledge/FAQ-01",headers=h).status_code==403

def test_gemini_adapter_strict_fallback(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY","test-only");monkeypatch.delenv("GROQ_API_KEY",raising=False)
    monkeypatch.setenv("GEMINI_MODEL","gemini-3.5-flash-lite")
    import requests
    class Response:
        def raise_for_status(self):pass
        def json(self):
            return {"candidates":[{"content":{"parts":[{"text":json.dumps({"problem":"Fridge not cooling","landmark":"Clock Tower","preferred_slot":"16:00","urgent":False})}]}}]}
    def post(url,**kwargs):
        assert kwargs["headers"]["x-goog-api-key"]=="test-only" and "test-only" not in url
        assert kwargs["json"]["generationConfig"]["maxOutputTokens"]==192
        return Response()
    monkeypatch.setattr(requests,"post",post)
    assert provider_status()["gemini"]
    result,mode=extract("Fridge not cooling, landmark: Clock Tower, 09:00",provider="gemini")
    assert mode=="langchain_gemini" and result.preferred_slot=="09:00"
    def fail(*a,**k):raise RuntimeError("test quota error")
    monkeypatch.setattr(requests,"post",fail)
    result,mode=extract("There is a burning smell from the washing machine.",provider="gemini")
    assert mode=="model_error_offline_fallback" and result.urgent
