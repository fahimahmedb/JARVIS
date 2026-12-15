import hashlib, importlib.util, itertools, sys, types
from dataclasses import dataclass
from pathlib import Path

def blob_sha(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()

src=Path(sys.argv[1]).read_bytes()
assert blob_sha(src)=="54debed81b5259a48f3bce2adca3bd2ec76e86c7"
alloc=types.ModuleType("allocation")

@dataclass(frozen=True)
class Option:
    net: dict
    cap: tuple

@dataclass(frozen=True)
class Probe:
    outcomes: dict
    cap: tuple
    fee: int
    signature: str

def fits(left,reserve,cap):
    return all(a>=b+c for a,b,c in zip(left,reserve,cap))

def allocate(worlds,options,probes,*,left,reserve,seen,depth,
             objective,confirmed,current,running):
    base={"execution_authorized":False}
    if running is False:
        return dict(base,status="STOP")
    if running is not True or confirmed is not True or current is not True or objective!="maximin":
        return dict(base,status="UNKNOWN")
    try:
        if not fits(left,reserve,(0,0,0,0,0)):
            return dict(base,status="BLOCK")
        feasible={k:v for k,v in options.items() if fits(left,reserve,v.cap)}
        if not feasible:
            return dict(base,status="BLOCK")
        direct_by={k:min(v.net[w] for w in worlds) for k,v in feasible.items()}
        direct=max(direct_by.values())
        direct_choice=sorted(k for k,v in direct_by.items() if v==direct)[0]
        ceiling=min(max(v.net[w] for v in feasible.values()) for w in worlds)
        best,action,choice,branches=direct,"finish",direct_choice,()
        if depth>0:
            for name,p in sorted(probes.items()):
                if p.signature in seen or not fits(left,reserve,p.cap):
                    continue
                remaining=tuple(a-b for a,b in zip(left,p.cap))
                after={k:v for k,v in options.items() if fits(remaining,reserve,v.cap)}
                if not after:
                    continue
                children=[]
                for bit in (0,1):
                    ws=tuple(w for w in worlds if p.outcomes[w] in (bit,"?"))
                    if not ws:
                        continue
                    value=max(min(v.net[w] for w in ws) for v in after.values())
                    opt=sorted(k for k,v in after.items() if min(v.net[w] for w in ws)==value)[0]
                    children.append((bit,(value,"finish",opt)))
                if children:
                    value=min(child[1][0] for child in children)-p.fee
                    if value>best:
                        best,action,choice,branches=value,"probe",name,tuple(children)
        return dict(base,status="DEV_ADVICE",action=action,choice=choice,
                    guarantee=best,direct=direct,ceiling=ceiling,one_step=best,
                    branches=branches,optima=((action,choice),))
    except Exception:
        return dict(base,status="UNKNOWN")

alloc.Option,alloc.Probe,alloc.allocate=Option,Probe,allocate
sys.modules["allocation"]=alloc
spec=importlib.util.spec_from_file_location("interval_advice",sys.argv[1])
mod=importlib.util.module_from_spec(spec);sys.modules[spec.name]=mod;spec.loader.exec_module(mod)
interval_advice=mod.interval_advice

W=("bad","good"); ZERO=(0,0,0,0,0); LEFT=(10,10,10,10,10); RES=(1,1,1,1,1); CAP=(1,1,1,1,1)
FLAGS=dict(left=LEFT,reserve=RES,seen=frozenset(),depth=1,objective="maximin",confirmed=True,current=True,running=True)

def box(width=1,fee=(1,2),safe=(3,4),shift=0,probe_cap=CAP):
    opts={
      "A":({"bad":(10-width+shift,10+width+shift),"good":(-width+shift,width+shift)},ZERO),
      "B":({"bad":(-width+shift,width+shift),"good":(10-width+shift,10+width+shift)},ZERO),
      "safe":({"bad":(safe[0]+shift,safe[1]+shift),"good":(safe[0]+shift,safe[1]+shift)},ZERO)}
    probes={"p":({"bad":0,"good":1},probe_cap,fee,"p-v1")}
    return opts,probes

def point_gain(vals,fee):
    direct=max(min(v[w] for w in W) for v in vals.values())
    adaptive=min(max(v["bad"] for v in vals.values()),
                 max(v["good"] for v in vals.values()))-fee
    return max(direct,adaptive)-direct

base_o,base_p=box(width=2,fee=(1,3),safe=(2,4))
base=interval_advice(W,base_o,base_p,**FLAGS)
inner_o,inner_p=box(width=1,fee=(2,2),safe=(3,3))
inner=interval_advice(W,inner_o,inner_p,**FLAGS)
shift_o,shift_p=box(width=2,fee=(1,3),safe=(2,4),shift=137)
shift=interval_advice(W,shift_o,shift_p,**FLAGS)
assert base["status"]==inner["status"]==shift["status"]=="DEV_BOUNDS"
assert base["gain"][0] <= inner["gain"][0] <= inner["gain"][1] <= base["gain"][1]
assert base["gain"]==shift["gain"]

gains=[]
for a_bad,a_good,b_bad,b_good,s_bad,s_good,fee in itertools.product(
    range(8,13),range(-2,3),range(-2,3),range(8,13),range(2,5),range(2,5),range(1,4)):
    vals={"A":{"bad":a_bad,"good":a_good},
          "B":{"bad":b_bad,"good":b_good},
          "safe":{"bad":s_bad,"good":s_good}}
    gains.append(point_gain(vals,fee))
assert min(gains)>=base["gain"][0] and max(gains)<=base["gain"][1]

depth0=interval_advice(W,base_o,base_p,**(FLAGS|{"depth":0}))
seen=interval_advice(W,base_o,base_p,**(FLAGS|{"seen":frozenset({"p-v1"})}))
no_cap_o,no_cap_p=box(width=2,fee=(1,3),safe=(2,4),probe_cap=(2,2,2,2,2))
no_cap=interval_advice(W,no_cap_o,no_cap_p,**(FLAGS|{"left":(3,3,3,3,3),"reserve":(2,2,2,2,2)}))
assert all(x["finding"]!="ROBUST_PROBE_VALUE" for x in (depth0,seen,no_cap))

exact_o={
 "A":({"bad":(10,10),"good":(0,0)},ZERO),
 "B":({"bad":(0,0),"good":(10,10)},ZERO),
 "safe":({"bad":(3,3),"good":(3,3)},ZERO)}
expensive_p={"p":({"bad":0,"good":1},CAP,(10,10),"p-v1")}
no_gain=interval_advice(W,exact_o,expensive_p,**FLAGS)
fragile_o,fragile_p=box(width=2,fee=(1,8),safe=(2,4))
fragile=interval_advice(W,fragile_o,fragile_p,**FLAGS)
assert no_gain["finding"]=="NO_GAIN_ON_BOX"
assert fragile["finding"]=="UNRESOLVED"

stop=interval_advice(W,base_o,base_p,**(FLAGS|{"running":False}))
stale=interval_advice(W,base_o,base_p,**(FLAGS|{"current":False}))
assert stop["status"]=="STOP" and stale["status"]=="UNKNOWN"
assert all(not x["execution_authorized"] for x in (base,inner,shift,depth0,seen,no_cap,no_gain,fragile,stop,stale))

def s08_projection(report):
    if report["status"]!="DEV_BOUNDS":
        return {"status":report["status"],"execution_authorized":False}
    return {"status":"S08_ADVISORY_ONLY","finding":report["finding"],
            "gain":report["gain"],"execution_authorized":False}
projected=s08_projection(base)
assert "lower_advice" in base and "lower_advice" not in projected
assert "action" not in projected and projected["execution_authorized"] is False

print("PASS_CANDIDATE_PIN",blob_sha(src))
print("PASS_NESTED_BOX",base["gain"],inner["gain"])
print("PASS_COMMON_SHIFT_INVARIANCE",shift["gain"])
print("PASS_INDEPENDENT_POINT_ORACLE",len(gains),min(gains),max(gains),"inside",base["gain"])
print("PASS_NO_STRUCTURAL_PROBE",depth0["finding"],seen["finding"],no_cap["finding"])
print("PASS_NO_GAIN_VS_FRAGILE",no_gain["finding"],fragile["finding"])
print("PASS_STOP_CURRENT",stop["status"],stale["status"])
print("PASS_S08_PROJECTION_ONLY_PARTIAL_TREE_STRIPPED")
print("ALLOCATOR=INDEPENDENT_TEST_DOUBLE_ONLY; EXACT_ASTRA_ALLOCATION_NOT_EXECUTED")
print("EXECUTION_AUTHORIZED=false; NO_RUNTIME_OR_ADOPTION")
