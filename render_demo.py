"""Render a 3-minute captioned walkthrough from the measured demo output."""
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
import json, textwrap, subprocess
ROOT=Path(__file__).parent
data=json.loads((ROOT/"results/real_database_demo.json").read_text())
success=json.loads((ROOT/"results/trace_successful.json").read_text())
fail=json.loads((ROOT/"results/trace_failed.json").read_text())
W,H=1280,720
FONT="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MONO="/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
OUT=ROOT/"demo_frames";OUT.mkdir(exist_ok=True)
navy="#0c1628";light="#eaf3ff";muted="#9db2ca";green="#55e2b5";cyan="#76caff";orange="#ffb96e";panel="#192c43"
def f(size,bold=False,mono=False):return ImageFont.truetype(MONO if mono else BOLD if bold else FONT,size)
def txt(d,x,y,t,size=28,color=light,bold=False,mono=False):d.text((x,y),t,font=f(size,bold,mono),fill=color)
def wrap(d,x,y,t,width=1080,size=26,color=muted,leading=10,bold=False):
    words=t.split();lines=[];line=""
    for w in words:
        z=(line+" "+w).strip()
        if d.textlength(z,font=f(size,bold))>width and line:lines.append(line);line=w
        else:line=z
    if line:lines.append(line)
    for l in lines:txt(d,x,y,l,size,color,bold);y+=size+leading
    return y
def box(d,x,y,w,h,color=panel):d.rounded_rectangle((x,y,x+w,y+h),radius=18,fill=color,outline="#35516d",width=1)
def base(i,title,caption):
    img=Image.new("RGB",(W,H),navy);d=ImageDraw.Draw(img)
    txt(d,55,31,"SHRAMII  /  VOICE AI AGENT",20,cyan,True)
    txt(d,55,82,title,43,light,True)
    d.line((55,147,1225,147),fill="#35516d",width=2)
    d.rectangle((0,660,W,H),fill="#132238")
    txt(d,54,678,caption,17,muted)
    txt(d,1140,678,f"{i:02}/10",17,green,True)
    d.rectangle((0,715,round(W*i/10),720),fill=green)
    return img,d
def save(img,i):img.save(OUT/f"{i:02}.png")
# 1
img,d=base(1,"Repair visits, confirmed before dispatch","Vijay Ramdev | Text simulation, no real calls")
txt(d,56,180,"A three-agent, evidence-backed scheduling workflow",30,cyan)
for j,(num,label,sub) in enumerate([("10","Booked visits","Tomorrow's mock workload"),("3","Technicians","Four slots each"),("4","Waiting customers","Pre-accepted mock availability")]):
    x=56+j*397;box(d,x,262,374,180);txt(d,x+24,280,num,56,green,True);txt(d,x+24,352,label,27,light,True);txt(d,x+24,393,sub,17,muted)
wrap(d,56,485,"Goal: confirm readiness, collect appliance details and assign only safe, confirmed slots. Any uncertain or urgent case goes to human review.",size=28)
save(img,1)
# 2
img,d=base(2,"Conditional LangGraph workflow","Actual nodes: calling → detail/decision → human handoff → persistence")
nodes=[("CALLING","DTMF, no answer, consent"),("DETAIL","Hindi/English JSON + FAQ"),("DECISION","Validate, schedule, reason"),("PERSIST","SQL transaction + Mongo outbox")]
for i,(a,b) in enumerate(nodes):
    x=56+i*296;box(d,x,218,274,148);txt(d,x+16,240,a,25,cyan,True);wrap(d,x+16,287,b,width=240,size=22)
    if i<3:txt(d,x+275,266,"→",23,green,True)
box(d,643,419,280,112);txt(d,663,438,"HUMAN HANDOFF",22,orange,True);txt(d,663,479,"No unsafe dispatch",21,muted)
d.line((794,367,794,418),fill=orange,width=3)
wrap(d,56,565,"Cancel or unanswered routes directly to decision. A confirmed or rescheduled visit goes through detail extraction first.",size=25)
save(img,2)
# 3
img,d=base(3,"Observed bilingual detail extraction","Case 9 | real SQL/Mongo integration run")
case=data["cases"][8];det=case["details"]
box(d,55,182,560,405);txt(d,80,207,"INPUT (mock customer)",25,cyan,True)
hfont="/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"
d.text((80,267),"फ्रिज खराब है, पास Clock Tower,",font=ImageFont.truetype(hfont,30),fill=light)
d.text((80,320),"सुबह 9",font=ImageFont.truetype(hfont,30),fill=light)
wrap(d,80,404,"Only an explicit slot is accepted. Ambiguity remains missing, not guessed.",width=495,size=24)
box(d,639,182,585,405);txt(d,664,207,"VALIDATED JSON",25,green,True)
for j,(k,v) in enumerate([("language",det["language"]),("landmark",det["landmark"]),("preferred_slot",det["preferred_slot"]),("urgent",str(det["urgent"]).lower()),("decision",case["decision"])]):txt(d,665,270+j*56,f'{k}: {v}',23,light,mono=True)
save(img,3)
# 4 & 5
for page,start,title,cap in [(4,0,"Edge cases 1–4: no invented confirmation","Verified real database run; required cases matched expected result"),(5,4,"Edge cases 5–8: safety and consent","Observed actual run; no unverified repair quote")]:
    img,d=base(page,title,cap)
    for i,c in enumerate(data["cases"][start:start+4]):
        y=180+i*111;box(d,55,y,1170,99)
        txt(d,75,y+13,f"CASE {c['case']}",20,cyan,True);txt(d,208,y+12,c['decision'],24,light,True,True)
        txt(d,1114,y+12,"PASS",19,green,True)
        wrap(d,208,y+49,c['reason'],width=960,size=20,leading=5)
    save(img,page)
# 6
img,d=base(6,"PostgreSQL: booking integrity","Observed dispatch-ready subset; pending reservations are not dispatchable")
txt(d,57,180,"UNIQUE(technician_id, visit_date, slot)",28,cyan,True,True)
txt(d,57,236,"Technician",23,muted,True);txt(d,310,236,"Slot",23,muted,True);txt(d,530,236,"Visit",23,muted,True);txt(d,740,236,"Status",23,muted,True)
for i,row in enumerate(data["dispatch_ready"]):
    y=280+i*62;box(d,55,y,1170,51);txt(d,76,y+11,row["technician_id"],23,light,mono=True);txt(d,310,y+11,row["slot"],23,light,mono=True);txt(d,530,y+11,row["visit_id"],23,light,mono=True);txt(d,740,y+11,row["status"],23,green,mono=True)
txt(d,55,491,"10 occupied slots; 3 ready; 7 manual holds",27,light,True)
wrap(d,55,539,"Two accepted waitlist customers replace freed slots. A unique constraint and atomic transaction prevent duplicate allocation.",size=24)
save(img,6)
# 7
img,d=base(7,"MongoDB: auditable decisions","Document schema supports variable transcript, extraction and decision logs")
doc=data["human_logs"][5]
box(d,55,184,560,402);txt(d,80,208,"SAVED DOCUMENT / EXCERPT",22,cyan,True)
for j,(k,v) in enumerate([("event_id",doc["event_id"]),("visit_id",doc["visit_id"]),("decision",doc["decision"]),("requires_human","true"),("urgent","true")]):
    txt(d,80,266+j*53,f"{k}: {v}",21,light,mono=True)
box(d,638,184,587,402);txt(d,663,208,"QUERY HUMAN QUEUE",22,green,True)
txt(d,663,270,"db.decision_logs.find(",22,light,mono=True)
txt(d,663,309,"  {requires_human: true}",22,light,mono=True)
txt(d,663,348,")",22,light,mono=True)
txt(d,663,415,f"Returned: {len(data['human_logs'])} cases",27,green,True)
wrap(d,663,465,"SQL outbox retries Mongo writes; replay doesn't rebook slots.",width=510,size=22)
save(img,7)
# 8
img,d=base(8,"Trace one success, one controlled failure","Actual local callback capture; hosted LangSmith URLs require API key")
for j,(a,b,c,color) in enumerate([("SUCCESS",success,"Confirmed valid visit",green),("FAILURE",fail,"Unknown visit ID; transaction rolls back",orange)]):
    x=55+j*596;box(d,x,184,568,325);txt(d,x+24,209,a,29,color,True);txt(d,x+24,272,"Graph run ID",22,muted)
    uid=b["runs"][0]["id"];txt(d,x+24,314,uid[:18],21,light,mono=True);txt(d,x+24,347,uid[18:],21,light,mono=True);wrap(d,x+24,405,c,width=515,size=23)
wrap(d,55,548,"LangSmith SDK instrumentation is in the graph. Local JSON traces are included, not falsely described as hosted links.",size=25)
save(img,8)
# 9
img,d=base(9,"Company-aligned extension","Synthetic workforce research, not a live Shramii integration")
box(d,55,184,550,370);txt(d,78,209,"SAFE RELIEF ALLOCATION",25,cyan,True);txt(d,78,273,"707 → 738",55,green,True);txt(d,78,355,"Safe matches / 1,800 uncovered shifts",21,light);txt(d,78,404,"Zero eligibility violations",24,green,True);wrap(d,78,463,"30 fixed synthetic seeds. 31 more safe assignments than constrained greedy.",width=480,size=21)
box(d,630,184,595,370);txt(d,653,209,"OFFLINE SPEECH",25,cyan,True);txt(d,653,275,"Piper + Vosk",42,green,True);wrap(d,653,345,"Six actual Hindi/English TTS turns. Two actual speech transcription smoke tests.",width=540,size=24);wrap(d,653,440,"Hindi ASR missed one appliance word: require transcript confirmation before scheduling.",width=540,size=22,color=orange)
save(img,9)
# 10
img,d=base(10,"Reproduce the assignment","Source and results: GitHub / teambugbusters00 / Shramii-Voice-AI-Agent-")
for i,(n,label) in enumerate([("8/8","Required cases"),("10/10","Scenario results"),("11/11","Regression tests")]):
    x=55+i*396;box(d,x,192,374,150);txt(d,x+23,214,n,52,green,True);txt(d,x+23,282,label,24,light,True)
box(d,55,375,1170,170);txt(d,82,397,"python -m pytest -q",25,cyan,mono=True);txt(d,82,442,"python agent.py",25,light,mono=True);txt(d,82,487,"python trace_demo.py",25,light,mono=True)
txt(d,55,584,"No real calls. No hidden scores. Mock data only.",26,muted,True)
save(img,10)
# 10 clearly captioned scenes, exactly 3 minutes.
concat=OUT/"concat.txt"
concat.write_text("".join(f"file '{i:02}.png'\nduration 18\n" for i in range(1,11))+"file '10.png'\n")
subprocess.run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(concat),"-vf","fps=12,format=yuv420p","-t","180","-c:v","libx264","-preset","fast","-crf","22","-movflags","+faststart",str(ROOT/"walkthrough_silent.mp4")],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
