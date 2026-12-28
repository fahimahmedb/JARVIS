"""Candidate lease-age display for the cockpit, compatible with _lease_text.

M05 · OWNER-20261227-F · scope DEV_CANDIDATE_ONLY.

Mission: display the age of a reservation (lease) in the cockpit. The
formatter presents the observed duration and its unit deterministically from
the two injected timestamps only (``task["lease_until"]`` and ``read_at``):

* a lease that ended at or before the attested read shows its exact age with
  one explicit unit (``s`` / ``min`` / ``h`` / ``j``);
* a missing, invalid or future timestamp stays explicitly unavailable -- never
  an invented "recently active" mission;
* no wall clock, no network, no cockpit/store access: this module only ever
  sees values handed to it.

Call contract is the one of ``jarvis.dashboard._lease_text(task, read_at)``;
its refusal vocabulary is reused verbatim so the candidate is a drop-in
extension, not an incompatible API. ``jarvis.dashboard`` is intentionally not
imported so the candidate stays isolated and executable on its own.
"""
from __future__ import annotations

import argparse
import math
import sys
from datetime import datetime, timezone

# Contract strings reused verbatim from jarvis.dashboard._lease_text.
AUCUN_BAIL = "aucun bail enregistré"
UNKNOWN_ECHEANCE = "UNKNOWN (échéance absente ou invalide)"
UNKNOWN_LECTURE = "UNKNOWN (lecture non attestée)"
STATE_EXPIRE = "expiré à la lecture"
STATE_NON_ECHU = "non échu à la lecture"

# Candidate-specific messages: the age is explicitly unavailable instead of
# being inferred from a missing or future date.
AGE_FUTURE = "ancienneté indisponible (échéance future à la lecture)"
AGE_UNKNOWN = "ancienneté indisponible"


def _utc_timestamp(value):
    """Format an epoch timestamp without coercing untrusted values.

    Same contract as ``jarvis.dashboard._utc_timestamp`` (copied verbatim so
    this candidate imports in isolation; parity is asserted by the test-suite).
    """
    if type(value) not in (int, float) or value < 0:
        return None
    try:
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    except (ValueError, OverflowError, OSError):
        return None


def _format_duration(seconds):
    """Deterministic duration with an explicit unit from an injected delta.

    The unit is chosen by fixed thresholds, the value is the floor of the
    whole units: same input -> same text, no locale, no rounding drift.
    Returns ``None`` when the delta is unusable (negative, non-finite, wrong
    type): the caller must then keep the age explicitly unavailable.
    """
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0:
        return None
    total = int(seconds)  # non-negative: floor, so never drifts upward
    if total < 60:
        return f"{total} s"
    if total < 3600:
        return f"{total // 60} min"
    if total < 86400:
        return f"{total // 3600} h"
    return f"{total // 86400} j"


def lease_age_text(task, read_at):
    """Display the observed age of a lease; call contract of _lease_text.

    ``(task, read_at) -> str``. Every timestamp is injected by the caller;
    nothing is read from a clock, so the output is deterministic.
    """
    deadline = task.get("lease_until")
    if deadline is None and task.get("status") != "LEASED":
        return AUCUN_BAIL
    stamp = _utc_timestamp(deadline)
    if stamp is None:
        return UNKNOWN_ECHEANCE
    if _utc_timestamp(read_at) is None:
        return f"{stamp} · {UNKNOWN_LECTURE}"
    if deadline > read_at:
        # Future deadline at read time: the lease was not due yet, so its age
        # cannot be observed. State it; never fabricate a recent active lease.
        return f"{stamp} · {STATE_NON_ECHU} · {AGE_FUTURE}"
    age_text = _format_duration(read_at - deadline)
    if age_text is None:
        return f"{stamp} · {STATE_EXPIRE} · {AGE_UNKNOWN}"
    return f"{stamp} · {STATE_EXPIRE} · il y a {age_text}"


def main(argv=None):
    """Executable demo: both epochs must be injected, never read from a clock."""
    parser = argparse.ArgumentParser(
        description="Format a lease age from injected timestamps "
                    "(no clock, no cockpit access).")
    parser.add_argument("lease_until",
                        help="epoch seconds of the lease deadline, or 'none'")
    parser.add_argument("read_at",
                        help="epoch seconds of the attested read, or 'none'")
    parser.add_argument("--status", default="LEASED",
                        help="recorded task status (default: LEASED)")
    args = parser.parse_args(argv)

    def epoch(raw):
        if raw.lower() == "none":
            return None
        try:
            return float(raw)
        except ValueError:
            return raw  # invalid input stays invalid: shown as unavailable

    task = {"status": args.status, "lease_until": epoch(args.lease_until)}
    print(lease_age_text(task, epoch(args.read_at)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
