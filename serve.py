"""ShiftRelay workspace API. All hosted review data is fictional; no outbound real calls."""
import os,hmac,threading,tempfile,subprocess,json,secrets,copy,re,unicodedata
from time import monotonic
import requests
from pathlib import Path
from typing import Optional,Literal
from fastapi import FastAPI, HTTPException, Header, Depends, Request
from fastapi.responses import Response, FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from speech_input import VoskAdapter
from pydantic import BaseModel,Field,ValidationError,ConfigDict
from agent import Store,make_graph,run_case,FAQ,retrieve,provider_status,select_provider
from voice_adapter import PiperVoiceAdapter,PROMPT,DETAIL
from shift_guard import scenario,allocate
from conversation_policy import Session
from workspace_api import AgentConfig,webhook_secret,valid_signature,utcnow,audit_summary,external_event

ROOT=Path(__file__).parent
MAX_EVENTS=100
_asr_budget_lock=threading.Lock()
_asr_requests=0
_asr_window=monotonic()

def asr_available():return bool(os.getenv("GROQ_API_KEY"))
def clone_available():
    url=os.getenv("SHIFTRELAY_VOICE_SERVICE_URL","")
    return bool(re.fullmatch(r"https://[a-z0-9-]+\.onrender\.com",url)) and bool(os.getenv("SHIFTRELAY_VOICE_SERVICE_TOKEN"))
def safe_voice_text(text):
    text=text.replace("₹","Rs. ").replace("–","-").replace("—","-").replace("’","'")
    text=unicodedata.normalize('NFKD',text).encode('ascii','ignore').decode().strip()
    return text if 0<len(text)<=165 else None


def hosted_transcribe(data,language,media):
    global _asr_requests,_asr_window
    with _asr_budget_lock:
        if monotonic()-_asr_window>900:
            _asr_window=monotonic();_asr_requests=0
        if _asr_requests>=20:raise HTTPException(429,"Public transcription budget temporarily reached; use text for now")
        _asr_requests+=1
    suffix={"audio/webm":"webm","audio/ogg":"ogg","audio/wav":"wav","audio/x-wav":"wav","audio/mp4":"m4a","audio/mpeg":"mp3","audio/flac":"flac"}[media]
    try:
        r=requests.post("https://api.groq.com/openai/v1/audio/transcriptions",headers={"Authorization":"Bearer "+os.environ["GROQ_API_KEY"]},files={"file":("speech."+suffix,data,media)},data={"model":"whisper-large-v3-turbo","language":language,"response_format":"json"},timeout=20)
        if r.status_code==429:raise HTTPException(429,"Speech service quota reached; type your response instead")
        if not r.ok:raise HTTPException(502,"Speech provider rejected the audio; try text instead")
        transcript=str(r.json().get("text","")).strip()[:500]
        return {"transcript":transcript,"language":language,"provider":"groq_whisper","mean_word_confidence":None,"requires_transcript_confirmation":True}
    except (requests.RequestException,ValueError):raise HTTPException(502,"Speech provider unavailable; type your response instead")
class CallEvent(BaseModel):
    model_config=ConfigDict(extra="forbid")
    event_id:str=Field(min_length=1,max_length=64,pattern=r"^[A-Za-z0-9_-]+$")
    visit_id:str=Field(pattern=r"^V\d{2}$")
    choice:Optional[str]=Field(default=None,max_length=100)
    detail:str=Field(default="",max_length=500)
class ConversationStart(BaseModel):
    visit_id:str=Field(pattern=r"^V\d{2}$")
    language:Optional[Literal["hi","en"]]=None
class ConversationTurn(BaseModel):
    text:Optional[str]=Field(default=None,max_length=500)
class VoicePrompt(BaseModel):
    language:Literal["hi","en"]
    stage:Literal["confirmation","detail"]
class KnowledgeQuery(BaseModel):
    text:str=Field(min_length=1,max_length=500)
class KnowledgeItem(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    keywords:list[str]=Field(min_length=1,max_length=8)
    answer:str=Field(min_length=3,max_length=300)

def create_app(db,token,tts_dir=None,asr_dir=None):
    if not token:raise ValueError("A nonempty API token is required")
    app=FastAPI(title="ShiftRelay Voice Operations API",version="2.0.0",docs_url=None,redoc_url=None,openapi_url=None)
    knowledge_items=copy.deepcopy(FAQ)
    graph=make_graph(db,knowledge_items);lock=threading.RLock();conversations={};session_meta={}
    config=AgentConfig();asr_count=0;dynamic_voice_count=0
    voice=PiperVoiceAdapter(tts_dir) if tts_dir else None
    speech=VoskAdapter(asr_dir) if asr_dir else None
    signing_key=webhook_secret(token)
    def auth(authorization:Optional[str]=Header(default=None)):
        if not authorization or not hmac.compare_digest(authorization.encode(),("Bearer "+token).encode()):raise HTTPException(401,"Invalid token")
    protected=[Depends(auth)]
    app.mount("/assets",StaticFiles(directory=ROOT/"web/assets"),name="assets")

    def event_capacity(event_id):
        already=db.q("SELECT event_id FROM call_responses WHERE event_id=?",("event-"+event_id,))
        if not already and db.q("SELECT COUNT(*) FROM call_responses")[0][0]>=MAX_EVENTS:
            raise HTTPException(429,"Workspace event limit reached; open a fresh mock session.")

    def execute_event(body:CallEvent,source="api"):
        event_capacity(body.event_id)
        try:
            state=run_case(graph,(body.event_id,body.choice,body.detail,body.visit_id,""),db,session_context={"source":source,"model_provider":config.model_provider})
            return {"result":state["result"],"extracted":state.get("extracted"),"faq_answer":state.get("faq_answer"),"replayed":bool(state.get("replayed"))}
        except KeyError:raise HTTPException(404,"Unknown visit")
        except ValueError as exc:raise HTTPException(409,str(exc))

    def session_details(sid):
        s=conversations[sid];m=session_meta[sid]
        return {"session_id":sid,"visit_id":s.visit_id,"status":"completed" if s.stage=="done" else "active",
                "stage":s.stage,"language":s.language,"turns":s.turns,"estimated_input_tokens":s.input_estimate,
                "detail_extraction_budget_used":s.model_calls,"started_at":m["started_at"],"ended_at":m.get("ended_at"),
                "terminal_reason":s.terminal_reason,"result":m.get("result"),"history":m["history"],
                "policy":{"max_turns":s.MAX_TURNS,"max_input_estimate":s.MAX_INPUT_ESTIMATE,"idle_seconds":s.IDLE_SECONDS,"max_extraction_calls":s.MAX_MODEL_CALLS}}

    def finalize(sid,out):
        s=conversations[sid];m=session_meta[sid]
        event_id="conversation-"+sid
        event_capacity(event_id)
        state=run_case(graph,(event_id,out["choice"],out["detail"],out["visit_id"],""),db,
            session_context={"source":"conversation","model_provider":m["model_provider"],"session_id":sid,"language":s.language,"turns":s.turns,"estimated_input_tokens":s.input_estimate,"terminal_reason":out["reason"]},
            conversation_history=m["history"])
        m["result"]=state["result"];m["ended_at"]=utcnow()
        terminal_voice={"idle_timeout":"The session timed out. A team member can follow up.","budget_exhausted":"The session limit was reached. I will leave this for manual review.","repeated_off_topic":"I can only assist with repair visits. This session is closed.","invalid_retry_exhausted":"I could not verify your choice. I will leave this for manual review."}
        spoken=terminal_voice.get(out["reason"],state["result"]["reason"])
        m["history"].append({"role":"agent","text":spoken,"at":utcnow()})
        return {**out,"spoken_reply":spoken,"graph_result":state["result"],"turns":s.turns,"estimated_input_tokens":s.input_estimate,"retry_history":s.transcript}

    @app.get("/",include_in_schema=False)
    def dashboard():return FileResponse(ROOT/"web/index.html",headers={"Cache-Control":"no-store"})
    @app.get("/health")
    def health():return {"status":"ok","scope":"mock booking service","voice_enabled":voice is not None,"transcription_enabled":speech is not None or asr_available(),"public_mode":False,"dynamic_clone_configured":clone_available(),"api_version":"2.0"}
    @app.get("/v1/agent",dependencies=protected)
    def get_agent():
        with lock:return {"config":config.model_dump(),"safety":{"urgent_handoff":True,"opt_out":True,"double_booking_guard":True,"max_detail_extractions_per_call":1,"model_max_output_tokens":192},"model_mode":select_provider(config.model_provider),"providers":provider_status(),"scope":"per workspace; changes apply to new calls"}
    @app.patch("/v1/agent",dependencies=protected)
    def update_agent(patch:dict):
        nonlocal config
        with lock:
            try:config=AgentConfig.model_validate({**config.model_dump(),**patch})
            except ValidationError as exc:raise HTTPException(422,json.loads(exc.json()))
            return get_agent()
    @app.get("/v1/visits",dependencies=protected)
    def visits():
        with lock:return {"items":[dict(zip(("visit_id","customer_id","language","technician_id","slot","status","do_not_call"),v)) for v in db.q("SELECT v.id,c.id,c.lang,v.technician_id,v.slot,v.status,c.do_not_call FROM visits v JOIN customers c ON v.customer_id=c.id ORDER BY v.id")]}
    @app.get("/v1/metrics",dependencies=protected)
    def metrics():
        with lock:
            docs,m=audit_summary(db)
            m.update(active_sessions=sum(s.stage!="done" for s in conversations.values()),completed_sessions=sum(s.stage=="done" for s in conversations.values()),estimated_input_tokens=sum(s.input_estimate for s in conversations.values()),max_workspace_events=MAX_EVENTS)
            return m
    @app.post("/v1/call-events",dependencies=protected)
    def event(body:CallEvent):
        with lock:return execute_event(body)
    @app.get("/v1/calls",dependencies=protected)
    def calls():
        with lock:return {"items":audit_summary(db)[0]}
    @app.get("/v1/calls/{event_id}",dependencies=protected)
    def call_record(event_id:str):
        with lock:
            doc=db.mongo.find_one({"event_id":event_id},{"_id":0})
            if not doc:raise HTTPException(404,"Unknown call")
            return doc
    @app.post("/v1/conversation/start",dependencies=protected)
    def start_conversation(body:ConversationStart):
        with lock:
            visit=db.q("SELECT v.status,c.do_not_call FROM visits v JOIN customers c ON c.id=v.customer_id WHERE v.id=?",(body.visit_id,))
            if not visit:raise HTTPException(404,"Unknown visit")
            if visit[0][1] or visit[0][0] in ("cancelled","postponed"):raise HTTPException(409,"This visit is closed or opted out; no conversation may be initiated.")
            for old_sid,old in list(conversations.items()):
                if old.visit_id==body.visit_id and old.stage!="done":
                    if monotonic()-old.last>old.IDLE_SECONDS:finalize(old_sid,old._end("idle_timeout",None,""))
                    else:raise HTTPException(409,"An active conversation already exists for this visit. End it first.")
            if len(conversations)>=30:raise HTTPException(429,"Conversation limit reached.")
            sid=secrets.token_urlsafe(12);language=body.language or config.language;s=Session(body.visit_id,sid,language=language,faq_enabled=config.faq_enabled,faq_items=copy.deepcopy(knowledge_items))
            s.MAX_TURNS=config.max_turns;s.MAX_INPUT_ESTIMATE=config.input_token_estimate;s.IDLE_SECONDS=config.idle_seconds;s.INVALID_RETRIES=config.invalid_retries;s.OFF_TOPIC_REDIRECTS=config.off_topic_redirects
            conversations[sid]=s
            prompt=config.greeting_hi if language=="hi" else config.greeting_en
            session_meta[sid]={"started_at":utcnow(),"model_provider":config.model_provider,"clone_allowed":language=="en" and config.greeting_en==AgentConfig().greeting_en and knowledge_items==FAQ,"voice_generated":set(),"history":[{"role":"agent","text":prompt,"at":utcnow()}]}
            return {"session_id":sid,"prompt":prompt,"language":language,"max_turns":s.MAX_TURNS,"policy":session_details(sid)["policy"]}
    @app.post("/v1/conversation/{sid}/turn",dependencies=protected)
    def conversation_turn(sid:str,body:ConversationTurn):
        with lock:
            s=conversations.get(sid)
            if s is None:raise HTTPException(404,"Unknown conversation")
            if s.stage=="done":return {"action":"already_closed","reason":s.terminal_reason,"graph_result":session_meta[sid].get("result")}
            session_meta[sid]["history"].append({"role":"customer","text":body.text or "(no response)","at":utcnow()})
            out=s.turn(body.text)
            if out["action"]=="stop":return finalize(sid,out)
            reply=" ".join(x for x in (out.get("answer"),out.get("prompt")) if x)
            if reply:session_meta[sid]["history"].append({"role":"agent","text":reply,"at":utcnow()})
            return out
    @app.post("/v1/conversation/{sid}/end",dependencies=protected)
    def end_conversation(sid:str):
        with lock:
            s=conversations.get(sid)
            if not s:raise HTTPException(404,"Unknown conversation")
            if s.stage=="done":return {"action":"already_closed","reason":s.terminal_reason,"graph_result":session_meta[sid].get("result")}
            return finalize(sid,s._end("operator_end",None,""))
    @app.get("/v1/conversations",dependencies=protected)
    def sessions():
        with lock:return {"items":[{k:v for k,v in session_details(sid).items() if k!="history"} for sid in reversed(list(conversations))]}
    @app.get("/v1/conversation/{sid}",dependencies=protected)
    def get_session(sid:str):
        with lock:
            if sid not in conversations:raise HTTPException(404,"Unknown conversation")
            return session_details(sid)
    @app.get("/v1/schedule",dependencies=protected)
    def schedule():
        with lock:
            rows=db.schedule()
            return {"dispatch_ready":[r for r in rows if r["status"] in ("confirmed","waitlist_confirmed")],"holds":[r for r in rows if r["status"] not in ("confirmed","waitlist_confirmed")]}
    @app.get("/v1/human-review",dependencies=protected)
    def human():
        with lock:return {"items":list(db.mongo.find({"requires_human":True},{"_id":0,"event_id":1,"visit_id":1,"decision":1,"reason":1,"timestamp":1}))}
    @app.get("/v1/knowledge",dependencies=protected)
    def knowledge():
        with lock:return {"items":knowledge_items,"source":"Workspace-scoped mock FAQ; no external knowledge or price guesses."}
    @app.post("/v1/knowledge",dependencies=protected)
    def add_knowledge(body:KnowledgeItem):
        keys=[k.strip().lower() for k in body.keywords]
        if any(not k or len(k)>60 for k in keys):raise HTTPException(422,"Each keyword must be 1–60 characters.")
        with lock:
            if len(knowledge_items)>=24:raise HTTPException(429,"Knowledge limit reached.")
            item={"id":"CUSTOM-"+secrets.token_hex(4),"keywords":list(dict.fromkeys(keys)),"answer":body.answer}
            knowledge_items.append(item);return item
    @app.delete("/v1/knowledge/{item_id}",dependencies=protected)
    def delete_knowledge(item_id:str):
        if not item_id.startswith("CUSTOM-"):raise HTTPException(403,"Built-in FAQ cannot be removed.")
        with lock:
            for i,item in enumerate(knowledge_items):
                if item["id"]==item_id:knowledge_items.pop(i);return {"deleted":True}
            raise HTTPException(404,"Unknown knowledge entry")
    @app.post("/v1/knowledge/search",dependencies=protected)
    def query_knowledge(body:KnowledgeQuery):
        d=retrieve(body.text,knowledge_items)
        return {"answer":d.page_content if d else "No grounded answer. Human review required.","faq_id":d.metadata["id"] if d else None}
    @app.post("/v1/voice",dependencies=protected)
    def synth(body:VoicePrompt):
        if not voice:raise HTTPException(503,"Local offline Piper model not configured")
        text=(PROMPT if body.stage=="confirmation" else DETAIL)[body.language]
        with lock,tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"prompt.wav";voice.speak(text,body.language,path)
            return Response(path.read_bytes(),media_type="audio/wav",headers={"Cache-Control":"no-store"})
    @app.post("/v1/conversation/{sid}/voice/latest",dependencies=protected)
    def clone_latest(sid:str,stream:bool=False):
        nonlocal dynamic_voice_count
        if not clone_available():raise HTTPException(503,"Dynamic clone service is not configured")
        with lock:
            if sid not in session_meta:raise HTTPException(404,"Unknown session")
            meta=session_meta[sid]
            if not meta["clone_allowed"]:raise HTTPException(403,"AI voice only supports the original English agent configuration")
            history=meta["history"]
            if not history or history[-1]["role"]!="agent":raise HTTPException(409,"No agent reply available")
            session=conversations[sid]
            if session.stage!="done" and monotonic()-session.last>session.IDLE_SECONDS:raise HTTPException(409,"Voice session expired")
            index=len(history)-1;text=safe_voice_text(history[-1]["text"])
            if not text:raise HTTPException(422,"This reply is unsupported by the clone service")
            if index in meta["voice_generated"]:raise HTTPException(409,"This reply was already requested")
            if dynamic_voice_count>=5:raise HTTPException(429,"Workspace voice synthesis budget reached")
            dynamic_voice_count+=1;meta["voice_generated"].add(index)
        def refresh_idle_after_voice():
            with lock:
                if session.stage!="done" and len(meta["history"])-1==index:session.last=monotonic()
        try:
            base=os.environ["SHIFTRELAY_VOICE_SERVICE_URL"];headers={"Authorization":"Bearer "+os.environ["SHIFTRELAY_VOICE_SERVICE_TOKEN"]}
            if stream:
                r=requests.post(base+"/synthesize-stream",headers=headers,json={"text":text},timeout=(15,110),stream=True)
                if r.ok and r.headers.get("Content-Type","").startswith("application/x-ndjson"):
                    def lines():
                        try:
                            for line in r.iter_lines(chunk_size=256):
                                if line and len(line)<=250000:
                                    if b'"type":"done"' in line or b'"type": "done"' in line:refresh_idle_after_voice()
                                    yield line+b"\n"
                        except requests.RequestException:yield b'{"type":"error"}\n'
                        finally:r.close()
                    return StreamingResponse(lines(),media_type="application/x-ndjson",headers={"Cache-Control":"no-store","X-Voice-Source":"ai-cloned-live-stream","X-Accel-Buffering":"no"})
                if getattr(r,"status_code",0)==429:
                    r.close()
                    raise HTTPException(429,"Voice queue full or wait expired; use device speech")
                r.close()
            r=requests.post(base+"/synthesize",headers=headers,json={"text":text},timeout=110)
            if getattr(r,"status_code",0)==429:raise HTTPException(429,"Voice queue full or wait expired; use device speech")
            if not r.ok or not r.headers.get("Content-Type","").startswith("audio/wav") or not r.content.startswith(b"RIFF") or len(r.content)>1200000:raise HTTPException(502,"Dynamic voice temporarily unavailable")
            refresh_idle_after_voice()
            return Response(r.content,media_type="audio/wav",headers={"Cache-Control":"no-store","X-Voice-Source":"ai-cloned-live"})
        except requests.RequestException:raise HTTPException(502,"Dynamic voice server timed out")
    @app.post("/v1/transcribe/{language}",dependencies=protected)
    async def transcribe(language:Literal["hi","en"],request:Request):
        nonlocal asr_count
        cloud=not speech and asr_available()
        if not speech and not cloud:raise HTTPException(503,"No speech transcription provider configured")
        media=request.headers.get("content-type","").split(";")[0].lower()
        allowed={"audio/webm","audio/ogg","audio/wav","audio/x-wav","audio/mp4","audio/mpeg","audio/flac"}
        if media not in allowed:raise HTTPException(415,"Supported audio types: WebM, Ogg, WAV, MP4, MP3, FLAC")
        if cloud and request.headers.get("x-audio-consent")!="confirmed":raise HTTPException(403,"Explicit audio processing consent required")
        data=bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data)>(2_000_000 if cloud else 5_000_000):raise HTTPException(413,"Audio upload too large")
        if not data:raise HTTPException(400,"Empty audio")
        if cloud:
            with lock:
                if asr_count>=8:raise HTTPException(429,"Workspace transcription limit reached; start a fresh workspace or use text")
                asr_count+=1
            return await run_in_threadpool(hosted_transcribe,bytes(data),language,media)
        def work():
            with lock,tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/"input.audio";path.write_bytes(data)
                return speech.transcribe(path,language)
        try:return await run_in_threadpool(work)
        except subprocess.CalledProcessError:raise HTTPException(422,"Audio decoding failed")
    @app.get("/v1/shift-coverage/{seed}",dependencies=protected)
    def coverage(seed:int):
        if not 0<=seed<30:raise HTTPException(400,"Seed must be between 0 and 29")
        s,r=scenario(seed)
        return {a:allocate(s,r,a) for a in ("safe_greedy","safe_matching")}
    @app.get("/v1/integrations",dependencies=protected)
    def integrations():
        return {"api_version":"2.0","authentication":"Bearer API key","webhook":{"endpoint":"/v1/webhooks/inbound","signature_algorithm":"HMAC-SHA256 over timestamp + '.' + exact body","timestamp_header":"X-ShiftRelay-Timestamp","signature_header":"X-ShiftRelay-Signature","max_skew_seconds":300,"secret":signing_key},"event_feed":"/v1/webhooks/events","openapi":"/v1/openapi","provider_mode":"Provider-agnostic signed inbound webhook; no connected phone provider."}
    @app.post("/v1/webhooks/inbound")
    async def inbound(request:Request,x_shiftrelay_timestamp:Optional[str]=Header(default=None),x_shiftrelay_signature:Optional[str]=Header(default=None)):
        raw=bytearray()
        async for c in request.stream():
            raw.extend(c)
            if len(raw)>8192:raise HTTPException(413,"Webhook body too large")
        if not x_shiftrelay_timestamp or not x_shiftrelay_signature or not valid_signature(signing_key,x_shiftrelay_timestamp,bytes(raw),x_shiftrelay_signature):raise HTTPException(401,"Invalid or stale webhook signature")
        try:body=CallEvent.model_validate_json(bytes(raw))
        except ValidationError:raise HTTPException(422,"Invalid event payload")
        def work():
            with lock:return execute_event(body,"signed_webhook")
        return await run_in_threadpool(work)
    @app.get("/v1/webhooks/events",dependencies=protected)
    def event_feed():
        with lock:return {"items":[external_event(d) for d in audit_summary(db)[0]],"delivery":"pull feed; no outbound HTTP calls"}
    @app.get("/v1/openapi",dependencies=protected,include_in_schema=False)
    def openapi():
        schema=app.openapi()
        schema.setdefault("components",{}).setdefault("securitySchemes",{})["bearerAuth"]={"type":"http","scheme":"bearer"}
        for p,methods in schema.get("paths",{}).items():
            if p.startswith("/v1/") and p!="/v1/webhooks/inbound":
                for op in methods.values():
                    if isinstance(op,dict):op["security"]=[{"bearerAuth":[]}]
        return schema
    return app

def main():
    from uvicorn import run
    token=os.getenv("AGENT_API_TOKEN")
    if not token:raise SystemExit("Set AGENT_API_TOKEN first (do not commit it)")
    db=Store(os.getenv("POSTGRES_DSN"),os.getenv("MONGODB_URI"))
    if not db.q("SELECT id FROM customers"):db.seed()
    run(create_app(db,token,os.getenv("TTS_MODEL_DIR"),os.getenv("ASR_MODEL_DIR")),host="127.0.0.1",port=8000,workers=1)
if __name__=="__main__":main()
