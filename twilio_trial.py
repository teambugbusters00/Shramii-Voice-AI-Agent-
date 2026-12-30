"""Opt-in, signed, inbound-only Twilio trial bridge for fictional repair appointments.

No real work orders, no outbound dialing, no recordings. Only a configured test
caller and rented trial number are accepted. One bounded mock graph per call.
"""
import os,re,time,threading,hmac,hashlib,base64,secrets
from urllib.parse import parse_qsl
from xml.etree.ElementTree import Element,SubElement,tostring
from fastapi import HTTPException,Request
from fastapi.responses import Response
from conversation_policy import Session
from agent import Store,make_graph,run_case,FAQ

def config():
    keys=("TWILIO_AUTH_TOKEN","TWILIO_ACCOUNT_SID","TWILIO_PHONE_NUMBER","TWILIO_ALLOWED_CALLER","TWILIO_WEBHOOK_BASE")
    values={k:os.getenv(k,"").strip() for k in keys}
    if not all(values.values()):return None
    if not values["TWILIO_WEBHOOK_BASE"].startswith("https://"):return None
    if not all(re.fullmatch(r"\+[1-9]\d{7,14}",values[k]) for k in ("TWILIO_PHONE_NUMBER","TWILIO_ALLOWED_CALLER")):return None
    if not re.fullmatch(r"AC[0-9a-fA-F]{32}",values["TWILIO_ACCOUNT_SID"]):return None
    return values

def signature(token,url,pairs):
    # Twilio's signed form contract: exact external URL then sorted names/values.
    grouped={}
    for k,v in pairs:grouped.setdefault(k,set()).add(v)
    raw=url+"".join(k+v for k in sorted(grouped) for v in sorted(grouped[k]))
    return base64.b64encode(hmac.new(token.encode(),raw.encode(),hashlib.sha1).digest()).decode()

def xml(prompt,action=None,stage="choice"):
    root=Element("Response")
    if action:
        attrs={"input":"dtmf speech" if stage=="choice" else "speech","action":action,"method":"POST","timeout":"5","speechTimeout":"auto","language":"en-US","actionOnEmptyResult":"true"}
        if stage=="choice":attrs["numDigits"]="1"
        parent=SubElement(root,"Gather",attrs)
    else:parent=root
    SubElement(parent,"Say",{"language":"en-US"}).text=prompt
    if not action:SubElement(root,"Hangup")
    return tostring(root,encoding="unicode")

def mount_twilio(app):
    lock=threading.RLock();calls={};TTL=300;MAX_CALLS=8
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
        if form.get("AccountSid")!=conf["TWILIO_ACCOUNT_SID"] or form.get("From")!=conf["TWILIO_ALLOWED_CALLER"] or form.get("To")!=conf["TWILIO_PHONE_NUMBER"]:raise HTTPException(403,"Only the authorized trial caller is allowed")
        if not re.fullmatch(r"CA[0-9a-fA-F]{32}",form.get("CallSid","")):raise HTTPException(422,"Missing call ID")
        return conf,form
    def reply(body):return Response(body,media_type="application/xml",headers={"Cache-Control":"no-store"})
    def url(conf,step):return conf["TWILIO_WEBHOOK_BASE"].rstrip("/")+"/twilio/turn?step="+str(step)
    def cleanup():
        for key,entry in list(calls.items()):
            if time.monotonic()-entry["created"]>TTL: calls.pop(key)
    @app.get("/twilio/status")
    def status():return {"configured":bool(config()),"mode":"signed inbound trial; authorized caller only; mock visit; no real dispatch","outbound_enabled":False,"recording_enabled":False}
    @app.post("/twilio/voice")
    async def voice(request:Request):
        conf,form=await verified(request);sid=form["CallSid"]
        with lock:
            cleanup()
            if sid in calls:return reply(calls[sid]["responses"][0])
            if len(calls)>=MAX_CALLS:raise HTTPException(429,"Trial call capacity reached")
            session=Session("V01",secrets.token_urlsafe(8),language="en")
            first=xml("Hello, this is ShiftRelay, an AI trial for a fictional repair visit. Please do not share personal information. Press 1 to confirm, 2 to cancel, or 3 to reschedule.",url(conf,1))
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
                    message="Trial outcome: "+result["result"]["reason"]+" No real booking was changed. Goodbye."
                finally:db.conn.close()
                response=xml(message)
            elif outcome["action"]=="already_closed":response=xml("The call is complete. Goodbye.")
            else:
                prompt=" ".join(x for x in (outcome.get("answer"),outcome.get("prompt")) if x) or "Please continue."
                response=xml(prompt,url(conf,step+1),session.stage)
            entry["responses"][step]=response;entry["next"]=step+1
            return reply(response)
