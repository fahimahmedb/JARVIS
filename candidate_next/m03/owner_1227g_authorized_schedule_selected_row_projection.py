"""Read-only projection of the entry selected by ``_head_locked``.

``AuthorizedDocumentSchedule._head_locked`` is the single selector of the
documentary schedule. Inside the Store writer transaction it requires, it
walks ``Store._fair_pending`` over the schedule lane (``_lane``) in fair order
(``p.last_served ASC,t.priority DESC,t.id ASC``) and returns the first row
whose ``_bound_runtime`` binding still matches its configured controller.
This module projects that contract without exercising it:

* ``observe_selection`` reports the exact queue identifiers of the lane in
  the exact fair order, the selection metadata of every row (bound or not),
  and the exact metadata of the head entry: row identity, ordering keys,
  bound controller audience, request digest and admission-origin digest.  It
  runs under the same ``Store.tx()`` writer serialization point the contract
  itself requires, because ``_head_locked`` refuses outside it.
* The observation carries an ``identity`` digest over every field of the
  observed selection that distinguishes one entry state from another
  (row columns, admission origin, bound controller configuration, project
  turn).  ``render_current_selection`` re-observes and renders a selection
  **only** when that identity is unchanged.  An entry whose identity changed
  after observation — requeued, leased, re-bound, its provenance altered, or
  replaced as head by a peer — is reported as ``SELECTION_IDENTITY_CHANGED``
  with ``selection=None`` and is never rendered as the current selection.

This module performs no admission, no claim, no reaping, no receipt, no
source read and no execution of any kind: only ``SELECT`` statements plus the
read-only contract helpers it projects. STOP, expiry and lease authority stay
with ``AuthorizedDocumentSchedule.cycle``; ``global_stop`` is reported as
metadata, never as permission.
"""

from __future__ import annotations

from jarvis.authorized_documents import OP, AuthorizedDocumentSchedule
from jarvis.core import Refusal, Store, canonical, digest

SCHEMA = "JARVIS-M03-HEAD-LOCKED-ROW-PROJECTION/1"
OBSERVED = "SELECTION_OBSERVED"
CURRENT = "SELECTION_CURRENT"
CHANGED = "SELECTION_IDENTITY_CHANGED"
NO_SELECTION = "NO_CURRENT_SELECTION"
# Exact ORDER BY of Store._fair_pending, the ordering contract of _head_locked.
FAIR_ORDER = "p.last_served ASC,t.priority DESC,t.id ASC"
_OBSERVATION_KEYS = frozenset(
    {"schema", "status", "lane", "ordering", "global_stop", "queue", "selection", "identity"})
_HEX = frozenset("0123456789abcdef")


def _identity_state(row, origin, ctrl, last_served):
    """Every field whose change makes the observed entry a different entry."""
    return {
        "task_id": row["id"],
        "project": row["project"],
        "op": row["op"],
        "input": row["input"],
        "source_sha": row["source_sha"],
        "expected": row["expected"],
        "status": row["status"],
        "priority": row["priority"],
        "capability": row["capability"],
        "owner": row["owner"],
        "generation": row["generation"],
        "lease_until": row["lease_until"],
        "attempts": row["attempts"],
        "reason": row["reason"],
        "origin_sha256": digest(canonical(origin).encode("utf-8")),
        "request_sha256": ctrl.request_sha256,
        "audience": ctrl.audience,
        "project_last_served": last_served,
    }


def _last_served(store, project):
    row = store.db.execute("SELECT last_served FROM projects WHERE id=?", (project,)).fetchone()
    if row is None:
        raise Refusal("PROJECTION_PROJECT_METADATA_MISSING")
    return row[0]


def observe_selection(store, schedule):
    """Project the exact ``_head_locked`` selection. Read-only, fail-closed."""
    if type(store) is not Store:
        raise Refusal("PROJECTION_STORE_INVALID")
    if type(schedule) is not AuthorizedDocumentSchedule:
        raise Refusal("PROJECTION_SCHEDULE_INVALID")
    with store.tx():
        # Authoritative contract call: _head_locked itself decides the head.
        selected = schedule._head_locked(store)
        where, args = schedule._lane()
        rows = store._fair_pending(where, args).fetchall()
        queue = []
        head = head_ctrl = head_entry = None
        for position, row in enumerate(rows):
            ctrl = schedule._bound_runtime(store, row)
            # Every lane row has a configured controller by construction;
            # report its configured audience plus whether it still binds.
            configured = schedule._controllers[row["id"]]
            entry = {
                "position": position,
                "task_id": row["id"],
                "project": row["project"],
                "status": row["status"],
                "priority": row["priority"],
                "generation": row["generation"],
                "attempts": row["attempts"],
                "reason": row["reason"],
                "project_last_served": _last_served(store, row["project"]),
                "bound": ctrl is not None,
                "audience": configured.audience,
            }
            queue.append(entry)
            if ctrl is not None and head is None:
                head, head_ctrl, head_entry = row, ctrl, entry
        # Defensive: the projected queue must agree with the contract call
        # made above from the same transaction snapshot.
        if (selected is None) != (head is None):
            raise Refusal("PROJECTION_SELECTION_INCONSISTENT")
        selection = None
        identity = None
        if selected is not None:
            if selected.task_id != head["id"]:
                raise Refusal("PROJECTION_SELECTION_INCONSISTENT")
            origin = store.provenance(head["id"])
            state = _identity_state(head, origin, head_ctrl,
                                    head_entry["project_last_served"])
            identity = digest(canonical(state).encode("utf-8"))
            selection = {
                "task_id": head["id"],
                "project": head["project"],
                "source_sha": head["source_sha"],
                "status": head["status"],
                "generation": head["generation"],
                "attempts": head["attempts"],
                "priority": head["priority"],
                "reason": head["reason"],
                "position": head_entry["position"],
                "project_last_served": head_entry["project_last_served"],
                "audience": head_ctrl.audience,
                "request_sha256": head_ctrl.request_sha256,
                "origin_sha256": state["origin_sha256"],
                "identity": identity,
            }
        stopped = store.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]
        return {
            "schema": SCHEMA,
            "status": OBSERVED,
            "lane": {"op": OP, "capability": "local",
                     "task_ids": [entry["task_id"] for entry in queue]},
            "ordering": FAIR_ORDER,
            "global_stop": bool(stopped),
            "queue": queue,
            "selection": selection,
            "identity": identity,
        }


def _checked_identity(observation):
    if (type(observation) is not dict
            or set(observation) != _OBSERVATION_KEYS
            or observation["schema"] != SCHEMA
            or observation["status"] != OBSERVED):
        raise Refusal("PROJECTION_OBSERVATION_INVALID")
    identity = observation["identity"]
    if identity is not None and (type(identity) is not str or len(identity) != 64
                                 or not set(identity) <= _HEX):
        raise Refusal("PROJECTION_OBSERVATION_INVALID")
    return identity


def render_current_selection(store, schedule, observation):
    """Render the observed selection only if its entry identity is unchanged.

    Fail-closed: any identity drift, absent selection, unverifiable origin or
    binding refusal between observation and render yields
    ``SELECTION_IDENTITY_CHANGED`` (or ``NO_CURRENT_SELECTION`` when neither
    observation ever had a selection) and never a rendered selection.
    """
    if type(store) is not Store:
        raise Refusal("PROJECTION_STORE_INVALID")
    if type(schedule) is not AuthorizedDocumentSchedule:
        raise Refusal("PROJECTION_SCHEDULE_INVALID")
    observed = _checked_identity(observation)
    try:
        current = observe_selection(store, schedule)
    except Refusal as exc:
        if str(exc) == "DOCUMENT_SCHEDULE_REQUIRES_WRITER":
            raise  # contract misuse, not an identity outcome
        return dict(schema=SCHEMA, status=CHANGED, reason=str(exc),
                    observed_identity=observed, current_identity=None, selection=None)
    identity = current["identity"]
    if observed is None and identity is None:
        return dict(schema=SCHEMA, status=NO_SELECTION, reason="NO_BOUND_SELECTION",
                    observed_identity=None, current_identity=None, selection=None)
    if identity is not None and identity == observed:
        return dict(schema=SCHEMA, status=CURRENT, observed_identity=observed,
                    current_identity=identity, selection=current["selection"])
    return dict(schema=SCHEMA, status=CHANGED, reason="IDENTITY_MISMATCH",
                observed_identity=observed, current_identity=identity, selection=None)
