"""Public evaluator sandbox: independent mock session per visitor, no real credentials/data."""
import secrets,time,threading,os
from pathlib import Path
from fastapi import FastAPI,HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import JSONResponse
from agent import Store
from serve import create_app,PROMPT,DETAIL,asr_available,clone_available
from twilio_trial import mount_twilio
root=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
mount_twilio(root)
root.mount("/assets",StaticFiles(directory=Path(__file__).parent/"web/assets"),name="assets")
# Bounded in-memory mock sessions, never persistent real customer records.
sessions={};guard=threading.RLock();TTL=1200;MAX=12
def clean():
    for key in [k for k,(at,_,_) in sessions.items() if time.monotonic()-at>TTL]:
        _,_,db=sessions.pop(key);db.conn.close()
@root.get("/")
def home():return FileResponse(Path(__file__).parent/"web/index.html",headers={"Cache-Control":"no-store"})
@root.get("/health")
def health():return {"status":"ok","mode":"isolated mock sandbox","public_mode":True,"voice_enabled":False,"transcription_enabled":asr_available(),"transcription_provider":"groq_whisper" if asr_available() else "browser","dynamic_clone_configured":clone_available(),"voice_output":"AI clone with explicitly labeled device fallback","api_version":"2.0"}
@root.post("/sandbox/new")
def session():
    with guard:
        clean()
        if len(sessions)>=MAX:raise HTTPException(429,"Sandbox capacity reached. Try later.")
        sid=secrets.token_urlsafe(12);key=secrets.token_urlsafe(32);db=Store();db.seed();sessions[sid]=(time.monotonic(),create_app(db,key),db)
        return {"session_id":sid,"api_key":key,"token":key,"base_path":"/sandbox/"+sid,"expires_in":TTL,"data_mode":"per-session mock SQL and document store"}
class Router:
    async def __call__(self,scope,receive,send):
        if scope.get("type")=="http":
            path=scope.get("path","")
            if path.startswith("/sandbox/") and path!="/sandbox/new":
                bits=path.split("/",3)
                if len(bits)<4:return await JSONResponse({"detail":"Missing session endpoint"},status_code=404)(scope,receive,send)
                sid=bits[2]
                with guard:
                    clean();entry=sessions.get(sid)
                    if entry:sessions[sid]=(time.monotonic(),entry[1],entry[2])
                if not entry:return await JSONResponse({"detail":"Expired or unknown sandbox"},status_code=401)(scope,receive,send)
                updated=dict(scope);updated["path"]="/"+bits[3];updated["raw_path"]=updated["path"].encode()
                return await entry[1](updated,receive,send)
        return await root(scope,receive,send)
app=Router()
if __name__=="__main__":
    # refuse external datastore configuration in public evaluator mode
    if os.getenv("POSTGRES_DSN") or os.getenv("MONGODB_URI"):raise SystemExit("Public sandbox must not connect to real databases")
    os.environ["SHIFTRELAY_PUBLIC_SANDBOX"]="1"
    import uvicorn
    uvicorn.run(app,host="0.0.0.0",port=int(os.getenv("PORT","8000")),workers=1)
