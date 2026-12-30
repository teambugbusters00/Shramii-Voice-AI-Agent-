"""Opt-in, signed Twilio trial bridge for fictional repair appointments.

No real work orders or recordings. Outbound test is owner-gated, one-shot and time-limited. Only a configured test
caller and rented trial number are accepted. One bounded mock graph per call.
"""
import os,re,time,threading,hmac,hashlib,base64,secrets
import requests
from urllib.parse import parse_qsl
from xml.etree.ElementTree import Element,SubElement,tostring
from fastapi import HTTPException,Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from conversation_policy import Session
from agent import Store,make_graph,run_case,FAQ

class TestCallRequest(BaseModel):
    phone:str=Field(pattern=r"^\+[1-9]\d{7,14}$")
    consent:bool

def config():
    keys=("TWILIO_AUTH_TOKEN","TWILIO_ACCOUNT_SID","TWILIO_PHONE_NUMBER","TWILIO_ALLOWED_CALLER","TWILIO_WEBHOOK_BASE")
    values={k:os.getenv(k,"").strip() for k in keys}
    if not all(values.values()):return None
    if not values["TWILIO_WEBHOOK_BASE"].startswith("https://"):return None
    allowed=[v.strip() for v in values["TWILIO_ALLOWED_CALLER"].split(",") if v.strip()]
    if not 1<=len(allowed)<=5 or not all(re.fullmatch(r"\+[1-9]\d{7,14}",v) for v in [values["TWILIO_PHONE_NUMBER"],*allowed]):return None
    values["allowed"]=set(allowed)
    if not re.fullmatch(r"AC[0-9a-fA-F]{32}",values["TWILIO_ACCOUNT_SID"]):return None
    return values

def signature(token,url,pairs):
    # Twilio's signed form contract: exact external URL then sorted names/values.
    grouped={}
    for k,v in pairs:grouped.setdefault(k,set()).add(v)
    raw=url+"".join(k+v for k in sorted(grouped) for v in sorted(grouped[k]))
    return base64.b64encode(hmac.new(token.encode(),raw.encode(),hashlib.sha1).digest()).decode()

def xml(prompt,action=None,stage="choice",clip=None,disclosure=None,closing=None):
    root=Element("Response")
    if action:
        attrs={"input":"dtmf speech" if stage=="choice" else "speech","action":action,"method":"POST","timeout":"5","speechTimeout":"auto","language":"en-US","actionOnEmptyResult":"true"}
        if stage=="choice":attrs["numDigits"]="1"
        parent=SubElement(root,"Gather",attrs)
    else:parent=root
    if disclosure:SubElement(parent,"Say",{"language":"en-US"}).text=disclosure
    if clip:SubElement(parent,"Play").text=clip
    else:SubElement(parent,"Say",{"language":"en-US"}).text=prompt
    if closing:SubElement(parent,"Say",{"language":"en-US"}).text=closing
    if not action:SubElement(root,"Hangup")
    return tostring(root,encoding="unicode")

def mount_twilio(app):
    lock=threading.RLock();calls={};TTL=300;MAX_CALLS=8;outbound_used=False
    async def verified(request):
        conf=config()
        if not conf:raise HTTPException(503,"Twilio test bridge is not configured")
        if not request.headers.get("content-type","").startswith("application/x-www-form-urlencoded"):raise HTTPException(415,"Expected signed form")
        raw=bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw)>8192:raise HTTPException(413,"Form too large")
        try:pairs=parse_qsl(raw.decode(),keep_blank_values=True,max_num_fields=64)
        except (UnicodeError,ValueError):raise HTTPException(422,"Invalid form")
        url=conf["TWILIO_WEBHOOK_BASE"].rstrip("/")+request.url.path
        if request.url.query:url+="?"+request.url.query
        expected=signature(conf["TWILIO_AUTH_TOKEN"],url,pairs)
        if not hmac.compare_digest(request.headers.get("x-twilio-signature",""),expected):raise HTTPException(401,"Invalid carrier signature")
        form=dict(pairs)
        inbound=form.get("From") in conf["allowed"] and form.get("To")==conf["TWILIO_PHONE_NUMBER"]
        outbound=form.get("From")==conf["TWILIO_PHONE_NUMBER"] and form.get("To") in conf["allowed"] and form.get("Direction")=="outbound-api"
        if form.get("AccountSid")!=conf["TWILIO_ACCOUNT_SID"] or not (inbound or outbound):raise HTTPException(403,"Only the authorized trial caller is allowed")
        if not re.fullmatch(r"CA[0-9a-fA-F]{32}",form.get("CallSid","")):raise HTTPException(422,"Missing call ID")
        return conf,form
    def reply(body):return Response(body,media_type="application/xml",headers={"Cache-Control":"no-store"})
    def url(conf,step):return conf["TWILIO_WEBHOOK_BASE"].rstrip("/")+"/twilio/turn?step="+str(step)
    # Only the six already-consented, published synthesized prompts may be played.
    def clip_url(conf,name):
        if name not in ("greeting","details","confirmed","no-answer","cancelled","closed"):return None
        return conf["TWILIO_WEBHOOK_BASE"].rstrip("/")+"/assets/voice/"+name+".mp3"
    def fixed_prompt_name(text):
        return {"Describe appliance problem, a nearby landmark, and a preferred slot (09:00 / 11:00 / 14:00 / 16:00).":"details","Customer confirmed and supplied all required details.":"confirmed","No answer; log and request manual review, no visit confirmation.":"no-answer","Customer explicitly cancelled; eligible waiting-list customer accepted freed slot.":"cancelled","Conversation closed.":"closed"}.get(text)
    def cleanup():
        for key,entry in list(calls.items()):
            if time.monotonic()-entry["created"]>TTL: calls.pop(key)
    @app.get("/twilio/status")
    def status():
        try:active=bool(os.getenv("TWILIO_TEST_TRIGGER")) and 0<int(os.getenv("TWILIO_TEST_EXPIRY","0"))-time.time()<=900 and not outbound_used
        except ValueError:active=False
        return {"configured":bool(config()),"mode":"signed trial; authorized caller only; mock visit; no real dispatch","outbound_enabled":bool(config()) and active,"recording_enabled":False}
    @app.post("/twilio/test-call")
    def test_call(request:Request,body:TestCallRequest):
        nonlocal outbound_used
        conf=config()
        token=os.getenv("TWILIO_TEST_TRIGGER","")
        try:expiry=int(os.getenv("TWILIO_TEST_EXPIRY","0"))
        except ValueError:expiry=0
        if not conf or not token or len(token)<32 or not 0<expiry-time.time()<=900:raise HTTPException(503,"One-time test disabled")
        auth=request.headers.get("authorization","")
        if not hmac.compare_digest(auth,"Bearer "+token):raise HTTPException(401,"Invalid test authorization")
        if not body.consent:raise HTTPException(403,"Explicit call consent is required")
        if body.phone not in conf["allowed"]:raise HTTPException(403,"Only verified, approved trial numbers may receive a call")
        with lock:
            if outbound_used:raise HTTPException(409,"Test already attempted; no automatic retry")
            outbound_used=True
        try:
            result=requests.post("https://api.twilio.com/2010-04-01/Accounts/"+conf["TWILIO_ACCOUNT_SID"]+"/Calls.json",
                auth=(conf["TWILIO_ACCOUNT_SID"],conf["TWILIO_AUTH_TOKEN"]),data={
                "To":body.phone,"From":conf["TWILIO_PHONE_NUMBER"],
                "Url":conf["TWILIO_WEBHOOK_BASE"].rstrip("/")+"/twilio/voice","Method":"POST","TimeLimit":"90","Timeout":"20"},timeout=12)
            body=result.json()
            if not result.ok:
                return {"accepted":False,"carrier_code":body.get("code"),"status":"rejected; no automatic retry"}
            return {"accepted":True,"call_sid":body.get("sid"),"status":body.get("status")}
        except (requests.RequestException,ValueError):
            return {"accepted":False,"status":"uncertain; no automatic retry"}
    @app.post("/twilio/voice")
    async def voice(request:Request):
        conf,form=await verified(request);sid=form["CallSid"]
        with lock:
            cleanup()
            if sid in calls:return reply(calls[sid]["responses"][0])
            if len(calls)>=MAX_CALLS:raise HTTPException(429,"Trial call capacity reached")
            session=Session("V01",secrets.token_urlsafe(8),language="en")
            first=xml("Hello, this is ShiftRelay. Press one to confirm, two to cancel, or three to reschedule.",url(conf,1),clip=clip_url(conf,"greeting"),disclosure="This is a fictional repair-visit trial with an AI-synthesized voice. Please do not share personal information.")
            calls[sid]={"created":time.monotonic(),"session":session,"responses":{0:first},"next":1}
            return reply(first)
    @app.post("/twilio/turn")
    async def turn(request:Request,step:int):
        conf,form=await verified(request);sid=form["CallSid"]
        with lock:
            cleanup();entry=calls.get(sid)
            if not entry:return reply(xml("This trial session expired. Goodbye."))
            if step in entry["responses"]:return reply(entry["responses"][step])
            if step!=entry["next"] or step>6:raise HTTPException(409,"Unexpected call step")
            session=entry["session"]
            value=(form.get("Digits") or form.get("SpeechResult") or "")[:500]
            outcome=session.turn(value)
            if outcome["action"]=="stop":
                # The call is explicitly a mock; prevent any real data mutation or external model call.
                db=Store()
                try:
                    db.seed();graph=make_graph(db,FAQ)
                    result=run_case(graph,("phone-"+session.id,outcome["choice"],outcome["detail"],"V01",""),db,
                                    session_context={"source":"twilio_trial","model_provider":"offline"})
                    message=result["result"]["reason"]
                finally:db.conn.close()
                response=xml("Trial outcome: "+message,clip=clip_url(conf,fixed_prompt_name(message)),closing="No real booking was changed. Goodbye.")
            elif outcome["action"]=="already_closed":response=xml("The call is complete. Goodbye.")
            else:
                prompt=" ".join(x for x in (outcome.get("answer"),outcome.get("prompt")) if x) or "Please continue."
                response=xml(prompt,url(conf,step+1),session.stage,clip=clip_url(conf,fixed_prompt_name(prompt)))
            entry["responses"][step]=response;entry["next"]=step+1
            return reply(response)
