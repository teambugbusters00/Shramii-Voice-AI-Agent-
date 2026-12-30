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
    # Explicit workspace and region support for workspace-scoped keys.
    endpoint=(os.getenv("LANGSMITH_ENDPOINT") or "https://api.smith.langchain.com").rstrip("/")
    allowed_endpoints={"https://api.smith.langchain.com","https://eu.api.smith.langchain.com","https://aws.api.smith.langchain.com","https://apac.api.smith.langchain.com","https://azure.api.smith.langchain.com"}
    if hosted and endpoint not in allowed_endpoints:
        raise ValueError("Unsupported LangSmith cloud endpoint; refusing to send the API key")
    workspace_id=(os.getenv("LANGSMITH_WORKSPACE_ID") or "").strip()
    options={"api_url":endpoint}
    if workspace_id: options["workspace_id"]=workspace_id
    client=Client(**options) if hosted else None
    verification_errors=[]
    for name,c in [("successful",("success","1","Fridge not cooling, landmark: Clock Tower, 09:00","V01","confirmed")),("failed",("failure","1","Fridge not cooling","V99","error"))]:
        error=None
        with tracing_context(enabled=True if hosted else False,client=client,project_name=os.getenv("LANGSMITH_PROJECT","shramii-voice-agent")):
            with collect_runs() as cb:
                try:run_case(g,c,db)
                except Exception as exc:error=f"{type(exc).__name__}: {exc}"
            assert cb.traced_runs, "Graph did not emit trace"
            roots=[r for r in cb.traced_runs if r.name==f"case-{c[0]}"]
            assert len(roots)==1, "Expected exactly one full graph case trace"
            graph_run=roots[0]
            assert graph_run.inputs.get("visit_id")==c[3]
            runs=[r.model_dump(mode="json",exclude_none=True) for r in cb.traced_runs]
        payload={"type":name,"mode":"hosted_configured" if hosted else "local LangChain callback capture, not a hosted LangSmith link","observed_error":error,"runs":runs}
        root.joinpath(f"trace_{name}.json").write_text(json.dumps(payload,indent=2,ensure_ascii=False,default=str).replace(str(Path(__file__).parent),"<project>"))
        print(name,"graph run ID",graph_run.id,"error",error)
        if hosted:
            client.flush()
            remote=None
            for i in range(8):
                try:
                    remote=client.read_run(graph_run.id);break
                except Exception:time.sleep(2)
            if remote is None:
                verification_errors.append(name)
                print("Hosted trace not verified:",name)
            else:
                if (getattr(remote,"error",None) is None)!=(name=="successful"):
                    raise RuntimeError("Hosted trace outcome does not match the fixture")
                url=client.get_run_url(run=remote,project_name=os.getenv("LANGSMITH_PROJECT","shramii-voice-agent"))
                assert remote.name==f"case-{c[0]}" and remote.inputs.get("visit_id")==c[3], "Remote trace is not the intended graph fixture"
                if name=="successful": assert remote.outputs.get("decision")=="confirmed", "Expected successful dispatch confirmation"
                payload["verified_hosted_url"]=url
                payload["graph_run_id"]=str(graph_run.id)
                payload["mode"]="hosted_verified"
                if os.getenv("LANGSMITH_SHARE_SYNTHETIC_TRACES","").lower()=="true":
                    # This script creates only the predefined fictional V01/V99 cases above.
                    # No public app session, microphone recording, or real data is used.
                    assert remote.inputs.get("detail")==c[2] and remote.inputs.get("event_id")==f"event-{c[0]}"
                    public_url=client.read_run_shared_link(graph_run.id) or client.share_run(graph_run.id)
                    assert public_url.startswith("https://aws.smith.langchain.com/public/") or public_url.startswith("https://smith.langchain.com/public/") or public_url.startswith("https://eu.smith.langchain.com/public/") or public_url.startswith("https://apac.smith.langchain.com/public/") or public_url.startswith("https://azure.smith.langchain.com/public/")
                    public_run=client.read_shared_run(public_url,run_id=graph_run.id)
                    assert str(public_run.id)==str(graph_run.id)
                    assert public_run.name==remote.name
                    payload["verified_public_url"]=public_url
                    print("Public reviewer URL",public_url)
                root.joinpath(f"trace_{name}.json").write_text(json.dumps(payload,indent=2,ensure_ascii=False,default=str).replace(str(Path(__file__).parent),"<project>"))
                print("LangSmith URL",url)
        assert (error is None)==(name=="successful")
    if verification_errors:
        raise RuntimeError("Hosted trace read-back failed for: "+", ".join(verification_errors))
if __name__=="__main__":main()
