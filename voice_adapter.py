"""Optional offline speech output adapter: genuine Piper ONNX inference, no telephony."""
import argparse, hashlib, json, time, wave, sys, subprocess
from pathlib import Path
from agent import Store, make_graph, run_case, CASES
ROOT=Path(__file__).parent
MODELS={"en":"en_US-lessac-medium","hi":"hi_IN-priyamvada-medium"}
PROMPT={
 "en":"Hello. This is the repair visit confirmation assistant. Press one to confirm tomorrow's visit, two to cancel, or three to reschedule.",
 "hi":"नमस्ते। मैं आपकी मरम्मत की बुकिंग की पुष्टि के लिए बोल रही हूँ। कल की विजिट पक्की करने के लिए एक, रद्द करने के लिए दो और समय बदलने के लिए तीन दबाएँ।"
}
DETAIL={
 "en":"Please tell me the appliance problem, a nearby landmark, and your preferred time slot: nine, eleven, two or four.",
 "hi":"कृपया बताइए उपकरण में क्या समस्या है, आपके पते के पास कौन सा लैंडमार्क है और आप सुबह नौ, ग्यारह, दोपहर दो या शाम चार बजे में से कब उपलब्ध हैं।"
}
HI_RESPONSES={"confirmed":"धन्यवाद। आपकी कल की विजिट पक्की हो गई है।","confirmed_rescheduled":"धन्यवाद। आपकी विजिट का नया समय पक्का हो गया है।","cancel":"आपकी विजिट रद्द हो गई है। धन्यवाद।","human_urgent":"सुरक्षा के लिए उपकरण का उपयोग बंद करें। यदि सुरक्षित हो तभी बिजली से अलग करें। आपकी समस्या तत्काल मानवीय समीक्षा के लिए भेजी जाएगी।","human_opt_out":"आपकी कॉल बंद करने की अनुरोध दर्ज हो गई है। अब आगे कॉल नहीं की जाएगी।","human_unknown_question":"सटीक कीमत की जानकारी नहीं है। एक प्रतिनिधि आपसे संपर्क करेगा।","human_unavailable":"कल की विजिट के लिए नया समय तय करने की आवश्यकता है।","human_slot_full":"माँगा गया समय उपलब्ध नहीं है। प्रतिनिधि अन्य विकल्प देखेंगे।","human_invalid_key":"यह विकल्प मान्य नहीं है। कृपया एक, दो या तीन दबाएँ।"}
class PiperVoiceAdapter:
    def __init__(self,model_dir):
        from piper_tts import PiperVoice
        self.PiperVoice=PiperVoice;self.model_dir=Path(model_dir);self.cache={}
    def speak(self,text,language,filename):
        name=MODELS[language];path=self.model_dir/(name+".onnx")
        if language not in self.cache:
            self.cache[language]=self.PiperVoice.load(path,config_path=path.with_suffix(".onnx.json"),use_cuda=False)
        start=time.monotonic();p=Path(filename);p.parent.mkdir(parents=True,exist_ok=True)
        with wave.open(str(p),"wb") as wav:self.cache[language].synthesize_wav(text,wav)
        elapsed=time.monotonic()-start
        with wave.open(str(p),"rb") as wav:
            duration=wav.getnframes()/wav.getframerate();pcm=wav.readframes(wav.getnframes());rate=wav.getframerate()
        if duration<=0 or not any(pcm):raise RuntimeError("TTS produced empty/silent output")
        return {"text":text,"language":language,"model":name,"wav":p.name,"sample_rate":rate,"seconds":round(duration,3),"synthesis_seconds":round(elapsed,3),"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
def run_session(db,graph,tts,case,lang,outdir,play=False):
    i,choice,details,visit,expected=case
    outdir=Path(outdir);turns=[]
    def say(text,name):
        print(text)
        path=outdir/f"{i}_{name}.wav"
        turns.append(tts.speak(text,lang,path))
        if play:subprocess.run(["ffplay","-nodisp","-autoexit","-loglevel","error",str(path)],check=False)
    say(PROMPT[lang],"confirmation")
    if choice in ("1","3"):say(DETAIL[lang],"detail")
    state=run_case(graph,case,db);result=state["result"]
    final=HI_RESPONSES.get(result["decision"],"यह अनुरोध एक प्रतिनिधि की समीक्षा के लिए दर्ज है।") if lang=="hi" else result["reason"]
    say(final,"result")
    return {"case":i,"result":result,"voice_turns":turns}
def interactive(db,graph,tts,lang,outdir,play):
    # Audio prompt before input; text/DTMF is the supported offline input adapter.
    turns=[]
    def say(text,name):
        print(text);p=outdir/f"interactive_{name}.wav";turns.append(tts.speak(text,lang,p))
        if play:subprocess.run(["ffplay","-nodisp","-autoexit","-loglevel","error",str(p)],check=False)
    say(PROMPT[lang],"confirmation")
    choice=input("DTMF (1/2/3, blank for no answer): ").strip() or None
    details=""
    if choice in ("1","3"):
        say(DETAIL[lang],"detail");details=input("Customer free text (Hindi/English): ").strip()
    state=run_case(graph,("interactive",choice,details,"V01",""),db);result=state["result"]
    say(HI_RESPONSES.get(result["decision"],"यह अनुरोध एक प्रतिनिधि की समीक्षा के लिए दर्ज है।") if lang=="hi" else result["reason"],"result")
    return {"case":"interactive","result":result,"voice_turns":turns}
def main():
    p=argparse.ArgumentParser();p.add_argument("--models",default=str(ROOT/"tts_models"));p.add_argument("--output",default=str(ROOT/"voice_output"));p.add_argument("--language",choices=["en","hi"],default="hi");p.add_argument("--interactive",action="store_true");p.add_argument("--play",action="store_true");args=p.parse_args()
    tts=PiperVoiceAdapter(args.models);db=Store();db.seed();g=make_graph(db);outdir=Path(args.output)
    if args.interactive:results=[interactive(db,g,tts,args.language,outdir,args.play)]
    else:
        # Actual graph and speech generation for an English urgent case and valid Hindi confirmation.
        results=[run_session(db,g,tts,CASES[5],"en",outdir,args.play),run_session(db,g,tts,CASES[8],"hi",outdir,args.play)]
    report={"runtime":"Piper CPU ONNX","input_adapter":"text/DTMF, no real call","sessions":results,"mode":"offline local synthesis"}
    outdir.mkdir(exist_ok=True);(outdir/"voice_results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("Saved",sum(len(x["voice_turns"]) for x in results),"actual audio turns")
if __name__=="__main__":main()
