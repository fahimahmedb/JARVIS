from pathlib import Path
from hashlib import sha1
from types import ModuleType
from itertools import product
from functools import lru_cache
from datetime import datetime, timezone
import sys, platform

ROOT = Path(__file__).resolve().parent
PINS = {
    "allocation.py": "5795b50a376c60c7147ca0478fb3d7b0c7f659f7",
    "helpers.part": "aae75ad4c6de6f1ef23939e8dbdf1958967eb7b4",
    "frontier.part": "4a16bcdf9e9f1130f099b506c0a7a401d07b8600",
    "fits.part": "9aef856069c49b918a21ca397510c40e4c308f1b",
    "advise.part": "b3b8d85f997850d3cd2a18e8b76b035e40b7fd20",
}
def blob(data):
    return sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def pins():
    for name, pin in PINS.items():
        assert blob((ROOT / name).read_bytes()) == pin, name

def src(name):
    return (ROOT / name).read_text()

def module(name, code="", **env):
    m = ModuleType(name)
    m.__dict__.update(env)
    sys.modules[name] = m
    exec(compile(code, name, "exec"), m.__dict__)
    return m

pins()
print("START", datetime.now(timezone.utc).isoformat(), platform.python_version(), "5 PINS PASS")
module("astra2")
module("prototypes")
s = module("astra2.strategy", src("helpers.part") + src("frontier.part"))
module("astra2.reasoning", src("fits.part"), require=s.require, natural=s.natural)
module("prototypes.information", src("advise.part"), lru_cache=lru_cache)
original = src("allocation.py")
needle = "    available = tuple(sorted(k for k,p in probes.items() if p.signature not in history))\n"
patch = """    if depth == 1:
        available = tuple(k for k in available if not any(
            probes[j].outcomes == probes[k].outcomes
            and probes[j].fee == probes[k].fee
            and probes[j].cap != probes[k].cap
            and all(a <= b for a,b in zip(probes[j].cap,probes[k].cap))
            for j in available))
"""
assert original.count(needle) == 1
old = module("allocation_original", original)
new = module("allocation_candidate", original.replace(needle, needle + patch))
W = ("w0", "w1")
signal = dict(zip(W, (0,1)))
flat = dict.fromkeys(W, 0)
zero = (0,)*5
def run(m, probes, **overrides):
    options = {"left": m.Option(dict(zip(W,(10,0))),zero),
               "right": m.Option(dict(zip(W,(0,10))),zero)}
    inputs = {k: m.Probe(*v) for k,v in probes.items()}
    flags = dict(left=(2,)*5,reserve=zero,seen=frozenset(),depth=1,
                 objective="maximin",confirmed=True,current=True,running=True)
    flags.update(overrides)
    r = m.allocate(W, options, inputs, **flags)
    assert r["execution_authorized"] is False
    return r
def pair(a,b,swap=False):
    x,y = ("z","a") if swap else ("a","z")
    return {x:(signal,b,1,"costly"),y:(signal,a,1,"cheap")},x,y
p,x,y = pair(zero,(1,)*5)
r0,r1=run(old,p),run(new,p)
assert (r0["choice"],r1["choice"],r0["guarantee"],r1["guarantee"]) == (x,y,9,9)
print("WITNESS",r0["choice"],r1["choice"],r0["guarantee"],p[x][1],p[y][1])
caps = list(product((0,1), repeat=5))
pairs=0
for a,b in product(caps,repeat=2):
    if a==b or not all(i<=j for i,j in zip(a,b)):
        continue
    for swap in (False,True):
        p,x,y=pair(a,b,swap)
        r0,r1=run(old,p),run(new,p)
        assert r0["choice"]==(y if swap else x)
        assert r1["choice"]==y
        assert r0["guarantee"]==r1["guarantee"]==9
        pairs+=1
assert pairs==422
print("DOMINANCE",pairs,"cases; baseline costly=211; candidate costly=0; guarantee parity=422")
p,x,y=pair(zero,(1,)*5)
assert run(new,p,seen=frozenset({"cheap"}))["choice"]==x
p[y]=(signal,zero,2,"cheap")
assert run(new,p)["choice"]==x
p[y]=(flat,zero,1,"cheap")
assert run(new,p)["choice"]==x
p,x,y=pair((0,1,0,0,0),(1,0,0,0,0))
assert run(new,p)==run(old,p)
p,x,y=pair(zero,(1,)*5)
assert run(new,p,depth=2)==run(old,p,depth=2)
assert run(new,p,running=False)["status"]=="STOP"
print("GUARDS",6,"PASS")
pins()
print("END",datetime.now(timezone.utc).isoformat(),"5 PINS PASS")
