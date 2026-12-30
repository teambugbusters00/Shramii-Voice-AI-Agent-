"""Bounded dialogue controller: deterministic stop/fallback, no unbounded model history."""
from dataclasses import dataclass,field
from time import monotonic
from typing import Optional
import re,math,json
from pathlib import Path
FAQ=json.loads((Path(__file__).parent/"data/faq.json").read_text())

def token_estimate(text:str)->int:
    # Conservative estimate for mixed Hindi/English, not provider usage.
    return math.ceil(len(text.encode("utf-8"))/3)
def explicit_choice(text: str):
    """Normalize spoken punctuation and clear natural-language booking intents, not guesses."""
    t=re.sub(r"[.!?,;:।]+$","",text.lower().strip()).strip()
    exact={"1":"1","one":"1","एक":"1","confirm":"1","yes":"1","हाँ":"1","हां":"1","2":"2","two":"2","दो":"2","cancel":"2","रद्द":"2","रद्द करें":"2","3":"3","three":"3","तीन":"3","reschedule":"3","समय बदलें":"3"}
    if t in exact:return exact[t]
    if re.search(r"\b(no|not|don.t|never|instead|or|maybe|if)\b|नहीं|मत",t):return None
    # Explicit choice verbs only; reject mixed instructions.
    hits=[]
    for n,pat in (("1",r"\bconfirm\b|पुष्टि"),("2",r"\bcancel\b|रद्द"),("3",r"\breschedule\b|\bchange (?:the |my )?(?:time|slot|appointment)\b|समय बदल")):
        if re.search(pat,t):hits.append(n)
    spoken_prefix=re.match(r"^(1|one|एक|2|two|दो|3|three|तीन)[\s,.:;—-]+(.+)$",t)
    if spoken_prefix:
        choice=exact[spoken_prefix.group(1)];tail=spoken_prefix.group(2).strip()
        if tail in ("please","thank you","thanks","जी"):return choice
        # ASR may render a spoken menu digit followed by a repeated explicit intent.
        # Never accept conflicting or ambiguous instructions.
        if hits==[choice] and re.match(r"^(?:please |i (?:want|would like|need) to |i.d like to |can you |could you |let.s )?(?:confirm|cancel|reschedule|change)\b",tail):return choice
        return None
    if len(hits)!=1:return None
    # Only direct requests or volunteered intention, not questions or quotations.
    direct=bool(re.match(r"^(?:yes[ ,]+|okay[ ,]+|ok[ ,]+)?(?:please |i (?:want|would like|need) to |i.d like to |can you |could you |let.s )?(?:confirm|cancel|reschedule|change)\b",t))
    if direct or re.match(r"^(?:हाँ[ ,]+|हां[ ,]+|कृपया )?(?:पुष्टि|रद्द|समय बदल)",t):return hits[0]
    return None

@dataclass
class Session:
    visit_id:str
    id:str
    started:float=field(default_factory=monotonic)
    last:float=field(default_factory=monotonic)
    stage:str="choice"
    choice:Optional[str]=None
    bad_turns:int=0
    off_topic_turns:int=0
    turns:int=0
    input_estimate:int=0
    model_calls:int=0
    transcript:list=field(default_factory=list)
    terminal_reason:Optional[str]=None
    language:str="en"
    faq_enabled:bool=True
    faq_items:Optional[list]=None
    INVALID_RETRIES:int=1
    OFF_TOPIC_REDIRECTS:int=1
    MAX_TURNS=4;MAX_INPUT_ESTIMATE=240;IDLE_SECONDS=120;MAX_MODEL_CALLS=1
    def _end(self,reason,choice,details):
        self.stage="done";self.terminal_reason=reason
        return {"action":"stop","reason":reason,"visit_id":self.visit_id,"choice":choice,"detail":details,"model_calls_budget":self.MAX_MODEL_CALLS}
    def turn(self,text,now=None):
        now=monotonic() if now is None else now
        if self.stage=="done":return {"action":"already_closed","reason":self.terminal_reason}
        if now-self.last>self.IDLE_SECONDS:return self._end("idle_timeout",None,"")
        self.last=now;self.turns+=1
        text=(text or "").strip();self.input_estimate+=token_estimate(text)
        self.transcript.append({"stage":self.stage,"input":text[:500]})
        t=text.lower()
        if re.search(r"do not call|don.t call|stop calling|कॉल मत|फोन मत",t):
            return self._end("opt_out","Do not call me again","")
        if re.search(r"burning smell|smoke|spark|जलने|धुआं|चिंगारी",t):
            return self._end("urgent_handoff","1",text[:500])
        if self.turns>self.MAX_TURNS or self.input_estimate>self.MAX_INPUT_ESTIMATE:
            return self._end("budget_exhausted","1","")
        if not text:return self._end("no_answer",None,"")
        return_prompt=("पुष्टि के लिए एक, रद्द करने के लिए दो, या समय बदलने के लिए तीन कहें।" if self.language=="hi" else "Press 1 to confirm, 2 to cancel, or 3 to reschedule.") if self.stage=="choice" else ("कृपया समस्या, पास का लैंडमार्क और पसंदीदा समय बताएं।" if self.language=="hi" else "Please describe the appliance issue, landmark, and preferred time.")
        hits=[(sum(k in t for k in f["keywords"]),f) for f in (FAQ if self.faq_items is None else self.faq_items)]
        hits.sort(key=lambda x:x[0],reverse=True)
        if self.faq_enabled and hits and hits[0][0]>0:
            f=hits[0][1];return {"action":"faq_return_to_task","answer":f["answer"],"faq_id":f["id"],"prompt":return_prompt}
        question=("?" in text or bool(re.search(r"(what|who|why|how|tell me)|क्या|क्यों|बताओ",t)))
        relevant=bool(re.search(r"repair|cost|price|how much|visit|appointment|technician|appliance|fridge|washing machine|time slot|मरम्मत|खर्च|कीमत|बुकिंग|विजिट|मशीन|फ्रिज|कितना",t))
        explicit_off_topic=bool(re.search(r"weather|cricket|joke|politics|capital of|football|programming|मौसम|चुटकुला|क्रिकेट",t))
        if explicit_off_topic or (question and not relevant and not (self.stage == "choice" and explicit_choice(text))):
            self.off_topic_turns+=1
            if self.off_topic_turns>self.OFF_TOPIC_REDIRECTS:return self._end("repeated_off_topic","1","")
            return {"action":"redirect","prompt":("मैं केवल मरम्मत विजिट की मदद कर सकती हूँ। " if self.language=="hi" else "I can help with the repair visit only. ")+return_prompt}
        if self.stage=="choice":
            choice=explicit_choice(text)
            if choice=="2":return self._end("explicit_cancel","2","")
            if choice in ("1","3"):
                self.choice=choice;self.stage="details"
                return {"action":"ask_details","prompt":("कृपया उपकरण की समस्या, पास का लैंडमार्क और पसंदीदा समय बताएं (09:00 / 11:00 / 14:00 / 16:00)।" if self.language=="hi" else "Describe appliance problem, a nearby landmark, and a preferred slot (09:00 / 11:00 / 14:00 / 16:00).")}
            self.bad_turns+=1
            if self.bad_turns>self.INVALID_RETRIES:return self._end("invalid_retry_exhausted",text[:100],"")
            return {"action":"retry","prompt":return_prompt}
        if self.stage=="details":
            # Exactly one full detail extraction opportunity; the agent's existing rules route missing/ambiguous to human.
            self.model_calls+=1
            return self._end("detail_received",self.choice,text[:500])
        return self._end("unknown_state","1","")
