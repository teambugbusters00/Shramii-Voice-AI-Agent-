"""Run actual LangChain/Groq structured extraction on a mock utterance if key configured."""
import os,json
from pathlib import Path
from agent import extract
if not os.getenv("GROQ_API_KEY"):
    print("SKIPPED: GROQ_API_KEY not configured");raise SystemExit(0)
detail,mode=extract("Fridge not cooling, landmark: Clock Tower, 9 am")
assert mode=="langchain_groq", f"Hosted model not confirmed: {mode}"
assert detail.preferred_slot=="09:00" and detail.problem and detail.landmark
out={"model":os.getenv("GROQ_MODEL","openai/gpt-oss-20b"),"mode":mode,"mock_input":"Fridge not cooling, landmark: Clock Tower, 9 am","output":detail.model_dump()}
Path("results/model_smoke.json").write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
