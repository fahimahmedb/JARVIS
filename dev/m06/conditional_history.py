"""M06 · DEV: compare a retained conditional branch, not a bypass or restart."""
from jarvis.core import SAFE_NAME, Store, canonical, digest
from jarvis.memory import HEX64, valid_document_query
from jarvis.m06_archive import ARCHIVE_FIELDS, _need, _version, compare_quarantined_copy
from jarvis.m06_review import ReviewError
from jarvis.model import strict_json
from dev.m06.dependency_history import EVENTS, STATE_FIELDS, event_subjects


SCHEMA = "D04-M06-CONDITIONAL-HISTORY/1"
ROLES = ("detector", "auxiliary", "target")
PINS = ("request_digest", "objective_version")


def _hex(value):
    return type(value) is str and HEX64.fullmatch(value) is not None


def _policy(raw, expected, project, task_id):
    _need(type(raw) is bytes and 0 < len(raw) <= 8192 and _hex(expected)
          and digest(raw) == expected, "M06_CONDITIONAL_POLICY_PIN")
    body = strict_json(raw.decode())
    _need(type(body) is dict and body.keys() == {"schema", "project", "roles", "detector_literal", "source_literal"}
          and body["schema"] == SCHEMA and body["project"] == project
          and canonical(body).encode() == raw
          and all(type(body[k]) is str and valid_document_query(body[k])
                  for k in ("detector_literal", "source_literal")),
          "M06_CONDITIONAL_SCOPE")
    roles = body["roles"]
    _need(type(roles) is dict and roles.keys() == set(ROLES)
          and all(type(o) is dict and o.keys() == {
              "task_id", "request_digest", "objective_version", "minimum_contents"}
                  and _hex(o["task_id"]) and _hex(o["request_digest"])
                  and type(o["objective_version"]) is int and 1 <= o["objective_version"] <= 2**31 - 1
                  and type(o["minimum_contents"]) is int and 1 <= o["minimum_contents"] <= 7
                  for o in roles.values())
          and roles["target"]["task_id"] == task_id
          and len({o["task_id"] for o in roles.values()}) == len(ROLES), "M06_CONDITIONAL_ROLES")
    return body


def _state(current, project, task_id, expected, roles):
    row = strict_json(canonical(current(project, task_id)))
    _need(type(row) is dict and row.keys() == {"policy_sha256", "policy_current", "records", "rights"}
          and row["policy_current"] is True and row["policy_sha256"] == expected
          and type(row["rights"]) is dict and row["rights"].keys() == set(ROLES)
          and all(v is True for v in row["rights"].values()), "M06_CONDITIONAL_CURRENT_POLICY")
    records = row["records"]
    _need(type(records) is dict and "detector" in records
          and records.keys() <= set(ROLES), "M06_CONDITIONAL_RECORDS")
    for role, record in records.items():
        _need(type(record) is dict and record.keys() == {"events", "observation"}
              and type(record["events"]) is dict and record["events"].keys() == set(EVENTS)
              and all(type(v) is int and v > 0 for v in record["events"].values()),
              "M06_CONDITIONAL_EVENT_RECORD")
        obs = record["observation"]
        _need(type(obs) is dict and obs.keys() == set(ARCHIVE_FIELDS) | STATE_FIELDS
              and obs["project"] == project and obs["task_id"] == roles[role]["task_id"]
              and all(canonical(obs[k]) == canonical(roles[role][k]) for k in PINS),
              "M06_CONDITIONAL_RECORD_SCOPE")
        _need(obs["stop"] is False and obs["authority_current"] is True
              and obs["quarantined"] is True and obs["lease_invalidated"] is True
              and obs["post_snapshot_effects"] == "RECONCILED", "M06_CONDITIONAL_CURRENT_GATE")
    return row


def compare_conditional_history(store, *, project, task_id, frozen_policy, expected_policy_sha256,
                                current, retained):
    """Reconcile complete branch evidence without guessing other blockers.

    This compares a frozen policy, observed local facts and proof custody for
    three separately scoped orders, not testimony that the live controller
    enforced the rule. Budget, STOP, vanished effects and absent records are
    not interchangeable with a BELOW or UNKNOWN literal finding.
    """
    try:
        _need(type(project) is str and SAFE_NAME.fullmatch(project) and _hex(task_id),
              "M06_CONDITIONAL_SCOPE")
        policy = _policy(frozen_policy, expected_policy_sha256, project, task_id)
        roles = policy["roles"]
        before = _state(current, project, task_id, expected_policy_sha256, roles)
        _need(type(retained) is dict and retained.keys() == before["records"].keys(),
              "M06_CONDITIONAL_BASELINES_REQUIRED")
        saved = {}
        for role, item in retained.items():
            _need(type(item) is dict and type(item.get("sources")) is dict, "M06_CONDITIONAL_BASELINE")
            saved[role] = dict(item, sources=item["sources"].copy())
        _need(type(store) is Store and store._created_here is False, "M06_CONDITIONAL_QUARANTINE")
        store._scope_file_guard()
        db = store.db
        _need(not db.in_transaction, "M06_CONDITIONAL_BUSY")
        version = _version(db)

        def fresh():
            later = _state(current, project, task_id, expected_policy_sha256, roles)
            _need(canonical(later) == canonical(before), "M06_CONDITIONAL_EXTERNAL_CHANGED")
            return later

        checked = {}

        def inspect(role):
            subject = roles[role]["task_id"]

            def scoped(p, t):
                _need((p, t) == (project, subject), "M06_CONDITIONAL_RECORD_SCOPE")
                return fresh()["records"][role]["observation"]

            result = compare_quarantined_copy(
                store, project=project, task_id=subject, current=scoped, retained=saved[role])
            _need(result["status"] == "DEV_ARCHIVE_MATCH_ONLY"
                  and result["retained"] == "DEV_SOURCE_RENDER_AND_COUNTS_MATCH"
                  and result["authority_granted"] is result["resume_allowed"]
                  is result["replay_allowed"] is False, "M06_CONDITIONAL_ARCHIVE")
            events = event_subjects(store, subject)
            _need(canonical(events) == canonical(before["records"][role]["events"]),
                  "M06_CONDITIONAL_EVENT_DRIFT")
            checked[role] = events
            brief = strict_json(saved[role]["brief"].decode())
            _need(canonical(brief["minimum_distinct_contents"]) ==
                  canonical(roles[role]["minimum_contents"]), "M06_CONDITIONAL_THRESHOLD")
            return brief

        def absent(role):
            subject = roles[role]["task_id"]
            row, = db.execute("""SELECT EXISTS(SELECT 1 FROM tasks WHERE id=?) OR
                EXISTS(SELECT 1 FROM events WHERE task_id=?) OR
                EXISTS(SELECT 1 FROM receipts WHERE task_id=?)""", (subject, subject, subject))
            _need(row[0] == 0, "M06_CONDITIONAL_ABSENCE_CONTRADICTED")

        def evaluated(brief, literal):
            match, = [f for f in brief["findings"] if f["query"] == literal]
            mark = match["verdict"]
            _need(mark in ("MET", "BELOW", "UNKNOWN"), "M06_CONDITIONAL_RESULT")
            return mark

        def follows(before_role, after_role):
            _need(checked[before_role]["DONE_VERIFIED"] < checked[after_role]["SUBMITTED"],
                  "M06_CONDITIONAL_BRANCH_CHRONOLOGY")

        detector = evaluated(inspect("detector"), policy["detector_literal"])
        if detector == "UNKNOWN":
            _need(before["records"].keys() == {"detector"}, "M06_CONDITIONAL_BRANCH_EVIDENCE")
            absent("auxiliary")
            absent("target")
            status = "DEV_CONDITIONAL_NOT_RESOLVED_NO_ADMISSION"
        elif detector == "BELOW":
            _need(before["records"].keys() == {"detector", "target"},
                  "M06_CONDITIONAL_BRANCH_EVIDENCE")
            absent("auxiliary")
            inspect("target")
            follows("detector", "target")
            status = "DEV_CONDITIONAL_BRANCH_NOT_NEEDED_MATCH"
        else:
            # A missing auxiliary receipt may be a budget limit, not a
            # negative result. Do not certify any cause from its absence.
            _need("auxiliary" in before["records"], "M06_CONDITIONAL_AUXILIARY_UNCONFIRMED")
            helper = evaluated(inspect("auxiliary"), policy["source_literal"])
            follows("detector", "auxiliary")
            if helper == "MET":
                _need(before["records"].keys() == set(ROLES), "M06_CONDITIONAL_BRANCH_EVIDENCE")
                inspect("target")
                follows("auxiliary", "target")
                status = "DEV_CONDITIONAL_BRANCH_TAKEN_MATCH"
            else:
                _need(before["records"].keys() == {"detector", "auxiliary"},
                      "M06_CONDITIONAL_BRANCH_EVIDENCE")
                absent("target")
                status = "DEV_CONDITIONAL_AUXILIARY_INSUFFICIENT_NO_ADMISSION"
        fresh()
        store._scope_file_guard()
        _need(not db.in_transaction and _version(db) == version
              and retained == saved, "M06_CONDITIONAL_COPY_CHANGED")
        return dict(status=status, archived_receipts=len(checked),
                    absence_confirmed=len(ROLES) - len(checked),
                    admission_allowed=False, authority_granted=False,
                    resume_allowed=False, replay_allowed=False)
    except ReviewError:
        raise
    except Exception:
        raise ReviewError("M06_CONDITIONAL_UNAVAILABLE") from None
