"""R08 G01 isolated synthetic witness; source pins are in SOURCE_PINS.json."""
from dataclasses import dataclass
from graphlib import TopologicalSorter
from itertools import product
import unittest

MAX_TASKS, MAX_BIDS, MAX_WITNESSES, MAX_VECTORS = 6, 4, 4096, 256

def require(ok, reason="unrepresentable"):
    if not ok: raise ValueError(reason)
def natural(x): return type(x) is int and 0 <= x <= 10**9
def label(x): return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())
def fits(rem, reserve, cost):
    require(all(type(v) is tuple and len(v)==3 and all(map(natural,v)) for v in (rem,reserve,cost)))
    return all(r >= s+c for r,s,c in zip(rem,reserve,cost))
def impact(graph, changed):
    require(type(graph) is dict and 0 < len(graph) <= 512 and all(label(k) and type(v) is tuple and len(v)<=len(graph) and all(label(p) and p in graph for p in v) and len(set(v))==len(v) for k,v in graph.items()))
    require(type(changed) in (tuple,set,frozenset) and set(changed)<=graph.keys())
    affected=set(changed)
    for k in TopologicalSorter(graph).static_order():
        if affected.intersection(graph[k]): affected.add(k)
    return dict(recheck=sorted(affected),preserve=sorted(graph.keys()-affected))
def frontier(options):
    require(type(options) is dict and 1<=len(options)<=MAX_VECTORS)
    n=len(next(iter(options.values())))
    require(1<=n<=32 and all(label(k) and type(v) is tuple and len(v)==n and all(type(x) is int for x in v) for k,v in options.items()))
    return sorted(k for k,v in options.items() if not any(w!=v and all(x>=y for x,y in zip(w,v)) for w in options.values()))

@dataclass(frozen=True)
class Bid:
    producer: str
    method: str
    quality_floor: int
    cost: tuple
    qualified: bool

# One source-derived loop; keep_all=False is the pinned setdefault behavior.
def assign_impl(work,bids,*,envelope,reserve,handoff,capacities,reviewer,keep_all):
    require(type(work) is dict and 1<=len(work)<=MAX_TASKS and type(bids) is dict and work.keys()==bids.keys() and type(capacities) is dict and all(label(k) and natural(v) for k,v in capacities.items()))
    keys=sorted(work); outputs=[work[k][0] for k in keys]
    require(all(map(label,outputs)) and len(set(outputs))==len(outputs),"duplicate deliverable")
    graph={k:work[k][1] for k in keys}; impact(graph,())
    person,verification,review_cost=reviewer
    require(label(person) and label(verification)); fits(envelope,reserve,handoff); fits(envelope,reserve,review_cost)
    choices=[]
    for k in keys:
        require(type(bids[k]) is tuple and 1<=len(bids[k])<=MAX_BIDS)
        pool=[]
        for b in bids[k]:
            require(type(b) is Bid and label(b.method) and label(b.producer) and natural(b.quality_floor) and type(b.qualified) is bool)
            if b.qualified and b.producer!=person and b.method!=verification and fits(envelope,reserve,b.cost): pool.append(b)
        choices.append(pool)
    alternatives={}; witness_count=0
    for team in product(*choices):
        people=tuple(b.producer for b in team)
        if any(people.count(p)>capacities.get(p,0) for p in set(people)): continue
        by_task=dict(zip(keys,people))
        if any(by_task[k]!=by_task[d] for k in keys for d in graph[k]): continue
        transfers=len(set(people))-1
        cost=tuple(sum(b.cost[i] for b in team)+transfers*handoff[i]+review_cost[i] for i in range(3))
        if not fits(envelope,reserve,cost): continue
        score=tuple(b.quality_floor for b in team)+tuple(-x for x in cost)
        witness=tuple((k,b.producer,b.method) for k,b in zip(keys,team)); option=(witness,cost,transfers)
        if keep_all:
            bucket=alternatives.setdefault(score,{})
            if option not in bucket:
                bucket[option]=option; witness_count+=1
                if witness_count>MAX_WITNESSES: return dict(status="UNKNOWN",execution_authorized=False)
        else:
            alternatives.setdefault(score,option)
    if not alternatives: return dict(status="BLOCK",execution_authorized=False)
    if len(alternatives)>MAX_VECTORS: return dict(status="UNKNOWN",execution_authorized=False)
    ordered=sorted(alternatives); scores={str(i):s for i,s in enumerate(ordered)}; best=frontier(scores)
    if keep_all:
        options=[]
        for k in best: options.extend(sorted(alternatives[scores[k]].values()))
        return dict(status="DEV_ADVICE",execution_authorized=False,options=options,feasible_vectors=len(scores),feasible_witnesses=witness_count)
    return dict(status="DEV_ADVICE",execution_authorized=False,options=[alternatives[scores[k]] for k in best],feasible_vectors=len(scores))

def assign_source(*a,**kw): return assign_impl(*a,keep_all=False,**kw)
def assign_candidate(*a,**kw): return assign_impl(*a,keep_all=True,**kw)

@dataclass(frozen=True)
class Evidence:
    rows: tuple; target: str; stratum: str; margin: float; alpha: float; independent: bool; frozen: bool
def _known(groups,p):
    deps=groups[p]; require(type(deps) is frozenset and deps and all(map(label,deps))); return deps
def effort(*a,**kw): raise AssertionError("unrequested effort path invoked")
def choose(assign_fn,work,bids,*,envelope,reserve,handoff,capacities,reviewer,lineage,evidence,running,current):
    base=dict(execution_authorized=False)
    if running is False: return dict(base,status="STOP")
    if current is not True or running is not True: return dict(base,status="UNKNOWN")
    try:
        require(type(bids) is dict and type(work) is dict and work.keys()==bids.keys() and 1<=len(work)<=MAX_TASKS and type(lineage) is dict and type(reviewer) is tuple)
        review_group=_known(lineage,reviewer[0]); eligible={}; lookup={}; people=set()
        for task,choices in bids.items():
            require(type(choices) is tuple and 1<=len(choices)<=MAX_BIDS); filtered=[]
            for b in choices:
                require(type(b) is Bid and type(b.qualified) is bool and label(b.producer) and label(b.method) and natural(b.quality_floor))
                if not b.qualified or b.method==reviewer[1] or b.producer==reviewer[0]: continue
                sources=_known(lineage,b.producer)
                if not sources.isdisjoint(review_group): continue
                key=(task,b.producer,b.method); require(key not in lookup); lookup[key]=b.quality_floor; people.add(b.producer); filtered.append(b)
            if not filtered: return dict(base,status="NO_INDEPENDENT_REVIEW")
            eligible[task]=tuple(filtered)
        for p in people:
            if any(p!=q and not lineage[p].isdisjoint(lineage[q]) for q in people): return dict(base,status="RECONCILE_ORIGINS")
        def compare(pool):
            out=assign_fn(work,pool,envelope=envelope,reserve=reserve,handoff=handoff,capacities=capacities,reviewer=reviewer)
            require(out["status"] in ("BLOCK","DEV_ADVICE"))
            return [(tuple(lookup[t] for t in plan),cost,plan) for plan,cost,_ in out.get("options",())]
        solos=[]
        for person in sorted(people):
            group={k:tuple(b for b in options if b.producer==person) for k,options in eligible.items()}
            if all(group.values()): solos.extend(compare(group))
        if not solos: return dict(base,status="NO_SOLO_COMPARISON")
        targets=tuple(map(max,zip(*(q for q,_,_ in solos)))); plans=compare(eligible)
        strong=[r for r in plans if len({x[1] for x in r[2]})>1 and all(x>=y for x,y in zip(r[0],targets)) and all(r[0]!=q for q,_,_ in solos)]
        if not strong: return dict(base,status="KEEP_SOLO",solo_upper=targets)
        if len(strong)!=1: return dict(base,status="PREFERENCE_REQUIRED",options=strong)
        quality,cost,plan=strong[0]
        if type(evidence) is not Evidence: return dict(base,status="KEEP_SOLO",reason="NO_HELD_OUT_SUPPORT")
        gate=effort(evidence.rows,target=evidence.target,signature=evidence.stratum,minimum_net=evidence.margin,alpha=evidence.alpha,independent=evidence.independent,frozen=evidence.frozen,remaining=envelope,reserve=reserve,cap=cost)
        if gate["status"]!="CONSIDER": return dict(base,status="KEEP_SOLO",reason=gate["status"])
        return dict(base,status="CONSIDER_TEAM",team=plan,quality=quality,solo_upper=targets,total=cost,net_lower=gate["lower"])
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,OverflowError): return dict(base,status="UNKNOWN")

R=("reviewer","verify",(0,0,0)); E=(100,100,100); Z=(0,0,0)
def bid(p,q): return Bid(p,"do",q,(1,1,1),True)
def lineage(ps): return {p:frozenset({"origin-"+p}) for p in set(ps)|{R[0]}}
def pair_fixture(reverse=False):
    w={"t0":("o0",()),"t1":("o1",("t0",)),"t2":("o2",()),"t3":("o3",("t2",)),"t4":("o4",()),"t5":("o5",("t4",))}
    groups=[("a","b","c"),("d","e","f"),("g","h","i")]; b={}; ps={"solo"}
    for i,k in enumerate(sorted(w)):
        opts=[bid("solo",5)]+[bid(p,10) for p in groups[i//2]]
        if reverse: opts.reverse()
        b[k]=tuple(opts); ps.update(x.producer for x in opts)
    caps={"solo":6}; caps.update({p:2 for g in groups for p in g})
    return w,b,caps,lineage(ps)
def max_fixture(reverse=False):
    w={}; b={}; ps=set()
    for i in range(6):
        k=f"t{i}"; w[k]=(f"o{i}",()); opts=[bid(f"p{i}{j}",10) for j in range(4)]
        if reverse: opts.reverse()
        b[k]=tuple(opts); ps.update(x.producer for x in opts)
    return w,b,{p:1 for p in ps},lineage(ps)
def pair_oracle():
    w,b,_,_=pair_fixture(); feasible=[t for t in product(*(b[k] for k in sorted(w))) if t[0].producer==t[1].producer and t[2].producer==t[3].producer and t[4].producer==t[5].producer]
    return len(feasible),sum(all(x.quality_floor==10 for x in t) for t in feasible)

class G01(unittest.TestCase):
    def test_preregistered_composition(self):
        w,b,c,l=pair_fixture(); self.assertEqual(pair_oracle(),(64,27))
        base=assign_source(w,b,envelope=E,reserve=Z,handoff=Z,capacities=c,reviewer=R); self.assertEqual(len(base["options"]),1)
        bc=choose(assign_source,w,b,envelope=E,reserve=Z,handoff=Z,capacities=c,reviewer=R,lineage=l,evidence=None,running=True,current=True)
        self.assertEqual((bc["status"],bc.get("reason")),("KEEP_SOLO","NO_HELD_OUT_SUPPORT"))
        cand=assign_candidate(w,b,envelope=E,reserve=Z,handoff=Z,capacities=c,reviewer=R); self.assertEqual(len(cand["options"]),27)
        cc=choose(assign_candidate,w,b,envelope=E,reserve=Z,handoff=Z,capacities=c,reviewer=R,lineage=l,evidence=None,running=True,current=True)
        self.assertEqual((cc["status"],len(cc["options"])),("PREFERENCE_REQUIRED",27)); self.assertIs(cc["execution_authorized"],False)
        print("PAIR feasible=64 top=27 baseline=1 candidate=27 choose=PREFERENCE_REQUIRED/27")
    def test_preregistered_maximum_and_order(self):
        a,b,c,_=max_fixture(); x=assign_candidate(a,b,envelope=E,reserve=Z,handoff=Z,capacities=c,reviewer=R)
        a2,b2,c2,_=max_fixture(True); y=assign_candidate(a2,b2,envelope=E,reserve=Z,handoff=Z,capacities=c2,reviewer=R)
        self.assertEqual((x["feasible_witnesses"],len(x["options"])),(4096,4096)); self.assertEqual(x["options"],y["options"])
        self.assertIs(x["execution_authorized"],False); print("MAX assignments=4096 retained=4096 order_invariant=True")
    def test_preregistered_outside_contract(self):
        w={}; b={}; ps=set()
        for i in range(7):
            k=f"t{i}"; w[k]=(f"o{i}",()); b[k]=tuple(bid(f"x{i}{j}",10) for j in range(4)); ps.update(x.producer for x in b[k])
        out=choose(assign_candidate,w,b,envelope=E,reserve=Z,handoff=Z,capacities={p:1 for p in ps},reviewer=R,lineage=lineage(ps),evidence=None,running=True,current=True)
        self.assertEqual(out["status"],"UNKNOWN"); self.assertIs(out["execution_authorized"],False); print("OUTSIDE tasks=7 status=UNKNOWN")
    def test_post_registration_score_vector_guard(self):
        w={}; b={}; ps={"solo"}; caps={"solo":6}
        for i in range(6):
            k=f"t{i}"; w[k]=(f"o{i}",()); opts=[bid("solo",0)]+[bid(f"q{i}{j}",j) for j in (1,2,3)]; b[k]=tuple(opts)
            ps.update(x.producer for x in opts); caps.update({x.producer:1 for x in opts[1:]})
        direct=assign_candidate(w,b,envelope=E,reserve=Z,handoff=Z,capacities=caps,reviewer=R); self.assertEqual(direct["status"],"UNKNOWN")
        chosen=choose(assign_candidate,w,b,envelope=E,reserve=Z,handoff=Z,capacities=caps,reviewer=R,lineage=lineage(ps),evidence=None,running=True,current=True)
        self.assertEqual(chosen["status"],"UNKNOWN"); self.assertIs(chosen["execution_authorized"],False)
        print("POST_REG_CHALLENGE vectors=4096 cap=256 assign=UNKNOWN choose=UNKNOWN")

    def test_post_registration_exact_duplicate_options(self):
        w={"t0":("o0",())}; a=bid("a",5); b=bid("b",5); bids={"t0":(a,a,b,b)}
        out=assign_candidate(w,bids,envelope=E,reserve=Z,handoff=Z,capacities={"a":1,"b":1},reviewer=R)
        self.assertEqual((out["status"],out["feasible_witnesses"],len(out["options"])),("DEV_ADVICE",2,2))
        chosen=choose(assign_candidate,w,bids,envelope=E,reserve=Z,handoff=Z,capacities={"a":1,"b":1},reviewer=R,lineage=lineage({"a","b"}),evidence=None,running=True,current=True)
        self.assertEqual(chosen["status"],"UNKNOWN"); self.assertIs(chosen["execution_authorized"],False)
        print("POST_REG_CHALLENGE duplicate_options=4 exact_witnesses=2 assign=2 choose=UNKNOWN")

if __name__=="__main__":
    print("PYTHON=3.13.5 ISOLATED=python3 -I -B -S")
    unittest.main(verbosity=2)
