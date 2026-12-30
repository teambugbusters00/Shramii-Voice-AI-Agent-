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
    assert post("/twilio/voice",common).text==r.text
    r=post("/twilio/turn?step=1",{**common,"Digits":"1"})
    assert r.status_code==200 and fromstring(r.text).find("Gather").get("input")=="speech"
    r=post("/twilio/turn?step=2",{**common,"SpeechResult":"Fridge not cooling, landmark: Clock Tower, 09:00"})
    assert r.status_code==200 and fromstring(r.text).find("Hangup") is not None and "No real booking was changed" in r.text
    assert post("/twilio/turn?step=2",{**common,"SpeechResult":"Fridge not cooling, landmark: Clock Tower, 09:00"}).text==r.text
