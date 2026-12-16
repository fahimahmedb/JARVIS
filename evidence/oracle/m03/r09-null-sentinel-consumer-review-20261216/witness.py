"""M03 source-slice consumer check for the R09 NULL-sentinel correction.
Evidence-only: no JARVIS package import, runtime, network, or shared state.
"""
import hashlib
import json
import platform
import sqlite3
import sys

SUBJECT = '''"""R09 DEV-only streaming constructor validation candidate; not product code."""
def validate_all_provenance_join(db, parse_detail, Refusal):
    """Validate every task with one ordered LEFT JOIN and O(1) Python state."""
    sql = """SELECT t.id AS task_id, e.seq AS event_seq, e.detail AS detail
             FROM tasks AS t
             LEFT JOIN events AS e
               ON e.task_id=t.id AND e.kind='SUBMITTED'
             ORDER BY t.id"""
    current = None
    count = 0
    raw = None

    def finish(event_count, detail):
        if event_count != 1:
            raise Refusal("ADMISSION_EVENT_INVARIANT_FAILURE")
        parse_detail(detail)

    for row in db.execute(sql):
        task_id = row["task_id"]
        if current is not None and task_id != current:
            finish(count, raw)
            count = 0
            raw = None
        current = task_id
        if row["event_seq"] is not None:
            count += 1
            raw = row["detail"]
    if current is not None:
        finish(count, raw)
'''

FIXED = '''"""R09 DEV-only minimal correction: distinguish NULL task IDs from no row."""
def validate_all_provenance_join(db, parse_detail, Refusal):
    """Validate every task with one ordered LEFT JOIN and O(1) Python state."""
    sql = """SELECT t.id AS task_id, e.seq AS event_seq, e.detail AS detail
             FROM tasks AS t
             LEFT JOIN events AS e
               ON e.task_id=t.id AND e.kind='SUBMITTED'
             ORDER BY t.id"""
    unset = object()
    current = unset
    count = 0
    raw = None

    def finish(event_count, detail):
        if event_count != 1:
            raise Refusal("ADMISSION_EVENT_INVARIANT_FAILURE")
        parse_detail(detail)

    for row in db.execute(sql):
        task_id = row["task_id"]
        if current is not unset and task_id != current:
            finish(count, raw)
            count = 0
            raw = None
        current = task_id
        if row["event_seq"] is not None:
            count += 1
            raw = row["detail"]
    if current is not unset:
        finish(count, raw)
'''

CORE_BLOB = "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601"
SUBJECT_BLOB = "b26f4456b904b5b249bda7d2eb5d4aed7572ba15"
FIXED_BLOB = "83f4167e0ee63985d22535c0cc809cea439da9d3"

def git_blob_sha1(text):
    data = text.encode("utf-8")
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)

def digest(data):
    return hashlib.sha256(data).hexdigest()

class Refusal(RuntimeError):
    pass

def parse_detail(raw):
    try:
        detail = json.loads(raw)
        if detail == {}:
            return None
        if (not isinstance(detail, dict) or set(detail) != {"origin", "origin_sha256"}
                or not isinstance(detail["origin"], dict)
                or digest(canonical(detail["origin"]).encode()) != detail["origin_sha256"]):
            raise Refusal("ORIGIN_EVIDENCE_INVARIANT_FAILURE")
        return detail["origin"]
    except (ValueError, TypeError, KeyError) as exc:
        raise Refusal("ORIGIN_EVIDENCE_INVARIANT_FAILURE") from exc

SCHEMA = """
CREATE TABLE control(id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL, seq INTEGER NOT NULL);
INSERT INTO control VALUES(1,0,0);
CREATE TABLE projects(id TEXT PRIMARY KEY, stopped INTEGER NOT NULL DEFAULT 0, last_served INTEGER NOT NULL DEFAULT 0);
CREATE TABLE tasks(
 id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id), op TEXT NOT NULL,
 input TEXT NOT NULL, source_sha TEXT NOT NULL, expected TEXT NOT NULL, label TEXT NOT NULL, priority INTEGER NOT NULL,
 capability TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('PENDING','LEASED','DONE_VERIFIED','BLOCK','PARK','UNKNOWN')), owner TEXT, generation INTEGER NOT NULL DEFAULT 0,
 lease_until REAL, attempts INTEGER NOT NULL DEFAULT 0, reason TEXT
);
CREATE TABLE receipts(task_id TEXT PRIMARY KEY REFERENCES tasks(id), generation INTEGER NOT NULL, evidence TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, kind TEXT NOT NULL, task_id TEXT, detail TEXT NOT NULL);
CREATE TABLE quota(name TEXT PRIMARY KEY, remaining INTEGER NOT NULL CHECK(remaining>=0));
INSERT INTO quota VALUES('synthetic',2);
PRAGMA user_version=1;
"""

def new_db():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript(SCHEMA)
    db.execute("INSERT INTO projects(id) VALUES ('project-1')")
    return db

def add_task(db, task_id):
    db.execute("""INSERT INTO tasks(id,project,op,input,source_sha,expected,label,priority,capability,status)
                  VALUES(?,?,?,?,?,?,?,?,?,?)""",
               (task_id, "project-1", "sha256", "input", "s", "{}", "label", 0, "local", "PENDING"))

def add_event(db, task_id, detail="{}", kind="SUBMITTED"):
    db.execute("INSERT INTO events(at,kind,task_id,detail) VALUES(1.0,?,?,?)", (kind, task_id, detail))

def baseline(db):
    for row in db.execute("SELECT id FROM tasks"):
        rows = db.execute("SELECT detail FROM events WHERE task_id=? AND kind='SUBMITTED'", (row["id"],)).fetchall()
        if len(rows) != 1:
            raise Refusal("ADMISSION_EVENT_INVARIANT_FAILURE")
        parse_detail(rows[0]["detail"])

def outcome(fn, db):
    try:
        fn(db)
        return "PASS"
    except Exception as exc:
        return f"{type(exc).__name__}:{exc}"

def main():
    assert git_blob_sha1(SUBJECT) == SUBJECT_BLOB, git_blob_sha1(SUBJECT)
    assert git_blob_sha1(FIXED) == FIXED_BLOB, git_blob_sha1(FIXED)
    assert hashlib.sha256(SUBJECT.encode()).hexdigest() == "ba93659a15542946736b2e9012faa026002a886515958203c9b79975610c5716"
    assert hashlib.sha256(FIXED.encode()).hexdigest() == "6b0de701917e70e69ce4ee3cbb339af6521e8ca9c77690f1239ffa4926801fe5"
    subject_ns, fixed_ns = {}, {}
    exec(compile(SUBJECT, "subject_constructor_join.py", "exec"), subject_ns)
    exec(compile(FIXED, "candidate_fixed.py", "exec"), fixed_ns)
    subject_join = subject_ns["validate_all_provenance_join"]
    fixed_join = fixed_ns["validate_all_provenance_join"]

    cases = []
    db = new_db(); add_task(db, "task-a"); add_event(db, "task-a"); add_event(db, "task-a", kind="HEARTBEAT"); cases.append(("valid_plus_non_submitted_event", db, "PASS"))
    db = new_db(); add_task(db, "task-a"); cases.append(("missing_event", db, "Refusal:ADMISSION_EVENT_INVARIANT_FAILURE"))
    db = new_db(); add_task(db, "task-a"); add_event(db, "task-a"); add_event(db, "task-a"); cases.append(("duplicate_submitted_events", db, "Refusal:ADMISSION_EVENT_INVARIANT_FAILURE"))
    db = new_db(); add_task(db, "task-a"); add_event(db, "task-a", detail="{"); cases.append(("malformed_detail", db, "Refusal:ORIGIN_EVIDENCE_INVARIANT_FAILURE"))
    db = new_db(); add_task(db, None); cases.append(("null_task", db, "Refusal:ADMISSION_EVENT_INVARIANT_FAILURE"))
    db = new_db(); add_task(db, None); add_event(db, None); cases.append(("null_task_and_null_event", db, "Refusal:ADMISSION_EVENT_INVARIANT_FAILURE"))
    db = new_db(); add_task(db, "task-a"); add_event(db, "task-a"); add_task(db, None); cases.append(("valid_plus_null_task", db, "Refusal:ADMISSION_EVENT_INVARIANT_FAILURE"))
    db = new_db(); add_task(db, None); add_task(db, None); cases.append(("two_null_tasks", db, "Refusal:ADMISSION_EVENT_INVARIANT_FAILURE"))
    db = new_db(); cases.append(("empty_tasks", db, "PASS"))
    db = new_db(); add_task(db, "None"); add_event(db, "None"); cases.append(("literal_none_string", db, "PASS"))
    db = new_db(); add_task(db, "task-a"); add_event(db, "orphan"); add_event(db, "task-a"); cases.append(("orphan_event_ignored", db, "PASS"))
    db = new_db(); add_task(db, "task-a"); add_event(db, "task-a", kind="HEARTBEAT"); cases.append(("non_submitted_only", db, "Refusal:ADMISSION_EVENT_INVARIANT_FAILURE"))

    null_cases = {"null_task", "null_task_and_null_event", "valid_plus_null_task", "two_null_tasks"}
    failures = 0
    print(f"ENV python={sys.version.split()[0]} sqlite={sqlite3.sqlite_version} platform={platform.platform()}")
    print(f"SOURCE core.py blob={CORE_BLOB}")
    print(f"SUBJECT blob={git_blob_sha1(SUBJECT)} sha256={hashlib.sha256(SUBJECT.encode()).hexdigest()}")
    print(f"FIXED blob={git_blob_sha1(FIXED)} sha256={hashlib.sha256(FIXED.encode()).hexdigest()}")
    for name, db, expected in cases:
        baseline_result = outcome(baseline, db)
        subject_result = outcome(lambda x: subject_join(x, parse_detail, Refusal), db)
        fixed_result = outcome(lambda x: fixed_join(x, parse_detail, Refusal), db)
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        fk_violations = len(list(db.execute("PRAGMA foreign_key_check")))
        expected_subject = "PASS" if name in null_cases else expected
        ok = (baseline_result == expected and fixed_result == expected
              and subject_result == expected_subject and integrity == "ok" and fk_violations == 0)
        print(f"CASE {name} baseline={baseline_result} subject={subject_result} fixed={fixed_result} integrity={integrity} fk={fk_violations} result={'PASS' if ok else 'FAIL'}")
        failures += not ok
        db.close()
    assert failures == 0, f"{failures} failed cases"
    print(f"PASS_SCOPE_M03_SENTINEL_SOURCE_SLICE={len(cases)}/{len(cases)}")
    print("FINDING_SUBJECT_JOIN_NULL_FALSE_PASS=4_CASES_CONFIRMED")
    print("FIXED_CANDIDATE_MATCHES_BASELINE=ALL_CASES")
    print("PACKAGE_TESTS=NOT_RUN TARGET_RUNTIME=UNKNOWN PRODUCT_CODE_CHANGED=NO")

if __name__ == "__main__":
    main()
