"""Optional AI narration for the noncommercial submission walkthrough."""
from pathlib import Path
import subprocess
from voice_adapter import PiperVoiceAdapter
ROOT=Path(__file__).parent;d=ROOT/"demo_frames";tts=PiperVoiceAdapter(ROOT/"tts_models")
texts=[
"This is the Shramii voice agent assignment by Vijay Ramdev. Ten fictional visits, three technicians and four waiting customers. The goal is safe confirmation before dispatch, without real phone calls.",
"The LangGraph calling agent captures keypad responses. The detail agent extracts validated Hindi or English data and retrieves approved FAQ answers. The decision agent schedules, or sends uncertain cases to human review.",
"Here is an actual Hindi confirmation. The extracted JSON contains the language, landmark, preferred slot and safety flag. We only accept explicit scheduling information.",
"The first four required cases correctly handled a wrong keypad input, no answer, a customer who will be away, and ambiguous timing. No uncertain visit is dispatched automatically.",
"Full slots, burning smells, unknown prices and opt outs are escalated safely. The customer is not given a fabricated quote. Future calls are suppressed after opt out.",
"Actual PostgreSQL service testing verified that duplicate technician slots are rejected. Two accepted waiting-list customers replaced freed slots. Three visits are ready and seven are held for review.",
"Actual MongoDB stored ten audit documents. The human review query returned eight cases. A transactional SQL outbox and idempotent writes allow retries without duplicating the booking.",
"These are genuine local success and controlled failure graph captures. Hosted LangSmith URLs require an authorized API key. The failed unknown visit ID produced an error and rolled back.",
"An independent Shramii-aligned experiment tests safe shift relief matching. It covered thirty-one more synthetic posts than eligibility-checked greedy. Real offline Piper and Vosk speech runs are included.",
"All eight required scenarios, two normal cases and eleven regression tests passed. The GitHub repository contains reproducible code, pinned voice model downloads, database evidence and integration design. Thank you."
]
for i,t in enumerate(texts,1):
 raw=d/f"narration-{i:02}.wav";meta=tts.speak(t,"en",raw)
 speed=max(1.0,meta["seconds"]/17.0)
 subprocess.run(["ffmpeg","-v","error","-y","-i",str(raw),"-af",f"atempo={speed:.5f},apad,atrim=duration=18","-ar","44100","-ac","1",str(d/f"narration-{i:02}-pad.wav")],check=True)
concat=d/"narration.txt";concat.write_text("".join(f"file 'narration-{i:02}-pad.wav'\n" for i in range(1,11)))
subprocess.run(["ffmpeg","-v","error","-y","-f","concat","-safe","0","-i",str(concat),"-i",str(ROOT/"walkthrough_silent.mp4"),"-map","1:v","-map","0:a","-c:v","copy","-c:a","aac","-b:a","48k","-t","180","-movflags","+faststart",str(ROOT/"Shramii-Voice-AI-Agent-Demo.mp4")],check=True)
