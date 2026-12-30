from shift_guard import Shift,Relief,violations,allocate,scenario
def r(id,sites,**kw):
    d=dict(id=id,tenant="A",sites=sites,roles=("guard",),accepted=True,offer_expires=10,travel_minutes=1,rest_hours=14,hours_already=0,overlapping=False,opt_out=False);d.update(kw);return Relief(**d)
def test_matching_beats_greedy_counterexample():
    shifts=[Shift("s1","A","x","guard",2,30,8),Shift("s2","A","y","guard",1,30,8)]
    rel=[r("flex",("x","y")),r("limited",("x",),travel_minutes=2)]
    assert allocate(shifts,rel,"safe_greedy")["safe_covered"]==1
    out=allocate(shifts,rel,"safe_matching");assert out["safe_covered"]==2 and out["unsafe"]==0
def test_consent_tenant_and_safety_gate():
    s=Shift("s","A","x","guard",2,30,8)
    bad=r("bad",("y",),tenant="B",accepted=False,offer_expires=0,travel_minutes=70,rest_hours=5,hours_already=8,overlapping=True,opt_out=True,roles=("facility",))
    assert len(violations(s,bad))==10
    assert allocate([s],[bad],"safe_matching")["human_queue"]==["s"]
def test_all_synthetic_seeds():
    for seed in range(30):
        shifts,relief=scenario(seed);opt=allocate(shifts,relief,"safe_matching");greedy=allocate(shifts,relief,"safe_greedy")
        assert opt["unsafe"]==0 and opt["safe_covered"]>=greedy["safe_covered"]
        assert len(set(opt["matches"].values()))==len(opt["matches"])
