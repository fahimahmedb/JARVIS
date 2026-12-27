"""V27-M01 F01 roadmap-gap probe (DEV candidate, M01).

Bounded, deterministic probe for ``PRODUCT:F01`` ("Mandat, rôles, skills,
contexte projet" -- canonical-SHA profiles, drift detection, no secrets).
The probe consumes caller-supplied bounded evidence records and produces a
dossier output recording F01 gap evidence, or fails closed with a stable
rejection reason.

Acceptance mapping (SFD V27-AI-M01-F01-GAP-PROBE):

* **"Record F01 gap evidence in dossier output"** -- an accepted probe emits
  ``gap_evidence`` and a ``dossier`` block (criterion, verdict, gaps, evidence
  refs) bound to ``probe_sha256``.
* **"Verify F01 probe exits with rc=0"** -- :func:`main` returns ``0`` only
  when the dossier is accepted, contains F01 evidence and has no external
  effects.
* **"Reject probe when F01 evidence is missing"** -- ``MISSING_F01_EVIDENCE``
  when no valid evidence record is anchored to ``PRODUCT:F01``.
* **"Reject probe when output contains external effects"** --
  ``EXTERNAL_EFFECTS`` when the input declares/embeds external effects or
  when the produced dossier is detected to contain any.

Hard boundaries (DEV_CANDIDATE_ONLY):

* Pure stdlib-first Python, deterministic, no network, no subprocess, no
  filesystem write, no production mutation, no secrets. Evidence is supplied
  by the caller; the CLI only reads ``--input`` (default stdin) and writes
  canonical JSON to stdout.
* Bounded input: at most 32 evidence records, bounded field lengths and a
  64 KiB total canonical input budget.
* Not a product qualification: this probe records bounded local gap evidence
  only and never claims F01 or JARVIS is qualified.
"""
from __future__ import annotations

import argparse
from collections.abc import Mapping
import hashlib
import json
import re
import sys
from typing import Any

SCHEMA = "jarvis.m01.f01_gap_probe/1"
CRITERION_ID = "PRODUCT:F01"
SOURCE_REFS = (CRITERION_ID,)
SCOPE = "bounded local F01 gap evidence probe; not product qualification"

MAX_EVIDENCE = 32
MAX_FIELD_CHARS = 1024
MAX_FINDING_CHARS = 2048
MAX_TOTAL_BYTES = 64 * 1024
MAX_DETAIL_CHARS = 300

ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")

STATUS_ACCEPTED = "ACCEPTED"
STATUS_REJECTED = "REJECTED"
VERDICT_GAP_RECORDED = "GAP_RECORDED"
VERDICT_NO_GAP_OBSERVED = "NO_GAP_OBSERVED"

REASON_INVALID_JSON = "INVALID_JSON"
REASON_INPUT_UNREADABLE = "INPUT_UNREADABLE"
REASON_INVALID_INPUT = "INVALID_INPUT"
REASON_INVALID_CRITERION = "INVALID_CRITERION"
REASON_MISSING_F01_EVIDENCE = "MISSING_F01_EVIDENCE"
REASON_INVALID_EVIDENCE = "INVALID_EVIDENCE"
REASON_DUPLICATE_EVIDENCE_ID = "DUPLICATE_EVIDENCE_ID"
REASON_LIMIT_EXCEEDED = "LIMIT_EXCEEDED"
REASON_EXTERNAL_EFFECTS = "EXTERNAL_EFFECTS"

INPUT_KEYS = frozenset({"criterion_id", "evidence", "external_effects"})
EVIDENCE_KEYS = frozenset({"id", "ref", "source", "sha256", "finding", "gap"})

# Keys whose truthy value declares an external effect. Only structured keys are
# inspected; free-text findings are never treated as effects.
EXTERNAL_EFFECT_KEYS = frozenset(
    {
        "external_effects",
        "external_effect",
        "side_effects",
        "side_effect",
        "network",
        "network_calls",
        "subprocess",
        "subprocess_calls",
        "filesystem_writes",
        "writes",
        "production_mutation",
        "deploy",
        "push",
        "secrets",
    }
)
ALLOWED_EFFECT_KEY = "external_effects"  # must be an explicitly empty list


class ProbeInputError(ValueError):
    """Typed refusal carrying a stable rejection reason."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def canonical(value: Any) -> str:
    """Canonical JSON (sorted keys, compact, no NaN)."""
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


def digest(data: bytes) -> str:
    """SHA-256 hex digest."""
    return hashlib.sha256(data).hexdigest()


def _is_f01_ref(ref: str) -> bool:
    return ref == CRITERION_ID or ref.startswith(CRITERION_ID + ":") or ref.startswith(CRITERION_ID + "/")


def _is_truthy_effect(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, (str, bytes)):
        return len(value) > 0
    if isinstance(value, (list, tuple, set)):
        return len(value) > 0
    if isinstance(value, Mapping):
        return len(value) > 0
    return value is not None


def detect_external_effects(value: Any, path: str = "$") -> list[str]:
    """Return sorted bounded paths of structured external-effect declarations."""
    found: list[str] = []

    def _walk(node: Any, where: str) -> None:
        if len(found) >= 16:
            return
        if isinstance(node, Mapping):
            for key in sorted(node, key=str):
                child = node[key]
                child_path = f"{where}.{key}"
                if (
                    key in EXTERNAL_EFFECT_KEYS
                    and key != ALLOWED_EFFECT_KEY
                    and _is_truthy_effect(child)
                ):
                    found.append(child_path[:MAX_DETAIL_CHARS])
                elif key == ALLOWED_EFFECT_KEY and _is_truthy_effect(child):
                    found.append(child_path[:MAX_DETAIL_CHARS])
                else:
                    _walk(child, child_path)
        elif isinstance(node, list):
            for index, child in enumerate(node[:MAX_EVIDENCE]):
                _walk(child, f"{where}[{index}]")

    _walk(value, path)
    return sorted(set(found))[:16]


def _bounded_str(value: Any, field: str, max_chars: int, reason: str) -> str:
    if not isinstance(value, str):
        raise ProbeInputError(reason, f"{field} must be a string")
    if not value.strip():
        raise ProbeInputError(reason, f"{field} must not be blank")
    if len(value) > max_chars:
        raise ProbeInputError(reason, f"{field} exceeds {max_chars} characters")
    return value


def _validate_evidence_index(index: int, raw: Any) -> dict:
    if not isinstance(raw, Mapping):
        raise ProbeInputError(REASON_INVALID_EVIDENCE, f"evidence[{index}] must be an object")
    keys = set(raw)
    unknown = sorted(str(k) for k in keys - EVIDENCE_KEYS)
    if unknown:
        raise ProbeInputError(
            REASON_INVALID_EVIDENCE,
            f"evidence[{index}] has unknown keys: {', '.join(unknown)[:120]}",
        )
    missing = sorted(EVIDENCE_KEYS - keys)
    if missing:
        raise ProbeInputError(
            REASON_INVALID_EVIDENCE,
            f"evidence[{index}] missing keys: {', '.join(missing)}",
        )
    item_id = _bounded_str(raw["id"], f"evidence[{index}].id", 64, REASON_INVALID_EVIDENCE)
    if not ID_RE.fullmatch(item_id):
        raise ProbeInputError(REASON_INVALID_EVIDENCE, f"evidence[{index}].id is not a valid id")
    ref = _bounded_str(raw["ref"], f"evidence[{index}].ref", 120, REASON_INVALID_EVIDENCE)
    source = _bounded_str(raw["source"], f"evidence[{index}].source", 256, REASON_INVALID_EVIDENCE)
    sha256 = _bounded_str(raw["sha256"], f"evidence[{index}].sha256", 64, REASON_INVALID_EVIDENCE)
    if not SHA256_RE.fullmatch(sha256):
        raise ProbeInputError(
            REASON_INVALID_EVIDENCE, f"evidence[{index}].sha256 must be 64 lowercase hex chars"
        )
    finding = _bounded_str(
        raw["finding"], f"evidence[{index}].finding", MAX_FINDING_CHARS, REASON_INVALID_EVIDENCE
    )
    gap = raw["gap"]
    if not isinstance(gap, bool):
        raise ProbeInputError(REASON_INVALID_EVIDENCE, f"evidence[{index}].gap must be a bool")
    return {
        "id": item_id,
        "ref": ref,
        "source": source,
        "sha256": sha256,
        "finding": finding,
        "gap": gap,
    }


def validate_dossier(dossier: Any) -> None:
    """Validate a produced dossier; any external effect rejects it."""
    if not isinstance(dossier, Mapping):
        raise ProbeInputError(REASON_INVALID_INPUT, "dossier must be an object")
    effects = detect_external_effects(dossier)
    if effects:
        raise ProbeInputError(
            REASON_EXTERNAL_EFFECTS, f"dossier contains external effects: {', '.join(effects)}"
        )
    declared = dossier.get("external_effects")
    if not isinstance(declared, list) or declared:
        raise ProbeInputError(REASON_EXTERNAL_EFFECTS, "dossier external_effects must be empty")
    encoded = canonical(dossier).encode("utf-8")
    if len(encoded) > MAX_TOTAL_BYTES:
        raise ProbeInputError(REASON_LIMIT_EXCEEDED, "dossier exceeds bounded size")


def _rejected(reason: str, detail: str, detected: list[str] | None = None) -> dict:
    payload = {
        "schema": SCHEMA,
        "criterion_id": CRITERION_ID,
        "source_refs": list(SOURCE_REFS),
        "scope": SCOPE,
        "status": STATUS_REJECTED,
        "reason": reason,
        "detail": detail[:MAX_DETAIL_CHARS],
        "verdict": None,
        "evidence_count": 0,
        "gap_count": 0,
        "gap_evidence": [],
        "dossier": {
            "criterion_id": CRITERION_ID,
            "verdict": None,
            "gap_evidence_recorded": False,
            "gaps": [],
            "evidence_refs": [],
        },
        "external_effects": [],
        "detected_external_effects": list(detected or [])[:16],
        "bounds": {
            "max_evidence": MAX_EVIDENCE,
            "max_field_chars": MAX_FIELD_CHARS,
            "max_finding_chars": MAX_FINDING_CHARS,
            "max_total_bytes": MAX_TOTAL_BYTES,
        },
    }
    payload["probe_sha256"] = digest(canonical(payload).encode("utf-8"))
    return payload


def probe_f01_gap(raw_input: Any) -> dict:
    """Run the bounded F01 gap probe on caller-supplied evidence."""
    detected: list[str] = []
    try:
        # 1. External effects anywhere in structured input are rejected first.
        detected = detect_external_effects(raw_input)
        if detected:
            raise ProbeInputError(
                REASON_EXTERNAL_EFFECTS,
                f"input contains external effects: {', '.join(detected)}",
            )
        if not isinstance(raw_input, Mapping):
            raise ProbeInputError(REASON_INVALID_INPUT, "input must be an object")
        raw_encoded = canonical(raw_input).encode("utf-8")
        if len(raw_encoded) > MAX_TOTAL_BYTES:
            raise ProbeInputError(
                REASON_LIMIT_EXCEEDED, f"input exceeds {MAX_TOTAL_BYTES} bytes"
            )
        unknown = sorted(str(k) for k in set(raw_input) - INPUT_KEYS)
        if unknown:
            raise ProbeInputError(
                REASON_INVALID_INPUT, f"unknown input keys: {', '.join(unknown)[:120]}"
            )
        criterion = raw_input.get("criterion_id")
        if criterion != CRITERION_ID:
            raise ProbeInputError(
                REASON_INVALID_CRITERION,
                f"criterion_id must be {CRITERION_ID}",
            )
        evidence = raw_input.get("evidence")
        if not isinstance(evidence, list):
            raise ProbeInputError(REASON_INVALID_INPUT, "evidence must be a list")
        if len(evidence) > MAX_EVIDENCE:
            raise ProbeInputError(
                REASON_LIMIT_EXCEEDED, f"evidence exceeds {MAX_EVIDENCE} records"
            )
        declared = raw_input.get("external_effects", [])
        if not isinstance(declared, list):
            raise ProbeInputError(REASON_INVALID_INPUT, "external_effects must be a list")
        if declared:
            raise ProbeInputError(REASON_EXTERNAL_EFFECTS, "external_effects must be empty")

        # 2. Validate every evidence record.
        records = [_validate_evidence_index(i, item) for i, item in enumerate(evidence)]
        seen: set[str] = set()
        for record in records:
            if record["id"] in seen:
                raise ProbeInputError(
                    REASON_DUPLICATE_EVIDENCE_ID, f"duplicate evidence id: {record['id']}"
                )
            seen.add(record["id"])

        # 3. At least one valid record must be anchored to PRODUCT:F01.
        anchored = [r for r in records if _is_f01_ref(r["ref"])]
        if not anchored:
            raise ProbeInputError(
                REASON_MISSING_F01_EVIDENCE,
                "no evidence record is anchored to PRODUCT:F01",
            )

        ordered = sorted(anchored, key=lambda r: (r["ref"], r["id"]))
        gap_evidence = [
            {
                "id": r["id"],
                "ref": r["ref"],
                "source": r["source"],
                "sha256": r["sha256"],
                "finding": r["finding"],
                "gap": r["gap"],
                "anchored_f01": True,
            }
            for r in ordered
        ]
        gaps = [
            {"id": r["id"], "ref": r["ref"], "finding": r["finding"]}
            for r in ordered
            if r["gap"]
        ]
        verdict = VERDICT_GAP_RECORDED if gaps else VERDICT_NO_GAP_OBSERVED
        payload = {
            "schema": SCHEMA,
            "criterion_id": CRITERION_ID,
            "source_refs": list(SOURCE_REFS),
            "scope": SCOPE,
            "status": STATUS_ACCEPTED,
            "reason": None,
            "detail": None,
            "verdict": verdict,
            "evidence_count": len(gap_evidence),
            "gap_count": len(gaps),
            "gap_evidence": gap_evidence,
            "dossier": {
                "criterion_id": CRITERION_ID,
                "verdict": verdict,
                "gap_evidence_recorded": True,
                "gaps": gaps,
                "evidence_refs": [
                    {"id": r["id"], "ref": r["ref"], "sha256": r["sha256"]}
                    for r in ordered
                ],
            },
            "external_effects": [],
            "detected_external_effects": [],
            "bounds": {
                "max_evidence": MAX_EVIDENCE,
                "max_field_chars": MAX_FIELD_CHARS,
                "max_finding_chars": MAX_FINDING_CHARS,
                "max_total_bytes": MAX_TOTAL_BYTES,
            },
        }
        payload["probe_sha256"] = digest(canonical(payload).encode("utf-8"))
        validate_dossier(payload)
        return payload
    except ProbeInputError as exc:
        return _rejected(exc.reason, exc.detail, detected if exc.reason == REASON_EXTERNAL_EFFECTS else None)


def export_json(report: Mapping) -> str:
    """Canonical JSON export of a probe dossier."""
    return canonical(report)


def main(
    argv: list[str] | None = None,
    stdin: Any = None,
    stdout: Any = None,
) -> int:
    """CLI entrypoint: rc=0 only for an accepted F01 evidence dossier."""
    parser = argparse.ArgumentParser(
        prog="v27_f01_gap_probe.py",
        description="Bounded PRODUCT:F01 roadmap-gap evidence probe (no external effects).",
    )
    parser.add_argument("--input", default="-", help="JSON input path, or - for stdin")
    args = parser.parse_args(argv)
    in_stream = sys.stdin if stdin is None else stdin
    out_stream = sys.stdout if stdout is None else stdout
    try:
        if args.input == "-":
            raw_text = in_stream.read()
        else:
            with open(args.input, "r", encoding="utf-8") as handle:
                raw_text = handle.read()
        if not isinstance(raw_text, str):
            raise ProbeInputError(REASON_INVALID_JSON, "input stream did not yield text")
        if len(raw_text.encode("utf-8")) > MAX_TOTAL_BYTES * 2:
            report = _rejected(
                REASON_LIMIT_EXCEEDED,
                f"input text exceeds {MAX_TOTAL_BYTES * 2} bytes",
            )
        else:
            try:
                parsed = json.loads(raw_text)
            except (ValueError, TypeError) as exc:
                report = _rejected(REASON_INVALID_JSON, f"invalid JSON input: {exc}")
            else:
                report = probe_f01_gap(parsed)
    except OSError as exc:
        report = _rejected(REASON_INPUT_UNREADABLE, f"cannot read input: {exc.__class__.__name__}")
    out_stream.write(export_json(report) + "\n")
    return 0 if report.get("status") == STATUS_ACCEPTED else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
