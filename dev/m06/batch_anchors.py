"""Controller-side bridge for the synthetic M03 batch, never for a backup.

A batch step intentionally elides views, terms and the full review context.
Before the fresh controller disappears, bind one acknowledged step to the
original order and retain only the ten fields needed by m06_archive. A copy
cannot enroll itself. Neither the output nor an intact receipt gives rights.
"""
from jarvis.core import SAFE_NAME, Store, canonical, digest
from jarvis.document_bundle_fixture import current as resolve, verify_description
from jarvis.document_service import FixtureMission, read_fixture_receipt
from jarvis.memory import HEX64
from jarvis.m06_archive import ARCHIVE_FIELDS, _need, _selected, _version
from jarvis.m06_review import ReviewError
from jarvis.model import strict_json


STEP_FIELDS = ("project", "task_id", "status", "observation",
               "archive_sha256", "attempt_id", "review_sha256")


def _live(order, current):
    # The external observer owns current permissions and the acknowledged step.
    # It must not synthesize the missing fields of a failed or absent step.
    row = strict_json(canonical(current(order.project, order.task_id)))
    _need(type(row) is dict and row.keys() == set(STEP_FIELDS) | {"stop", "authority_current"}
          and row["stop"] is False and row["authority_current"] is True
          and row["status"] == "DONE_VERIFIED"
          and row["observation"] == "DEV_REVIEWED_PREVIEW_RENDERED"
          and row["project"] == order.project and row["task_id"] == order.task_id
          and all(type(row[k]) is str and HEX64.fullmatch(row[k]) for k in (
              "task_id", "archive_sha256", "attempt_id", "review_sha256")),
          "M06_CONTROLLER_STEP_REQUIRED")
    auth = resolve(order.resolve, order.project, order.task_id)
    env, _, _ = verify_description(auth, project=order.project, task_id=order.task_id)
    _need(digest(auth.request) == order.request_digest
          and digest(auth.envelope) == order.envelope_sha256
          and type(order.objective_version) is int
          and env["objective_version"] == order.objective_version,
          "M06_CONTROLLER_ORDER_CHANGED")
    return row


def retain_batch_anchor(store, *, order, current):
    """Extract one scoped, serializable comparison record, before backing up.

    current(project, task_id): return only STEP_FIELDS read from the externally
    held successful batch response plus fresh boolean authority_current and stop.
    The controller must keep custody separately; this helper does not store or
    sign anything and cannot manufacture permission, documents or user data.
    """
    try:
        _need(type(order) is FixtureMission and type(store) is Store
              and store._created_here is True, "M06_ORIGINAL_CONTROLLER_REQUIRED")
        _need(type(order.project) is str and SAFE_NAME.fullmatch(order.project)
              and type(order.task_id) is str and HEX64.fullmatch(order.task_id),
              "M06_CONTROLLER_SCOPE")
        before = _live(order, current)
        store._scope_file_guard()
        db = store.db
        _need(not db.in_transaction, "M06_CONTROLLER_BUSY")
        version = _version(db)
        detail = _selected(store, order.project, order.task_id)
        checked = read_fixture_receipt(store, order.task_id, expected_anchor=before["archive_sha256"])
        _need(checked["status"] == "DEV_ARCHIVE_MATCH_ONLY"
              and checked["authority_granted"] is checked["resume_allowed"]
              is checked["replay_allowed"] is False
              and all(checked[k] == before[k] for k in (
                  "attempt_id", "archive_sha256", "review_sha256")), "M06_STEP_MISMATCH")
        rendered, = db.execute("""SELECT detail FROM events
            WHERE task_id=? AND kind='D04_FIXTURE_RENDERED'""", (order.task_id,))
        view = strict_json(rendered[0])
        _need(canonical([view["selected_path"], view["minimum_contents"], view["compare_all"]])
              == canonical([order.selected_path, order.minimum_contents, order.compare_all]),
              "M06_CONTROLLER_VIEW_CHANGED")
        anchor = dict(detail["expected"], archive_sha256=checked["archive_sha256"],
                      review_sha256=checked["review_sha256"])
        _need(anchor.keys() == set(ARCHIVE_FIELDS) and anchor["project"] == order.project
              and anchor["task_id"] == order.task_id and anchor["attempt_id"] == before["attempt_id"]
              and detail["handoff"]["envelope_sha256"] == order.envelope_sha256
              and anchor["request_digest"] == order.request_digest
              and anchor["objective_version"] == order.objective_version,
              "M06_CONTROLLER_LINEAGE")
        _need(canonical(_live(order, current)) == canonical(before), "M06_CONTROLLER_STEP_CHANGED")
        store._scope_file_guard()
        _need(_version(db) == version and not db.in_transaction, "M06_CONTROLLER_CHANGED")
        return anchor
    except ReviewError:
        raise
    except Exception:
        raise ReviewError("M06_BATCH_ANCHOR_UNAVAILABLE") from None
