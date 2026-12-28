"""State projection for the learning_probe.step(path, phase) contract.

DEV candidate only, isolated and offline. This module never imports or runs
learning_probe, chat, skills_runtime or any subprocess: it only projects a
static, synthetic fixture set onto the two phases that step() actually
handles in the versioned source (deploy/conversation/learning_probe.py):

    def step(path, phase):
        ...
        for name, f in CASES.items():
            if phase == "train":
                ...  # learn + refused control, prints {family: [tid, program]}
            else:
                ...  # unseen points + retirement; revokes only when phase == "use"
        if phase == "use":
            chat.admin("revoke")
        print(json.dumps(results))

The projection keeps three notions strictly separate:
* the phase *selected* by the caller (which may be unknown);
* the *observed status* of each known phase, derived from the fixtures only
  (``complete`` / ``incomplete`` / ``not_observed``);
* completion, which is true only for a known, selected phase whose fixture is
  actually observed and valid. An unknown or never-observed phase is never
  reported complete.

Fixture contract accepted (in-memory data only, never executed):
* a mapping ``{phase_name: body}`` or a list of wrappers carrying ``"phase"``;
* a wrapper ``{"phase", "rc", "stdout", "payload", "observed"}`` where
  ``stdout`` is the raw JSON text printed by step() (or by the phase-receipt
  candidate), ``payload`` the already parsed object, ``rc`` the process
  return code (default 0) and ``observed`` a boolean (default true);
* or a raw step() stdout object directly: train maps each family of CASES to
  ``[lesson_tid, program]``; use prints ``{}``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping

SCHEMA = "jarvis.probe-step-phase-projection/1"

# Phases handled by the versioned step() contract.
KNOWN_PHASES = ("train", "use")
# Families of the versioned CASES table in learning_probe.py.
FAMILIES = ("surface", "stock", "charge")
# Phase-receipt payload schema already used by the M02 candidate fixtures.
RECEIPT_SCHEMA = "jarvis.probe-phase-receipt/1"

STATUS_COMPLETE = "complete"
STATUS_INCOMPLETE = "incomplete"
STATUS_NOT_OBSERVED = "not_observed"
STATUS_UNKNOWN = "unknown"

def _normalise_entries(fixtures):
    """Yield (declared_phase, body) pairs in deterministic order."""
    if fixtures is None:
        return [], []
    errors = []
    if isinstance(fixtures, Mapping):
        entries = []
        for name in sorted(fixtures, key=lambda item: str(item)):
            entries.append((name, fixtures[name]))
        return entries, errors
    if isinstance(fixtures, (list, tuple)):
        entries = []
        for body in fixtures:
            if isinstance(body, Mapping):
                entries.append((body.get("phase"), body))
            else:
                errors.append("MALFORMED_FIXTURE")
                entries.append((None, body))
        return entries, errors
    return [(None, fixtures)], ["MALFORMED_FIXTURE_SET"]


def _has_any(body, keys):
    return isinstance(body, Mapping) and any(key in body for key in keys)


def _parse_payload(body):
    """Return (observed, rc, payload, payload_error)."""
    if not isinstance(body, Mapping):
        if isinstance(body, str):
            try:
                parsed = json.loads(body)
            except ValueError:
                return True, 0, None, "MALFORMED_PAYLOAD"
            if isinstance(parsed, dict):
                return True, 0, parsed, None
            return True, 0, None, "MALFORMED_PAYLOAD"
        return True, 0, None, "MALFORMED_PAYLOAD"

    observed = body.get("observed", True)
    if observed is not True:
        # Anything other than an explicit true observation is not an
        # observation at all; never guess completion from a partial fixture.
        return False, None, None, None

    rc = body.get("rc", body.get("returncode", 0))
    if isinstance(rc, bool) or not isinstance(rc, int):
        return True, None, None, "MALFORMED_RETURN_CODE"

    if "stdout" in body:
        raw = body.get("stdout")
        if isinstance(raw, Mapping):
            payload = dict(raw)
        elif isinstance(raw, str):
            try:
                payload = json.loads(raw)
            except ValueError:
                return True, rc, None, "MALFORMED_PAYLOAD"
        else:
            return True, rc, None, "MALFORMED_PAYLOAD"
    elif "payload" in body:
        payload = body.get("payload")
    elif _has_any(body, ("schema", "receipts")):
        payload = dict(body)
    else:
        # Mapping like {"train": {"surface": [tid, program], ...}} or a raw
        # use() stdout object {}.
        payload = dict(body)
    if not isinstance(payload, Mapping):
        return True, rc, None, "MALFORMED_PAYLOAD"
    return True, rc, dict(payload), None


def _validate_receipt_payload(name, payload):
    """Validate the phase-receipt fixture payload already used by M02."""
    errors = set()
    if payload.get("schema") != RECEIPT_SCHEMA:
        errors.add("UNKNOWN_SCHEMA")
    if "phase" in payload and payload.get("phase") != name:
        errors.add("PHASE_LABEL_MISMATCH")
    receipts = payload.get("receipts")
    if not isinstance(receipts, list) or not receipts:
        errors.add("RECEIPTS_INCOMPLETE")
        return errors
    families_seen = set()
    for receipt in receipts:
        if not isinstance(receipt, Mapping):
            errors.add("RECEIPTS_INCOMPLETE")
            continue
        if receipt.get("phase") != name:
            errors.add("PHASE_LABEL_MISMATCH")
        if receipt.get("model_calls") != 0:
            errors.add("MODEL_CALLS_NONZERO")
        family = receipt.get("family")
        if family in FAMILIES:
            families_seen.add(family)
        else:
            errors.add("FAMILY_UNEXPECTED")
    if families_seen != set(FAMILIES):
        errors.add("FAMILY_OMITTED")
    return errors


def _validate_raw_step_payload(name, payload):
    """Validate stdout shaped exactly like learning_probe.step()."""
    errors = set()
    if "phase" in payload and payload.get("phase") != name:
        errors.add("PHASE_LABEL_MISMATCH")
    if name == "train":
        # train builds results[family] = [tid, program] for every CASES entry.
        if set(payload) != set(FAMILIES):
            errors.add("FAMILY_OMITTED" if set(payload) < set(FAMILIES) else "FAMILY_UNEXPECTED")
        for family, value in payload.items():
            if family not in FAMILIES:
                continue
            if (
                not isinstance(value, (list, tuple))
                or len(value) != 2
                or not all(isinstance(part, str) and part for part in value)
            ):
                errors.add("MALFORMED_TRAIN_RESULT")
    else:
        # use() never fills results, so step() prints {}. Any JSON object is
        # accepted as an observed use phase, but never a non-object.
        if not isinstance(payload, Mapping):
            errors.add("MALFORMED_PAYLOAD")
    return errors


def _classify_observation(name, body):
    """Return (status, errors) for one fixture body attached to name."""
    if name not in KNOWN_PHASES:
        return STATUS_UNKNOWN, {"UNKNOWN_PHASE"}
    observed, rc, payload, parse_error = _parse_payload(body)
    if not observed:
        return STATUS_NOT_OBSERVED, set()
    errors = set()
    if parse_error:
        errors.add(parse_error)
    if rc is None:
        errors.add("MALFORMED_RETURN_CODE")
    elif rc != 0:
        errors.add("PHASE_RC_NONZERO")
    if payload is not None:
        if "phase" in payload and payload.get("phase") != name:
            errors.add("PHASE_LABEL_MISMATCH")
        if "schema" in payload or "receipts" in payload:
            errors.update(_validate_receipt_payload(name, payload))
        else:
            errors.update(_validate_raw_step_payload(name, payload))
    elif not errors:
        errors.add("MALFORMED_PAYLOAD")
    return (STATUS_INCOMPLETE if errors else STATUS_COMPLETE), errors


def project_step_state(fixtures, *, selected_phase):
    """Project static phase fixtures into a step-contract state view.

    ``fixtures`` is synthetic data only (never a callable, never a path); the
    caller owns any I/O. ``selected_phase`` is preserved verbatim and kept
    separate from the observed status. No probe code is imported or executed.
    """
    if callable(fixtures):
        raise TypeError("fixtures must be static data, not executable")
    if callable(selected_phase):
        raise TypeError("selected_phase must be a label, not executable")

    entries, errors = _normalise_entries(fixtures)
    errors = set(errors)
    by_phase = {}
    unknown_observed = set()
    duplicates = set()

    for declared, body in entries:
        # A list wrapper may declare its phase inside the body; a mapping key
        # is authoritative, but a conflicting body label must be caught.
        body_phase = body.get("phase") if isinstance(body, Mapping) else None
        if declared is None:
            declared = body_phase
        if declared is None:
            errors.add("MALFORMED_FIXTURE")
            continue
        if not isinstance(declared, str) or declared not in KNOWN_PHASES:
            unknown_observed.add(str(declared))
            errors.add("UNKNOWN_PHASE")
            continue
        if body_phase is not None and body_phase != declared:
            errors.add("PHASE_LABEL_MISMATCH")
            by_phase.setdefault(declared, []).append(
                (STATUS_INCOMPLETE, {"PHASE_LABEL_MISMATCH"})
            )
            continue
        by_phase.setdefault(declared, []).append(_classify_observation(declared, body))

    observed_status = {}
    phase_errors = {}
    unknown_names = set(unknown_observed)
    if not isinstance(selected_phase, str) or selected_phase not in KNOWN_PHASES:
        unknown_names.add(str(selected_phase))
        errors.add("UNKNOWN_PHASE")

    for phase in KNOWN_PHASES:
        observed = by_phase.get(phase, [])
        if not observed:
            observed_status[phase] = STATUS_NOT_OBSERVED
            phase_errors[phase] = []
            continue
        if len(observed) > 1:
            errors.add("DUPLICATE_PHASE_OBSERVATION")
            observed_status[phase] = STATUS_INCOMPLETE
            phase_errors[phase] = sorted({"DUPLICATE_PHASE_OBSERVATION"})
            continue
        status, errs = observed[0]
        observed_status[phase] = status
        phase_errors[phase] = sorted(errs)
        errors.update(errs)

    selected_known = isinstance(selected_phase, str) and selected_phase in KNOWN_PHASES
    if selected_known:
        selected_observed_status = observed_status[selected_phase]
    else:
        selected_observed_status = STATUS_UNKNOWN
    selected_complete = bool(
        selected_known and selected_observed_status == STATUS_COMPLETE
    )

    phases = {}
    for phase in KNOWN_PHASES:
        phases[phase] = {
            "phase": phase,
            "observed": observed_status[phase] != STATUS_NOT_OBSERVED,
            "observed_status": observed_status[phase],
            "complete": observed_status[phase] == STATUS_COMPLETE,
            "errors": phase_errors[phase],
        }

    return {
        "schema": SCHEMA,
        "selected_phase": selected_phase,
        "selected_known": selected_known,
        "selected_observed_status": selected_observed_status,
        "selected_complete": selected_complete,
        "observed_status": dict(observed_status),
        "phases": phases,
        "complete_phases": [
            phase for phase in KNOWN_PHASES if observed_status[phase] == STATUS_COMPLETE
        ],
        "not_observed_phases": [
            phase for phase in KNOWN_PHASES if observed_status[phase] == STATUS_NOT_OBSERVED
        ],
        "unknown_phases": sorted(unknown_names),
        "errors": sorted(errors),
        "probe_executed": False,
    }


def step_contract_concordance(source):
    """Read-only textual concordance with versioned learning_probe.py.

    Confirms the labels projected above still match the actual step() source
    without importing or executing it.
    """
    if not isinstance(source, str):
        return {
            "step_signature": False,
            "train_phase": False,
            "use_phase": False,
            "use_revoke": False,
            "stdout_json": False,
            "families": False,
        }
    return {
        "step_signature": "def step(path, phase):" in source,
        "train_phase": 'if phase == "train":' in source,
        "use_phase": 'if phase == "use":' in source,
        "use_revoke": 'chat.admin("revoke")' in source,
        "stdout_json": "print(json.dumps(results))" in source,
        "families": all('"{}": lambda'.format(name) in source for name in FAMILIES),
    }
