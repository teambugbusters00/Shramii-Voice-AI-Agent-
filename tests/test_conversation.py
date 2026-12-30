from conversation_policy import Session
from fastapi.testclient import TestClient
from serve import create_app
from agent import Store
def test_retry_stop_and_timeout():
    s=Session("V01","t");assert s.turn("7")["action"]=="retry"
    assert s.turn("8")["reason"]=="invalid_retry_exhausted"
    assert s.turn("1")["action"]=="already_closed"
    s=Session("V02","t");assert s.turn("1",now=s.last+121)["reason"]=="idle_timeout"
    s=Session("V03","t");assert s.turn("1")["action"]=="ask_details"
    assert s.turn("x"*1000)["reason"]=="budget_exhausted"
def test_safety_and_real_graph_conversation():
    s=Session("V04","t");assert s.turn("Do not call again")["reason"]=="opt_out"
    s=Session("V04","t");assert s.turn("Do not call me again")["reason"]=="opt_out"
    s=Session("V05","t");assert s.turn("burning smell")["reason"]=="urgent_handoff"
    db=Store();db.seed();c=TestClient(create_app(db,"test"));h={"Authorization":"Bearer test"}
    a=c.post("/v1/conversation/start",json={"visit_id":"V01"},headers=h).json()["session_id"]
    url=f"/v1/conversation/{a}/turn"
    assert c.post(url,json={"text":"1"},headers=h).json()["action"]=="ask_details"
    r=c.post(url,json={"text":"Fridge not cooling, landmark: Clock Tower, 09:00"},headers=h).json()
    assert r["graph_result"]["decision"]=="confirmed" and r["action"]=="stop"
    assert c.post(url,json={"text":"hello"},headers=h).json()["action"]=="already_closed"

def test_offtopic_redirect_and_faq_return():
    s=Session("V01","t");assert s.turn("Tell me a joke")["action"]=="redirect"
    assert s.turn("What is the weather?")["reason"]=="repeated_off_topic"
    s=Session("V02","t");assert s.turn("1")["action"]=="ask_details"
    r=s.turn("What is the inspection fee?");assert r["action"]=="faq_return_to_task" and r["faq_id"]=="FAQ-01"
    assert s.turn("Fridge not cooling, landmark: Clock Tower, 09:00")["action"]=="stop"


def test_spoken_choice_paraphrases_and_punctuation():
    from conversation_policy import explicit_choice
    assert explicit_choice("One.")=="1"
    assert explicit_choice("One, I would like to confirm my appointment.")=="1"
    assert explicit_choice("2, please cancel.")=="2"
    assert explicit_choice("One, cancel it.") is None
    assert explicit_choice("Yes, I would like to confirm my appointment.")=="1"
    assert explicit_choice("Please reschedule my visit.")=="3"
    assert explicit_choice("Please cancel my visit!")=="2"
    assert explicit_choice("I do not want to cancel.") is None
    assert explicit_choice("Confirm or cancel") is None
    assert explicit_choice("How do I cancel?") is None


def test_agent_clarifies_missing_detail_once_and_safely_combines():
    db=Store();db.seed();c=TestClient(create_app(db,"clarify-test"));h={"Authorization":"Bearer clarify-test"}
    c.patch('/v1/agent',headers=h,json={"model_provider":"offline"})
    sid=c.post('/v1/conversation/start',json={"visit_id":"V01"},headers=h).json()['session_id'];url=f'/v1/conversation/{sid}/turn'
    assert c.post(url,json={"text":"Confirm."},headers=h).json()['action']=='ask_details'
    missing=c.post(url,json={"text":"Fridge not cooling, near Clock Tower"},headers=h).json()
    assert missing['action']=='clarify_details' and missing['missing_fields']==['preferred_slot']
    result=c.post(url,json={"text":"nine"},headers=h).json();assert result['graph_result']['decision']=='confirmed'
    s=Session('V02','ambiguity');s.turn('1');assert s.turn('Maybe sometime after lunch')['action']=='stop'
    s=Session('V03','limit');s.turn('1');assert s.turn('Fridge not cooling')['action']=='clarify_details';assert s.turn('No idea')['action']=='stop'

def test_conflicting_slots_are_not_silently_invented():
    from agent import fallback
    d=fallback('Fridge not cooling, near Clock Tower, 09:00 or 11:00')
    assert d.ambiguous and d.preferred_slot is None
    d=fallback('near Clock Tower; fridge not cooling; nine in the morning')
    assert d.problem=='fridge not cooling' and d.preferred_slot=='09:00'

def test_stale_conversation_does_not_block_next_session(monkeypatch):
    import serve
    db=Store();db.seed();c=TestClient(create_app(db,'stale-test'));h={'Authorization':'Bearer stale-test'}
    first=c.post('/v1/conversation/start',headers=h,json={'visit_id':'V01'}).json()['session_id'];base=serve.monotonic()
    monkeypatch.setattr(serve,'monotonic',lambda:base+360)
    r=c.post('/v1/conversation/start',headers=h,json={'visit_id':'V01'})
    assert r.status_code==200 and r.json()['session_id']!=first
    history=c.get('/v1/conversation/'+first,headers=h).json();assert history['status']=='completed' and history['terminal_reason']=='idle_timeout'
