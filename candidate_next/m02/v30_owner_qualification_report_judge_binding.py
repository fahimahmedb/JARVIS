"""Pure, fail-closed validation of skill qualification reports.

This candidate adapts the report returned by ``evaluate_skill.evaluate`` and
``workshop.qualify`` to the later ``workshop.verify`` boundary.  The pinned
implementation checks the headline counters but does not bind the report to
its judge, reference answer, candidate rendering, or complete staging trace.
This module closes those gaps without changing the production modules.

The controller, not the report, supplies the trusted context:

* ``expected_judge`` is :func:`judge_identity` applied to the exact bytes read
  from the controller-pinned ``evaluate_skill.py`` file;
* ``expected_version`` is the current ``skills_runtime.release_id()``;
* ``reference``, ``candidate_output`` and ``expected_fragments`` are the exact
  inputs/outputs used by ``evaluate_skill.compare``;
* at the verify boundary, ``expected_stage_hash`` is the independently
  recomputed ``workshop.preview(plan)[1]``.

``validate_qualify_report`` accepts only the exact six-field evaluator report.
``validate_verify_report`` additionally requires every field persisted by
``workshop.step`` before ``workshop.verify`` can consume it.  Integer metrics
exclude booleans and floats.  Digests and scores are recomputed from trusted
context rather than inferred from the report's own 6/24/gain claims.

The functions return the original report for convenient composition.  This is
only data validation: no promotion verdict, registry mutation, model call,
filesystem access, subprocess, network access, or product qualification.
"""

from __future__ import annotations

import hashlib
import json
import math

LOCAL_EVIDENCE = "local_peer_and_mapped_file"

BASE_REPORT_KEYS = frozenset(
    {"comparison", "valid", "refused", "candidate", "version", "judge"}
)
COMPARISON_KEYS = frozenset(
    {
        "reference_fields",
        "candidate_fields",
        "expected_fields",
        "reference_calls",
        "candidate_calls",
        "reference_digest",
        "candidate_digest",
    }
)
TRACE_KEYS = frozenset(
    {
        "reference_evidence",
        "reference_seconds",
        "reference_tokens",
        "example",
        "stage_hash",
        "commit",
        "evidence",
        "seconds",
        "tokens",
    }
)

# Exact plan vocabulary of the pinned skills_runtime.py.  The integration
# tests compare fingerprints and outputs with that real implementation.
TARGET_BLOCKS = {
    "bilan": frozenset({"acquis", "reste", "action", "source"}),
    "suite": frozenset({"action", "reste", "source"}),
    "preuves": frozenset({"acquis", "critere", "reste", "source"}),
}
EXPECTED_FIELD_COUNTS = {"bilan": 2, "suite": 1, "preuves": 3}
VERBS = frozenset({"Vérifier", "Documenter", "Établir la preuve de"})
HEX = frozenset("0123456789abcdef")


class ReportRefusal(ValueError):
    """Stable validation refusal with a machine-readable code and JSON path."""

    def __init__(self, code: str, path: str):
        self.code = code
        self.path = path
        super().__init__(f"{code} at {path}")


def _require(condition: bool, code: str, path: str) -> None:
    if not condition:
        raise ReportRefusal(code, path)


def _hex(value: object, length: int, code: str, path: str) -> str:
    _require(
        type(value) is str
        and len(value) == length
        and all(character in HEX for character in value),
        code,
        path,
    )
    return value


def _integer(value: object, path: str) -> int:
    # bool is deliberately not accepted as an int; JSON 1.0 is not an integer
    # for this schema even when Python considers it numerically equal to one.
    _require(type(value) is int, "INTEGER_INVALID", path)
    return value


def _exact_keys(
    value: object, required: frozenset[str], allowed: frozenset[str], path: str
) -> dict:
    _require(type(value) is dict, "OBJECT_INVALID", path)
    keys = set(value)
    _require(required <= keys, "FIELDS_MISSING", path)
    _require(keys <= allowed, "FIELDS_UNEXPECTED", path)
    return value


def canonical_json(value: object) -> str:
    """The exact canonical JSON representation used by ``skills_runtime``."""

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _validate_plan(plan: object) -> str:
    _exact_keys(
        plan,
        frozenset({"target", "blocks", "verb"}),
        frozenset({"target", "blocks", "verb"}),
        "plan",
    )
    target = plan["target"]
    blocks = plan["blocks"]
    _require(
        type(target) is str and target in TARGET_BLOCKS,
        "PLAN_TARGET_INVALID",
        "plan.target",
    )
    _require(type(blocks) is list, "PLAN_BLOCKS_INVALID", "plan.blocks")
    _require(
        len(blocks) == len(TARGET_BLOCKS[target])
        and all(type(block) is str for block in blocks)
        and set(blocks) == TARGET_BLOCKS[target],
        "PLAN_BLOCKS_INVALID",
        "plan.blocks",
    )
    _require(
        type(plan["verb"]) is str and plan["verb"] in VERBS,
        "PLAN_VERB_INVALID",
        "plan.verb",
    )
    return target


def plan_fingerprint(plan: object) -> str:
    """SHA-256 of a valid plan, compatible with ``runtime.fingerprint``."""

    _validate_plan(plan)
    return hashlib.sha256(canonical_json(plan).encode("utf-8")).hexdigest()


def text_sha256(text: object, path: str = "text") -> str:
    """Hash exact UTF-8 text, rejecting non-string and unencodable input."""

    _require(type(text) is str, "TEXT_INVALID", path)
    try:
        raw = text.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ReportRefusal("TEXT_INVALID", path) from exc
    return hashlib.sha256(raw).hexdigest()


def judge_identity(pinned_judge_bytes: object) -> str:
    """Compute expected judge identity from exact controller-pinned bytes.

    Reading and authorizing the pinned path intentionally remains a controller
    responsibility; this pure function never accepts a report-controlled path.
    """

    _require(
        type(pinned_judge_bytes) is bytes and bool(pinned_judge_bytes),
        "JUDGE_BYTES_INVALID",
        "judge_bytes",
    )
    return hashlib.sha256(pinned_judge_bytes).hexdigest()


def _validate_context(
    plan: object,
    reference: object,
    candidate_output: object,
    expected_fragments: object,
    expected_version: object,
    expected_judge: object,
) -> tuple[str, tuple[str, ...], str, str]:
    target = _validate_plan(plan)
    _require(
        type(reference) is str and bool(reference.strip()),
        "REFERENCE_INVALID",
        "reference",
    )
    _require(
        type(candidate_output) is str and bool(candidate_output),
        "CANDIDATE_OUTPUT_INVALID",
        "candidate_output",
    )
    _require(
        type(expected_fragments) in (list, tuple),
        "EXPECTED_FRAGMENTS_INVALID",
        "expected_fragments",
    )
    fragments = tuple(expected_fragments)
    expected_count = EXPECTED_FIELD_COUNTS[target]
    _require(
        len(fragments) == expected_count
        and all(type(fragment) is str and bool(fragment) for fragment in fragments),
        "EXPECTED_FRAGMENTS_INVALID",
        "expected_fragments",
    )
    version = _hex(
        expected_version, 64, "EXPECTED_VERSION_INVALID", "expected_version"
    )
    judge = _hex(expected_judge, 64, "EXPECTED_JUDGE_INVALID", "expected_judge")
    # Validate encodability before any report comparison.
    text_sha256(reference, "reference")
    text_sha256(candidate_output, "candidate_output")
    return target, fragments, version, judge


def _validate_metrics(
    report: dict,
    target: str,
    fragments: tuple[str, ...],
    reference: str,
    candidate_output: str,
) -> None:
    valid = _integer(report["valid"], "report.valid")
    refused = _integer(report["refused"], "report.refused")
    _require(0 <= valid <= 6, "VALID_COUNT_OUT_OF_DOMAIN", "report.valid")
    _require(0 <= refused <= 24, "REFUSED_COUNT_OUT_OF_DOMAIN", "report.refused")
    _require(valid == 6, "VALID_COUNT_MISMATCH", "report.valid")
    _require(refused == 24, "REFUSED_COUNT_MISMATCH", "report.refused")

    comparison = _exact_keys(
        report["comparison"], COMPARISON_KEYS, COMPARISON_KEYS, "report.comparison"
    )
    for key in (
        "reference_fields",
        "candidate_fields",
        "expected_fields",
        "reference_calls",
        "candidate_calls",
    ):
        value = _integer(comparison[key], f"report.comparison.{key}")
        _require(
            value >= 0,
            "METRIC_OUT_OF_DOMAIN",
            f"report.comparison.{key}",
        )

    expected_count = EXPECTED_FIELD_COUNTS[target]
    expected_fields = comparison["expected_fields"]
    candidate_fields = comparison["candidate_fields"]
    reference_fields = comparison["reference_fields"]
    _require(
        expected_fields == expected_count,
        "EXPECTED_FIELDS_MISMATCH",
        "report.comparison.expected_fields",
    )
    _require(
        candidate_fields <= expected_count and reference_fields <= expected_count,
        "METRIC_OUT_OF_DOMAIN",
        "report.comparison",
    )
    _require(
        comparison["reference_calls"] == 1,
        "REFERENCE_CALLS_MISMATCH",
        "report.comparison.reference_calls",
    )
    _require(
        comparison["candidate_calls"] == 0,
        "CANDIDATE_CALLS_MISMATCH",
        "report.comparison.candidate_calls",
    )

    actual_candidate = sum(
        fragment in candidate_output for fragment in fragments
    )
    actual_reference = sum(fragment in reference for fragment in fragments)
    _require(
        actual_candidate == expected_count and candidate_fields == actual_candidate,
        "CANDIDATE_FIELDS_MISMATCH",
        "report.comparison.candidate_fields",
    )
    _require(
        reference_fields == actual_reference,
        "REFERENCE_FIELDS_MISMATCH",
        "report.comparison.reference_fields",
    )
    _require(
        candidate_fields >= reference_fields,
        "GAIN_MISMATCH",
        "report.comparison",
    )
    _require(
        comparison["reference_digest"] == text_sha256(reference, "reference"),
        "REFERENCE_DIGEST_MISMATCH",
        "report.comparison.reference_digest",
    )
    _require(
        comparison["candidate_digest"]
        == text_sha256(candidate_output, "candidate_output"),
        "CANDIDATE_DIGEST_MISMATCH",
        "report.comparison.candidate_digest",
    )


def _duration(value: object, path: str) -> None:
    _require(type(value) in (int, float), "DURATION_INVALID", path)
    if type(value) is float:
        _require(math.isfinite(value), "DURATION_INVALID", path)
    _require(value >= 0, "DURATION_INVALID", path)


def _token_count(value: object, path: str) -> None:
    _require(
        value is None or (type(value) is int and value >= 0),
        "TOKEN_COUNT_INVALID",
        path,
    )


def _validate_trace(
    report: dict, candidate_output: str, expected_stage_hash: object
) -> None:
    missing = TRACE_KEYS - set(report)
    _require(not missing, "TRACE_INCOMPLETE", "report")
    _require(
        report["evidence"] == LOCAL_EVIDENCE,
        "CANDIDATE_EVIDENCE_MISMATCH",
        "report.evidence",
    )
    _require(
        report["reference_evidence"] == LOCAL_EVIDENCE,
        "REFERENCE_EVIDENCE_MISMATCH",
        "report.reference_evidence",
    )
    _require(
        report["example"] == candidate_output,
        "EXAMPLE_MISMATCH",
        "report.example",
    )
    stage_hash = _hex(
        expected_stage_hash, 64, "EXPECTED_STAGE_HASH_INVALID", "expected_stage_hash"
    )
    _require(
        report["stage_hash"] == stage_hash,
        "STAGE_HASH_MISMATCH",
        "report.stage_hash",
    )
    _hex(report["commit"], 40, "COMMIT_INVALID", "report.commit")
    _duration(report["seconds"], "report.seconds")
    _duration(report["reference_seconds"], "report.reference_seconds")
    _token_count(report["tokens"], "report.tokens")
    _token_count(report["reference_tokens"], "report.reference_tokens")
    if "learning" in report:
        # Its source-turn and packet equality remain workshop.learning's
        # independent responsibility; this adapter only enforces the envelope.
        _require(
            type(report["learning"]) is dict,
            "LEARNING_ENVELOPE_INVALID",
            "report.learning",
        )


def _validate_report(
    report: object,
    *,
    verify: bool,
    plan: object,
    reference: object,
    candidate_output: object,
    expected_fragments: object,
    expected_version: object,
    expected_judge: object,
    expected_stage_hash: object = None,
) -> dict:
    target, fragments, version, judge = _validate_context(
        plan,
        reference,
        candidate_output,
        expected_fragments,
        expected_version,
        expected_judge,
    )
    allowed = BASE_REPORT_KEYS | TRACE_KEYS | {"learning"} if verify else BASE_REPORT_KEYS
    checked = _exact_keys(report, BASE_REPORT_KEYS, allowed, "report")
    _require(
        checked["candidate"] == plan_fingerprint(plan),
        "CANDIDATE_MISMATCH",
        "report.candidate",
    )
    _require(
        checked["version"] == version,
        "VERSION_MISMATCH",
        "report.version",
    )
    _require(checked["judge"] == judge, "JUDGE_MISMATCH", "report.judge")
    _validate_metrics(checked, target, fragments, reference, candidate_output)
    if verify:
        _validate_trace(checked, candidate_output, expected_stage_hash)
    return checked


def validate_qualify_report(
    report: object,
    *,
    plan: object,
    reference: object,
    candidate_output: object,
    expected_fragments: object,
    expected_version: object,
    expected_judge: object,
) -> dict:
    """Validate the exact report returned by ``evaluate``/``workshop.qualify``."""

    return _validate_report(
        report,
        verify=False,
        plan=plan,
        reference=reference,
        candidate_output=candidate_output,
        expected_fragments=expected_fragments,
        expected_version=expected_version,
        expected_judge=expected_judge,
    )


def validate_verify_report(
    report: object,
    *,
    plan: object,
    reference: object,
    candidate_output: object,
    expected_fragments: object,
    expected_version: object,
    expected_judge: object,
    expected_stage_hash: object,
) -> dict:
    """Validate the complete persisted report before ``workshop.verify``.

    Success returns data only.  It never authorizes ``workshop.promote``.
    """

    return _validate_report(
        report,
        verify=True,
        plan=plan,
        reference=reference,
        candidate_output=candidate_output,
        expected_fragments=expected_fragments,
        expected_version=expected_version,
        expected_judge=expected_judge,
        expected_stage_hash=expected_stage_hash,
    )


__all__ = [
    "BASE_REPORT_KEYS",
    "COMPARISON_KEYS",
    "LOCAL_EVIDENCE",
    "ReportRefusal",
    "TRACE_KEYS",
    "canonical_json",
    "judge_identity",
    "plan_fingerprint",
    "text_sha256",
    "validate_qualify_report",
    "validate_verify_report",
]
