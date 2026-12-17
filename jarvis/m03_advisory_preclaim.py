"""Bound, read-only view of a reserved D04 DEV order for off-path M02 advice.

A valid projection has no authority, is not a lease, and does not freeze
the queue after this point-in-time read. Never treat it as an execution input.
The independent manifest pin is established by the trusted controller.
"""
from __future__ import annotations

from threading import Lock
from uuid import uuid4
from weakref import WeakKeyDictionary

from .core import Store, Refusal, SAFE_NAME, canonical, digest
from .document_observation_budget import ObservationAllowance
from .document_service import FixtureMission, fixture_order_queue_sha
from .memory import HEX40, HEX64
from .model import strict_json

SCHEMA="JARVIS-M03-D04-PRECLAIM-ADVISORY/1"
DECL="JARVIS-M03-D04-ADVISORY-MANIFEST/1"
FIELDS={"schema","project","task_id","source_commit","objective_version","request_digest",
        "queue_order_sha256","origin_sha256","work_budget","verification_reserve",
        "basis_task_id","basis_report_sha256"}
_INSTANCES=WeakKeyDictionary()
_INSTANCE_LOCK=Lock()


def instance_pin(store):
    # A previous advisory record must not become current again after opening a
    # restored/older database. No path, inode or machine identifier is exposed.
    with _INSTANCE_LOCK:
        if store not in _INSTANCES:
            _INSTANCES[store]=uuid4().hex
        return _INSTANCES[store]


def need(ok, reason):
    if not ok:
        raise Refusal("M03_ADVISORY_"+reason)


def hex64(value):
    return type(value) is str and HEX64.fullmatch(value) is not None


def parse(raw, expected):
    need(type(raw) is bytes and 0 < len(raw) <= 16_384 and hex64(expected)
         and digest(raw)==expected,"MANIFEST_PIN")
    try:
        m=strict_json(raw.decode("utf-8"))
    except (ValueError,TypeError,UnicodeError,RecursionError) as exc:
        raise Refusal("M03_ADVISORY_MANIFEST_SHAPE") from exc
    need(type(m) is dict and m.keys()==FIELDS and m["schema"]==DECL
         and type(m["project"]) is str and SAFE_NAME.fullmatch(m["project"])
         and type(m["source_commit"]) is str and HEX40.fullmatch(m["source_commit"])
         and all(hex64(m[k]) for k in ("task_id","request_digest","queue_order_sha256","origin_sha256"))
         and type(m["objective_version"]) is int and 0 < m["objective_version"] < 2**31
         and type(m["work_budget"]) is int and type(m["verification_reserve"]) is int
         and 0 <= m["verification_reserve"] < m["work_budget"] <= 128,"MANIFEST_SHAPE")
    task,report=m["basis_task_id"],m["basis_report_sha256"]
    need((task is None and report is None) or (hex64(task) and hex64(report) and task!=m["task_id"]),
         "BASIS_IDENTITY")
    return m


def project(store, mission, raw_manifest, *, expected_manifest_sha256):
    """Use one coherent read transaction; never admit, claim, reserve or mutate."""
    m=parse(raw_manifest,expected_manifest_sha256)
    need(type(store) is Store and type(mission) is FixtureMission and mission.require_queued is True,
         "TRUSTED_FIXTURE_ORDER_REQUIRED")
    allowance=mission.observation_allowance
    need(type(allowance) is ObservationAllowance
         and allowance.planned <= m["work_budget"] - m["verification_reserve"],
         "MEASURED_WORK_NOT_WITHIN_BUDGET")
    need(m["project"]==mission.project and m["task_id"]==mission.task_id
         and m["objective_version"]==mission.objective_version and m["request_digest"]==mission.request_digest
         and m["queue_order_sha256"]==fixture_order_queue_sha(mission),"ORDER_MISMATCH")
    store._scope_file_guard()
    db=store.db
    need(not db.in_transaction,"SEPARATE_READ_SNAPSHOT_REQUIRED")
    db.execute("BEGIN")
    try:
        row=db.execute("""SELECT t.id,t.project,t.status,t.generation,t.attempts,t.source_sha,
                                 p.stopped AS project_stop,c.stopped AS global_stop
                          FROM tasks t JOIN projects p ON t.project=p.id CROSS JOIN control c
                          WHERE t.id=? AND c.id=1""",(m["task_id"],)).fetchone()
        need(row is not None and row["project"]==m["project"],"TASK_NOT_BOUND")
        # Store._fixture_queue_contract also checks the actual status reason.
        # It requires the complete task row and validates the persistent marker.
        full=db.execute("SELECT * FROM tasks WHERE id=?",(m["task_id"],)).fetchone()
        need(store._fixture_queue_contract(full)==m["queue_order_sha256"],"RESERVATION_MISMATCH")
        origin=store.provenance(m["task_id"])
        need(type(origin) is dict and origin.get("kind")=="git-synthetic"
             and origin.get("commit")==m["source_commit"]
             and origin.get("source_sha")==row["source_sha"]
             and digest(canonical(origin).encode("utf-8"))==m["origin_sha256"],"ORIGIN_MISMATCH")
        count=db.execute("SELECT count(*) FROM events").fetchone()[0]
        if row["global_stop"] or row["project_stop"]:
            phase="STOPPED_NO_ADVICE"
        elif row["status"]=="PENDING" and row["attempts"]==0:
            phase="PENDING_PRECLAIM"
        elif row["status"]=="PENDING":
            phase="RETRY_PENDING_NO_ADVICE"
        elif row["status"]=="LEASED":
            phase="ALREADY_CLAIMED_NO_ADVICE"
        else:
            phase="TERMINAL_OR_UNAVAILABLE_NO_ADVICE"
        view=dict(schema=SCHEMA,task_id=m["task_id"],project=m["project"],source_commit=m["source_commit"],
                  objective_version=m["objective_version"],generation=row["generation"],attempts=row["attempts"],
                  phase=phase,global_stop=bool(row["global_stop"]),project_stop=bool(row["project_stop"]),
                  work_budget=m["work_budget"],verification_reserve=m["verification_reserve"],
                  planned_observations=allowance.planned,request_digest=m["request_digest"],
                  admission_manifest_sha256=expected_manifest_sha256,
                  basis_task_id=m["basis_task_id"],basis_report_sha256=m["basis_report_sha256"],
                  basis_verified_by_projection=False,snapshot_event_count=count,
                  controller_instance=instance_pin(store),
                  authority="NONE",authority_granted=False,lease_issued=False,
                  eligible_as_mission_result=False,source_kind="SYNTHETIC_GIT_FIXTURE",
                  scope="POINT_IN_TIME_ADVICE_ONLY")
    finally:
        db.execute("ROLLBACK")
    store._scope_file_guard()
    return dict(view,projection_sha256=digest(canonical(view).encode("utf-8")))

# The external engine receives this exact 15-field projection, never the
# controller's richer diagnostic record. This is data for comparing advice,
# not a command, capability token, or evidence that a read has run.
M02_FIELDS=("task_id", "request_digest", "project", "source_commit", "objective_version",
            "generation", "attempts", "phase", "global_stop", "project_stop", "work_budget",
            "verification_reserve", "admission_manifest_sha256", "basis_task_id", "basis_report_sha256")


def for_m02(view):
    need(type(view) is dict and view.get("schema")==SCHEMA and view.get("authority")=="NONE"
         and view.get("lease_issued") is False and view.get("authority_granted") is False
         and view.get("eligible_as_mission_result") is False
         and all(k in view for k in M02_FIELDS)
         and hex64(view.get("projection_sha256"))
         and digest(canonical({k:v for k,v in view.items() if k!="projection_sha256"}).encode("utf-8"))
         == view["projection_sha256"],"PROJECTION_DIGEST")
    return {k:view[k] for k in M02_FIELDS}


def same_controller_context(prior, fresh):
    """Fence advice even across a transient STOP; does not fence actual claims.

    Both records must come from the trusted controller's fresh Store reads.
    The persisted event marker is deliberately conservative: even an
    unrelated event invalidates an advice comparison rather than carrying it
    across a queue edit or STOP followed by RESUME. A new Store handle,
    including a process restart or reopening a restoration, starts a new
    ephemeral controller identity rather than reviving old advice.
    """
    before=for_m02(prior)
    now=for_m02(fresh)
    return (before==now and now["phase"]=="PENDING_PRECLAIM"
            and now["global_stop"] is False and now["project_stop"] is False
            and type(prior.get("controller_instance")) is str
            and prior["controller_instance"]==fresh.get("controller_instance")
            and type(prior.get("snapshot_event_count")) is int
            and prior["snapshot_event_count"]==fresh.get("snapshot_event_count")
            and prior["projection_sha256"]==fresh["projection_sha256"])
