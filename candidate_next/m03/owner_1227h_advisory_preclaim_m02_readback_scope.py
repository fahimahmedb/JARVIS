"""Synthetic readback of the preclaim projection for the M02 role.

Reads the controller's point-in-time record through the real for_m02
contract and classifies it for M02 consumption without inventing an API:

- included: exactly the 15 M02_FIELDS returned by the versioned for_m02,
  never one key more;
- omitted: every other field of the controller record, declared by name with
  an explicit OMITTED_NOT_RETURNED marker, never returned as a value and
  never rendered as an empty confirmation;
- mission_scope: the exact mission perimeter, stated from the frozen
  contract constants and validated against the record markers.

A readback has no authority, issues no lease and is never an execution
input: the record stays POINT_IN_TIME_ADVICE_ONLY. Pure local data, no
network, no queue effect, DEV_CANDIDATE_ONLY.
"""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from jarvis.core import Refusal, canonical, digest
from jarvis.m03_advisory_preclaim import M02_FIELDS, SCHEMA, for_m02

READBACK_SCHEMA = "JARVIS-M03-M02-READBACK-SCOPE/1"
OMITTED_STATE = "OMITTED_NOT_RETURNED"

# Complete shape of the record produced by project(). Fields outside
# M02_FIELDS are the controller's diagnostics: the external engine never
# receives them, and this component never restitutes them either.
VIEW_FIELDS = frozenset({
    "schema", "task_id", "project", "source_commit", "objective_version",
    "generation", "attempts", "phase", "global_stop", "project_stop",
    "work_budget", "verification_reserve", "planned_observations",
    "request_digest", "admission_manifest_sha256", "basis_task_id",
    "basis_report_sha256", "basis_verified_by_projection",
    "snapshot_event_count", "controller_instance", "authority",
    "authority_granted", "lease_issued", "eligible_as_mission_result",
    "source_kind", "scope", "projection_sha256",
})

# Exact mission perimeter of the read. These are contract constants, not
# values read from the record; readback() only verifies the record markers
# agree before stating them.
MISSION_SCOPE = {
    "target_role": "M02",
    "advisory_schema": SCHEMA,
    "scope": "POINT_IN_TIME_ADVICE_ONLY",
    "authority": "NONE",
    "authority_granted": False,
    "lease_issued": False,
    "eligible_as_mission_result": False,
    "execution_input": False,
    "source_kind": "SYNTHETIC_GIT_FIXTURE",
}


def need(ok, reason):
    if not ok:
        raise Refusal("M03_READBACK_" + reason)


def seal(view):
    """Attach the projection digest exactly as project() computes it."""
    return dict(view, projection_sha256=digest(canonical(
        {k: v for k, v in view.items() if k != "projection_sha256"}
    ).encode("utf-8")))


def synthetic_view(**overrides):
    """One complete, self-consistent controller record as pure synthetic data."""
    view = dict(
        schema=SCHEMA, task_id="a" * 64, project="demo",
        source_commit="1" * 40, objective_version=2, generation=0, attempts=0,
        phase="PENDING_PRECLAIM", global_stop=False, project_stop=False,
        work_budget=7, verification_reserve=2, planned_observations=5,
        request_digest="1" * 64, admission_manifest_sha256="3" * 64,
        basis_task_id="b" * 64, basis_report_sha256="c" * 64,
        basis_verified_by_projection=False, snapshot_event_count=424242,
        controller_instance="feedface" * 4, authority="NONE",
        authority_granted=False, lease_issued=False,
        eligible_as_mission_result=False,
        source_kind="SYNTHETIC_GIT_FIXTURE",
        scope="POINT_IN_TIME_ADVICE_ONLY",
    )
    view.update(overrides)
    need(set(view) == VIEW_FIELDS - {"projection_sha256"},
         "SYNTHETIC_VIEW_SHAPE")
    return seal(view)


def classify(view):
    """Validate through the real contract; split included / omitted / scope.

    The record must match the complete known shape, so a genuine omission
    (a diagnostic field withheld from M02) is distinguishable from a
    malformed or extended record, which is refused outright.
    """
    need(type(view) is dict and set(view) == VIEW_FIELDS, "VIEW_SHAPE")
    included = for_m02(view)
    need(type(included) is dict and set(included) == set(M02_FIELDS),
         "INCLUDED_NOT_EXACT_M02_FIELDS")
    need(view["scope"] == MISSION_SCOPE["scope"], "SCOPE_MISMATCH")
    need(view["source_kind"] == MISSION_SCOPE["source_kind"],
         "SOURCE_KIND_MISMATCH")
    omitted = sorted(set(view) - set(M02_FIELDS))
    need(all(name in VIEW_FIELDS for name in omitted), "OMITTED_OUT_OF_RECORD")
    return dict(
        included=included,
        omitted={name: OMITTED_STATE for name in omitted},
        mission_scope=dict(MISSION_SCOPE),
    )


def readback(view):
    """One structured read: included data, omitted names, exact scope."""
    payload = dict(classify(view), schema=READBACK_SCHEMA)
    return dict(payload,
                readback_sha256=digest(canonical(payload).encode("utf-8")))


def field(view, name):
    """Value only from the M02 view; omitted is never an empty confirmation."""
    need(type(name) is str, "FIELD_NAME_SHAPE")
    classify(view)
    if name in M02_FIELDS:
        return view[name]
    if name in VIEW_FIELDS:
        raise Refusal("M03_READBACK_FIELD_OMITTED_NOT_EMPTY")
    raise Refusal("M03_READBACK_FIELD_OUT_OF_VIEW")


if __name__ == "__main__":
    import json
    print(json.dumps(readback(synthetic_view()), sort_keys=True, indent=2))
