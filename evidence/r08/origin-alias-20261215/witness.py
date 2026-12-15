"""R08 G02: exhaustive source-alias/origin-disjointness witness."""
from dataclasses import dataclass
from itertools import combinations, product, permutations
from time import perf_counter

PINS = {
    "team.py": "e473156d8d909c3ccc307eb9da928b2ab7ab143e",
    "evidence.py": "137383196ff4c4dc61f27bf937859edf06decdf5",
    "strategy.py": "37b5a6e3e5b631ede7cb9b7160a07f8571165e9e",
    "test_team.py": "3985968787f4a633731955d0d07a0ab57d3c2005",
    "cost_team.py": "97b860067220a04139d2dc9853340a5ba0418227",
}

def require(condition, reason="unrepresentable"):
    if not condition: raise ValueError(reason)

def natural(x): return type(x) is int and 0 <= x <= 10**9

def label(x): return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())

@dataclass(frozen=True)
class Claim:
    key: str
    value: str
    source: str
    version: str
    visible: bool
    valid_until: int
    basis: str

def reconcile(key, claims, versions, now, minimum):
    require(label(key) and natural(now) and natural(minimum) and minimum > 0
            and type(versions) is dict and type(claims) is tuple and len(claims) <= 256)
    rejected, supported, origins = [], {}, {}
    for c in claims:
        require(type(c) is Claim and all(map(label,(c.key,c.value,c.source,c.version,c.basis)))
                and natural(c.valid_until) and type(c.visible) is bool)
        if c.key != key or not c.visible or c.valid_until <= now or versions.get(c.source) != c.version:
            rejected.append(c.source); continue
        if origins.setdefault(c.source,c.basis) != c.basis:
            return dict(status="CONFLICT",counts={},excluded=[c.source],authority_granted=False,claim_status="UNKNOWN")
        supported.setdefault(c.value,set()).add(c.basis)
    conflict=len(supported)>1
    enough=len(supported)==1 and len(next(iter(supported.values())))>=minimum
    return dict(status="CONFLICT" if conflict else "SUPPORTED" if enough else "INSUFFICIENT",
                counts={k:len(v) for k,v in supported.items()},excluded=rejected,
                authority_granted=False,claim_status="UNKNOWN")

def _known(groups, principal):
    deps=groups[principal]
    require(type(deps) is frozenset and deps and all(map(label,deps)))
    return deps

def corroborate(key, claims, versions, *, now, minimum, roots, verified):
    base=dict(execution_authorized=False,promotion=False)
    try:
        require(type(verified) is frozenset and type(roots) is dict)
        initial=reconcile(key,claims,versions,now,minimum)
        if initial["status"]!="SUPPORTED": return dict(base,status=initial["status"])
        valid=tuple(c for c in claims if c.key==key and c.visible and c.valid_until>now
                    and versions.get(c.source)==c.version)
        require(all(c.source in verified for c in valid))
        families={c.basis:_known(roots,c.basis) for c in valid}
        if len(families)>14: return dict(base,status="UNKNOWN")
        groups=sorted(families)
        def find(start,used,remaining):
            if not remaining: return ()
            for j in range(start,len(groups)-remaining+1):
                g=groups[j]
                if not used.isdisjoint(families[g]): continue
                other=find(j+1,used|families[g],remaining-1)
                if other is not None: return (g,)+other
            return None
        witness=find(0,frozenset(),minimum)
        return dict(base,status="SUPPORTED" if witness else "SHARED_ORIGIN",witness=witness)
    except (ValueError,TypeError,KeyError,IndexError,AttributeError):
        return dict(base,status="UNKNOWN")

KEY="net amount EUR 2026"
SOURCES=("src0","src1","src2","src3")
BASES=("A","B","C","D")
ROOT_SETS=tuple(frozenset(c) for n in range(1,4) for c in combinations("xyz",n))
VERSIONS=dict.fromkeys(SOURCES,"v1")
VERIFIED=frozenset(SOURCES)

def oracle(assignment,roots,minimum):
    unique=sorted(set(assignment))
    if len(unique)<minimum: return "INSUFFICIENT",None
    for subset in combinations(unique,minimum):
        if all(roots[a].isdisjoint(roots[b]) for a,b in combinations(subset,2)):
            return "SUPPORTED",subset
    return "SHARED_ORIGIN",None

def exhaustive():
    assignments=[a for a in product(BASES,repeat=4) if len(set(a))<4]
    assert len(assignments)==232
    counts={"SUPPORTED":0,"SHARED_ORIGIN":0,"INSUFFICIENT":0}; checked=0; t=perf_counter()
    for assignment in assignments:
        claims=tuple(Claim(KEY,"7",s,"v1",True,100,b) for s,b in zip(SOURCES,assignment))
        for rs in product(ROOT_SETS,repeat=4):
            roots=dict(zip(BASES,rs))
            for minimum in (2,3):
                expected,_=oracle(assignment,roots,minimum)
                got=corroborate(KEY,claims,VERSIONS,now=1,minimum=minimum,roots=roots,verified=VERIFIED)
                assert got["status"]==expected,(assignment,rs,minimum,expected,got)
                assert got["execution_authorized"] is False and got["promotion"] is False
                if expected=="SUPPORTED":
                    w=got["witness"]
                    assert len(w)==minimum and tuple(sorted(w))==w and set(w)<=set(assignment)
                    assert all(roots[a].isdisjoint(roots[b]) for a,b in combinations(w,2))
                else: assert got.get("witness") is None
                counts[expected]+=1; checked+=1
    return dict(assignments=len(assignments),graphs=len(ROOT_SETS)**4,thresholds=2,
                decisions=checked,counts=counts,elapsed_s=round(perf_counter()-t,3))

def c(source,basis,value="7",version="v1",visible=True,until=100,key=KEY):
    return Claim(key,value,source,version,visible,until,basis)

def guards():
    v={"s1":"v1","s2":"v1","s3":"v1"}; allv=frozenset(v)
    cases=[
      ("four_source_aliases_one_basis",(c("s1","A"),c("s2","A"),c("s3","A")),v,{"A":frozenset("x")},allv,2,1,"INSUFFICIENT"),
      ("duplicate_basis_plus_disjoint",(c("s1","A"),c("s2","A"),c("s3","B")),v,{"A":frozenset("x"),"B":frozenset("y")},allv,2,1,"SUPPORTED"),
      ("same_basis_minimum_one",(c("s1","A"),c("s2","A")),v,{"A":frozenset("x")},allv,1,1,"SUPPORTED"),
      ("same_source_two_bases",(c("s1","A"),c("s1","B")),v,{"A":frozenset("x"),"B":frozenset("y")},allv,2,1,"CONFLICT"),
      ("same_source_two_values",(c("s1","A","7"),c("s1","A","8")),v,{"A":frozenset("x")},allv,2,1,"CONFLICT"),
      ("different_sources_conflict",(c("s1","A","7"),c("s2","B","8")),v,{"A":frozenset("x"),"B":frozenset("y")},allv,2,1,"CONFLICT"),
      ("unverified_current_alias",(c("s1","A"),c("s2","B")),v,{"A":frozenset("x"),"B":frozenset("y")},frozenset({"s1"}),2,1,"UNKNOWN"),
      ("missing_root_basis",(c("s1","A"),c("s2","B")),v,{"A":frozenset("x")},allv,2,1,"UNKNOWN"),
      ("mutable_root_set",(c("s1","A"),c("s2","B")),v,{"A":set("x"),"B":frozenset("y")},allv,2,1,"UNKNOWN"),
      ("empty_root_set",(c("s1","A"),c("s2","B")),v,{"A":frozenset(),"B":frozenset("y")},allv,2,1,"UNKNOWN"),
      ("expired_alias_ignored",(c("s1","A"),c("s1","B",until=1),c("s2","C")),v,{"A":frozenset("x"),"C":frozenset("y")},allv,2,1,"SUPPORTED"),
      ("hidden_alias_ignored",(c("s1","A"),c("s1","B",visible=False),c("s2","C")),v,{"A":frozenset("x"),"C":frozenset("y")},allv,2,1,"SUPPORTED"),
      ("stale_version_alias_ignored",(c("s1","A"),c("s1","B",version="old"),c("s2","C")),v,{"A":frozenset("x"),"C":frozenset("y")},allv,2,1,"SUPPORTED"),
      ("same_root_distinct_basis",(c("s1","A"),c("s2","B")),v,{"A":frozenset("x"),"B":frozenset("x")},allv,2,1,"SHARED_ORIGIN"),
      ("invalid_verified_type",(c("s1","A"),c("s2","B")),v,{"A":frozenset("x"),"B":frozenset("y")},set(allv),2,1,"UNKNOWN"),
      ("invalid_minimum_bool",(c("s1","A"),c("s2","B")),v,{"A":frozenset("x"),"B":frozenset("y")},allv,True,1,"UNKNOWN"),
    ]
    results=[]
    for name,claims,versions,roots,verified,minimum,now,expected in cases:
        got=corroborate(KEY,claims,versions,now=now,minimum=minimum,roots=roots,verified=verified)
        assert got["status"]==expected,(name,expected,got)
        results.append((name,got["status"]))
    for n in (14,15):
        claims=tuple(c(f"p{i}",f"B{i}") for i in range(n))
        versions={f"p{i}":"v1" for i in range(n)}
        roots={f"B{i}":frozenset({f"r{i}"}) for i in range(n)}
        expected="SUPPORTED" if n==14 else "UNKNOWN"
        got=corroborate(KEY,claims,versions,now=1,minimum=14 if n==14 else 2,
                        roots=roots,verified=frozenset(versions))
        assert got["status"]==expected,(n,expected,got)
        results.append((f"{n}_family_boundary",got["status"]))
    pc=(c("s1","A"),c("s2","A"),c("s3","B"),c("s4","C"))
    pv={f"s{i}":"v1" for i in range(1,5)}
    pr={"A":frozenset("x"),"B":frozenset("xy"),"C":frozenset("y")}
    outcomes=set(); witnesses=set()
    for p in permutations(pc):
        got=corroborate(KEY,p,pv,now=1,minimum=2,roots=pr,verified=frozenset(pv))
        outcomes.add(got["status"]); witnesses.add(got.get("witness"))
    assert outcomes=={"SUPPORTED"} and witnesses=={("A","C")}
    results.append(("24_claim_permutations_same_basis_aliases","PASS"))
    return dict(guards=len(results),results=results)

if __name__=="__main__":
    print("SOURCE_PINS="+repr(PINS))
    print("EXHAUSTIVE="+repr(exhaustive()))
    print("GUARDS="+repr(guards()))
    print("PASS_ORIGIN_ALIAS_ORACLE=1")
    print("EXECUTION_AUTHORITY=FALSE")
