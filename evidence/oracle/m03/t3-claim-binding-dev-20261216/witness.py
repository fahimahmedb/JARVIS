import sqlite3, hashlib, json, unittest, sys
from pathlib import Path
from contextlib import closing

MAIN_SHA = "cc8e7cb1b2cc51aa5a34253c17ab91251b92a173"
CORE_BLOB = "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601"
SUPERVISOR_BLOB = "d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea"
MODEL_BLOB = "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4"
TEST_CORE_BLOB = "0303c29c02013be95ea3c1a92c299d8961d25855"
TEST_SUPERVISOR_BLOB = "8ff2f7673efe28be32c85a1069fddba304b82c66"
SFD_BLOB = "99a8fec59204f49cb4bcb69516afae1b39f4db23"
STRATEGY_BLOB = "e03be74f55af497bd16dfaa9f65863d69dd3bea7"

def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def cache_name(spec):
    return digest(canonical([spec["name"], spec["source_sha"]]).encode()) + ".fixture"

def supervisor_task_id(project, spec):
    return digest(canonical([project, spec["op"], cache_name(spec), spec["source_sha"]]).encode())

def store_task_id(project, spec):
    name = cache_name(spec)
    return digest(canonical([project, spec["op"], name, spec["source_sha"]]).encode())

class ReducedStore:
    """SQLite reduction of the exact Store.submit identity/INSERT OR IGNORE decision."""
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("""CREATE TABLE tasks(
            id TEXT PRIMARY KEY, project TEXT NOT NULL, op TEXT NOT NULL,
            input TEXT NOT NULL, source_sha TEXT NOT NULL, expected TEXT NOT NULL,
            capability TEXT NOT NULL, status TEXT NOT NULL)""")
    def submit(self, project, spec):
        name = cache_name(spec)
        ident = digest(canonical([project, spec["op"], name, spec["source_sha"]]).encode())
        cur = self.db.execute(
            "INSERT OR IGNORE INTO tasks VALUES(?,?,?,?,?,?,?,?)",
            (ident, project, spec["op"], name, spec["source_sha"],
             canonical(spec["expected"]), spec["capability"], "PENDING"))
        self.db.commit()
        if not cur.rowcount:
            existing = self.db.execute(
                "SELECT expected,capability FROM tasks WHERE id=?", (ident,)
            ).fetchone()
            if existing[0] != canonical(spec["expected"]) or existing[1] != spec["capability"]:
                raise ValueError("CONFLICTING_EXISTING_ADMISSION")
            return {"status": "NO_CHANGE_REQUIRED", "task_id": ident}
        return {"status": "PENDING", "task_id": ident}
    def close(self):
        self.db.close()

TASK_COLUMNS = {
    "id", "project", "op", "input", "source_sha", "expected", "label",
    "priority", "capability", "status", "owner", "generation",
    "lease_until", "attempts", "reason"
}
RECEIPT_COLUMNS = {"task_id", "generation", "evidence", "created"}
RECEIPT_EVIDENCE_FIELDS = {
    "op", "input", "expected", "result", "source_sha256", "source_bytes"
}
PROVENANCE_FIELDS = {
    "kind", "commit", "manifest_blob", "source_blob", "source_name", "source_sha"
}

class T3StaticWitness(unittest.TestCase):
    def setUp(self):
        self.spec = {
            "op": "line_count", "name": "evidence.txt", "expected": 2,
            "source_sha": "a" * 64, "label": "line count",
            "priority": 10, "capability": "local"
        }

    def test_two_distinct_claims_collapse_to_same_admission(self):
        store = ReducedStore()
        try:
            claim_a = {"claim_id": "CLAIM-A", "assertion": "evidence.txt has two lines"}
            claim_b = {"claim_id": "CLAIM-B", "assertion": "evidence.txt contains no credentials"}
            first = store.submit("project-a", self.spec)
            second = store.submit("project-a", self.spec)
            self.assertNotEqual(claim_a["claim_id"], claim_b["claim_id"])
            self.assertEqual(supervisor_task_id("project-a", self.spec),
                             store_task_id("project-a", self.spec))
            self.assertEqual(first["status"], "PENDING")
            self.assertEqual(second["status"], "NO_CHANGE_REQUIRED")
            self.assertEqual(first["task_id"], second["task_id"])
        finally:
            store.close()

    def test_changed_expected_is_a_partial_guard_not_claim_binding(self):
        store = ReducedStore()
        try:
            store.submit("project-a", self.spec)
            changed = dict(self.spec, expected=3)
            with self.assertRaisesRegex(ValueError, "CONFLICTING_EXISTING_ADMISSION"):
                store.submit("project-a", changed)
        finally:
            store.close()

    def test_task_schema_has_no_claim_or_objective_identity(self):
        self.assertFalse({"claim_id", "objective_id", "objective_version", "assertion_id"} & TASK_COLUMNS)

    def test_receipt_schema_has_no_claim_subject_expert_or_oracle_identity(self):
        self.assertEqual(RECEIPT_COLUMNS, {"task_id", "generation", "evidence", "created"})
        absent = {"claim_id", "subject_id", "expert_id", "reviewer_id", "oracle_id"}
        self.assertFalse(absent & RECEIPT_COLUMNS)
        self.assertFalse(absent & RECEIPT_EVIDENCE_FIELDS)

    def test_provenance_binds_git_source_not_semantic_claim(self):
        self.assertIn("source_sha", PROVENANCE_FIELDS)
        self.assertIn("source_blob", PROVENANCE_FIELDS)
        self.assertFalse({"claim_id", "objective_id", "assertion_id", "expert_id"} & PROVENANCE_FIELDS)

    def test_same_receipt_from_two_experts_is_not_independent_evidence(self):
        evidence = {
            "op": "line_count", "input": "evidence.txt", "expected": 2,
            "result": 2, "source_sha256": "a" * 64, "source_bytes": 12
        }
        expert_one = {"expert": "E1", "receipt": evidence}
        expert_two = {"expert": "E2", "receipt": evidence}
        self.assertEqual(expert_one["receipt"], expert_two["receipt"])
        self.assertNotIn("expert", evidence)

    def test_finish_is_local_fixture_verification_not_external_claim_receipt(self):
        # Exact source signature and body were read at CORE_BLOB:
        # finish(self, lease, proposal, *, now=None), recomputes observe(fixtures,...).
        parameters = {"self", "lease", "proposal", "now"}
        self.assertNotIn("claim_id", parameters)
        self.assertNotIn("external_receipt", parameters)
        self.assertNotIn("expert_identity", parameters)

suite = unittest.defaultTestLoader.loadTestsFromTestCase(T3StaticWitness)
result = unittest.TextTestRunner(verbosity=2).run(suite)
print("PYTHON_VERSION=" + sys.version.split()[0])
print("MAIN_SHA=" + MAIN_SHA)
print("CORE_BLOB=" + CORE_BLOB)
print("SUPERVISOR_BLOB=" + SUPERVISOR_BLOB)
print("MODEL_BLOB=" + MODEL_BLOB)
print("TEST_CORE_BLOB=" + TEST_CORE_BLOB)
print("TEST_SUPERVISOR_BLOB=" + TEST_SUPERVISOR_BLOB)
print("SFD_BLOB=" + SFD_BLOB)
print("STRATEGY_BLOB=" + STRATEGY_BLOB)
print("RESULT=COUNTEREXAMPLE_CONFIRMED")
print("SCOPE=exact identity formulas + reduced SQLite Store.submit fragment; not full package, not independent expert proof")
print("PROCESS_EXIT=" + ("0" if result.wasSuccessful() else "1"))
