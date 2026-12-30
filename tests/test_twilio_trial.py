from fastapi import FastAPI
from fastapi.testclient import TestClient
from twilio_trial import mount_twilio,signature
from urllib.parse import urlencode
from xml.etree.ElementTree import fromstring

def test_trial_signature_scope_and_replay(monkeypatch):
    base="https://mock.example";token="test-only-secret";account="AC"+"1"*32
    phone="+15005550006";caller="+15005550007"
    for k,v in {"TWILIO_AUTH_TOKEN":token,"TWILIO_ACCOUNT_SID":account,"TWILIO_PHONE_NUMBER":phone,"TWILIO_ALLOWED_CALLER":caller,"TWILIO_WEBHOOK_BASE":base}.items():monkeypatch.setenv(k,v)
    app=FastAPI();mount_twilio(app);client=TestClient(app)
    common={"CallSid":"CA"+"2"*32,"AccountSid":account,"To":phone,"From":caller}
    def post(path,fields,valid=True):
        pairs=list(fields.items())
        return client.post(path,content=urlencode(pairs),headers={"Content-Type":"application/x-www-form-urlencoded","X-Twilio-Signature":signature(token,base+path,pairs) if valid else "bad"})
    assert client.get("/twilio/status").json()["configured"]
    assert post("/twilio/voice",common,False).status_code==401
    assert post("/twilio/voice",{**common,"From":"+15005550008"}).status_code==403
    r=post("/twilio/voice",common)
    assert r.status_code==200 and fromstring(r.text).find("Gather") is not None
    assert fromstring(r.text).find("Gather/Play").text==base+"/assets/voice/greeting.mp3"
    assert "AI-synthesized" in r.text
    assert post("/twilio/voice",common).text==r.text
    r=post("/twilio/turn?step=1",{**common,"Digits":"1"})
    assert r.status_code==200 and fromstring(r.text).find("Gather").get("input")=="speech"
    assert fromstring(r.text).find("Gather/Play").text==base+"/assets/voice/details.mp3"
    r=post("/twilio/turn?step=2",{**common,"SpeechResult":"Fridge not cooling, landmark: Clock Tower, 09:00"})
    assert r.status_code==200 and fromstring(r.text).find("Hangup") is not None and "No real booking was changed" in r.text
    assert fromstring(r.text).find("Play").text==base+"/assets/voice/confirmed.mp3"
    assert post("/twilio/turn?step=2",{**common,"SpeechResult":"Fridge not cooling, landmark: Clock Tower, 09:00"}).text==r.text

def test_one_shot_outbound_is_scoped(monkeypatch):
    import time,requests
    base="https://mock.example";account="AC"+"1"*32;phone="+15005550006";caller="+15005550007";secret="x"*40
    for k,v in {"TWILIO_AUTH_TOKEN":"not-real","TWILIO_ACCOUNT_SID":account,"TWILIO_PHONE_NUMBER":phone,"TWILIO_ALLOWED_CALLER":caller,"TWILIO_WEBHOOK_BASE":base,"TWILIO_TEST_TRIGGER":secret,"TWILIO_TEST_EXPIRY":str(int(time.time())+300)}.items():monkeypatch.setenv(k,v)
    seen=[]
    class R:
        ok=True
        def json(self):return {"sid":"CA"+"3"*32,"status":"queued"}
    def fake_post(url,**kwargs):
        seen.append(kwargs)
        assert kwargs["data"]["To"]==caller and kwargs["data"]["From"]==phone and kwargs["data"]["TimeLimit"]=="90"
        return R()
    monkeypatch.setattr(requests,"post",fake_post)
    app=FastAPI();mount_twilio(app);c=TestClient(app)
    payload={"phone":caller,"consent":True}
    assert c.post("/twilio/test-call",json=payload).status_code==401
    auth={"Authorization":"Bearer "+secret}
    assert c.post("/twilio/test-call",headers=auth,json={"phone":"+15005550008","consent":True}).status_code==403
    assert c.post("/twilio/test-call",headers=auth,json={**payload,"consent":False}).status_code==403
    assert c.post("/twilio/test-call",headers=auth,json=payload).json()["accepted"]
    assert c.post("/twilio/test-call",headers=auth,json=payload).status_code==409
    assert len(seen)==1
