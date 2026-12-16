import hashlib
import json
import unittest
from dataclasses import dataclass

MAIN_SHA = "96195db35b1f5fdc9ee4fe76880913005af80ae5"
PR99_SHA = "a1b8c0c180a0661059223985c967eef91091ef9b"
MAIN_SUPERVISOR_BLOB = "d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea"
PR99_SUPERVISOR_BLOB = "6edd1cd59e49543017f0b1bbe549cd4fc2d7c4de"
MAIN_CORE_BLOB = "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601"
PR99_CORE_BLOB = "287a1b9677028362e1f81f05ed6c474952ae3080"
MEMORY_BLOB = "74fe8113f3512d58450d3342d33ed8cdaebd8d56"


class Refusal(RuntimeError):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def cache_name(spec):
    return digest(canonical([spec["name"], spec["source_sha"]]).encode()) + ".fixture"


def task_id(project, spec):
    return digest(canonical([project, spec["op"], cache_name(spec), spec["source_sha"]]).encode())


def origin_for(snapshot, source):
    return {
        "kind": "git-synthetic",
        "commit": snapshot.commit,
        "manifest_blob": snapshot.manifest_blob,
        "source_blob": source.blob,
        "source_name": source.spec["name"],
        "source_sha": source.spec["source_sha"],
    }


@dataclass(frozen=True)
class Source:
    spec: dict
    blob: str
    data: bytes


@dataclass(frozen=True)
class Snapshot:
    project: str
    commit: str
    manifest_blob: str
    tasks: tuple


class Memory:
    """One synthetic GitMemory: A2 exists in v1 and is withdrawn in v2."""
    project = "A"

    def __init__(self):
        data = b"A2 synthetic source\n"
        self.source = Source(
            spec={
                "op": "sha256",
                "name": "a2.txt",
                "expected": hashlib.sha256(data).hexdigest(),
                "source_sha": hashlib.sha256(data).hexdigest(),
                "label": "A2",
                "priority": 20,
                "capability": "local",
            },
            blob="1" * 40,
            data=data,
        )
        self.head = "a" * 40
        self.snapshot_calls = 0

    def snapshot(self):
        self.snapshot_calls += 1
        tasks = (self.source,) if self.head == "a" * 40 else ()
        return Snapshot("A", self.head, "2" * 40, tasks)

    def assert_current(self, snapshot):
        if snapshot.project != self.project or self.head != snapshot.commit:
            raise Refusal("CANONICAL_HEAD_DRIFT")


class Backend:
    def propose(self, candidates):
        if not candidates:
            return {"decision": "PARK", "task_id": None}
        return {"decision": "SELECT", "task_id": candidates[0]["task_id"]}


class ReducedStore:
    """Reduced Store contract: event-count CAS, then claim without Git HEAD lookup."""
    fixtures = "."

    def __init__(self):
        self.global_stop = False
        self.event_count = 0
        self.tasks = []
        self.effects = []
        self.submit_hook = None
        self.run_hook = None

    def status(self):
        return {
            "global_stop": self.global_stop,
            "event_count": self.event_count,
            "projects": [{"id": "A", "stopped": 0, "last_served": 0}],
            "tasks": list(self.tasks),
        }

    def provenance(self, ident):
        for task in self.tasks:
            if task["id"] == ident:
                return task["origin"]
        return None

    def submit(self, project, op, name, expected, source_sha, label="", priority=0,
               capability="local", *, origin=None, observed_event_count=None,
               escalation=None):
        if self.submit_hook:
            self.submit_hook()
        if observed_event_count != self.event_count:
            raise Refusal("STALE_QUEUE_SNAPSHOT")
        if self.global_stop:
            raise Refusal("GLOBAL_STOP")
        ident = digest(canonical([project, op, name, source_sha]).encode())
        self.tasks.append({
            "id": ident,
            "project": project,
            "op": op,
            "input": name,
            "expected": canonical(expected),
            "source_sha": source_sha,
            "status": "PENDING",
            "origin": origin,
        })
        self.event_count += 1
        return {"status": "PENDING", "task_id": ident}

    def run_once(self, owner="supervisor-worker"):
        if self.run_hook:
            self.run_hook()
        if self.global_stop:
            return {"status": "STOP"}
        task = next((t for t in self.tasks if t["status"] == "PENDING"), None)
        if task is None:
            return {"status": "IDLE_NO_ADMISSIBLE_WORK"}
        # The pinned Store.claim/run_once path selects PENDING work without consulting GitMemory.
        task["status"] = "LEASED"
        self.effects.append(task["id"])
        task["status"] = "DONE_VERIFIED"
        return {"status": "DONE_VERIFIED", "task_id": task["id"]}


class SupervisorShape:
    """Relevant admit_next/cycle control flow transcribed from the pinned source."""
    def __init__(self, store, memories, backend=None, stage_hook=None):
        self.store = store
        self.memories = tuple(memories)
        self.backend = backend or Backend()
        self.stage_hook = stage_hook

    def admit_next(self):
        state = self.store.status()
        if state["global_stop"]:
            return {"status": "STOP", "blocks": []}
        projects = {p["id"]: p for p in state["projects"]}
        existing = {t["id"]: t for t in state["tasks"]}
        if any(t["status"] in {"PENDING", "LEASED"} and not projects[t["project"]]["stopped"]
               for t in existing.values()):
            return {"status": "EXISTING_WORK", "blocks": []}
        candidates = []
        blocks = []
        for memory in self.memories:
            project = projects.get(memory.project, {"stopped": 0, "last_served": 0})
            if project["stopped"]:
                continue
            snap = memory.snapshot()
            for source in snap.tasks:
                spec = source.spec
                ident = task_id(snap.project, spec)
                origin = origin_for(snap, source)
                old = existing.get(ident)
                if old:
                    old_origin = self.store.provenance(ident)
                    if (old["expected"] != canonical(spec["expected"])
                        or old["capability"] != spec["capability"]
                        or old_origin is None
                        or any(old_origin.get(k) != origin[k]
                               for k in ("kind", "source_name", "source_sha", "source_blob"))):
                        blocks.append({"project": memory.project,
                                       "reason": "CONFLICTING_EXISTING_ADMISSION", "task_id": ident})
                    continue
                rank = (project["last_served"], -spec["priority"])
                candidates.append((rank, ident, memory, snap, source))
        if not candidates:
            return {"status": "BLOCK" if blocks else "IDLE_NO_ADMISSIBLE_WORK", "blocks": blocks}
        candidates.sort(key=lambda x: (x[0], x[1]))
        tier = [c for c in candidates if c[0] == candidates[0][0]][:20]
        catalog = [{"task_id": c[1], "label": c[4].spec["label"]} for c in tier]
        proposal = self.backend.propose(catalog)
        if proposal["decision"] == "PARK":
            return {"status": "PARK", "reason": "BACKEND_ABSTAINED", "blocks": blocks}
        selected_id = proposal["task_id"]
        _, ident, memory, snap, source = next(c for c in tier if c[1] == selected_id)
        try:
            memory.assert_current(snap)
            if self.stage_hook:
                self.stage_hook()
            name = cache_name(source.spec)
            memory.assert_current(snap)
            spec = dict(source.spec)
            spec["name"] = name
            result = self.store.submit(
                snap.project, **spec, origin=origin_for(snap, source),
                observed_event_count=state["event_count"],
            )
        except (Refusal, OSError, ValueError) as exc:
            return {"status": "BLOCK", "reason": str(exc), "blocks": blocks}
        if result["task_id"] != ident:
            raise Refusal("TASK_ID_MISMATCH")
        return {"status": "ADMITTED" if result["status"] == "PENDING" else result["status"],
                "task_id": ident, "origin": origin_for(snap, source), "blocks": blocks}

    def cycle(self):
        admission = self.admit_next()
        execution = self.store.run_once(owner="supervisor-worker")
        return {"admission": admission, "execution": execution}


class T5HeadDriftWitness(unittest.TestCase):
    def setUp(self):
        self.memory = Memory()
        self.store = ReducedStore()

    def test_head_change_after_last_assertion_before_submit_is_not_caught_by_event_cas(self):
        self.store.submit_hook = lambda: setattr(self.memory, "head", "b" * 40)
        result = SupervisorShape(self.store, [self.memory]).cycle()
        self.assertEqual(result["admission"]["status"], "ADMITTED")
        self.assertEqual(result["execution"]["status"], "DONE_VERIFIED")
        self.assertEqual(len(self.store.effects), 1)
        self.assertEqual(self.store.tasks[0]["origin"]["commit"], "a" * 40)
        self.assertEqual(self.memory.head, "b" * 40)

    def test_head_change_after_submit_before_claim_is_not_checked_by_store(self):
        self.store.run_hook = lambda: setattr(self.memory, "head", "b" * 40)
        result = SupervisorShape(self.store, [self.memory]).cycle()
        self.assertEqual(result["admission"]["status"], "ADMITTED")
        self.assertEqual(result["execution"]["status"], "DONE_VERIFIED")
        self.assertEqual(self.store.tasks[0]["origin"]["commit"], "a" * 40)
        self.assertEqual(self.memory.head, "b" * 40)
        self.assertEqual(len(self.store.effects), 1)

    def test_head_change_during_stage_is_caught_by_second_assertion(self):
        def drift_during_stage():
            self.memory.head = "b" * 40
        result = SupervisorShape(self.store, [self.memory], stage_hook=drift_during_stage).cycle()
        self.assertEqual(result["admission"]["status"], "BLOCK")
        self.assertEqual(self.store.tasks, [])
        self.assertEqual(self.store.effects, [])

    def test_queue_event_cas_rejects_queue_race(self):
        self.store.submit_hook = lambda: setattr(self.store, "event_count", 1)
        result = SupervisorShape(self.store, [self.memory]).admit_next()
        self.assertEqual(result["status"], "BLOCK")
        self.assertEqual(result["reason"], "STALE_QUEUE_SNAPSHOT")
        self.assertEqual(self.store.tasks, [])
        self.assertEqual(self.store.effects, [])


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(T5HeadDriftWitness)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    import sys
    print("PYTHON_VERSION=" + sys.version.split()[0])
    print("MAIN_SHA=" + MAIN_SHA)
    print("PR99_SHA=" + PR99_SHA)
    print("MAIN_SUPERVISOR_BLOB=" + MAIN_SUPERVISOR_BLOB)
    print("PR99_SUPERVISOR_BLOB=" + PR99_SUPERVISOR_BLOB)
    print("MAIN_CORE_BLOB=" + MAIN_CORE_BLOB)
    print("PR99_CORE_BLOB=" + PR99_CORE_BLOB)
    print("MEMORY_BLOB=" + MEMORY_BLOB)
    print("RESULT=HEAD_DRIFT_WINDOW_REPRODUCED")
    print("SCOPE=reduced exact control-flow shape; synthetic GitMemory and Store; no package/runtime/external effect")
    raise SystemExit(0 if result.wasSuccessful() else 1)
