"""M06 · DEV: compare retained, same-project prerequisites after quarantine.

This reads a pre-existing SQLite copy; it does not restore one. The frozen
policy, post-run reference records and current rights are controller inputs.
A positive result is historical consistency, never permission to admit,
resume, dispatch, or treat a literal as a true statement.
"""
from jarvis.core import SAFE_NAME, Store, canonical, digest
from jarvis.memory import HEX64, valid_document_query
from jarvis.m06_archive import ARCHIVE_FIELDS, _need, _version, compare_quarantined_copy
from jarvis.m06_review import ReviewError
from jarvis.model import strict_json


SCHEMA = "D04-M06-DEPENDENCY-HISTORY/1"
LIMIT_TASKS = 32
LIMIT_EDGES = 64
EVENTS = ("SUBMITTED", "LEASED", "D04_FIXTURE_REVIEWED", "DONE_VERIFIED")
STATE_FIELDS = {"quarantined", "stop", "authority_current", "lease_invalidated",
                "post_snapshot_effects"}


def _hex(value):
    return type(value) is str and HEX64.fullmatch(value) is not None


def _plan(raw, expected, project, task_id):
    _need(type(raw) is bytes and 0 < len(raw) <= 32768 and _hex(expected)
          and digest(raw) == expected, "M06_HISTORY_POLICY_PIN")
    body = strict_json(raw.decode())
    _need(type(body) is dict and body.keys() == {"schema", "project", "target", "tasks", "requires"}
          and body["schema"] == SCHEMA and body["project"] == project and body["target"] == task_id
          and canonical(body).encode() == raw, "M06_HISTORY_POLICY_SCOPE")
    tasks, requires = body["tasks"], body["requires"]
    _need(type(tasks) is dict and 2 <= len(tasks) <= LIMIT_TASKS and task_id in tasks
          and all(_hex(k) and type(p) is dict and p.keys() == {
              "request_digest", "objective_version", "minimum_contents"}
                  and _hex(p["request_digest"])
                  and type(p["objective_version"]) is int and 1 <= p["objective_version"] <= 2**31 - 1
                  and type(p["minimum_contents"]) is int and 1 <= p["minimum_contents"] <= 7
                  for k, p in tasks.items()), "M06_HISTORY_TASKS")
    _need(type(requires) is list and 1 <= len(requires) <= LIMIT_EDGES, "M06_HISTORY_RULES")
    edges = {k: [] for k in tasks}
    members = set()
    for entry in requires:
        _need(type(entry) is dict and entry.keys() == {"from_task", "to_task", "literal"},
              "M06_HISTORY_RULE")
        parent, child, term = entry["from_task"], entry["to_task"], entry["literal"]
        _need(_hex(parent) and _hex(child) and parent in tasks and child in tasks
              and type(term) is str and valid_document_query(term)
              and (parent, child, term) not in members, "M06_HISTORY_RULE")
        edges[child].append((parent, term))
        members.add((parent, child, term))

    order, visited, active = [], set(), set()

    def visit(child):
        _need(child not in active, "M06_HISTORY_POLICY_CYCLE")
        if child not in visited:
            active.add(child)
            for parent, _ in edges[child]:
                visit(parent)
            active.remove(child)
            visited.add(child)
            order.append(child)

    visit(task_id)
    _need(visited == set(tasks), "M06_HISTORY_DISCONNECTED")
    return tasks, edges, order


def event_subjects(store, task_id):
    """The observation to retain on the original controller; not an authority."""
    rows = store.db.execute("""
        SELECT kind,seq FROM events WHERE task_id=? AND kind IN
        ('SUBMITTED','LEASED','D04_FIXTURE_REVIEWED','DONE_VERIFIED') ORDER BY seq""",
        (task_id,)).fetchall()
    _need(tuple(r["kind"] for r in rows) == EVENTS, "M06_HISTORY_EVENTS")
    return {r["kind"]: r["seq"] for r in rows}


def _fresh(current, project, target, tasks, expected):
    value = strict_json(canonical(current(project, target)))
    _need(type(value) is dict and value.keys() == {"policy_sha256", "policy_current", "target_state", "target_authority", "records"}
          and value["policy_current"] is True and value["policy_sha256"] == expected
          and value["target_authority"] is True and value["target_state"] in ("COMPLETE", "WITHHELD")
          and type(value["records"]) is dict, "M06_HISTORY_NO_CURRENT_POLICY")
    covered = set(tasks) - ({target} if value["target_state"] == "WITHHELD" else set())
    _need(value["records"].keys() == covered, "M06_HISTORY_EXTERNAL_SUBJECTS")
    for tid, row in value["records"].items():
        _need(type(row) is dict and row.keys() == {"observation", "events"}
              and type(row["events"]) is dict and row["events"].keys() == set(EVENTS)
              and all(type(v) is int and v > 0 for v in row["events"].values()),
              "M06_HISTORY_EXTERNAL_EVENTS")
        obs = row["observation"]
        _need(type(obs) is dict and obs.keys() == set(ARCHIVE_FIELDS) | STATE_FIELDS
              and obs["project"] == project and obs["task_id"] == tid
              and canonical(obs["objective_version"]) == canonical(tasks[tid]["objective_version"])
              and obs["request_digest"] == tasks[tid]["request_digest"], "M06_HISTORY_EXTERNAL_SCOPE")
        _need(obs["stop"] is False and obs["authority_current"] is True
              and obs["quarantined"] is True and obs["lease_invalidated"] is True
              and obs["post_snapshot_effects"] == "RECONCILED", "M06_HISTORY_EXTERNAL_GATE")
    return value


def compare_dependency_history(store, *, project, task_id, frozen_policy, expected_policy_sha256,
                               current, retained):
    """Require a complete reachable chain, typed current rights and retained bytes.

    current(project, task_id) returns the project's scoped external policy and
    records, including ordered event identifiers retained on the original
    controller. It must not infer them from the copy. Neither the comparison
    nor external pins by themselves attest that the live controller enforced
    the rule. Use the existing M03 admission proof for that.
    """
    try:
        _need(type(project) is str and SAFE_NAME.fullmatch(project) and _hex(task_id),
              "M06_HISTORY_SCOPE")
        tasks, edges, order = _plan(frozen_policy, expected_policy_sha256, project, task_id)
        before = _fresh(current, project, task_id, tasks, expected_policy_sha256)
        withheld = before["target_state"] == "WITHHELD"
        _need(type(retained) is dict and retained.keys() == before["records"].keys(),
              "M06_HISTORY_BASELINES_REQUIRED")
        # Freeze the supplied inputs so re-observation cannot substitute a
        # different bundle halfway through a multi-step comparison.
        saved = {}
        for tid, bundle in retained.items():
            _need(type(bundle) is dict and type(bundle.get("sources")) is dict,
                  "M06_HISTORY_BASELINE")
            saved[tid] = {**bundle, "sources": bundle["sources"].copy()}
        _need(type(store) is Store and store._created_here is False,
              "M06_HISTORY_QUARANTINE_REQUIRED")
        store._scope_file_guard()
        db = store.db
        _need(not db.in_transaction, "M06_HISTORY_BUSY")
        version = _version(db)

        def fresh_bound(subject, tid):
            _need(subject == project and tid in tasks, "M06_HISTORY_EXTERNAL_SCOPE")
            now = _fresh(current, project, task_id, tasks, expected_policy_sha256)
            _need(canonical(now) == canonical(before), "M06_HISTORY_EXTERNAL_CHANGED")
            return now["records"][tid]["observation"]

        findings, observed_events = {}, {}
        missing = 0
        for tid in order:
            decisions = [findings[parent].get(term) for parent, term in edges[tid]]
            _need(all(mark in ("MET", "BELOW", "UNKNOWN") for mark in decisions),
                  "M06_HISTORY_REQUIREMENT_NOT_REVIEWED")
            if tid == task_id and withheld:
                guard, = db.execute("""SELECT p.stopped,c.stopped FROM projects AS p
                    CROSS JOIN control AS c WHERE p.id=? AND c.id=1""", (project,))
                _need(tuple(guard) == (0, 0), "M06_HISTORY_COPY_STOP")
                missing = sum(mark != "MET" for mark in decisions)
                _need(missing > 0, "M06_HISTORY_WITHHELD_NOT_EXPLAINED")
                rows = db.execute("""SELECT EXISTS(SELECT 1 FROM tasks WHERE id=?) OR
                      EXISTS(SELECT 1 FROM events WHERE task_id=?) OR
                      EXISTS(SELECT 1 FROM receipts WHERE task_id=?)""", (tid, tid, tid)).fetchone()
                _need(rows[0] == 0, "M06_HISTORY_WITHHELD_PRESENT")
                continue
            _need(all(mark == "MET" for mark in decisions), "M06_HISTORY_REQUIREMENT_NOT_MET")
            verdict = compare_quarantined_copy(
                store, project=project, task_id=tid, current=fresh_bound, retained=saved.get(tid))
            _need(verdict["status"] == "DEV_ARCHIVE_MATCH_ONLY"
                  and verdict["authority_granted"] is verdict["replay_allowed"]
                  is verdict["resume_allowed"] is False, "M06_HISTORY_ARCHIVE_ONLY")
            actual = event_subjects(store, tid)
            _need(canonical(actual) == canonical(before["records"][tid]["events"]),
                  "M06_HISTORY_EVENT_DRIFT")
            for parent, _ in edges[tid]:
                _need(observed_events[parent]["DONE_VERIFIED"] < actual["SUBMITTED"],
                      "M06_HISTORY_ORDER")
            observed_events[tid] = actual
            _need(verdict["retained"] == "DEV_SOURCE_RENDER_AND_COUNTS_MATCH",
                  "M06_HISTORY_BASELINE")
            summary = strict_json(saved[tid]["brief"].decode())
            _need(canonical(summary["minimum_distinct_contents"]) ==
                  canonical(tasks[tid]["minimum_contents"]), "M06_HISTORY_THRESHOLD")
            findings[tid] = {item["query"]: item["verdict"] for item in summary["findings"]}
        _need(canonical(_fresh(current, project, task_id, tasks, expected_policy_sha256)) ==
              canonical(before), "M06_HISTORY_EXTERNAL_CHANGED")
        store._scope_file_guard()
        _need(not db.in_transaction and _version(db) == version
              and retained == saved, "M06_HISTORY_COPY_CHANGED")
        return dict(status=("DEV_WITHHELD_WITHOUT_ADMISSION" if withheld else
                            "DEV_RETAINED_PREREQUISITE_HISTORY_MATCH"),
                    unmet_rules=missing,
                    prerequisites=len(order) - 1, verified_rules=sum(map(len, edges.values())),
                    authority_granted=False, resume_allowed=False, replay_allowed=False,
                    admission_allowed=False)
    except ReviewError:
        raise
    except Exception:
        raise ReviewError("M06_HISTORY_UNAVAILABLE") from None
