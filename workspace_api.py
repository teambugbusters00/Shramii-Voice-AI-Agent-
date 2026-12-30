"""Voice-agent workspace settings, explicit per-session limits and integration signing."""
import hashlib,hmac,json,time
from datetime import datetime,timezone
from typing import Literal,Optional
from pydantic import BaseModel,Field,ConfigDict

class AgentConfig(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    name:str=Field(default="ShiftRelay Assistant",min_length=2,max_length=60)
    language:Literal["en","hi"]="en"
    model_provider:Literal["auto","groq","gemini","offline"]="auto"
    greeting_en:str=Field(default="Hello, I am ShiftRelay. I can help confirm, cancel or reschedule your mock repair visit. Press 1, 2 or 3.",min_length=8,max_length=260)
    greeting_hi:str=Field(default="नमस्ते, मैं शिफ्ट रिले हूँ। कल की विजिट की पुष्टि के लिए एक, रद्द करने के लिए दो और समय बदलने के लिए तीन दबाएँ।",min_length=8,max_length=260)
    max_turns:int=Field(default=4,ge=2,le=6)
    input_token_estimate:int=Field(default=240,ge=64,le=240)
    idle_seconds:int=Field(default=120,ge=30,le=180)
    invalid_retries:int=Field(default=1,ge=0,le=1)
    off_topic_redirects:int=Field(default=1,ge=0,le=1)
    voice_rate:float=Field(default=1.0,ge=0.8,le=1.2)
    faq_enabled:bool=True

def webhook_secret(api_key:str)->str:
    return hmac.new(api_key.encode(),b"shiftrelay-inbound-webhook:v2",hashlib.sha256).hexdigest()

def valid_signature(secret:str,timestamp:str,raw:bytes,signature:str,now:Optional[int]=None)->bool:
    try:
        ts=int(timestamp)
        if abs((int(time.time()) if now is None else now)-ts)>300:return False
    except (ValueError,TypeError):return False
    if not signature or not signature.startswith("sha256="):return False
    expected="sha256="+hmac.new(secret.encode(),timestamp.encode()+b"."+raw,hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature,expected)

def utcnow():return datetime.now(timezone.utc).isoformat()

def audit_summary(db):
    docs=list(db.mongo.find({},{"_id":0}).sort("timestamp",-1).limit(100))
    decisions={}
    for d in docs:decisions[d.get("decision","unknown")]=decisions.get(d.get("decision","unknown"),0)+1
    rows=db.schedule()
    return docs,{"calls":len(docs),"confirmed":sum(v for k,v in decisions.items() if k.startswith("confirmed")),"escalated":sum(1 for d in docs if d.get("requires_human")),"cancelled":decisions.get("cancel",0),"replacements":sum(1 for d in docs if d.get("replacement")),"dispatch_ready":sum(r["status"] in ("confirmed","waitlist_confirmed") for r in rows),"holds":sum(r["status"] not in ("confirmed","waitlist_confirmed") for r in rows),"outcomes":decisions}

def external_event(doc):
    return {"id":doc["event_id"],"type":"call.review_required" if doc.get("requires_human") else "call.completed","created_at":doc.get("timestamp"),"data":{"visit_id":doc.get("visit_id"),"decision":doc.get("decision"),"reason":doc.get("reason"),"replacement":doc.get("replacement")}}
