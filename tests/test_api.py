from fastapi.testclient import TestClient
from serve import create_app
from agent import Store
def test_auth_idempotency_and_handoff():
    db=Store();db.seed();client=TestClient(create_app(db,"test-only"))
    token={"Authorization":"Bearer test-only"}
    assert client.get("/health").status_code==200
    assert client.get("/v1/schedule").status_code==401
    event={"event_id":"event-unique","visit_id":"V03","choice":"1","detail":"Actually, I will not be home"}
    r=client.post("/v1/call-events",json=event,headers=token);assert r.status_code==200 and r.json()["result"]["replacement"]=="W11"
    r=client.post("/v1/call-events",json=event,headers=token);assert r.json()["replayed"]
    assert client.post("/v1/call-events",json={**event,"choice":"2"},headers=token).status_code==409
    assert client.post("/v1/call-events",json={**event,"event_id":"unknown","visit_id":"V99"},headers=token).status_code==404
    assert len(client.get("/v1/human-review",headers=token).json()["items"])==1
    closed=client.post("/v1/call-events",json={**event,"event_id":"new-event","choice":"2"},headers=token).json()
    assert closed["result"]["decision"]=="human_closed_visit" and closed["result"]["replacement"] is None
    assert len(client.get("/v1/schedule",headers=token).json()["dispatch_ready"])==1
    assert client.post("/v1/voice",json={"language":"hi","stage":"confirmation"},headers=token).status_code==503
    p=client.get("/v1/shift-coverage/0",headers=token).json();assert p["safe_matching"]["unsafe"]==0
