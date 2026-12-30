"""Train advisory open-set intent classifier on pinned human-authored CLINC150."""
from pathlib import Path
import json,hashlib,time, argparse
import numpy as np
import requests
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import SGDClassifier
from sklearn.pipeline import Pipeline
from sklearn.metrics import accuracy_score, f1_score
import joblib
ROOT=Path(__file__).parent
REPO="https://raw.githubusercontent.com/clinc/oos-eval/828f8093932c8fe6ca7936c3d2e52903b1c523de/data/data_full.json"
SHA="36923c3705a59e08fe9c3883d8bc2dd966ef93e22cb78ac41171782a698d56e0"
def source():
    p=ROOT/"data_cache/clinc.json";p.parent.mkdir(exist_ok=True)
    if not p.exists():
        r=requests.get(REPO,timeout=30);r.raise_for_status();p.write_bytes(r.content)
    assert hashlib.sha256(p.read_bytes()).hexdigest()==SHA
    return json.loads(p.read_text())
def fit():
    start=time.monotonic();d=source()
    # No heldout examples accessed until training/threshold choice.
    X,y=zip(*d["train"]);val,vlabels=zip(*d["val"]);ov=[x[0] for x in d["oos_val"]]
    model=Pipeline([("tfidf",TfidfVectorizer(ngram_range=(1,2),min_df=2,max_features=40000,sublinear_tf=True)),("intent",SGDClassifier(loss="log_loss",alpha=2e-5,max_iter=150,random_state=42))])
    model.fit(X,y)
    vp=model.predict_proba(val);op=model.predict_proba(ov);vc=vp.max(1);oc=op.max(1);vy=model.classes_[vp.argmax(1)]
    candidates=[]
    for t in np.arange(.10,1.001,.025):
        fa=float((oc>=t).mean());correct=float(((vc>=t)&(vy==vlabels)).mean())
        if fa<=.10:candidates.append((correct,-fa,float(t)))
    threshold=max(candidates)[2] if candidates else 1.01
    test,ty=zip(*d["test"]);ot=[x[0] for x in d["oos_test"]]
    pred=model.predict_proba(test);conf=pred.max(1);labels=model.classes_[pred.argmax(1)];accept=conf>=threshold
    oosconf=model.predict_proba(ot).max(1)
    relevant={"yes","no","cancel","cancel_reservation","confirm_reservation","meeting_schedule","schedule_meeting","schedule_maintenance","reminder_update","repeat","goodbye"}
    subset=np.array([x in relevant for x in ty]);metrics={"source":REPO,"source_sha256":SHA,"scope":"CLINC150 crowdsourced English intent utterances, not repair customer calls or Hindi. Advisory predictions only; never authorize cancellation or dispatch.","train":len(X),"validation":len(val),"validation_oos":len(ov),"test":len(test),"test_oos":len(ot),"classes":len(model.classes_),"test_accuracy":float(accuracy_score(ty,labels)),"test_macro_f1":float(f1_score(ty,labels,average="macro")),"abstention_threshold":threshold,"validation_oos_false_accept":float((oc>=threshold).mean()),"test_in_scope_coverage":float(accept.mean()),"test_in_scope_accepted_precision":float((labels[accept]==np.array(ty)[accept]).mean()) if accept.any() else None,"test_oos_false_accept":float((oosconf>=threshold).mean()),"related_intent_test_rows":int(subset.sum()),"related_intent_top1_accuracy":float((labels[subset]==np.array(ty)[subset]).mean()),"elapsed_seconds":round(time.monotonic()-start,3)}
    bundle={"model":model,"threshold":threshold}
    out=ROOT/"results/intent_metrics.json";out.write_text(json.dumps(metrics,indent=2));joblib.dump(bundle,ROOT/"data_cache/intent_advisory.joblib",compress=3)
    print(json.dumps(metrics,indent=2))
def advisory_predict(text,model_file):
    bundle=joblib.load(model_file);m=bundle["model"];p=m.predict_proba([text])[0];i=int(np.argmax(p));label=m.classes_[i];conf=float(p[i])
    # Do not permit classifier alone to authorize a booking mutation.
    return {"intent":str(label) if conf>=bundle["threshold"] else "clarify_or_human","confidence":conf,"advisory_only":True}
if __name__=="__main__":fit()
