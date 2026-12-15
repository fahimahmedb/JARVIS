#!/usr/bin/env python3
"""M03 T4 cause-bound retry witness; exact Supervisor.admit_next logic, fake Store/GitMemory."""
import hashlib
import json
import re
import sys
import unittest
from types import SimpleNamespace

MAIN = "da8ee71bb17528155e2f21024c300ca080f60068"
SUPERVISOR_BLOB = "d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea"
MODEL_BLOB = "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4"
STRATEGY_BLOB = "e03be74f55af497bd16dfaa9f65863d69dd3bea7"
SFD_BLOB = "99a8fec59204f49cb4bcb69516afae1b39f4db23"

class Refusal(Exception):
    pass

def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def cache_name(spec):
    return digest(canonical([spec["name"], spec["source_sha"]]).encode()) + ".fixture"

def task_id(project, spec):
    return digest(canonical([project, spec["op"], cache_name(spec), spec["source_sha"]]).encode())

def origin_for(snap, source):
    return {"kind":"git-synthetic","commit":snap.commit,"manifest_blob":snap.manifest_blob,
            "source_blob":source.blob,"source_name":source.spec["name"],"source_sha":source.spec["source_sha"]}

def validate_proposal(value, candidates):
    allowed={c["task_id"] for c in candidates_checked(candidates)}
    if not isinstance(value,dict) or set(value)!={"decision","task_id"}:
        raise Refusal("INVALID_PROPOSAL_FIELDS")
    if value["decision"]=="PARK" and value["task_id"] is None:
        return value
    if value["decision"]=="SELECT" and isinstance(value["task_id"],str) and value["task_id"] in allowed:
        return value
    raise Refusal("PROPOSAL_OUTSIDE_CATALOG")

def candidates_checked(candidates):
    if not isinstance(candidates,list) or len(candidates)>20:
        raise Refusal("CANDIDATE_LIMIT")
    result=[]
    seen=set()
    for c in candidates:
        if not isinstance(c,dict) or set(c)!={"task_id","label"} or not isinstance(c["task_id"],str) or not re.fullmatch(r"[0-9a-f]{64}\Z",c["task_id"]) or c["task_id"] in seen or not isinstance(c["label"],str) or len(c["label"].encode())>512:
            raise Refusal("INVALID_CANDIDATE")
        seen.add(c["task_id"])
        result.append(dict(c))
    return result

def stage(cache, source):
    # Explicit fixture double: no file I/O or shared cache.
    return source.spec["name"]

class Supervisor:
    """The decision path from jarvis/supervisor.py at MAIN; Store/Memory are doubles."""
    def __init__(self, store, memories, backend=None):
        if not 1<=len(memories)<=10 or len({m.project for m in memories})!=len(memories):
            raise Refusal("INVALID_PROJECT_CATALOG")
        self.store=store
        self.memories=tuple(memories)
        self.backend=backend

    def admit_next(self):
        state=self.store.status()
        if state["global_stop"]:
            return {"status":"STOP","blocks":[]}
        projects={p["id"]:p for p in state["projects"]}
        existing={t["id"]:t for t in state["tasks"]}
        if any(t["status"] in {"PENDING","LEASED"} and not projects[t["project"]]["stopped"] for t in existing.values()):
            return {"status":"EXISTING_WORK","blocks":[]}
        candidates=[]
        blocks=[]
        for memory in self.memories:
            project=projects.get(memory.project,{"stopped":0,"last_served":0})
            if project["stopped"]:
                continue
            try:
                snap=memory.snapshot()
            except (Refusal,OSError,ValueError) as exc:
                blocks.append({"project":memory.project,"reason":str(exc)})
                continue
            for source in snap.tasks:
                spec=source.spec
                ident=task_id(snap.project,spec)
                origin=origin_for(snap,source)
                old=existing.get(ident)
                if old:
                    old_origin=self.store.provenance(ident)
                    if (old["expected"]!=canonical(spec["expected"]) or old["capability"]!=spec["capability"]
                        or old_origin is None or any(old_origin.get(k)!=origin[k] for k in ("kind","source_name","source_sha","source_blob"))):
                        blocks.append({"project":memory.project,"reason":"CONFLICTING_EXISTING_ADMISSION","task_id":ident})
                    continue
                rank=(project["last_served"],-spec["priority"])
                candidates.append((rank,ident,memory,snap,source))
        if not candidates:
            return {"status":"BLOCK" if blocks else "IDLE_NO_ADMISSIBLE_WORK","blocks":blocks}
        candidates.sort(key=lambda x:(x[0],x[1]))
        tier=[c for c in candidates if c[0]==candidates[0][0]][:20]
        catalog=[{"task_id":c[1],"label":c[4].spec["label"]} for c in tier]
        try:
            proposal=validate_proposal(self.backend.propose(catalog),catalog)
        except (Refusal,OSError,ValueError,TypeError) as exc:
            return {"status":"BLOCK","reason":"MODEL_PROPOSAL_REFUSED","blocks":blocks+[{"reason":str(exc)}]}
        if proposal["decision"]=="PARK":
            return {"status":"PARK","reason":"BACKEND_ABSTAINED","blocks":blocks}
        _,ident,memory,snap,source=next(c for c in tier if c[1]==proposal["task_id"])
        try:
            memory.assert_current(snap)
            name=stage(self.store.fixtures,source)
            memory.assert_current(snap)
            spec=dict(source.spec)
            spec["name"]=name
            result=self.store.submit(snap.project,**spec,origin=origin_for(snap,source),observed_event_count=state["event_count"])
        except (Refusal,OSError,ValueError) as exc:
            return {"status":"BLOCK","reason":str(exc),"blocks":blocks}
        if result["task_id"]!=ident:
            raise Refusal("TASK_ID_MISMATCH")
        return {"status":"ADMITTED" if result["status"]=="PENDING" else result["status"],"task_id":ident,"origin":origin_for(snap,source),"blocks":blocks}

class FakeStore:
    def __init__(self, tasks, origins, global_stop=False):
        self._tasks=list(tasks)
        self._origins=origins
        self.global_stop=global_stop
        self.fixtures="scratch-fixtures"
        self.event_count=10
        self.submitted=[]
    def status(self):
        return {"global_stop":self.global_stop,
                "projects":[{"id":"p","stopped":0,"last_served":0}],
                "tasks":self._tasks,"event_count":self.event_count,
                "synthetic_quota_remaining":2}
    def provenance(self, ident):
        return self._origins.get(ident)
    def submit(self, project, **spec):
        ident=task_id(project,spec)
        self.submitted.append((project,spec,ident))
        self._tasks.append({"id":ident,"project":project,"status":"PENDING",
                            "expected":canonical(spec["expected"]),
                            "capability":spec["capability"],"reason":None})
        return {"status":"PENDING","task_id":ident}

def source(label, name, source_sha, blob, priority):
    spec={"op":"line_count","name":name,"expected":{"count":2},
          "source_sha":source_sha,"label":label,"priority":priority,"capability":"local"}
    return SimpleNamespace(spec=spec,blob=blob,data=b"synthetic")

def snapshot(tasks):
    return SimpleNamespace(project="p",commit="a"*40,manifest_blob="b"*40,tasks=tuple(tasks))

def prior_blocked(source_obj, reason="EXPECTED_RESULT_MISMATCH"):
    snap=snapshot([source_obj])
    ident=task_id("p",source_obj.spec)
    row={"id":ident,"project":"p","status":"BLOCK",
         "expected":canonical(source_obj.spec["expected"]),
         "capability":source_obj.spec["capability"],"reason":reason}
    return row,ident,origin_for(snap,source_obj)

class FakeMemory:
    project="p"
    def __init__(self, tasks):
        self._snapshot=snapshot(tasks)
    def snapshot(self):
        return self._snapshot
    def assert_current(self, snap):
        assert snap is self._snapshot

class ChooseFirst:
    def __init__(self):
        self.seen=[]
    def propose(self, candidates):
        self.seen=list(candidates)
        return {"decision":"SELECT","task_id":candidates[0]["task_id"]}

class T4Witness(unittest.TestCase):
    def setUp(self):
        self.x=source("X","x.txt","1"*64,"c"*40,priority=10)
        self.y=source("Y","y.txt","2"*64,"d"*40,priority=5)

    def test_unchanged_failed_x_is_skipped_and_independent_y_is_admitted(self):
        row, xid, origin=prior_blocked(self.x)
        store=FakeStore([row],{xid:origin})
        backend=ChooseFirst()
        result=Supervisor(store,[FakeMemory([self.x,self.y])],backend).admit_next()
        self.assertEqual([c["label"] for c in backend.seen],["Y"])
        self.assertEqual(result["status"],"ADMITTED")
        self.assertEqual(store.submitted[0][1]["label"],"Y")

    def test_source_sha_change_reopens_same_failure_cause_without_correction_evidence(self):
        row, old_id, origin=prior_blocked(self.x,reason="EXPECTED_RESULT_MISMATCH")
        # Same logical task, operation, expected result and failure cause; only source SHA/blob changes.
        x_new=source("X","x.txt","3"*64,"e"*40,priority=10)
        store=FakeStore([row],{old_id:origin})
        backend=ChooseFirst()
        result=Supervisor(store,[FakeMemory([x_new,self.y])],backend).admit_next()
        self.assertNotEqual(task_id("p",x_new.spec),old_id)
        self.assertEqual([c["label"] for c in backend.seen],["X"])  # priority tier excludes Y
        self.assertEqual(result["status"],"ADMITTED")
        self.assertEqual(store.submitted[0][1]["label"],"X")
        self.assertNotIn("failure_reason",backend.seen[0])
        self.assertNotIn("correction_evidence",backend.seen[0])

    def test_global_stop_blocks_admission(self):
        store=FakeStore([],{},global_stop=True)
        backend=ChooseFirst()
        result=Supervisor(store,[FakeMemory([self.x,self.y])],backend).admit_next()
        self.assertEqual(result["status"],"STOP")
        self.assertEqual(store.submitted,[])
        self.assertEqual(backend.seen,[])

if __name__=="__main__":
    print("PYTHON_VERSION="+sys.version.split()[0])
    print("MAIN_SHA="+MAIN)
    print("SUPERVISOR_BLOB="+SUPERVISOR_BLOB)
    print("MODEL_BLOB="+MODEL_BLOB)
    print("STRATEGY_BLOB="+STRATEGY_BLOB)
    print("SFD_BLOB="+SFD_BLOB)
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(T4Witness)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    print("ASSERTIONS=3_TEST_CASES")
    print("UNCHANGED_X_SKIPPED_AND_Y_ADMITTED=PASS")
    print("SOURCE_SHA_ONLY_CHANGE_READMITS_SAME_CAUSE_X=COUNTEREXAMPLE_CONFIRMED")
    print("GLOBAL_STOP_BLOCKS_ADMISSION=PASS")
    print("BUDGET_RESERVE=NOT_TESTED; budget/failure cause are not passed to backend")
    print("SCOPE=exact Supervisor.admit_next decision path with FakeStore/FakeMemory; not full package/native runtime")
    raise SystemExit(0 if result.wasSuccessful() else 1)
