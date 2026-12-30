from fastapi.testclient import TestClient
from render_start import app,sessions
def test_public_session_isolation():
    with TestClient(app) as c:
        assert c.get("/health").json()["public_mode"] is True
        a=c.post("/sandbox/new").json()["token"];b=c.post("/sandbox/new").json()["token"]
        ah={"Authorization":"Bearer "+a};bh={"Authorization":"Bearer "+b}
        assert c.get(f"/sandbox/{a}/v1/schedule",headers=bh).status_code==401
        ev={"event_id":"test","visit_id":"V01","choice":"1","detail":"Fridge not cooling, landmark: Clock Tower, 09:00"}
        assert c.post(f"/sandbox/{a}/v1/call-events",headers=ah,json=ev).json()["result"]["decision"]=="confirmed"
        assert len(c.get(f"/sandbox/{a}/v1/schedule",headers=ah).json()["dispatch_ready"])==1
        assert len(c.get(f"/sandbox/{b}/v1/schedule",headers=bh).json()["dispatch_ready"])==0
