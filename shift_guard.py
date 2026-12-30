"""Independent company-aligned extension: safe pre-shift relief allocation on synthetic data."""
from dataclasses import dataclass,asdict
from random import Random
from pathlib import Path
from collections import Counter
import json
@dataclass(frozen=True)
class Shift:
    id:str;tenant:str;site:str;role:str;priority:int;starts:int;hours:int
@dataclass(frozen=True)
class Relief:
    id:str;tenant:str;sites:tuple;roles:tuple;accepted:bool;offer_expires:int
    travel_minutes:int;rest_hours:int;hours_already:int;overlapping:bool;opt_out:bool
def violations(s,r,now=0,rest_min=11,max_hours=12):
    checks={
      "wrong_tenant":s.tenant!=r.tenant,
      "site_not_cleared":s.site not in r.sites,
      "role_not_qualified":s.role not in r.roles,
      "no_explicit_acceptance":not r.accepted,
      "offer_expired":r.offer_expires<=now,
      "cannot_arrive":now+r.travel_minutes>s.starts,
      "insufficient_rest":r.rest_hours<rest_min,
      "hours_cap":r.hours_already+s.hours>max_hours,
      "overlap":r.overlapping,
      "opt_out":r.opt_out,
    }
    return [k for k,v in checks.items() if v]
def allocate(shifts,relief,algorithm):
    shifts=sorted(shifts,key=lambda s:(-s.priority,s.starts,s.id));workers={r.id:r for r in relief};used={};match={}
    if algorithm=="naive_fifo":
        for s,r in zip(shifts,relief):match[s.id]=r.id
    elif algorithm=="safe_greedy":
        for s in shifts:
            eligible=sorted((r for r in relief if r.id not in used and not violations(s,r)),key=lambda r:(r.travel_minutes,r.id))
            if eligible:match[s.id]=eligible[0].id;used[eligible[0].id]=s.id
    elif algorithm=="safe_matching":
        byid={s.id:s for s in shifts}
        adjacency={s.id:[r.id for r in sorted(relief,key=lambda r:(r.travel_minutes,r.id)) if not violations(s,r)] for s in shifts}
        def augment(sid,seen):
            for rid in adjacency[sid]:
                if rid in seen:continue
                seen.add(rid);previous=used.get(rid)
                if previous is None or augment(previous,seen):
                    used[rid]=sid;return True
            return False
        # Priority order ensures earlier critical shifts are never dropped by augmentation.
        for s in shifts:augment(s.id,set())
        match={sid:rid for rid,sid in used.items()}
    else:raise ValueError(algorithm)
    assert len(set(match.values()))==len(match)
    reasons={sid:violations(next(s for s in shifts if s.id==sid),workers[rid]) for sid,rid in match.items()}
    unsafe={sid:v for sid,v in reasons.items() if v}
    uncovered=[s.id for s in shifts if s.id not in match or s.id in unsafe]
    return {"algorithm":algorithm,"total_shifts":len(shifts),"assigned":len(match),"safe_covered":len(match)-len(unsafe),"unsafe":len(unsafe),"uncovered_or_unsafe":len(uncovered),"critical_safe":sum(s.priority==2 and s.id in match and s.id not in unsafe for s in shifts),"matches":match,"violations":unsafe,"human_queue":uncovered}
def scenario(seed):
    rng=Random(seed);sites=[f"S{i:02}" for i in range(20)];roles=("guard","supervisor","facility")
    planned=[Shift(f"shift-{i:03}","agency-A" if i%2 else "agency-B",sites[i%20],roles[i%3],2 if i%5==0 else 1,rng.choice((30,45,60)),8) for i in range(500)]
    uncovered=rng.sample(planned,60)
    relief=[]
    for i in range(100):
        tenant=rng.choice(("agency-A","agency-B"));my_sites=tuple(rng.sample(sites,rng.randint(2,8)));my_roles=tuple(rng.sample(roles,rng.randint(1,3)))
        relief.append(Relief(f"R{i:03}",tenant,my_sites,my_roles,rng.random()>.12,0 if rng.random()<.08 else 120,rng.randint(5,80),rng.randint(8,18),rng.choice((0,0,0,4,8)),rng.random()<.07,rng.random()<.03))
    return uncovered,relief
def run():
    runs=[]
    for seed in range(30):
        shifts,relief=scenario(seed)
        out={a:allocate(shifts,relief,a) for a in ("naive_fifo","safe_greedy","safe_matching")}
        assert out["safe_matching"]["unsafe"]==out["safe_greedy"]["unsafe"]==0
        assert out["safe_matching"]["safe_covered"]>=out["safe_greedy"]["safe_covered"]
        for a,v in out.items():runs.append({"seed":seed,**{k:v[k] for k in ("algorithm","total_shifts","assigned","safe_covered","unsafe","uncovered_or_unsafe","critical_safe")}})
    summary={}
    for a in ("naive_fifo","safe_greedy","safe_matching"):
        rows=[r for r in runs if r["algorithm"]==a]
        summary[a]={k:sum(r[k] for r in rows) for k in ("total_shifts","assigned","safe_covered","unsafe","uncovered_or_unsafe","critical_safe")}
    payload={"scope":"30 deterministic synthetic scenarios; 500 scheduled posts each, 60 uncovered posts and 100 relief candidates; not Shramii data, not production efficacy","policy":{"rest_hours":11,"max_total_hours":12,"configurable_workload_assumption_not_legal_advice":True},"summary":summary,"runs":runs}
    Path("results/shift_guard.json").write_text(json.dumps(payload,indent=2));print(json.dumps(summary,indent=2))
if __name__=="__main__":run()
