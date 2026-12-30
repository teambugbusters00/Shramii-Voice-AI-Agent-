"""Text-simulated repair dispatch; all data is fictional."""
import json, os, re, sqlite3, threading,time
from contextlib import contextmanager
from datetime import date, timedelta, datetime, timezone
from pathlib import Path
from typing import TypedDict, Literal, Optional
from pydantic import BaseModel, Field
from langgraph.graph import StateGraph, START, END
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda
from langsmith import traceable
import mongomock
from pymongo import MongoClient
import psycopg
ROOT = Path(__file__).parent
SLOTS = ("09:00","11:00","14:00","16:00")
TOMORROW = (date.today()+timedelta(days=1)).isoformat()
FAQ = json.loads((ROOT/"data/faq.json").read_text())
class Details(BaseModel):
    problem: Optional[str] = None
    landmark: Optional[str] = None
    preferred_slot: Optional[Literal["09:00","11:00","14:00","16:00"]] = None
    urgent: bool = False
    unavailable: bool = False
    opt_out: bool = False
    ambiguous: bool = False
    question: Optional[str] = None
    language: Literal["hi","en"] = "en"
class State(TypedDict, total=False):
    visit_id: str
    choice: Optional[str]
    detail: str
    language: str
    event_id: str
    response: str
    decision: str
    reason: str
    log: list[dict]
    extracted: dict
    faq_id: Optional[str]
    faq_answer: Optional[str]
    intent_advisory: Optional[dict]
    result: dict
    replacement: Optional[str]
    conversation_history: list[dict]
    session_context: dict
def now(): return datetime.now(timezone.utc).isoformat()
def retrieve(q,entries=None):
    q=q.lower()
    # Deliberate precision-first lexical RAG, no unsupported price guesses.
    hits=[(sum(k in q for k in e["keywords"]),e) for e in (FAQ if entries is None else entries)]
    hits.sort(key=lambda x:x[0],reverse=True)
    return Document(page_content=hits[0][1]["answer"],metadata={"id":hits[0][1]["id"]}) if hits[0][0]>0 else None
retriever = RunnableLambda(retrieve)
def fallback(text):
    t=text.lower()
    problem=None; landmark=None; slot=None
    clauses=re.split(r"[,;.!]",text)
    for pattern,name in [(r"burning smell|जलने की बदबू|धुआं|smoke","Burning smell / smoke"),(r"fridge|refrigerator|फ्रिज","Refrigerator problem"),(r"washing machine|washer|वॉशिंग मशीन","Washing machine problem"),(r"(?<![a-z])ac(?![a-z])|एसी","AC problem"),(r"microwave|माइक्रोवेव","Microwave problem")]:
        if re.search(pattern,t):problem=next((c.strip()[:240] for c in clauses if re.search(pattern,c,re.I)),None);break
    marks=[m.strip() for m in re.findall(r"(?:landmark\s*[:=-]?|\bnear(?:by)?\b|पास|के सामने)\s*([^,;.!]+)",text,re.I)]
    # Avoid including a trailing expressed time in the address text.
    marks=[re.split(r"\s+(?:at|around|for)\s+(?:\d|nine|eleven|two|four)",m,maxsplit=1,flags=re.I)[0].strip() for m in marks]
    if marks:landmark=marks[0]
    found_slots=[]
    for s,patterns in {"09:00":[r"\b09:00\b",r"\b9\s*am\b",r"सुबह 9",r"सुबह नौ",r"\bnine am\b",r"\b(?:9|nine) in the morning\b"],"11:00":[r"\b11:00\b",r"\b11\s*am\b",r"सुबह 11",r"सुबह ग्यारह",r"\beleven am\b",r"\b(?:11|eleven) in the morning\b"],"14:00":[r"\b14:00\b",r"\b2\s*pm\b",r"दोपहर 2",r"दोपहर दो",r"\btwo pm\b",r"\b(?:2|two) in the afternoon\b"],"16:00":[r"\b16:00\b",r"\b4\s*pm\b",r"शाम 4",r"शाम चार",r"\bfour pm\b",r"\b(?:4|four) in the (?:afternoon|evening)\b"]}.items():
        if any(re.search(x,t) for x in patterns):found_slots.append(s)
    if len(found_slots)==1:slot=found_slots[0]
    urgent=bool(re.search(r"burning smell|smoke|spark|fire|जलने|धुआं|चिंगारी",t))
    unavailable=bool(re.search(r"will not be home|won.t be home|not home|घर पर नहीं|घर नहीं",t))
    opt=bool(re.search(r"do not call|don.t call|stop calling|फोन मत|कॉल मत",t))
    ambiguous=bool(re.search(r"maybe|sometime|after lunch|शायद|कभी भी|पता नहीं",t)) or len(found_slots)>1 or len({m.casefold() for m in marks})>1
    question=text if ("?" in text or "how much" in t or "कितना खर्च" in t or "price" in t) else None
    return Details(problem=problem,landmark=landmark,preferred_slot=slot,urgent=urgent,unavailable=unavailable,opt_out=opt,ambiguous=ambiguous,question=question,language="hi" if re.search(r"[\u0900-\u097f]",text) else "en")
_public_model_lock=threading.Lock()
_public_model_calls=0
_public_model_window=time.monotonic()
def model_budget_available():
    global _public_model_calls,_public_model_window
    if os.getenv("SHIFTRELAY_PUBLIC_SANDBOX")!="1":return True
    with _public_model_lock:
        if time.monotonic()-_public_model_window>900:
            _public_model_window=time.monotonic();_public_model_calls=0
        if _public_model_calls>=40:return False
        _public_model_calls+=1
        return True
PROMPT=ChatPromptTemplate.from_messages([("system","Extract only explicitly stated repair details. Do not invent landmark, slot, problem, or intent. Recognize Hindi and English, opt-out, urgency, unavailability and ambiguity. Use null for missing facts. Slots: 09:00,11:00,14:00,16:00 only."),("human","{text}")])
def provider_status():
    return {"groq":bool(os.getenv("GROQ_API_KEY")),"gemini":bool(os.getenv("GEMINI_API_KEY")),"offline":True}
def select_provider(preference="auto"):
    configured=provider_status()
    if preference=="auto":return "groq" if configured["groq"] else ("gemini" if configured["gemini"] else "offline")
    return preference if configured.get(preference,False) else "offline"
def gemini_extract(text):
    import requests
    model=os.getenv("GEMINI_MODEL","gemini-3.5-flash-lite")
    if not re.fullmatch(r"[A-Za-z0-9._-]+",model):raise ValueError("Invalid Gemini model")
    prompt=f"Extract only explicitly stated repair details. Recognize Hindi/English, opt-out, urgency, unavailability, ambiguity. Use null for missing facts. Do not invent a slot or landmark. Customer: {text}"
    payload={"contents":[{"parts":[{"text":prompt}]}],"generationConfig":{"temperature":0,"maxOutputTokens":192,"responseMimeType":"application/json","responseJsonSchema":Details.model_json_schema()}}
    r=requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",headers={"x-goog-api-key":os.environ["GEMINI_API_KEY"],"Content-Type":"application/json"},json=payload,timeout=14)
    r.raise_for_status()
    parts=r.json()["candidates"][0]["content"]["parts"]
    raw="".join(p.get("text","") for p in parts if not p.get("thought"))
    return Details.model_validate_json(raw)
@traceable(name="structured_detail_extraction")
def extract(text,provider="auto"):
    baseline=fallback(text)
    from conversation_policy import token_estimate
    if token_estimate(text)>240:
        baseline.ambiguous=True
        return baseline,"input_budget_exceeded_manual_review"
    selected=select_provider(provider)
    if selected=="offline":
        return RunnableLambda(fallback).invoke(text), "deterministic_offline"
    if not model_budget_available():
        return baseline,"public_process_model_budget_exhausted"
    try:
        if selected=="gemini":
            d=RunnableLambda(gemini_extract).invoke(text)
            mode="langchain_gemini"
        else:
            from langchain_groq import ChatGroq
            model=ChatGroq(model=os.getenv("GROQ_MODEL","openai/gpt-oss-20b"),temperature=0,max_retries=0,max_tokens=192,timeout=14)
            d=(PROMPT|model.with_structured_output(Details,method="function_calling")).invoke({"text":text})
            mode="langchain_groq"
        # Deterministic safety flags and explicit slot evidence remain authoritative.
        d.urgent |= baseline.urgent;d.unavailable |= baseline.unavailable;d.opt_out |= baseline.opt_out;d.ambiguous |= baseline.ambiguous
        d.preferred_slot=baseline.preferred_slot
        if not baseline.landmark:d.landmark=None
        elif not d.landmark or d.landmark.lower() not in text.lower():d.landmark=baseline.landmark
        if not d.problem or d.problem.lower() not in text.lower():d.problem=baseline.problem
        if baseline.question:d.question=baseline.question
        return d,mode
    except Exception:
        return baseline,"model_error_offline_fallback"
class Store:
    def __init__(self, pg=None, mongo=None):
        self.pg=bool(pg)
        self.in_tx=False
        self.conn=psycopg.connect(pg,autocommit=True) if pg else sqlite3.connect(":memory:",check_same_thread=False)
        if not pg:self.conn.execute("PRAGMA foreign_keys=ON")
        self.mongo=(MongoClient(mongo,serverSelectionTimeoutMS=4000) if mongo else mongomock.MongoClient())["shramii_demo"]["decision_logs"]
        if mongo:self.mongo.database.client.admin.command("ping")
        for s in (ROOT/"schema.sql").read_text().split(";"):
            if s.strip():self.q(s)
        self.mongo.create_index("event_id",unique=True)
    def q(self,sql,args=()):
        if self.pg:sql=sql.replace("?","%s")
        c=self.conn.execute(sql,args)
        if c.description:return c.fetchall()
        if not self.pg and not self.in_tx:self.conn.commit()
        return []
    @contextmanager
    def transaction(self):
        if self.pg:
            with self.conn.transaction():
                # Small demo serializes schedule writes; production should use per-slot locks.
                self.q("LOCK TABLE final_schedule, waiting_list, call_responses IN SHARE ROW EXCLUSIVE MODE")
                yield
        else:
            self.conn.execute("BEGIN IMMEDIATE");self.in_tx=True
            try:
                yield
                self.conn.commit()
            except BaseException:
                self.conn.rollback();raise
            finally:self.in_tx=False
    def flush_outbox(self):
        for event_id,payload in self.q("SELECT event_id,payload FROM audit_outbox WHERE delivered=0"):
            doc=json.loads(payload)
            # Upsert allows safe retry after MongoDB or network failure.
            self.mongo.replace_one({"event_id":event_id},doc,upsert=True)
            self.q("UPDATE audit_outbox SET delivered=1 WHERE event_id=?",(event_id,))
    def seed(self):
        if self.q("SELECT id FROM customers"):raise RuntimeError("Use a fresh isolated database/schema for this demo")
        for i in range(1,15):self.q("INSERT INTO customers(id,name,lang) VALUES(?,?,?)",(f"C{i:02}",f"Mock Customer {i:02}","hi" if i%2==0 else "en"))
        for i in range(1,4):self.q("INSERT INTO technicians VALUES(?,?)",(f"T{i}",f"Technician {i}"))
        assignments=[(f"T{i//4+1}",SLOTS[i%4]) for i in range(10)]
        for i,(tech,slot) in enumerate(assignments,1):
            v=f"V{i:02}";self.q("INSERT INTO visits VALUES(?,?,?,?,?,?)",(v,f"C{i:02}",TOMORROW,tech,slot,"booked"));self.q("INSERT INTO final_schedule VALUES(?,?,?,?,?)",(v,tech,TOMORROW,slot,"pending_confirmation"))
        for i in range(11,15):self.q("INSERT INTO waiting_list VALUES(?,?,?,?,?)",(f"C{i:02}",i-10,"any",1,"waiting"))
    def current(self,v):
        rows=self.q("SELECT customer_id,technician_id,slot FROM visits WHERE id=?",(v,))
        if not rows:raise KeyError(f"Unknown visit ID: {v}")
        return rows[0]
    def status(self,v,s):
        self.q("UPDATE visits SET status=? WHERE id=?",(s,v));self.q("UPDATE final_schedule SET status=? WHERE visit_id=?",(s,v))
    def release(self,v,status):
        c,t,s=self.current(v)
        # In production this is in a DB transaction; unique slot constraint is authoritative.
        self.q("UPDATE visits SET status=? WHERE id=?",(status,v));self.q("DELETE FROM final_schedule WHERE visit_id=?",(v,))
        wait=self.q("SELECT customer_id FROM waiting_list WHERE status='waiting' AND accepted=1 AND (preferred_slot='any' OR preferred_slot=?) ORDER BY priority LIMIT 1",(s,))
        if not wait:return None
        w=wait[0][0];replacement="W"+w[1:]
        self.q("INSERT INTO visits VALUES(?,?,?,?,?,?)",(replacement,w,TOMORROW,t,s,"waitlist_confirmed"))
        self.q("INSERT INTO final_schedule VALUES(?,?,?,?,?)",(replacement,t,TOMORROW,s,"waitlist_confirmed"))
        self.q("UPDATE waiting_list SET status='allocated' WHERE customer_id=?",(w,))
        return replacement
    def schedule(self):
        return [dict(zip(("technician_id","date","slot","visit_id","status"),r)) for r in self.q("SELECT technician_id,visit_date,slot,visit_id,status FROM final_schedule ORDER BY technician_id,slot")]
    def persist(self,st):
        self.q("INSERT INTO call_responses VALUES(?,?,?,?,?,?)",(st["event_id"],st["visit_id"],str(st.get("choice")),st.get("detail",""),st["decision"],now()))
        doc={"event_id":st["event_id"],"visit_id":st["visit_id"],"transcript":[{"speaker":"agent","text":"Press 1 to confirm tomorrow, 2 to cancel, 3 to reschedule."},{"speaker":"customer","text":str(st.get("choice"))},{"speaker":"agent","text":st.get("response","")},{"speaker":"customer","text":st.get("detail","")}],"extracted":st.get("extracted"),"intent_advisory":st.get("intent_advisory"),"decision":st["decision"],"reason":st["reason"],"faq_id":st.get("faq_id"),"faq_answer":st.get("faq_answer"),"requires_human":st["decision"].startswith("human"),"decision_log":st.get("log",[]),"conversation_history":st.get("conversation_history",[]),"session_context":st.get("session_context",{}),"replacement":st.get("replacement"),"timestamp":now()}
        self.q("INSERT INTO audit_outbox(event_id,payload) VALUES(?,?)",(st["event_id"],json.dumps(doc,ensure_ascii=False)))
        return doc
def event(state,node,**fields):
    return state.get("log",[])+[{"node":node,"at":now(),**fields}]
def make_graph(db,faq_entries=None):
    @traceable(name="calling_agent")
    def calling(st):
        choice=str(st.get("choice") or "").strip()
        customer=db.current(st["visit_id"])[0]
        if db.q("SELECT do_not_call FROM customers WHERE id=?",(customer,))[0][0]:
            dec,reply="human_opt_out","Do-not-call flag active. No outbound call."
        elif re.search(r"do not call|don.t call|stop calling|फोन मत|कॉल मत",choice,re.I):
            db.q("UPDATE customers SET do_not_call=1 WHERE id=?",(customer,));dec,reply="human_opt_out","Opt-out recorded. No further calls; send booking to human."
        elif db.q("SELECT status FROM visits WHERE id=?",(st["visit_id"],))[0][0] in ("cancelled","postponed"):
            dec,reply="human_closed_visit","This visit is already closed; human review is required for a new booking."
        elif not choice:dec,reply="human_no_answer","No answer; log and request manual review, no visit confirmation."
        elif choice=="2":dec,reply="cancel","Visit cancelled. Thank you."
        elif choice in ("1","3"):dec,reply="collect","Please describe appliance problem, address landmark and exact preferred time slot."
        else:dec,reply="human_invalid_key","Invalid selection. Press 1, 2 or 3; simulated retry exhausted."
        return {"decision":dec,"response":reply,"log":event(st,"calling",choice=choice,decision=dec)}
    @traceable(name="detail_agent")
    def detail(st):
        d,mode=extract(st.get("detail",""),st.get("session_context",{}).get("model_provider","auto"))
        f=retrieve(d.question,faq_entries) if d.question else None
        advisory=None
        if os.getenv("INTENT_MODEL_PATH"):
            try:
                from train_intent import advisory_predict
                advisory=advisory_predict(st.get("detail",""),os.environ["INTENT_MODEL_PATH"])
            except Exception:advisory={"intent":"clarify_or_human","advisory_only":True,"status":"unavailable"}
        return {"intent_advisory":advisory,"extracted":d.model_dump(),"faq_id":f.metadata["id"] if f else None,"faq_answer":f.page_content if f else ("I do not have an exact answer; I will ask a human." if d.question else None),"log":event(st,"detail",mode=mode)}
    @traceable(name="decision_agent")
    def decision(st):
        v=st["visit_id"]; d=Details.model_validate(st.get("extracted") or {}); dec=st["decision"]; repl=None
        if dec=="cancel":
            repl=db.release(v,"cancelled"); reason="Customer explicitly cancelled; eligible waiting-list customer accepted freed slot."
        elif dec.startswith("human"):
            if dec!="human_closed_visit":db.status(v,"human_review")
            reason=st["response"]
        elif d.opt_out:
            db.q("UPDATE customers SET do_not_call=1 WHERE id=?",(db.current(v)[0],));db.status(v,"human_review");dec="human_opt_out";reason="Suppressed future calls; existing booking requires manual review."
        elif d.urgent:
            dec="human_urgent";db.status(v,"human_review");reason="Possible electrical hazard: stop using the appliance; disconnect only if safe; queued for urgent human review."
        elif d.unavailable:
            dec="human_unavailable";repl=db.release(v,"postponed");reason="Customer explicitly will not be home; release slot and arrange new visit manually."
        elif d.question and not st.get("faq_id"):
            dec="human_unknown_question";db.status(v,"human_review");reason="No grounded exact answer in FAQ; no fabricated quote."
        elif d.ambiguous or not (d.problem and d.landmark and d.preferred_slot):
            dec="human_unclear";db.status(v,"human_review");reason="Missing or ambiguous details; do not invent or dispatch."
        else:
            _,tech,old=db.current(v)
            if d.preferred_slot!=old:
                available=[(t,) for (t,) in db.q("SELECT id FROM technicians ORDER BY id") if not db.q("SELECT 1 FROM final_schedule WHERE technician_id=? AND visit_date=? AND slot=?",(t,TOMORROW,d.preferred_slot))]
                if not available:
                    dec="human_slot_full";db.status(v,"human_review");reason="Requested time full; keep current reservation pending human alternatives."
                else:
                    new=available[0][0]
                    db.q("UPDATE final_schedule SET technician_id=?,slot=?,status='confirmed' WHERE visit_id=?",(new,d.preferred_slot,v))
                    db.q("UPDATE visits SET technician_id=?,slot=?,status='confirmed' WHERE id=?",(new,d.preferred_slot,v))
                    # Rescheduling frees old slot; fill after successfully reserving new.
                    wait=db.q("SELECT customer_id FROM waiting_list WHERE status='waiting' AND accepted=1 AND (preferred_slot='any' OR preferred_slot=?) ORDER BY priority LIMIT 1",(old,))
                    if wait:
                        w=wait[0][0];repl="W"+w[1:]
                        db.q("INSERT INTO visits VALUES(?,?,?,?,?,?)",(repl,w,TOMORROW,tech,old,"waitlist_confirmed"))
                        db.q("INSERT INTO final_schedule VALUES(?,?,?,?,?)",(repl,tech,TOMORROW,old,"waitlist_confirmed"));db.q("UPDATE waiting_list SET status='allocated' WHERE customer_id=?",(w,))
                    dec="confirmed_rescheduled";reason="Explicit requested slot available; rebooked and retained unique constraint."
            else:
                db.status(v,"confirmed");dec="confirmed";reason="Customer confirmed and supplied all required details."
        return {"decision":dec,"reason":reason,"replacement":repl,"log":event(st,"decision",decision=dec,reason=reason)}
    @traceable(name="human_handoff")
    def handoff(st):
        return {"log":event(st,"human_handoff",reason=st["reason"])}
    def persist(st):
        db.persist(st)
        return {"result":{"visit_id":st["visit_id"],"decision":st["decision"],"reason":st["reason"],"replacement":st.get("replacement")}}
    g=StateGraph(State)
    for name,fn in [("calling",calling),("detail",detail),("decision",decision),("human_handoff",handoff),("persist",persist)]:g.add_node(name,fn)
    g.add_edge(START,"calling")
    g.add_conditional_edges("calling",lambda s:"detail" if s["decision"]=="collect" else "decision",{"detail":"detail","decision":"decision"})
    g.add_edge("detail","decision")
    g.add_conditional_edges("decision",lambda s:"human_handoff" if s["decision"].startswith("human") else "persist",{"human_handoff":"human_handoff","persist":"persist"})
    g.add_edge("human_handoff","persist");g.add_edge("persist",END)
    return g.compile()
CASES=[
("1","7","","V01","human_invalid_key"),
("2",None,"","V02","human_no_answer"),
("3","1","Actually, I will not be home","V03","human_unavailable"),
("4","1","Come sometime after lunch, maybe","V04","human_unclear"),
("5","3","Fridge not cooling, landmark: Clock Tower, 11:00","V05","human_slot_full"),
("6","1","There is a burning smell from the washing machine.","V06","human_urgent"),
("7","1","How much will the repair cost?","V07","human_unknown_question"),
("8","1","Do not call me again","V08","human_opt_out"),
("9","1","फ्रिज खराब है, पास Clock Tower, सुबह 9","V09","confirmed"),
("10","2","","V10","cancel"),
]
@traceable(name="run_repair_case")
def run_case(g,case,db,session_context=None,conversation_history=None):
    i,choice,detail,v,expected=case;event_id="event-"+i
    with db.transaction():
        previous=db.q("SELECT visit_id,raw_choice,raw_details FROM call_responses WHERE event_id=?",(event_id,))
        if previous:
            if tuple(previous[0])!=(v,str(choice),detail):raise ValueError("Idempotency key reused for different input")
            doc=json.loads(db.q("SELECT payload FROM audit_outbox WHERE event_id=?",(event_id,))[0][0])
            state={"result":{k:doc.get(k) for k in ("visit_id","decision","reason","replacement")},"extracted":doc.get("extracted"),"faq_answer":doc.get("faq_answer"),"replayed":True}
        else:
            state=g.invoke({"event_id":event_id,"visit_id":v,"choice":choice,"detail":detail,"log":[],"conversation_history":conversation_history or [],"session_context":session_context or {}},config={"run_name":"case-"+i,"metadata":{"case":i,"expected":expected}})
    db.flush_outbox()
    return state
def main():
    db=Store(os.getenv("POSTGRES_DSN"),os.getenv("MONGODB_URI"));db.seed();g=make_graph(db)
    out=[]
    for c in CASES:
        st=run_case(g,c,db);result=st["result"];result.update(case=c[0],expected=c[4],passed=result["decision"]==c[4],details=st.get("extracted"),faq_answer=st.get("faq_answer"));out.append(result);print(f"Case {c[0]}: {result['decision']} | {result['reason']} | {'PASS' if result['passed'] else 'FAIL'}")
    logs=list(db.mongo.find({"requires_human":True},{"_id":0}))
    # Verify real SQL constraint using a cancelled visit and an occupied slot (not a duplicate primary key).
    collision_rejected=False
    try:
        with db.transaction():
            db.q("INSERT INTO final_schedule VALUES(?,?,?,?,?)",("V10","T1",TOMORROW,"09:00","confirmed"))
    except (sqlite3.IntegrityError,psycopg.errors.UniqueViolation):
        collision_rejected=True
    assert collision_rejected
    integrity={"duplicate_slot_rejected":collision_rejected,"call_response_count":db.q("SELECT count(*) FROM call_responses")[0][0],"outbox_delivered":db.q("SELECT count(*) FROM audit_outbox WHERE delivered=1")[0][0],"mongo_document_count":db.mongo.count_documents({}),"mongo_human_query_count":len(logs),"do_not_call_saved":bool(db.q("SELECT do_not_call FROM customers WHERE id='C08'")[0][0])}
    export={"mode":{"postgresql":"real" if db.pg else "SQLite schema simulation","mongodb":"real" if os.getenv("MONGODB_URI") else "mongomock","langsmith":"configured" if os.getenv("LANGSMITH_API_KEY") else "local decision logs (not LangSmith traces)"},"integrity":integrity,"cases":out,"schedule":db.schedule(),"dispatch_ready":[x for x in db.schedule() if x["status"] in ("confirmed","waitlist_confirmed")],"human_logs":logs,"all_logs":list(db.mongo.find({},{"_id":0}))}
    (ROOT/"results").mkdir(exist_ok=True);(ROOT/"results/demo.json").write_text(json.dumps(export,ensure_ascii=False,indent=2))
    (ROOT/"docs/graph.mmd").write_text(g.get_graph().draw_mermaid())
    assert all(x["passed"] for x in out)
    print("All",len(out),"scenario expectations passed; human cases",len(logs));print("Integrity:",integrity)
    for s in export["schedule"]:print(s)
if __name__=="__main__":main()
