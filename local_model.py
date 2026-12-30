"""Optional local Qwen structured proposal; deterministic scheduler remains authoritative."""
import json,re,os,time
from functools import lru_cache
from pathlib import Path
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel
from typing import Optional,Literal
class Proposal(BaseModel):
    problem:Optional[str]=None
    landmark:Optional[str]=None
    preferred_slot:Optional[Literal["09:00","11:00","14:00","16:00"]]=None
    urgent:bool=False
    unavailable:bool=False
    opt_out:bool=False
    ambiguous:bool=False
    question:Optional[str]=None
    language:Literal["en","hi"]="en"
PROMPT=ChatPromptTemplate.from_messages([("system","Extract repair-visit details as one JSON object. Use keys problem, landmark, preferred_slot, urgent, unavailable, opt_out, ambiguous, question, language. Use null for missing text and false for absent flags. Valid slots: 09:00,11:00,14:00,16:00. Do not guess. Hindi or English. Return JSON only."),("human","{text}")])
@lru_cache(maxsize=1)
def load_model(path):
    import torch
    from transformers import AutoTokenizer,AutoModelForCausalLM
    torch.set_num_threads(min(4,os.cpu_count() or 2))
    tokenizer=AutoTokenizer.from_pretrained(path,local_files_only=True)
    model=AutoModelForCausalLM.from_pretrained(path,local_files_only=True,torch_dtype=torch.bfloat16,trust_remote_code=False)
    model.eval()
    return tokenizer,model
def propose(text,path):
    import torch
    tok,model=load_model(str(path))
    def run(prompt):
        messages=[{"role":"system" if m.type=="system" else "user","content":m.content} for m in prompt.messages]
        ids=tok.apply_chat_template(messages,add_generation_prompt=True,return_tensors="pt")
        start=time.monotonic()
        with torch.inference_mode():y=model.generate(ids,max_new_tokens=150,do_sample=False,pad_token_id=tok.eos_token_id)
        return {"raw":tok.decode(y[0,ids.shape[1]:],skip_special_tokens=True),"seconds":round(time.monotonic()-start,3)}
    out=(PROMPT|RunnableLambda(run)).invoke({"text":text})
    raw=out["raw"]
    try:
        # Strip optional markdown only; no repair/data invention.
        m=re.search(r"\{.*\}",raw,re.S)
        if not m:raise ValueError("No JSON object")
        out["proposal"]=Proposal.model_validate_json(m.group()).model_dump();out["valid_json_schema"]=True
    except Exception as exc:
        out["proposal"]=None;out["valid_json_schema"]=False;out["error"]=str(exc)[:250]
    return out
def main():
    path=os.environ["LOCAL_MODEL_DIR"]
    tests=[("Fridge not cooling, landmark: Clock Tower, 9 am",{"problem_contains":"fridge","landmark":"Clock Tower","preferred_slot":"09:00"}),("There is a burning smell from the washing machine.",{"urgent":True}),("फ्रिज खराब है, पास मंदिर, दोपहर 2",{"landmark":"मंदिर","preferred_slot":"14:00","language":"hi"})]
    rows=[]
    for text,gold in tests:
        out=propose(text,path);p=out["proposal"] or {};out["input"]=text;out["expected_subset"]=gold
        out["subset_match"]=bool(out["valid_json_schema"] and all((v.lower() in str(p.get("problem","")).lower()) if k=="problem_contains" else p.get(k)==v for k,v in gold.items()))
        rows.append(out);print(json.dumps(out,ensure_ascii=False),flush=True)
    result={"model":"Qwen/Qwen2.5-0.5B-Instruct","revision":"eaa56b503cc0a8a4d15de1dd8bd2a7e95a716be2","checkpoint_sha256":"fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe","runtime":"actual CPU bfloat16 LangChain Runnable over local Transformers generation","scope":"3 illustrative mock inputs, no training or accuracy benchmark claim; model output advisory","valid_schema":sum(r["valid_json_schema"] for r in rows),"matched_expected_subset":sum(r["subset_match"] for r in rows),"rows":rows}
    Path("results/local_llm_smoke.json").write_text(json.dumps(result,ensure_ascii=False,indent=2));print("Done",result["valid_schema"],result["matched_expected_subset"])
if __name__=="__main__":main()
