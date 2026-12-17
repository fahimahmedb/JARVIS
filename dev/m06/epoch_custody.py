"""M06 · DEV: require an independent, current custody epoch before rereading.

The returned callable is not a right. Every invocation asks the caller's
trusted controller for a new observation outside the SQLite copy.
"""
from jarvis.core import SAFE_NAME, canonical, digest
from jarvis.m06_archive import ARCHIVE_FIELDS, _need
from jarvis.m06_review import ReviewError
from jarvis.memory import HEX64
from jarvis.model import strict_json


SCHEMA = "D04-M06-CUSTODY-EPOCH/1"
EPOCHS = ("global_stop_epoch", "project_stop_epoch", "authority_epoch")
GATES = ("quarantined", "stop", "authority_current", "lease_invalidated",
         "post_snapshot_effects")


def _hex(value):
    return type(value) is str and HEX64.fullmatch(value) is not None


def _epochs(value):
    return (type(value) is dict and value.keys() == set(EPOCHS)
            and all(type(value[k]) is int and 0 <= value[k] < 2**63 for k in EPOCHS))


def scope_to_epoch(*, project, task_id, sealed_record, expected_sha256, observe):
    """Build a reader from one retained reference and separate trusted pin.

    The controller must report its authenticated identity, target-specific
    current scope, and monotonic STOP and authority transitions. Epochs do not
    go backwards or reset on a fresh process. Invalidate this reference after
    any change; a cleared flag is not an implicit reauthorization of it.
    """
    _need(type(project) is str and SAFE_NAME.fullmatch(project) and _hex(task_id),
          "M06_EPOCH_SCOPE")
    _need(type(sealed_record) is bytes and 0 < len(sealed_record) <= 8192
          and _hex(expected_sha256) and digest(sealed_record) == expected_sha256,
          "M06_EPOCH_EXTERNAL_PIN")
    try:
        frozen = strict_json(sealed_record.decode())
        _need(type(frozen) is dict and frozen.keys() == {"schema", "custodian", "anchor", "epochs"}
              and canonical(frozen).encode() == sealed_record and frozen["schema"] == SCHEMA
              and _hex(frozen["custodian"]) and _epochs(frozen["epochs"]), "M06_EPOCH_RECORD")
        before = frozen["anchor"]
        _need(type(before) is dict and before.keys() == set(ARCHIVE_FIELDS)
              and before["project"] == project and before["task_id"] == task_id,
              "M06_EPOCH_SCOPE")
    except ReviewError:
        raise
    except Exception:
        raise ReviewError("M06_EPOCH_RECORD") from None

    def current(p, t):
        _need((p, t) == (project, task_id), "M06_EPOCH_SCOPE")
        try:
            last = strict_json(canonical(observe(frozen["custodian"], p, t)))
            _need(type(last) is dict and last.keys() == set(GATES) | {
                "custodian", "project", "task_id", "epochs"}
                  and (last["custodian"], last["project"], last["task_id"]) ==
                      (frozen["custodian"], project, task_id)
                  and _epochs(last["epochs"]), "M06_EPOCH_OBSERVATION")
            _need(canonical(last["epochs"]) == canonical(frozen["epochs"]),
                  "M06_EPOCH_CHANGED")
            _need(last["authority_current"] is True and last["quarantined"] is True
                  and last["stop"] is False and last["lease_invalidated"] is True
                  and last["post_snapshot_effects"] == "RECONCILED", "M06_EPOCH_CURRENT_GATE")
            return dict(before, **{k: last[k] for k in GATES})
        except ReviewError:
            raise
        except Exception:
            raise ReviewError("M06_EPOCH_OBSERVATION") from None

    return current
