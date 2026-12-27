"""Candidate telemetry contract for learning_probe periodic()/step() phase receipts.

DEV candidate only, isolated and offline: this module never runs chat,
learning_probe or any subprocess itself, never touches the conversation home
and opens no socket. It consumes the phase outputs that periodic() already
captures (train then use) and derives the report counters from the
observations instead of the final hard-coded counters of the periodic report.

Contract mirrored from deploy/conversation/learning_probe.py:
* every declared family is observed once in the train phase and once in the
  use phase, identified explicitly per family in ``per_family``;
* the lesson tid and the program digest learned in train are carried into use
  (program continuity proof), and every unseen point repeats both;
* each turn receipt asserts ``model_calls == 0`` (native arithmetic identity);
* the train negative control ("Aucun changement") and the use retirement proof
  ("retiree" then "absente") are the negative observations;
* anything less than the complete observation set yields ``incomplete`` —
  never ``pass`` — matching the probe report vocabulary.
"""

from __future__ import annotations

import json

PHASES = ("train", "use")
FAMILIES = ("surface", "stock", "charge")
UNSEEN_POINTS = ((5, 7), (-8, 9), (11, -3))
NEGATIVE_KINDS = ("control", "retirement")

SCHEMA = "jarvis.probe-phase-receipt/1"
PASS = "pass"
INCOMPLETE = "incomplete"

RECEIPT_FIELDS = frozenset(
    {
        "receipt_id",
        "phase",
        "family",
        "epoch",
        "build",
        "seq",
        "lesson_tid",
        "program",
        "model_calls",
        "control",
        "points",
        "retirement",
    }
)
POINT_FIELDS = frozenset({"x", "y", "tid", "lesson", "program", "model_calls"})


def train_receipt(
    family,
    *,
    epoch,
    build,
    lesson_tid,
    program,
    control_tid,
    seq=0,
    receipt_id=None,
):
    """One train-phase receipt: learned lesson plus its refused control turn."""
    return {
        "receipt_id": receipt_id or "train:{}:{}".format(family, lesson_tid),
        "phase": "train",
        "family": family,
        "epoch": epoch,
        "build": build,
        "seq": seq,
        "lesson_tid": lesson_tid,
        "program": program,
        "model_calls": 0,
        "control": {"tid": control_tid, "outcome": "refused", "model_calls": 0},
        "points": [],
        "retirement": None,
    }


def use_receipt(
    family,
    *,
    epoch,
    build,
    lesson_tid,
    program,
    points,
    retirement_tid,
    seq=0,
    receipt_id=None,
    absent_verified=True,
):
    """One use-phase receipt: unseen points, retirement and absence proof."""
    return {
        "receipt_id": receipt_id or "use:{}:{}".format(family, lesson_tid),
        "phase": "use",
        "family": family,
        "epoch": epoch,
        "build": build,
        "seq": seq,
        "lesson_tid": lesson_tid,
        "program": program,
        "model_calls": 0,
        "control": None,
        "points": [
            {
                "x": x,
                "y": y,
                "tid": tid,
                "lesson": lesson_tid,
                "program": program,
                "model_calls": 0,
            }
            for x, y, tid in points
        ],
        "retirement": {
            "tid": retirement_tid,
            "retired": True,
            "absent_verified": bool(absent_verified),
            "model_calls": 0,
        },
    }


def phase_stdout(phase, receipts, *, epoch, build):
    """Serialize a phase payload the way step() would print it on stdout."""
    if phase not in PHASES:
        raise ValueError("unknown phase")
    return json.dumps(
        {
            "schema": SCHEMA,
            "phase": phase,
            "epoch": epoch,
            "build": build,
            "receipts": [dict(r) for r in receipts],
        },
        sort_keys=True,
    )


def run_phases(runner, *, families=FAMILIES, epoch, build):
    """Mirror periodic()'s train -> use loop; the runner owns the subprocess.

    ``runner(phase, carry)`` returns ``(rc, stdout)`` exactly as a
    subprocess.run result would be observed. The parsed train stdout becomes
    the carry for the use phase, like ``values = json.loads(proc.stdout)``.
    """
    carry = {}
    outputs = []
    for phase in PHASES:
        rc, stdout = runner(phase, carry)
        outputs.append({"phase": phase, "rc": rc, "stdout": stdout})
        if rc == 0:
            try:
                parsed = json.loads(stdout or "")
            except ValueError:
                parsed = None
            carry = parsed if isinstance(parsed, dict) else {}
    return evaluate_phase_receipts(
        outputs, families=families, epoch=epoch, build=build
    )


def evaluate_phase_receipts(phase_outputs, *, families=FAMILIES, epoch, build):
    """Qualify captured phase outputs; counters are derived, never constant."""
    families = tuple(families)
    errors = set()
    observed = {"train": {}, "use": {}}
    seqs = {"train": [], "use": []}
    identity = {}
    seen_receipt_ids = set()
    train_tids = set()
    use_tids = set()
    observation_tids = set()
    unseen_keys = set()
    negative_keys = set()

    outputs = list(phase_outputs)
    if [o.get("phase") for o in outputs] != list(PHASES):
        errors.add("PHASE_ORDER")

    for index, out in enumerate(outputs):
        expected = PHASES[index] if index < len(PHASES) else None
        phase = out.get("phase")
        if expected is None or phase != expected:
            errors.add("PHASE_ORDER")
            continue
        if out.get("rc") != 0:
            errors.add("PHASE_RC_NONZERO")
            continue
        try:
            payload = json.loads(out.get("stdout") or "")
        except ValueError:
            payload = None
        if (
            not isinstance(payload, dict)
            or payload.get("schema") != SCHEMA
            or payload.get("phase") != phase
        ):
            errors.add("PHASE_OUTPUT_MALFORMED")
            continue
        if payload.get("epoch") != epoch:
            errors.add("EPOCH_MISMATCH")
        if payload.get("build") != build:
            errors.add("BUILD_MISMATCH")
        identity[phase] = (payload.get("epoch"), payload.get("build"))
        receipts = payload.get("receipts")
        if not isinstance(receipts, list):
            errors.add("PHASE_INCOMPLETE")
            continue

        for receipt in receipts:
            if not isinstance(receipt, dict) or not RECEIPT_FIELDS <= set(receipt):
                errors.add("PHASE_INCOMPLETE")
                continue
            family = receipt["family"]
            if family not in families:
                errors.add("FAMILY_UNEXPECTED")
                continue
            if receipt["phase"] != phase:
                errors.add("PHASE_ORDER")
                continue
            if receipt["epoch"] != payload.get("epoch"):
                errors.add("EPOCH_MISMATCH")
            if receipt["build"] != payload.get("build"):
                errors.add("BUILD_MISMATCH")
            if receipt["epoch"] != epoch:
                errors.add("EPOCH_MISMATCH")
            if receipt["build"] != build:
                errors.add("BUILD_MISMATCH")
            if receipt["model_calls"] != 0:
                errors.add("MODEL_CALLS_NONZERO")
            if not isinstance(receipt["seq"], int):
                errors.add("PHASE_INCOMPLETE")
                continue
            if receipt["receipt_id"] in seen_receipt_ids:
                errors.add("DUPLICATE_RECEIPT")
            seen_receipt_ids.add(receipt["receipt_id"])
            if family in observed[phase]:
                errors.add("DUPLICATE_RECEIPT")
            else:
                observed[phase][family] = receipt
                seqs[phase].append(receipt["seq"])

            if phase == "train":
                if receipt["points"] or receipt["retirement"] is not None:
                    errors.add("PHASE_INCOMPLETE")
                if receipt["lesson_tid"] in train_tids:
                    errors.add("DUPLICATE_RECEIPT")
                train_tids.add(receipt["lesson_tid"])
                control = receipt["control"]
                if (
                    not isinstance(control, dict)
                    or control.get("outcome") != "refused"
                    or control.get("model_calls", 1) != 0
                    or not control.get("tid")
                ):
                    errors.add("NEGATIVE_CONTROL_INVALID")
                else:
                    if control["tid"] in observation_tids:
                        errors.add("DOUBLE_COUNTING")
                    observation_tids.add(control["tid"])
                    negative_keys.add(("train", family, "control"))
            else:
                if receipt["control"] is not None:
                    errors.add("PHASE_INCOMPLETE")
                if receipt["lesson_tid"] in use_tids:
                    errors.add("DUPLICATE_RECEIPT")
                use_tids.add(receipt["lesson_tid"])
                points = receipt["points"]
                if not isinstance(points, list):
                    errors.add("PHASE_INCOMPLETE")
                    points = []
                seen_xy = []
                for point in points:
                    if not isinstance(point, dict) or not POINT_FIELDS <= set(point):
                        errors.add("PHASE_INCOMPLETE")
                        continue
                    if point["model_calls"] != 0:
                        errors.add("MODEL_CALLS_NONZERO")
                    if point["lesson"] != receipt["lesson_tid"]:
                        errors.add("LESSON_TID_MISMATCH")
                    if point["program"] != receipt["program"]:
                        errors.add("DIGEST_MISMATCH")
                    xy = (point["x"], point["y"])
                    if xy in seen_xy:
                        errors.add("DOUBLE_COUNTING")
                    seen_xy.append(xy)
                    if point["tid"] in observation_tids:
                        errors.add("DOUBLE_COUNTING")
                    observation_tids.add(point["tid"])
                    unseen_keys.add(("use", family, xy))
                if len(seen_xy) != len(UNSEEN_POINTS) or set(seen_xy) != set(
                    UNSEEN_POINTS
                ):
                    errors.add("COVERAGE_MISMATCH")
                retirement = receipt["retirement"]
                if (
                    not isinstance(retirement, dict)
                    or retirement.get("retired") is not True
                    or retirement.get("absent_verified") is not True
                    or retirement.get("model_calls", 1) != 0
                    or not retirement.get("tid")
                ):
                    errors.add("RETIREMENT_UNPROVEN")
                else:
                    if retirement["tid"] in observation_tids:
                        errors.add("DOUBLE_COUNTING")
                    observation_tids.add(retirement["tid"])
                    negative_keys.add(("use", family, "retirement"))

        for family in families:
            if family not in observed[phase]:
                errors.add("FAMILY_OMITTED")

    identities = set(identity.values())
    if len(identities) > 1:
        if len({pair[0] for pair in identities}) > 1:
            errors.add("EPOCH_CHANGED")
        if len({pair[1] for pair in identities}) > 1:
            errors.add("BUILD_CHANGED")
    if seqs["train"] and seqs["use"] and max(seqs["train"]) >= min(seqs["use"]):
        errors.add("PHASE_ORDER")

    per_family = {}
    for family in families:
        trained = observed["train"].get(family)
        used = observed["use"].get(family)
        if trained and used:
            if trained["lesson_tid"] != used["lesson_tid"]:
                errors.add("LESSON_TID_MISMATCH")
            if trained["program"] != used["program"]:
                errors.add("DIGEST_MISMATCH")
        continuity = bool(
            trained
            and used
            and trained["lesson_tid"] == used["lesson_tid"]
            and trained["program"] == used["program"]
        )
        per_family[family] = {
            "train": trained is not None,
            "use": used is not None,
            "lesson_tid": (trained or used or {}).get("lesson_tid"),
            "program": (trained or used or {}).get("program"),
            "continuity": continuity,
        }

    unseen = len(unseen_keys)
    negative = len(negative_keys)
    expected_unseen = len(families) * len(UNSEEN_POINTS)
    expected_negative = len(families) * len(NEGATIVE_KINDS)
    if unseen != expected_unseen:
        errors.add("COVERAGE_MISMATCH")
    if negative != expected_negative:
        errors.add("COVERAGE_MISMATCH")

    return {
        "schema": SCHEMA,
        "result": PASS if not errors else INCOMPLETE,
        "errors": sorted(errors),
        "phases": [o.get("phase") for o in outputs],
        "families": list(families),
        "per_family": per_family,
        "unseen": unseen,
        "negative": negative,
        "expected_unseen": expected_unseen,
        "expected_negative": expected_negative,
        "continuity": all(row["continuity"] for row in per_family.values())
        if families
        else False,
        "epoch": epoch,
        "build": build,
    }


def probe_source_concordance(source):
    """Read-only textual concordance against learning_probe.py source.

    Checks that the candidate constants still match the versioned interface:
    the three CASES families and the three unseen points used by step().
    """
    needle_unseen = "=".join(("unseen", "9"))
    needle_negative = "=".join(("negative", "6"))
    return {
        "families": all('"{}"'.format(name) in source for name in FAMILIES),
        "unseen_points": all(str(point) in source for point in UNSEEN_POINTS),
        "phases": all('"{}"'.format(phase) in source for phase in PHASES),
        "hardcoded_counters": needle_unseen in source and needle_negative in source,
    }
