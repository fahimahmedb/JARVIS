"""Offline DEV witness; no native calls."""
from pathlib import Path
from hashlib import sha1, sha256
from itertools import product, combinations
import json, sys, platform
from datetime import datetime, timezone

def blob(data):
    return sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()

def load_source():
    data = Path(__file__).with_name("source.pyfrag").read_bytes()
    if len(sys.argv)!=2 or blob(data)!=sys.argv[1]:
        raise SystemExit("source pin mismatch")
    ns={}
    exec(compile(data,"source.pyfrag","exec"),ns)
    return ns,blob(data)

def class_diagnostic(models, observed, experiments, budget, *, unit, confirmed, source, frontier):
    """Optional read-only projection of named-hypothesis partitions."""
    base=dict(execution_authorized=False,promotion=False)
    if unit!="AFFORDABLE_BEHAVIOR_CLASSES" or confirmed is not True:
        return dict(base,status="UNKNOWN")
    try:
        raw=source(models,observed,experiments,budget)
        names=tuple(sorted(raw["partitions"]))
        positive={k:set(raw["partitions"][k][True]) for k in names}
        classes={}
        for label in sorted(raw["compatible"]):
            signature=tuple(label in positive[k] for k in names)
            classes.setdefault(signature,[]).append(label)
        members=tuple(sorted(tuple(v) for v in classes.values()))
        scores={}
        for i,k in enumerate(names):
            n1=sum(signature[i] for signature in classes)
            scores[k]=(-max(n1,len(classes)-n1),-experiments[k][2])
        return dict(base,status=raw["status"],raw=raw,
                    affordable=tuple(sorted(k for k,v in experiments.items() if v[2]<=budget)),
                    members=members,class_count=len(members),
                    class_worst={k:-v[0] for k,v in scores.items()},
                    class_designs=frontier(scores) if scores else [])
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):
        return dict(base,status="UNKNOWN")

def fixture(rows,costs=(1,1,1)):
    models={}
    for name,bits in rows.items():
        models[name]={"trigger":((),(False,))}
        for k,b in zip("ABC",bits):
            models[name][k]=(("trigger",),(False,bool(b)))
    experiments={k:({"trigger":True},k,c) for k,c in zip("ABC",costs)}
    return models,{"A":False,"B":False,"C":False},experiments

def oracle(rows,costs,budget):
    ids=[i for i,c in enumerate(costs) if c<=budget]
    classes={}
    for k,bits in rows.items():
        classes.setdefault(tuple(bits[i] for i in ids),[]).append(k)
    members=tuple(sorted(tuple(sorted(v)) for v in classes.values()))
    scores={}
    for j,i in enumerate(ids):
        a=sum(s[j]==0 for s in classes)
        b=sum(s[j]==1 for s in classes)
        if a and b: scores["ABC"[i]]=(max(a,b),costs[i])
    choices=sorted(k for k,(w,c) in scores.items() if not any(
        w2<=w and c2<=c and (w2<w or c2<c) for w2,c2 in scores.values()))
    return members,{k:v[0] for k,v in scores.items()},choices

def main():
    ns,source_blob=load_source()
    source=ns["discriminate"]
    def project(m,o,e,b,unit="AFFORDABLE_BEHAVIOR_CLASSES",confirmed=True):
        return class_diagnostic(m,o,e,b,unit=unit,confirmed=confirmed,
                                source=source,frontier=ns["frontier"])
    def check(rows,costs=(1,1,1),budget=1):
        m,o,e=fixture(rows,costs)
        actual=project(m,o,e,budget)
        members,worst,choices=oracle(rows,costs,budget)
        assert actual["status"]=="CONDITIONAL_ONLY"
        assert actual["raw"]==source(m,o,e,budget)
        assert actual["raw"]["compatible"]==sorted(rows)
        assert (actual["members"],actual["class_worst"],actual["class_designs"])==(members,worst,choices)
        assert actual["class_count"]==len(members)
        assert actual["affordable"]==tuple(k for k,c in zip("ABC",costs) if c<=budget)
        assert actual["execution_authorized"] is False and actual["promotion"] is False
        return actual
    core={str(i):b for i,b in enumerate(((0,0,0),(0,0,1),(1,0,0),(1,1,0)))}
    aliases=core|{f"alias{i}":(1,1,0) for i in range(3)}
    before=check(core); after=check(aliases)
    assert before["raw"]["designs"]==["A"] and after["raw"]["designs"]==["B"]
    assert before["class_designs"]==after["class_designs"]==["A"]
    print("contrast raw A->B, classes A->A",flush=True)
    bits=tuple(product((0,1),repeat=3))
    original=dup=scoped=0
    for n in range(1,9):
        for subset in combinations(bits,n):
            rows={str(i):b for i,b in enumerate(subset)}
            normal=check(rows); original+=1
            for b in subset:
                other=check(rows|{"alias1":b,"alias2":b}); dup+=1
                assert other["class_count"]==normal["class_count"]
                assert other["class_worst"]==normal["class_worst"]
                assert other["class_designs"]==normal["class_designs"]
            for budget in range(4):
                check(rows,(1,2,3),budget); scoped+=1
    assert (original,dup,scoped)==(255,1024,1020)
    print(f"oracle original={original} duplicated={dup} scope={scoped}",flush=True)
    m,o,e=fixture(core)
    assert project(m,o,e,1,confirmed=False)["status"]=="UNKNOWN"
    assert project(m,o,e,1,unit="NAMED_HYPOTHESES")["status"]=="UNKNOWN"
    assert project(m,o,e,-1)["status"]=="UNKNOWN"
    no=project(m,{"A":True},e,1)
    assert no["status"]=="MODEL_MISS" and no["class_count"]==0 and no["class_designs"]==[]
    none=project(m,o,{},1)
    assert none["class_count"]==1 and none["class_designs"]==[]
    assert none["members"]==(tuple(sorted(core)),)
    for result in (no,none,project(m,o,e,1,confirmed=False)):
        assert result["execution_authorized"] is False and result["promotion"] is False
    print("5 explicit guard cases PASS",flush=True)
    data=Path(__file__).read_bytes()
    print(json.dumps({"source_blob":source_blob,"runner_blob":blob(data),
                      "runner_sha256":sha256(data).hexdigest(),"python":platform.python_version(),
                      "producer_utc":datetime.now(timezone.utc).isoformat(),
                      "original":original,"dup":dup,"scoped":scoped,"guards":5,
                      "contrast":"PASS","status":"PASS_SCOPE_DEV"},sort_keys=True),flush=True)

if __name__=="__main__":
    main()
