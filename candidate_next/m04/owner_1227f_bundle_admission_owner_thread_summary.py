#!/usr/bin/env python3
"""Owner-thread binding diagnostic for a documentary Admission — M04, DEV only.

Contract read in the versioned source ``jarvis/document_bundle_fixture.py``::

    @dataclass(frozen=True)
    class Admission:
        ...
        owner_thread: int

        def assert_owner_thread(self):
            need(threading.get_ident() == self.owner_thread, "BUNDLE_THREAD")

This candidate reduces that single predicate to a local diagnostic summary
built on fictional fixtures: a machine-readable ``reason``, the thread
reference involved (``owner_thread``, ``current_thread``,
``thread_reference``) and an explicit statement that the diagnostic grants
neither admission nor authorization.

Guarantees
----------
* A discordant thread is never turned into favourable evidence: no status,
  no reason and no field of this summary is an admission or an authorization.
* A missing, non-integer or unevaluable ``owner_thread`` reference is
  reported as unavailable, never as a match.
* Only ``THREAD_CONCORDANT`` means "the calling thread is the owner thread",
  and that statement covers thread identity alone.

No network, no user data, no product qualification: ``scope`` is
``DEV_DIAGNOSTIC_ONLY``.  Negative evidence cannot be waived by this module.
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

try:  # Running with the repository root already importable.
    from jarvis.core import Refusal, canonical
except ModuleNotFoundError as exc:  # Isolated execution from candidate_next/m04.
    if exc.name not in ("jarvis",) and not str(exc.name).startswith("jarvis."):
        raise
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from jarvis.core import Refusal, canonical

# Machine-readable statuses.
THREAD_CONCORDANT = "THREAD_CONCORDANT"
THREAD_DISCORDANT = "THREAD_DISCORDANT"
THREAD_ASSERTION_REFUSED = "THREAD_ASSERTION_REFUSED"
THREAD_UNAVAILABLE = "THREAD_UNAVAILABLE"

# Machine-readable reasons.  REASON_DISCORDANT is the exact reason the
# versioned contract raises (need(..., "BUNDLE_THREAD")).
REASON_CONCORDANT = "THREAD_CONCORDANT"
REASON_DISCORDANT = "BUNDLE_THREAD"
REASON_REFERENCE_UNAVAILABLE = "BUNDLE_THREAD_REFERENCE_UNAVAILABLE"

SCOPE = "DEV_DIAGNOSTIC_ONLY"
CONTRACT = "jarvis.document_bundle_fixture.Admission.assert_owner_thread"

STATUSES = (THREAD_CONCORDANT, THREAD_DISCORDANT, THREAD_ASSERTION_REFUSED, THREAD_UNAVAILABLE)
REASONS = (REASON_CONCORDANT, REASON_DISCORDANT, REASON_REFERENCE_UNAVAILABLE)

SUMMARY_KEYS = frozenset({
    "status", "reason", "detail", "scope", "contract",
    "owner_thread", "current_thread", "thread_reference", "owner_thread_match",
    "contract_reason", "contract_agrees",
    "admission_granted", "authorization_granted",
})

_MISSING = object()


def _is_thread_ref(value) -> bool:
    """A usable owner-thread reference is a plain int (never a bool)."""
    return type(value) is int


def _thread_reference(owner, current) -> str:
    owner_text = str(owner) if _is_thread_ref(owner) else "<unavailable>"
    current_text = str(current) if _is_thread_ref(current) else "<unavailable>"
    return f"owner={owner_text};current={current_text}"


def _build(status, reason, owner, current, match, contract_reason, agrees, detail) -> dict:
    return {
        "status": status,
        "reason": reason,
        "detail": detail,
        "scope": SCOPE,
        "contract": CONTRACT,
        "owner_thread": owner if _is_thread_ref(owner) else None,
        "current_thread": current if _is_thread_ref(current) else None,
        "thread_reference": _thread_reference(owner, current),
        "owner_thread_match": match,
        "contract_reason": contract_reason,
        "contract_agrees": agrees,
        # Never favourable: a thread diagnostic admits nobody.
        "admission_granted": False,
        "authorization_granted": False,
    }


def owner_thread_summary(admission) -> dict:
    """Local diagnostic of the owner-thread binding of a documentary Admission.

    The versioned predicate is executed when it is available, and its outcome
    is cross-checked against an independent comparison of the thread
    references.  Any disagreement, refusal, missing reference or unexpected
    error yields a non-favourable summary; only an evaluated match with a
    non-refusing contract yields ``THREAD_CONCORDANT``, which still grants no
    admission and no authorization.

    ``contract_agrees`` records whether the contract outcome (pass or refuse)
    agrees with the independent comparison; agreement never upgrades a
    discordance, a refusal or a missing reference into concordant evidence.
    """
    try:
        current = threading.get_ident()
    except Exception as exc:  # pragma: no cover - threading is always present
        return _build(THREAD_UNAVAILABLE, REASON_REFERENCE_UNAVAILABLE, _MISSING, None,
                      None, None, None,
                      f"threading.get_ident unavailable: {type(exc).__name__}: {exc}")

    reference_error = None
    try:
        owner = _MISSING if admission is None else getattr(admission, "owner_thread", _MISSING)
        method = None if admission is None else getattr(admission, "assert_owner_thread", None)
        method = method if callable(method) else None
    except Exception as exc:
        owner, method = _MISSING, None
        reference_error = f"reading the admission raised {type(exc).__name__}: {exc}"

    def unavailable(detail):
        return _build(THREAD_UNAVAILABLE, REASON_REFERENCE_UNAVAILABLE, owner, current,
                      None, None, None, detail)

    if reference_error is not None:
        return unavailable(reference_error)
    if admission is None:
        return unavailable("admission is None")
    if owner is _MISSING:
        return unavailable("owner_thread reference is absent from the admission")
    if not _is_thread_ref(owner):
        return unavailable(f"owner_thread reference unavailable: {owner!r} is not a thread id")
    if method is None:
        return unavailable("assert_owner_thread is not callable on this admission")

    contract_reason = None
    try:
        method()
        contract_pass = True
    except Refusal as exc:
        contract_reason, contract_pass = str(exc), False
    except Exception as exc:
        return unavailable(f"assert_owner_thread raised {type(exc).__name__}: {exc}")

    match = owner == current
    agrees = contract_pass is match

    if match and contract_pass:
        return _build(THREAD_CONCORDANT, REASON_CONCORDANT, owner, current, True,
                      contract_reason, agrees,
                      "thread identity only; no admission and no authorization granted")
    if not match:
        detail = ("assert_owner_thread returned without refusing although the thread "
                  "differs from owner_thread" if contract_pass else None)
        reason = contract_reason or REASON_DISCORDANT
        return _build(THREAD_DISCORDANT, reason, owner, current, False,
                      contract_reason, agrees, detail)
    return _build(THREAD_ASSERTION_REFUSED, contract_reason or REASON_DISCORDANT, owner,
                  current, True, contract_reason, agrees,
                  "ident equals owner_thread yet assert_owner_thread refused; "
                  "never reported as concordant")


def is_concordant(summary: dict) -> bool:
    """True only for an evaluated, contract-agreed owner-thread match."""
    return summary["status"] == THREAD_CONCORDANT


def grants_admission(summary: dict) -> bool:
    """Always False: this diagnostic is not an admission nor an authorization."""
    return bool(summary["admission_granted"] or summary["authorization_granted"])


def to_json(summary: dict) -> str:
    """Deterministic, machine-readable rendering of a summary."""
    return canonical(summary)


def fictional_admission(owner_thread, **overrides):
    """Real ``Admission`` instance filled with fictional, non-functional fields.

    Only ``owner_thread`` and the contract method are meaningful here: no
    authority, no grant, no store and no Git memory are enrolled, so the
    fixture cannot admit, bind or run anything.
    """
    from jarvis.document_bundle_fixture import Admission

    fields = dict(
        resolve=None,
        authority=None,
        grant=None,
        sources=(),
        origin=(),
        store=None,
        memory=None,
        selected_task="f" * 64,
        expected_owner="fixture-owner",
        objective_version=1,
        owner_thread=owner_thread,
        profile_gate=None,
        compatibility=None,
    )
    fields.update(overrides)
    return Admission(**fields)


def demo() -> list:
    """Three fictional outcomes: concordant, discordant and unavailable."""
    return [
        owner_thread_summary(fictional_admission(threading.get_ident())),
        owner_thread_summary(fictional_admission(-1)),
        owner_thread_summary(fictional_admission(None)),
    ]


def main(argv=None) -> int:
    for summary in demo():
        print(to_json(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
