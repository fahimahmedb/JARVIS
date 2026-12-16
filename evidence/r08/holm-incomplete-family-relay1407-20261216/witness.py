import itertools, json, sys, hashlib
from fractions import Fraction
from pathlib import Path
src = Path(__file__).with_name("source.pyfrag").read_bytes()
ns = {}
exec(compile(src, "source.pyfrag", "exec"), ns)
holm, label = ns["holm"], ns["label"]

def bounds(family, reports, *, frozen):
    base = dict(execution_authorized=False, promotion=False)
    if (frozen is not True or type(family) is not tuple or not family
        or not all(label(k) for k in family) or len(set(family)) != len(family)
        or type(reports) is not dict or set(reports) != set(family)
        or not all(v is None or (type(v) in (float,int) and 0 <= v <= 1)
                   for v in reports.values())):
        return dict(base, status="UNKNOWN")
    observed = [k for k in family if reports[k] is not None]
    lower = holm({k: 0 if reports[k] is None else reports[k] for k in family})
    upper = holm({k: 1 if reports[k] is None else reports[k] for k in family})
    return dict(base, status="DESCRIPTIVE_COMPLETE" if len(observed)==len(family) else "DESCRIPTIVE_INCOMPLETE",
                raw=dict(reports), lower={k:lower[k] for k in observed}, upper={k:upper[k] for k in observed})

def oracle(complete, k):
    x = Fraction(complete[k])
    vals = [Fraction(v) for v in complete.values()]
    return max(min(Fraction(1), t*sum(v>=t for v in vals)) for t in set(vals) if t<=x)

def guard_result(got):
    assert got["status"]=="UNKNOWN" and not got["execution_authorized"] and not got["promotion"]
    assert set(got)=={"status","execution_authorized","promotion"}

grid=(0,0.125,0.25,0.5,1)
configs=completions=full=0
for n in range(1,5):
    family=tuple(f"t{i}" for i in range(n))
    for vals in itertools.product((None,*grid),repeat=n):
        raw=dict(zip(family,vals))
        got=bounds(family,raw,frozen=True)
        obs=[k for k in family if raw[k] is not None]
        missing=[k for k in family if raw[k] is None]
        assert got["raw"]==raw and not got["execution_authorized"] and not got["promotion"]
        assert set(got["lower"])==set(got["upper"])==set(obs)
        assert got["status"]==("DESCRIPTIVE_INCOMPLETE" if missing else "DESCRIPTIVE_COMPLETE")
        if obs:
            assert got["lower"]==holm({k:raw[k] for k in obs})
        if not missing:
            assert got["lower"]==got["upper"]==holm(raw)
            full+=1
        extrema={k:[] for k in obs}
        for filling in itertools.product(grid,repeat=len(missing)):
            complete=raw|dict(zip(missing,filling))
            for k in obs:
                extrema[k].append(oracle(complete,k))
            completions+=1
        for k in obs:
            assert Fraction(got["lower"][k])==min(extrema[k])
            assert Fraction(got["upper"][k])==max(extrema[k])
        configs+=1
assert (configs,completions,full)==(1554,11110,780)
example=bounds(("a","b","c","d"),{"a":1/32,"b":None,"c":None,"d":None},frozen=True)
assert example["lower"]=={"a":1/32} and example["upper"]=={"a":1/8}
guards=[(("a",),{"a":0},False),(("a","a"),{"a":0},True),(("a",),{},True),
        (("a",),{"a":0,"b":0},True),(("a",),{"a":True},True),(("a",),{"a":float("nan")},True),
        (("a",),{"a":-1},True),(("a",),{"a":2},True)]
for fam,raw,lock in guards: guard_result(bounds(fam,raw,frozen=lock))
print(json.dumps(dict(configurations=configs,completions=completions,complete_families=full,guards=len(guards),
                      counterexample=example,python=sys.version.split()[0],source_sha256=hashlib.sha256(src).hexdigest(),
                      verdict="PASS_SCOPE_DEV"),sort_keys=True))
