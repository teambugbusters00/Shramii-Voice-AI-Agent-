import json,sqlite3
import pytest
from agent import Store, make_graph, run_case, CASES, fallback, retrieve, TOMORROW

def test_edge_cases_and_waitlist():
    db=Store();db.seed();g=make_graph(db)
    results=[run_case(g,c,db)["result"] for c in CASES]
    assert [r["decision"] for r in results]==[c[4] for c in CASES]
    assert [r["replacement"] for r in results if r.get("replacement")]==["W11","W12"]
    s=db.schedule()
    assert len(s)==10 and len({(r["technician_id"],r["date"],r["slot"]) for r in s})==10
    assert len([r for r in s if r["status"] in ("confirmed","waitlist_confirmed")])==3
    assert db.mongo.count_documents({"requires_human":True})==8
    assert db.q("SELECT do_not_call FROM customers WHERE id='C08'")==[(1,)]
    assert len(db.q("SELECT event_id FROM call_responses"))==10
    assert db.q("SELECT count(*) FROM audit_outbox WHERE delivered=1")==[(10,)]
    old=db.schedule();r=run_case(g,CASES[2],db)
    assert r["replayed"] and db.schedule()==old
    with pytest.raises(ValueError):run_case(g,("3","2","","V03","cancel"),db)
def test_unique_slot():
    db=Store();db.seed()
    db.q("DELETE FROM final_schedule WHERE visit_id='V10'")
    with pytest.raises(sqlite3.IntegrityError):
        db.q("INSERT INTO final_schedule VALUES(?,?,?,?,?)",("V10","T1",TOMORROW,"09:00","confirmed"))
def test_faq_and_hindi():
    assert retrieve("What is the inspection fee?").metadata["id"]=="FAQ-01"
    assert retrieve("How much will the repair cost?") is None
    d=fallback("फ्रिज खराब, पास मंदिर, दोपहर 2")
    assert d.language=="hi" and d.preferred_slot=="14:00" and d.landmark=="मंदिर"
    assert fallback("Come sometime after lunch maybe").ambiguous
def test_reschedule_success_and_waitlist():
    db=Store();db.seed();g=make_graph(db)
    # 14:00 is free at T3, so V01 moves and accepted W11 replaces old slot.
    result=run_case(g,("11","3","Fridge not cooling, landmark: Library, 14:00","V01","confirmed_rescheduled"),db)["result"]
    assert result["decision"]=="confirmed_rescheduled" and result["replacement"]=="W11"
    assert len({(r["technician_id"],r["date"],r["slot"]) for r in db.schedule()})==11
def test_raw_optout_and_suppression():
    db=Store();db.seed();g=make_graph(db)
    r=run_case(g,("11","Do not call me again","","V01","human_opt_out"),db)["result"]
    assert r["decision"]=="human_opt_out"
    r=run_case(g,("12","1","Fridge, near clock tower, 09:00","V01","human_opt_out"),db)["result"]
    assert r["decision"]=="human_opt_out"
def test_failure_rollback():
    db=Store();db.seed();g=make_graph(db);before=db.schedule()
    with pytest.raises(IndexError):run_case(g,("99","1","","V99","error"),db)
    assert db.schedule()==before and not db.q("SELECT event_id FROM call_responses")
def test_outbox_retry():
    db=Store();db.seed();g=make_graph(db)
    original=db.mongo
    class Down:
        def replace_one(self,*a,**kw):raise ConnectionError("simulated Mongo outage")
    db.mongo=Down()
    with pytest.raises(ConnectionError):run_case(g,CASES[2],db)
    assert db.q("SELECT delivered FROM audit_outbox")==[(0,)]
    db.mongo=original
    assert run_case(g,CASES[2],db)["replayed"]
    assert db.q("SELECT delivered FROM audit_outbox")==[(1,)]
    assert db.mongo.count_documents({})==1
