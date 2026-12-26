"""Wave 1 cost per qualified mission calculator (R09 DEV candidate).

The calculator consumes one strict in-memory envelope: a policy pinning one
project, base SHA, currency, revision and total cost ceiling, plus a request
declaring one bounded list of missions with their declared cost and
qualification evidence.  It computes cost per qualified mission with exact
integer micro-unit arithmetic and deterministic decimal formatting.

Verdicts are deterministic dictionaries, never prose:
  CALCULATED  every mission has current cost and qualification evidence, at
              least one mission is QUALIFIED, and the total stays within the
              policy ceiling,
  UNKNOWN     the envelope is well formed and pinned but evidence is absent
              (no mission, absent cost or qualification evidence) or no
              mission is qualified; absence of evidence is never zero cost nor
              a fabricated ratio,
  REFUSE      structural defect, missing/unexpected field, malformed value,
              stale or mismatched SHA pin, project scope mismatch, duplicate
              mission, currency mismatch or exceeded total cost ceiling.

No model call, no network call, no clock read, no randomness and no filesystem
effect: every input is a declared in-memory object and ``now_epoch`` is
supplied by the caller.  Every document carries canonical provenance digests
(input, policy, request, per-mission and complete result body, excluding only
the self-referencing ``result_sha256`` field).

Scope: isolated DEV candidate component (candidate_next/r09), references
PRODUCT:F05 (zero/free cost boundary), PRODUCT:F25 (observability: explicit
cost and recovery-ready receipts) and PRODUCT:F29 (quality gain measured on
declared qualified missions).  No production, no native qualification, no
external effect.  Exit codes: 0 CALCULATED, 3 UNKNOWN, 2 REFUSE or undecodable
input.
"""
from __future__ import annotations

import argparse
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
import hashlib
import json
import re
import sys

REQUEST_SCHEMA = "JARVIS-R09-V28-W1-COST-QUALITY-REQUEST/1"
POLICY_SCHEMA = "JARVIS-R09-V28-W1-COST-QUALITY-POLICY/1"
OUTPUT_SCHEMA = "JARVIS-R09-V28-W1-COST-QUALITY-RESULT/1"

CALCULATED = "CALCULATED"
UNKNOWN = "UNKNOWN"
REFUSE = "REFUSE"

QUALIFIED = "QUALIFIED"
NOT_QUALIFIED = "NOT_QUALIFIED"

MAX_MISSIONS = 256
MAX_AGE = 604800
MAX_MICROS = 10 ** 18
MAX_ENVELOPE = 262144
MAX_ID = 96
MICROS_PER_UNIT = 1_000_000

HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
PROJECT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
MISSION_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}")
CURRENCY_RE = re.compile(r"[A-Z]{3}")

_ENVELOPE_KEYS = frozenset({"policy", "request"})
_POLICY_KEYS = frozenset({
    "schema",
    "project",
    "base_sha",
    "revision",
    "issued_at_epoch",
    "max_age_seconds",
    "currency",
    "max_total_micros",
    "manifest_sha256",
})
_REQUEST_KEYS = frozenset({
    "schema",
    "project",
    "base_sha",
    "pin",
    "now_epoch",
    "missions",
})
_PIN_KEYS = frozenset({"sha256", "revision", "observed_at_epoch"})
_MISSION_KEYS = frozenset({"id", "project", "qualification", "cost"})
_QUALIFICATION_KEYS = frozenset({"status", "receipt_sha256"})
_COST_KEYS = frozenset({"micros", "currency", "receipt_sha256"})

LIMITS = [
    "DECLARED_EVIDENCE: costs and qualification status are caller-declared; no receipt content is read or independently verified.",
    "NO_NETWORK: nothing is fetched, resolved, invoked or timed; now_epoch is supplied by the caller.",
    "FAIL_CLOSED: malformed input, missing field, stale or mismatched SHA pin, project scope mismatch or currency mismatch refuses the whole envelope.",
    "UNKNOWN_IS_EXPLICIT: absent cost or qualification evidence, no mission or zero qualified mission yields UNKNOWN, never zero or a fabricated ratio.",
    "MICRO_UNITS: costs are non-negative integers in 1e-6 currency units; the ratio is formatted deterministically with half-even rounding to six decimals.",
    "NO_SIDE_EFFECT: no file, environment, network or production mutation; outputs are deterministic dictionaries and canonical JSON.",
]


class Refusal(ValueError):
    """Fail-closed admission error with a stable machine-readable reason code."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _need(condition: bool, code: str) -> bool:
    if not condition:
        raise Refusal(code)
    return True


def canonical_json(value: object) -> str:
    """Strict canonical JSON: sorted keys, compact separators, no NaN."""

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def provenance_digest(value: object) -> str:
    """SHA-256 of the exact UTF-8 canonical JSON representation."""

    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def safe_digest(value: object) -> str:
    """Digest a value when it is canonically serializable, else UNKNOWN."""

    try:
        return provenance_digest(value)
    except (TypeError, ValueError, RecursionError):
        return UNKNOWN


def manifest_digest(policy: dict) -> str:
    """Digest of the policy body, excluding only its self-referencing manifest."""

    body = {key: value for key, value in policy.items() if key != "manifest_sha256"}
    return provenance_digest(body)


def result_digest(document: dict) -> str:
    """Digest of the complete result document, excluding only result_sha256."""

    body = {key: value for key, value in document.items() if key != "result_sha256"}
    return provenance_digest(body)


def _exact_keys(value: object, required: frozenset, prefix: str) -> dict:
    _need(type(value) is dict, f"{prefix}_SHAPE_INVALID")
    keys = set(value)
    _need(required <= keys, f"{prefix}_FIELDS_MISSING")
    _need(keys == required, f"{prefix}_FIELDS_UNEXPECTED")
    return value


def _text(value: object, pattern: re.Pattern, code: str, limit: int, low: int = 1) -> str:
    _need(
        type(value) is str
        and low <= len(value) <= limit
        and pattern.fullmatch(value) is not None,
        code,
    )
    return value


def _integer(value: object, low: int, high: int, code: str) -> int:
    _need(type(value) is int and type(value) is not bool and low <= value <= high, code)
    return value


def _hex64(value: object, code: str) -> str:
    _need(type(value) is str and HEX64.fullmatch(value) is not None, code)
    return value


def _hex40(value: object, code: str) -> str:
    _need(type(value) is str and HEX40.fullmatch(value) is not None, code)
    return value


def _currency(value: object, code: str) -> str:
    _need(type(value) is str and CURRENCY_RE.fullmatch(value) is not None, code)
    return value


def parse_policy(policy: object) -> dict:
    """Strict policy parse; fail closed on any missing, extra or malformed field."""

    doc = _exact_keys(policy, _POLICY_KEYS, "POLICY")
    _need(doc["schema"] == POLICY_SCHEMA, "POLICY_SHAPE_INVALID")
    _text(doc["project"], PROJECT_RE, "PROJECT_INVALID", 64)
    _hex40(doc["base_sha"], "BASE_SHA_INVALID")
    _integer(doc["revision"], 1, 10 ** 9, "POLICY_SHAPE_INVALID")
    _integer(doc["issued_at_epoch"], 0, 10 ** 12, "POLICY_SHAPE_INVALID")
    _integer(doc["max_age_seconds"], 1, MAX_AGE, "POLICY_SHAPE_INVALID")
    _currency(doc["currency"], "CURRENCY_INVALID")
    _integer(doc["max_total_micros"], 0, MAX_MICROS, "POLICY_SHAPE_INVALID")
    _hex64(doc["manifest_sha256"], "POLICY_SHAPE_INVALID")
    _need(manifest_digest(doc) == doc["manifest_sha256"], "POLICY_DIGEST_MISMATCH")
    return doc


def parse_request(request: object) -> dict:
    """Strict request shape parse; mission values are validated with the policy."""

    doc = _exact_keys(request, _REQUEST_KEYS, "REQUEST")
    _need(doc["schema"] == REQUEST_SCHEMA, "REQUEST_SHAPE_INVALID")
    _text(doc["project"], PROJECT_RE, "PROJECT_INVALID", 64)
    _hex40(doc["base_sha"], "BASE_SHA_INVALID")
    _integer(doc["now_epoch"], 0, 10 ** 12, "REQUEST_SHAPE_INVALID")
    pin = _exact_keys(doc["pin"], _PIN_KEYS, "PIN")
    _hex64(pin["sha256"], "PIN_SHAPE_INVALID")
    _integer(pin["revision"], 1, 10 ** 9, "PIN_SHAPE_INVALID")
    _integer(pin["observed_at_epoch"], 0, 10 ** 12, "PIN_SHAPE_INVALID")
    missions = doc["missions"]
    _need(type(missions) is list, "MISSIONS_SHAPE_INVALID")
    _need(len(missions) <= MAX_MISSIONS, "TOO_MANY_MISSIONS")
    return doc


def parse_mission(mission: object, policy_project: str, policy_currency: str) -> dict:
    """Strict mission parse; explicit None qualification/cost means absent evidence."""

    doc = _exact_keys(mission, _MISSION_KEYS, "MISSION")
    mission_id = _text(doc["id"], MISSION_ID_RE, "MISSION_ID_INVALID", MAX_ID)
    project = _text(doc["project"], PROJECT_RE, "PROJECT_INVALID", 64)
    _need(project == policy_project, "PROJECT_SCOPE_MISMATCH")
    raw_qualification = doc["qualification"]
    if raw_qualification is None:
        qualification = None
    else:
        item = _exact_keys(raw_qualification, _QUALIFICATION_KEYS, "QUALIFICATION")
        _need(
            item["status"] in (QUALIFIED, NOT_QUALIFIED),
            "QUALIFICATION_STATUS_INVALID",
        )
        receipt = _hex64(item["receipt_sha256"], "QUALIFICATION_RECEIPT_INVALID")
        qualification = {"status": item["status"], "receipt_sha256": receipt}
    raw_cost = doc["cost"]
    if raw_cost is None:
        cost = None
    else:
        item = _exact_keys(raw_cost, _COST_KEYS, "COST")
        micros = _integer(item["micros"], 0, MAX_MICROS, "COST_INVALID")
        currency = _currency(item["currency"], "COST_INVALID")
        _need(currency == policy_currency, "CURRENCY_MISMATCH")
        receipt = _hex64(item["receipt_sha256"], "COST_RECEIPT_INVALID")
        cost = {"micros": micros, "currency": currency, "receipt_sha256": receipt}
    normalized = {
        "id": mission_id,
        "project": project,
        "qualification": qualification,
        "cost": cost,
    }
    normalized["mission_sha256"] = provenance_digest(normalized)
    return normalized


def parse_envelope(envelope: object) -> tuple[dict, dict]:
    """Strict envelope parse for callers that want an exception, not a verdict."""

    doc = _exact_keys(envelope, _ENVELOPE_KEYS, "INPUT_MALFORMED")
    return parse_request(doc["request"]), parse_policy(doc["policy"])


def _format_ratio(total_micros: int, qualified_count: int) -> str:
    with localcontext() as context:
        context.prec = 50
        value = Decimal(total_micros) / Decimal(qualified_count) / Decimal(MICROS_PER_UNIT)
        rounded = value.quantize(Decimal("0.000001"), rounding=ROUND_HALF_EVEN)
        return format(rounded, "f")


def _unknown_provenance() -> dict:
    return {
        "envelope_sha256": UNKNOWN,
        "request_sha256": UNKNOWN,
        "policy_sha256": UNKNOWN,
        "policy_manifest_sha256": UNKNOWN,
        "policy_revision": UNKNOWN,
        "pin": {
            "sha256": UNKNOWN,
            "revision": UNKNOWN,
            "observed_at_epoch": UNKNOWN,
        },
    }


def _document(
    *,
    verdict: str,
    project: str = UNKNOWN,
    currency: str = UNKNOWN,
    total_missions: object = UNKNOWN,
    qualified_missions: object = UNKNOWN,
    total_cost_micros: object = UNKNOWN,
    cost_per_qualified: str = UNKNOWN,
    ratio: object = UNKNOWN,
    missions: list | None = None,
    reasons: list | None = None,
    provenance: dict | None = None,
) -> dict:
    document = {
        "schema": OUTPUT_SCHEMA,
        "verdict": verdict,
        "project": project,
        "currency": currency,
        "total_missions": total_missions,
        "qualified_missions": qualified_missions,
        "total_cost_micros": total_cost_micros,
        "cost_per_qualified": cost_per_qualified,
        "cost_per_qualified_ratio_micros": ratio if ratio is not None else UNKNOWN,
        "missions": list(missions) if missions is not None else [],
        "reasons": sorted(set(reasons or [])),
        "provenance": provenance if provenance is not None else _unknown_provenance(),
        "limits": list(LIMITS),
    }
    document["result_sha256"] = result_digest(document)
    return document


def _refused(code: str, provenance: dict | None = None, project: str = UNKNOWN,
             currency: str = UNKNOWN) -> dict:
    return _document(
        verdict=REFUSE,
        project=project,
        currency=currency,
        reasons=[code],
        provenance=provenance,
    )


def assess(envelope: object) -> dict:
    """Deterministic cost-quality document for one envelope; never raises."""

    provenance = _unknown_provenance()
    project = UNKNOWN
    try:
        provenance["envelope_sha256"] = safe_digest(envelope)
        _need(type(envelope) is dict, "INPUT_MALFORMED")
        _need(set(envelope) == _ENVELOPE_KEYS, "INPUT_MALFORMED")
        raw_request, raw_policy = envelope["request"], envelope["policy"]
        if type(raw_request) is dict:
            provenance["request_sha256"] = safe_digest(raw_request)
            raw_project = raw_request.get("project")
            if type(raw_project) is str:
                project = raw_project if PROJECT_RE.fullmatch(raw_project) else UNKNOWN
        if type(raw_policy) is dict:
            provenance["policy_sha256"] = safe_digest(raw_policy)
        request = parse_request(raw_request)
        policy = parse_policy(raw_policy)
    except Refusal as refusal:
        return _refused(refusal.code, provenance, project)

    provenance["policy_manifest_sha256"] = policy["manifest_sha256"]
    provenance["policy_revision"] = policy["revision"]
    provenance["pin"] = {
        "sha256": request["pin"]["sha256"],
        "revision": request["pin"]["revision"],
        "observed_at_epoch": request["pin"]["observed_at_epoch"],
    }

    pin = request["pin"]
    now = request["now_epoch"]
    envelope_reasons = []
    if request["project"] != policy["project"]:
        envelope_reasons.append("PROJECT_SCOPE_MISMATCH")
    if request["base_sha"] != policy["base_sha"]:
        envelope_reasons.append("STALE_BASE_SHA_PIN")
    if pin["revision"] != policy["revision"]:
        envelope_reasons.append("PIN_REVISION_MISMATCH")
    if pin["sha256"] != policy["manifest_sha256"]:
        envelope_reasons.append("PIN_DIGEST_MISMATCH")
    if pin["observed_at_epoch"] > now:
        envelope_reasons.append("PIN_FROM_FUTURE")
    elif now - pin["observed_at_epoch"] > policy["max_age_seconds"]:
        envelope_reasons.append("STALE_SHA_PIN")
    if envelope_reasons:
        return _document(
            verdict=REFUSE,
            project=request["project"],
            currency=policy["currency"],
            reasons=envelope_reasons,
            provenance=provenance,
        )

    missions = []
    seen = set()
    try:
        for raw_mission in request["missions"]:
            mission = parse_mission(raw_mission, policy["project"], policy["currency"])
            _need(mission["id"] not in seen, "DUPLICATE_MISSION_ID")
            seen.add(mission["id"])
            missions.append(mission)
    except Refusal as refusal:
        return _refused(refusal.code, provenance, request["project"], policy["currency"])

    missions.sort(key=lambda mission: mission["id"])
    total_missions = len(missions)
    missing_cost = any(mission["cost"] is None for mission in missions)
    missing_qualification = any(mission["qualification"] is None for mission in missions)
    known_cost_total = sum(
        mission["cost"]["micros"] for mission in missions if mission["cost"] is not None
    )
    if known_cost_total > policy["max_total_micros"]:
        return _document(
            verdict=REFUSE,
            project=request["project"],
            currency=policy["currency"],
            reasons=["BUDGET_CAP_EXCEEDED"],
            provenance=provenance,
        )

    qualified_count = sum(
        1
        for mission in missions
        if mission["qualification"] is not None
        and mission["qualification"]["status"] == QUALIFIED
    )
    no_missions = total_missions == 0
    total_cost_micros = UNKNOWN if (missing_cost or no_missions) else known_cost_total
    qualified_value = UNKNOWN if (missing_qualification or no_missions) else qualified_count

    rendered_missions = []
    for mission in missions:
        qualification = mission["qualification"]
        cost = mission["cost"]
        rendered_missions.append({
            "id": mission["id"],
            "project": mission["project"],
            "qualification_status": (
                UNKNOWN if qualification is None else qualification["status"]
            ),
            "qualification_receipt_sha256": (
                UNKNOWN if qualification is None else qualification["receipt_sha256"]
            ),
            "cost_micros": UNKNOWN if cost is None else cost["micros"],
            "currency": UNKNOWN if cost is None else cost["currency"],
            "cost_receipt_sha256": (
                UNKNOWN if cost is None else cost["receipt_sha256"]
            ),
            "mission_sha256": mission["mission_sha256"],
        })

    reasons = []
    if total_missions == 0:
        reasons.append("NO_MISSIONS")
    if missing_cost:
        reasons.append("COST_EVIDENCE_ABSENT")
    if missing_qualification:
        reasons.append("QUALIFICATION_EVIDENCE_ABSENT")
    if not missing_qualification and qualified_count == 0:
        reasons.append("NO_QUALIFIED_MISSION")

    if reasons:
        return _document(
            verdict=UNKNOWN,
            project=request["project"],
            currency=policy["currency"],
            total_missions=total_missions,
            qualified_missions=qualified_value,
            total_cost_micros=total_cost_micros,
            missions=rendered_missions,
            reasons=reasons,
            provenance=provenance,
        )

    return _document(
        verdict=CALCULATED,
        project=request["project"],
        currency=policy["currency"],
        total_missions=total_missions,
        qualified_missions=qualified_count,
        total_cost_micros=known_cost_total,
        cost_per_qualified=_format_ratio(known_cost_total, qualified_count),
        ratio={"numerator": known_cost_total, "denominator": qualified_count},
        missions=rendered_missions,
        reasons=[],
        provenance=provenance,
    )


def main(argv=None, *, source=None) -> int:
    """Pure stdin/stdout CLI; returns 0 CALCULATED, 3 UNKNOWN, 2 REFUSE."""

    cli = argparse.ArgumentParser(description=__doc__)
    cli.parse_args(argv)
    raw = b""
    try:
        raw = (sys.stdin.buffer if source is None else source).read(MAX_ENVELOPE + 1)
        _need(type(raw) is bytes and len(raw) > 0, "INPUT_EMPTY")
        _need(len(raw) <= MAX_ENVELOPE, "INPUT_TOO_LARGE")
        envelope = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError, TypeError, RecursionError, OSError, Refusal) as exc:
        code = str(exc) if isinstance(exc, Refusal) else "INPUT_UNDECODABLE"
        provenance = _unknown_provenance()
        if isinstance(raw, bytes) and raw:
            provenance["envelope_sha256"] = hashlib.sha256(raw).hexdigest()
        print(canonical_json(_refused(code, provenance)))
        return 2
    document = assess(envelope)
    print(canonical_json(document))
    return 0 if document["verdict"] == CALCULATED else (
        3 if document["verdict"] == UNKNOWN else 2
    )


if __name__ == "__main__":
    raise SystemExit(main())
