"""Actual local LangChain graph run capture; LangSmith cloud upload if configured."""
import json, os, time
from pathlib import Path
from langchain_core.tracers.context import collect_runs
from langsmith import Client, tracing_context
from agent import Store, make_graph, run_case
def main():
    root=Path(__file__).parent/"results";root.mkdir(exist_ok=True)
    db=Store();db.seed();g=make_graph(db)
    hosted=bool(os.getenv("LANGSMITH_API_KEY") and os.getenv("LANGSMITH_TRACING","").lower()=="true")
    client=Client() if hosted else None
    for name,c in [("successful",("success","1","Fridge not cooling, landmark: Clock Tower, 09:00","V01","confirmed")),("failed",("failure","1","Fridge not cooling","V99","error"))]:
        error=None
        with tracing_context(enabled=True if hosted else False,client=client,project_name=os.getenv("LANGSMITH_PROJECT","shramii-voice-agent")):
            with collect_runs() as cb:
                try:run_case(g,c,db)
                except Exception as exc:error=f"{type(exc).__name__}: {exc}"
            assert cb.traced_runs, "Graph did not emit trace"
            runs=[r.model_dump(mode="json",exclude_none=True) for r in cb.traced_runs]
        payload={"type":name,"mode":"hosted_configured" if hosted else "local LangChain callback capture, not a hosted LangSmith link","observed_error":error,"runs":runs}
        root.joinpath(f"trace_{name}.json").write_text(json.dumps(payload,indent=2,ensure_ascii=False,default=str).replace(str(Path(__file__).parent),"<project>"))
        print(name,"graph run ID",cb.traced_runs[0].id,"error",error)
        if hosted:
            client.flush()
            remote=None
            for i in range(8):
                try:
                    remote=client.read_run(cb.traced_runs[0].id);break
                except Exception:time.sleep(2)
            if remote is None:raise RuntimeError("Hosted trace not yet verified")
            url=client.get_run_url(run=remote,project_name=os.getenv("LANGSMITH_PROJECT","shramii-voice-agent"))
            payload["verified_hosted_url"]=url
            root.joinpath(f"trace_{name}.json").write_text(json.dumps(payload,indent=2,ensure_ascii=False,default=str).replace(str(Path(__file__).parent),"<project>"))
            print("LangSmith URL",url)
        assert (error is None)==(name=="successful")
if __name__=="__main__":main()
