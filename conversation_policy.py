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
def social_intent(text: str):
    """Recognize only standalone polite turns, never hide booking facts or risks."""
    t=re.sub(r"[.!?,;:।]+$","",text.lower().strip()).strip()
    t=re.sub(r"\s+"," ",t)
    if re.fullmatch(r"(?:hi+|hello+|hey+|hii+|hiya|namaste|namaskar|good morning|good afternoon|good evening|नमस्ते|नमस्कार|हेलो|हाय)(?: there| ji| agent| shiftrelay)?",t):return "greet"
    if re.fullmatch(r"(?:(?:hi|hello|hey)[, ]+)?(?:how are you(?: doing)?|how's it going|how are you today|are you there|are you listening|can you hear me|कैसे हो|कैसी हो|कैसे हैं|सुन रहे हो|सुन रही हो)",t):return "presence"
    if re.fullmatch(r"(?:who are you|what are you|are you a bot|are you an ai|are you human|what can you do|can you help(?: me)?|help me|what is shiftrelay|आप कौन हैं|तुम कौन हो|आप क्या करते हैं|मदद करो)",t):return "identity"
    if re.fullmatch(r"(?:what do you mean|what should i do|can you repeat(?: that)?|could you repeat(?: that)?|please explain|repeat|फिर से बताओ|समझा नहीं)",t):return "clarify"
    if re.fullmatch(r"(?:thanks|thank you(?: so much)?|thx|धन्यवाद|शुक्रिया|बहुत धन्यवाद)",t):return "thanks"
    return None

def explicit_choice(text: str):
    """Normalize spoken punctuation and clear natural-language booking intents, not guesses."""
    t=re.sub(r"[.!?,;:।]+$","",text.lower().strip()).strip()
    # Ignore a leading greeting only before a real direct request.
    t=re.sub(r"^(?:hi+|hello+|hey+|namaste|नमस्ते|हेलो)[\s,!:।-]+","",t).strip()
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
    social_turns:int=0
    turns:int=0
    input_estimate:int=0
    model_calls:int=0
    transcript:list=field(default_factory=list)
    pending_detail:str=""
    clarification_used:bool=False
    terminal_reason:Optional[str]=None
    language:str="en"
    faq_enabled:bool=True
    faq_items:Optional[list]=None
    MAX_SOCIAL_TURNS:int=2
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
        return_prompt=("पुष्टि के लिए एक, रद्द करने के लिए दो, या समय बदलने के लिए तीन कहें।" if self.language=="hi" else "Would you like to confirm, cancel or reschedule your repair visit?") if self.stage=="choice" else ("कृपया समस्या, पास का लैंडमार्क और पसंदीदा समय बताएं।" if self.language=="hi" else "Please describe the appliance issue, landmark, and preferred time.")
        # Small talk is finite, deterministic, and respects the hard session budget.
        # A greeting cannot become a booking choice or be mistaken for a landmark.
        social=social_intent(text)
        if social:
            self.social_turns+=1
            if self.social_turns>self.MAX_SOCIAL_TURNS:return self._end("repeated_off_topic","1","")
            en={"greet":"Hi there! Happy to help.","presence":"I'm here and ready to help you.","identity":"I'm ShiftRelay, your AI repair-visit assistant. I can help confirm, cancel or reschedule your visit.","clarify":"Sure, let me explain.","thanks":"You're welcome!"}
            hi={"greet":"नमस्ते! आपकी मदद के लिए यहाँ हूँ।","presence":"हाँ, मैं आपकी मदद के लिए तैयार हूँ।","identity":"मैं ShiftRelay, आपकी AI मरम्मत-विजिट सहायक हूँ।","clarify":"ज़रूर, फिर से बताती हूँ।","thanks":"आपका स्वागत है!"}
            # If the agent already asked for a missing field, preserve that context.
            if self.stage=="details" and self.pending_detail:
                from agent import fallback
                pending=fallback(self.pending_detail)
                labels={"problem":"the appliance issue","landmark":"a nearby landmark","preferred_slot":"your preferred time"}
                labels_hi={"problem":"उपकरण की समस्या","landmark":"पास का लैंडमार्क","preferred_slot":"पसंदीदा समय"}
                fields=[name for name,val in (("problem",pending.problem),("landmark",pending.landmark),("preferred_slot",pending.preferred_slot)) if not val]
                if fields:
                    selected=labels_hi if self.language=="hi" else labels
                    needed=(" और " if self.language=="hi" else " and ").join(selected[k] for k in fields)
                    return_prompt=("कृपया बताएं: "+needed+"।" if self.language=="hi" else "Could you tell me "+needed+"?")
            return {"action":"courtesy","answer":(hi if self.language=="hi" else en)[social],"prompt":return_prompt}
        hits=[(sum(k in t for k in f["keywords"]),f) for f in (FAQ if self.faq_items is None else self.faq_items)]
        hits.sort(key=lambda x:x[0],reverse=True)
        if self.faq_enabled and hits and hits[0][0]>0:
            f=hits[0][1];return {"action":"faq_return_to_task","answer":f["answer"],"faq_id":f["id"],"prompt":return_prompt}
        question=("?" in text or bool(re.search(r"\b(what|who|why|how|tell me)\b|क्या|क्यों|बताओ",t)))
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
            return {"action":"retry","prompt":("माफ़ कीजिए, मैं समझ नहीं पाई। " if self.language=="hi" else "Sorry, I didn’t quite catch that. ")+return_prompt}
        if self.stage=="details":
            # One bounded clarification using deterministic evidence; one final model extraction only.
            from agent import fallback
            prior=self.pending_detail
            if prior:
                previous=fallback(prior);fresh=fallback(text)
                missing=[name for name,val in (("problem",previous.problem),("landmark",previous.landmark),("preferred_slot",previous.preferred_slot)) if not val]
                if missing==["preferred_slot"] and not fresh.preferred_slot:
                    # Only interpret an unambiguous offered slot when the agent just asked for the time.
                    numeric={"9":"09:00","nine":"09:00","11":"11:00","eleven":"11:00","2":"14:00","two":"14:00","4":"16:00","four":"16:00"}
                    bare=re.sub(r"[.,!?]+$","",text.lower().strip()).strip()
                    if bare in numeric:text=numeric[bare]
                elif missing==["landmark"] and not fresh.landmark and not(fresh.problem or fresh.preferred_slot or fresh.urgent or fresh.unavailable or fresh.opt_out or fresh.ambiguous or fresh.question):
                    bare=text.strip(" .!?,;")
                    if 3<=len(bare)<=80 and not re.search(r"\b(yes|no|okay|ok|sure|thanks|unknown|here|there|sorry|dont|don't|none)\b|नहीं|हाँ|पता नहीं",bare,re.I):text="landmark: "+bare
            combined=(prior+"; "+text if prior else text)[:500];details=fallback(combined)
            missing=[name for name,val in (("problem",details.problem),("landmark",details.landmark),("preferred_slot",details.preferred_slot)) if not val]
            unsafe=details.urgent or details.unavailable or details.opt_out or details.ambiguous or bool(details.question)
            if missing and not unsafe and not self.clarification_used and self.turns < self.MAX_TURNS:
                self.pending_detail=combined;self.clarification_used=True
                labels={"problem":"the appliance problem","landmark":"a nearby landmark","preferred_slot":"your preferred time"}
                labels_hi={"problem":"उपकरण की समस्या","landmark":"पास का लैंडमार्क","preferred_slot":"पसंदीदा समय"}
                words=(labels_hi if self.language=="hi" else labels)
                needed=(" और " if self.language=="hi" else " and ").join(words[k] for k in missing)
                prompt=("कृपया बताएं: "+needed+"।" if self.language=="hi" else "Thanks. Please tell me "+needed+".")
                return {"action":"clarify_details","prompt":prompt,"missing_fields":missing}
            self.model_calls+=1
            return self._end("detail_received",self.choice,combined)
        return self._end("unknown_state","1","")
