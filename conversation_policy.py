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
        return_prompt="Press 1 to confirm, 2 to cancel, or 3 to reschedule." if self.stage=="choice" else "Please describe the appliance issue, landmark, and preferred time."
        hits=[(sum(k in t for k in f["keywords"]),f) for f in FAQ]
        hits.sort(key=lambda x:x[0],reverse=True)
        if hits and hits[0][0]>0:
            f=hits[0][1];return {"action":"faq_return_to_task","answer":f["answer"],"faq_id":f["id"],"prompt":return_prompt}
        question=("?" in text or bool(re.search(r"(what|who|why|how|tell me)|क्या|क्यों|बताओ",t)))
        relevant=bool(re.search(r"repair|cost|price|how much|visit|appointment|technician|appliance|fridge|washing machine|time slot|मरम्मत|खर्च|कीमत|बुकिंग|विजिट|मशीन|फ्रिज|कितना",t))
        explicit_off_topic=bool(re.search(r"weather|cricket|joke|politics|capital of|football|programming|मौसम|चुटकुला|क्रिकेट",t))
        if explicit_off_topic or (question and not relevant):
            self.off_topic_turns+=1
            if self.off_topic_turns>=2:return self._end("repeated_off_topic","1","")
            return {"action":"redirect","prompt":"I can help with the repair visit only. "+return_prompt}
        if self.stage=="choice":
            if text in ("2","cancel","रद्द"):return self._end("explicit_cancel","2","")
            if text in ("1","3"):
                self.choice=text;self.stage="details"
                return {"action":"ask_details","prompt":"Describe appliance problem, a nearby landmark, and a preferred slot (09:00 / 11:00 / 14:00 / 16:00)."}
            self.bad_turns+=1
            if self.bad_turns>=2:return self._end("invalid_retry_exhausted",text[:100],"")
            return {"action":"retry","prompt":"Press 1 to confirm, 2 to cancel, or 3 to reschedule."}
        if self.stage=="details":
            # Exactly one full detail extraction opportunity; the agent's existing rules route missing/ambiguous to human.
            self.model_calls+=1
            return self._end("detail_received",self.choice,text[:500])
        return self._end("unknown_state","1","")
