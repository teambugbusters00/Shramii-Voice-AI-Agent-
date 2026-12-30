"""Offline Hindi/English speech input via Vosk; transcript must be confirmed before a booking write."""
import argparse,json,subprocess,tempfile, wave,time,os
from pathlib import Path
from voice_adapter import PiperVoiceAdapter
from agent import Store,make_graph,run_case
ROOT=Path(__file__).parent
ASR_MODELS={"en":"vosk-model-small-en-us-0.15","hi":"vosk-model-small-hi-0.22"}
class VoskAdapter:
    def __init__(self,model_dir):
        self.model_dir=Path(model_dir);self.models={}
    def transcribe(self,path,lang):
        from vosk import Model,KaldiRecognizer,SetLogLevel
        SetLogLevel(-1)
        if lang not in self.models:self.models[lang]=Model(str(self.model_dir/ASR_MODELS[lang]))
        start=time.monotonic()
        with tempfile.TemporaryDirectory() as tmp:
            pcm=Path(tmp)/"audio.wav"
            # Convert user-supplied recording to Vosk's required 16 kHz mono PCM. Bound to 60s.
            subprocess.run(["ffmpeg","-v","error","-y","-i",str(path),"-t","60","-ar","16000","-ac","1","-c:a","pcm_s16le",str(pcm)],check=True)
            result=[];words=[]
            with wave.open(str(pcm),"rb") as w:
                duration=w.getnframes()/w.getframerate()
                rec=KaldiRecognizer(self.models[lang],w.getframerate());rec.SetWords(True)
                while True:
                    chunk=w.readframes(4000)
                    if not chunk:break
                    if rec.AcceptWaveform(chunk):
                        x=json.loads(rec.Result());result.append(x.get("text",""));words.extend(x.get("result",[]))
                x=json.loads(rec.FinalResult());result.append(x.get("text",""));words.extend(x.get("result",[]))
        text=" ".join(x for x in result if x).strip()
        confidence=sum(x.get("conf",0) for x in words)/len(words) if words else 0.0
        return {"transcript":text,"language":lang,"audio_seconds":round(duration,3),"inference_seconds":round(time.monotonic()-start,3),"mean_word_confidence":round(confidence,4),"requires_transcript_confirmation":True}
def main():
    p=argparse.ArgumentParser();p.add_argument("--audio");p.add_argument("--language",choices=["en","hi"],default="en");p.add_argument("--models",default=str(ROOT/"asr_models"));p.add_argument("--tts-models",default=str(ROOT/"tts_models"));p.add_argument("--roundtrip",action="store_true");args=p.parse_args();asr=VoskAdapter(args.models)
    if args.roundtrip:
        # Synthetic Piper -> Vosk smoke run, not human speech accuracy.
        tts=PiperVoiceAdapter(args.tts_models);rows=[]
        cases=[("en","My fridge is not cooling. Near the clock tower. At nine AM."),("hi","फ्रिज खराब है। पास मंदिर है। सुबह नौ बजे।")]
        with tempfile.TemporaryDirectory() as d:
            for lang,text in cases:
                path=Path(d)/f"{lang}.wav";tts.speak(text,lang,path);r=asr.transcribe(path,lang);r["synthetic_reference"]=text;rows.append(r);print(json.dumps(r,ensure_ascii=False))
        (ROOT/"results/speech_roundtrip.json").write_text(json.dumps({"scope":"2 synthetic Piper speaker utterances, genuine Vosk inference. No human ASR accuracy claim.","rows":rows},ensure_ascii=False,indent=2));return
    if not args.audio:p.error("--audio or --roundtrip required")
    r=asr.transcribe(args.audio,args.language);print(json.dumps(r,ensure_ascii=False,indent=2))
    # Never auto-dispatch from a transcript; confirmation is explicit and may correct it.
    if not r["transcript"]:print("No usable speech; manual review required.");return
    choice=input("Confirm/reschedule/cancel DTMF (1/3/2), or blank to exit: ").strip()
    if choice not in ("1","2","3"):print("No booking write.");return
    confirmed=input("Type the confirmed/corrected detail text (blank = no confirmation): ").strip()
    if choice!="2" and not confirmed:print("No booking write.");return
    db=Store();db.seed();g=make_graph(db)
    state=run_case(g,("speech",choice,confirmed,"V01",""),db)
    print(json.dumps(state["result"],ensure_ascii=False,indent=2))
if __name__=="__main__":main()
