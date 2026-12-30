"""Authenticated local API; use mock data only unless a tested real booking adapter exists."""
import os,hmac,threading,tempfile,subprocess
from pathlib import Path
from typing import Optional,Literal
from fastapi import FastAPI, HTTPException, Header, Depends, Request
from fastapi.responses import Response, FileResponse
from starlette.concurrency import run_in_threadpool
from speech_input import VoskAdapter
from pydantic import BaseModel,Field
from agent import Store,make_graph,run_case
from voice_adapter import PiperVoiceAdapter,PROMPT,DETAIL
from shift_guard import scenario,allocate
from conversation_policy import Session
import secrets
class CallEvent(BaseModel):
    event_id:str=Field(min_length=1,max_length=64,pattern=r"^[A-Za-z0-9_-]+$")
    visit_id:str=Field(pattern=r"^V\d{2}$")
    choice:Optional[str]=Field(default=None,max_length=100)
    detail:str=Field(default="",max_length=500)
class ConversationStart(BaseModel):
    visit_id:str=Field(pattern=r"^V\d{2}$")
class ConversationTurn(BaseModel):
    text:Optional[str]=Field(default=None,max_length=500)
class VoicePrompt(BaseModel):
    language:Literal["hi","en"]
    stage:Literal["confirmation","detail"]
def create_app(db,token,tts_dir=None,asr_dir=None):
    if not token:raise ValueError("A nonempty API token is required")
    app=FastAPI(title="Repair Dispatch Voice Agent",version="1.1.0",docs_url=None,redoc_url=None,openapi_url=None)
    graph=make_graph(db);lock=threading.RLock();conversations={};voice=PiperVoiceAdapter(tts_dir) if tts_dir else None
    speech=VoskAdapter(asr_dir) if asr_dir else None
    def auth(authorization:Optional[str]=Header(default=None)):
        if not authorization or not hmac.compare_digest(authorization.encode(),("Bearer "+token).encode()):raise HTTPException(401,"Invalid token")
    @app.get("/",include_in_schema=False)
    def dashboard():return FileResponse(Path(__file__).parent/"web/index.html")
    @app.get("/health")
    def health():return {"status":"ok","scope":"mock booking service","voice_enabled":voice is not None,"transcription_enabled":speech is not None}
    @app.post("/v1/call-events",dependencies=[Depends(auth)])
    def event(body:CallEvent):
        with lock:
            try:
                state=run_case(graph,(body.event_id,body.choice,body.detail,body.visit_id,""),db)
                return {"result":state["result"],"extracted":state.get("extracted"),"faq_answer":state.get("faq_answer"),"replayed":bool(state.get("replayed"))}
            except KeyError:raise HTTPException(404,"Unknown visit")
            except ValueError as exc:raise HTTPException(409,str(exc))
    @app.post("/v1/conversation/start",dependencies=[Depends(auth)])
    def start_conversation(body:ConversationStart):
        with lock:
            if not db.q("SELECT id FROM visits WHERE id=?",(body.visit_id,)):raise HTTPException(404,"Unknown visit")
            # Per authenticated browser sandbox, finite session registry.
            if len(conversations)>=12:raise HTTPException(429,"Conversation limit reached")
            sid=secrets.token_urlsafe(12);conversations[sid]=Session(body.visit_id,sid)
            return {"session_id":sid,"prompt":PROMPT["en"],"max_turns":Session.MAX_TURNS}
    @app.post("/v1/conversation/{sid}/turn",dependencies=[Depends(auth)])
    def conversation_turn(sid:str,body:ConversationTurn):
        with lock:
            session=conversations.get(sid)
            if session is None:raise HTTPException(404,"Unknown conversation")
            out=session.turn(body.text)
            if out["action"]=="stop":
                state=run_case(graph,("conversation-"+sid,out["choice"],out["detail"],out["visit_id"],""),db)
                return {**out,"graph_result":state["result"],"turns":session.turns,"estimated_input_tokens":session.input_estimate,"retry_history":session.transcript}
            return out
    @app.get("/v1/schedule",dependencies=[Depends(auth)])
    def schedule():
        with lock:
            rows=db.schedule()
            return {"dispatch_ready":[r for r in rows if r["status"] in ("confirmed","waitlist_confirmed")],"holds":[r for r in rows if r["status"] not in ("confirmed","waitlist_confirmed")]}
    @app.get("/v1/human-review",dependencies=[Depends(auth)])
    def human():
        with lock:return {"items":list(db.mongo.find({"requires_human":True},{"_id":0,"event_id":1,"visit_id":1,"decision":1,"reason":1,"timestamp":1}))}
    @app.post("/v1/voice",dependencies=[Depends(auth)])
    def synth(body:VoicePrompt):
        if not voice:raise HTTPException(503,"Offline voice models not configured")
        text=(PROMPT if body.stage=="confirmation" else DETAIL)[body.language]
        with lock,tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"prompt.wav";voice.speak(text,body.language,path)
            return Response(path.read_bytes(),media_type="audio/wav",headers={"Cache-Control":"no-store"})
    @app.post("/v1/transcribe/{language}",dependencies=[Depends(auth)])
    async def transcribe(language:Literal["hi","en"],request:Request):
        if not speech:raise HTTPException(503,"Offline ASR models not configured")
        if not request.headers.get("content-type","").startswith("audio/"):raise HTTPException(415,"Audio content type required")
        data=bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data)>5_000_000:raise HTTPException(413,"Maximum audio upload is 5 MB")
        if not data:raise HTTPException(400,"Empty audio")
        def work():
            with lock,tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/"input.audio";path.write_bytes(data)
                return speech.transcribe(path,language)
        try:return await run_in_threadpool(work)
        except subprocess.CalledProcessError:raise HTTPException(422,"Audio decoding failed")
    @app.get("/v1/shift-coverage/{seed}",dependencies=[Depends(auth)])
    def coverage(seed:int):
        if not 0<=seed<30:raise HTTPException(400,"Seed must be between 0 and 29")
        s,r=scenario(seed)
        return {a:allocate(s,r,a) for a in ("safe_greedy","safe_matching")}
    return app
def main():
    from uvicorn import run
    token=os.getenv("AGENT_API_TOKEN")
    if not token:raise SystemExit("Set AGENT_API_TOKEN first (do not commit it)")
    db=Store(os.getenv("POSTGRES_DSN"),os.getenv("MONGODB_URI"))
    if not db.q("SELECT id FROM customers"):db.seed()
    run(create_app(db,token,os.getenv("TTS_MODEL_DIR"),os.getenv("ASR_MODEL_DIR")),host="127.0.0.1",port=8000,workers=1)
if __name__=="__main__":main()
