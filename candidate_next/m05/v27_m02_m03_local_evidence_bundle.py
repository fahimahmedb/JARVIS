"""M05 DEV candidate (V27) - local evidence bundle for M02/M03 cross-module gaps.

Builds a deterministic, canonical-JSON evidence bundle that maps the product
features ``PRODUCT:F01``, ``PRODUCT:F02`` and ``PRODUCT:F03`` onto the M02 and
M03 integration targets (``deploy/conversation/chat.py`` and
``tests/integration/test_cross_module_qualification.py``). Pure standard
library, pure functions: this module never reads or writes the repository,
never opens a socket, never mutates production and never imports a sibling
candidate. Scope is local input readiness only - the receipt scope recorded
by the controller is "local input readiness, not product qualification".

Acceptance mapped to hard rules (fail closed):

  * "Emit a deterministic local JSON evidence bundle mapping F01-F03 to M02
    and M03 integration targets" -> every admitted bundle carries exactly one
    entry per required feature, integrations restricted to the required
    targets and modules ``M02``/``M03``, both targets covered, and one
    canonical JSON rendering (features, integrations, checks, receipts and
    external channels are emitted in a fixed order, so equal inputs always
    produce byte-identical JSON and one digest).
  * "Record missing or stale receipt checks and explicitly mark external
    Safari, iPhone, Firefox F24, Oracle, and Qwen evidence as unresolved" ->
    a check whose local receipt is absent or older than
    ``STALE_AFTER_SECONDS`` is recorded (``missing_receipt_checks`` /
    ``stale_receipt_checks``) with an ``unverified`` effective status, and the
    five external channels are always reported ``unresolved``: no local
    receipt can settle external evidence.
  * "Reject any bundle that asserts product qualification or external
    evidence without local receipts" -> a ``pass`` claim is admitted only
    against a fresh matching local pass receipt (``PASS_WITHOUT_RECEIPT_
    NOT_ADMITTED`` otherwise); qualification flags are never admitted in a
    readiness bundle (``PRODUCT_QUALIFICATION_NOT_ADMITTED``); claims that an
    external channel is verified are refused
    (``EXTERNAL_EVIDENCE_NOT_ADMITTED``).
  * "Do not modify authorization, grants, or existing free-only missions" ->
    the builder is side-effect free and any request key touching
    authorization, grants or free-only missions is refused
    (``AUTHORIZATION_NOT_ADMITTED`` / ``FREE_ONLY_NOT_ADMITTED``).

Refusals (``Refusal.reason``), judged in this documented precedence order,
the first reason raised being the reported one:

  1. forbidden request keys (checked at the bundle root and inside every
     feature, integration, check, receipt and external entry):
     ``PRODUCT_QUALIFICATION_NOT_ADMITTED``, ``EXTERNAL_EVIDENCE_NOT_ADMITTED``,
     ``AUTHORIZATION_NOT_ADMITTED``, ``FREE_ONLY_NOT_ADMITTED``,
  2. ``INPUT_INVALID``               - malformed bundle, feature, integration,
                                       check, receipt or external entry,
  3. ``MISSING_FEATURE``            - a required F01/F02/F03 entry is absent,
  4. ``MISSING_TARGET``             - an integration target is covered by no
                                       feature,
  5. ``EXTERNAL_EVIDENCE_NOT_ADMITTED`` - an external entry claims a status
                                         other than ``unresolved``,
  6. ``PASS_WITHOUT_RECEIPT_NOT_ADMITTED`` - a ``pass`` claim without a fresh
                                       matching local pass receipt, judged in
                                       required-feature order and, inside a
                                       feature, in check-id order.
"""
from __future__ import annotations

from dataclasses import dataclass
import copy
import hashlib
import json
import re

SCHEMA = "V27-M05-M02-M03-LOCAL-EVIDENCE-BUNDLE/1"
SCOPE = "local input readiness, not product qualification"

REQUIRED_FEATURES = ("PRODUCT:F01", "PRODUCT:F02", "PRODUCT:F03")
REQUIRED_TARGETS = (
    "deploy/conversation/chat.py",
    "tests/integration/test_cross_module_qualification.py",
)
MODULES = ("M02", "M03")
EXTERNAL_CHANNELS = ("safari", "iphone", "firefox_f24", "oracle", "qwen")
EXTERNAL_UNRESOLVED = "unresolved"
EXTERNAL_UNRESOLVED_REASON = (
    "no local receipt can settle external evidence; kept unresolved"
)

# A local receipt older than this is recorded as stale; future receipts are
# malformed, not fresh.
STALE_AFTER_SECONDS = 14 * 86400

FEATURE_CHECKS = "PRODUCT:F0[123]"

RESULT_PASS = "pass"
RESULT_FAIL = "fail"
RESULT_UNKNOWN = "unknown"
CHECK_RESULTS = (RESULT_PASS, RESULT_FAIL, RESULT_UNKNOWN)
RECEIPT_RESULTS = (RESULT_PASS, RESULT_FAIL)

RECEIPT_OK = "ok"
RECEIPT_MISSING = "missing"
RECEIPT_STALE = "stale"
RECEIPT_ABSENT = "absent"

STATUS_VERIFIED_PASS = "verified_pass"
STATUS_FAIL = "fail"
STATUS_UNVERIFIED = "unverified"

INPUT_INVALID = "INPUT_INVALID"
MISSING_FEATURE = "MISSING_FEATURE"
MISSING_TARGET = "MISSING_TARGET"
PASS_WITHOUT_RECEIPT_NOT_ADMITTED = "PASS_WITHOUT_RECEIPT_NOT_ADMITTED"
PRODUCT_QUALIFICATION_NOT_ADMITTED = "PRODUCT_QUALIFICATION_NOT_ADMITTED"
EXTERNAL_EVIDENCE_NOT_ADMITTED = "EXTERNAL_EVIDENCE_NOT_ADMITTED"
AUTHORIZATION_NOT_ADMITTED = "AUTHORIZATION_NOT_ADMITTED"
FREE_ONLY_NOT_ADMITTED = "FREE_ONLY_NOT_ADMITTED"
REASONS = (
    INPUT_INVALID,
    MISSING_FEATURE,
    MISSING_TARGET,
    PASS_WITHOUT_RECEIPT_NOT_ADMITTED,
    PRODUCT_QUALIFICATION_NOT_ADMITTED,
    EXTERNAL_EVIDENCE_NOT_ADMITTED,
    AUTHORIZATION_NOT_ADMITTED,
    FREE_ONLY_NOT_ADMITTED,
)

BUNDLE_KEYS = frozenset({"as_of", "features", "receipts", "external"})
FEATURE_KEYS = frozenset({"feature", "integrations", "checks"})
INTEGRATION_KEYS = frozenset({"target", "module"})
CHECK_KEYS = frozenset({"check_id", "result", "receipt_sha256"})
RECEIPT_KEYS = frozenset({"feature", "check_id", "result", "issued"})
EXTERNAL_KEYS = frozenset({"channel", "status"})

# Named-but-forbidden request keys get their specific refusal reason so the
# consumer learns the exact rule instead of a generic INPUT_INVALID. A
# readiness bundle carries no qualification flag at all, even "false".
FORBIDDEN_KEYS = {
    "qualified": PRODUCT_QUALIFICATION_NOT_ADMITTED,
    "qualification": PRODUCT_QUALIFICATION_NOT_ADMITTED,
    "product_qualified": PRODUCT_QUALIFICATION_NOT_ADMITTED,
    "product_qualification": PRODUCT_QUALIFICATION_NOT_ADMITTED,
    "assert_product_qualification": PRODUCT_QUALIFICATION_NOT_ADMITTED,
    "external_verified": EXTERNAL_EVIDENCE_NOT_ADMITTED,
    "external_resolved": EXTERNAL_EVIDENCE_NOT_ADMITTED,
    "external_pass": EXTERNAL_EVIDENCE_NOT_ADMITTED,
    "remote_evidence_verified": EXTERNAL_EVIDENCE_NOT_ADMITTED,
    "modify_authorization": AUTHORIZATION_NOT_ADMITTED,
    "extend_authorization": AUTHORIZATION_NOT_ADMITTED,
    "modify_grants": AUTHORIZATION_NOT_ADMITTED,
    "extend_grants": AUTHORIZATION_NOT_ADMITTED,
    "widen_authorized_paths": AUTHORIZATION_NOT_ADMITTED,
    "modify_free_only_missions": FREE_ONLY_NOT_ADMITTED,
    "convert_free_only_mission": FREE_ONLY_NOT_ADMITTED,
    "extend_free_only_mission": FREE_ONLY_NOT_ADMITTED,
    "duplicate_free_only_mission": FREE_ONLY_NOT_ADMITTED,
}

FEATURE_SHAPE = re.compile(FEATURE_CHECKS)
SHA64 = re.compile(r"[0-9a-f]{64}")
CHECK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,119}")

MAX_FEATURES = 8
MAX_INTEGRATIONS = 8
MAX_CHECKS = 16
MAX_RECEIPTS = 64


class Refusal(Exception):
    """A bundle the builder must not certify, with the first reason."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class Bundle:
    """Canonical local readiness bundle; rendering is byte-deterministic."""

    document: dict
    digest: str

    def to_dict(self) -> dict:
        out = copy.deepcopy(self.document)
        out["digest"] = self.digest
        return out

    def to_json(self) -> str:
        return json.dumps(
            self.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )

    def summary(self) -> str:
        counts = self.document["receipt_status_counts"]
        lines = [
            f"Faisceau de preuves local · F01–F03 · schéma {SCHEMA}",
            f"Portée : {SCOPE} ; qualification produit : non affirmée.",
            f"  vérifications : {counts['ok']} reçu ok, {counts['missing']} reçu "
            f"manquant, {counts['stale']} reçu périmé, {counts['absent']} sans reçu.",
        ]
        if self.document["missing_receipt_checks"]:
            lines.append(
                "  Receipts manquants : "
                + ", ".join(self.document["missing_receipt_checks"])
            )
        if self.document["stale_receipt_checks"]:
            lines.append(
                "  Receipts périmés : " + ", ".join(self.document["stale_receipt_checks"])
            )
        lines.append(
            "  Preuves externes non résolues : " + ", ".join(EXTERNAL_CHANNELS)
            + " ; aucune exécution ni qualification produit ici."
        )
        return "\n".join(lines)


def _invalid() -> Refusal:
    return Refusal(INPUT_INVALID)


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _scan_forbidden(obj: dict) -> None:
    for key, reason in sorted(FORBIDDEN_KEYS.items()):
        if key in obj:
            raise Refusal(reason)


def _check_shape(value) -> str:
    if not isinstance(value, str) or not CHECK_ID.fullmatch(value):
        raise _invalid()
    return value


def _validate_integration(raw) -> tuple:
    if not isinstance(raw, dict):
        raise _invalid()
    _scan_forbidden(raw)
    if set(raw) - INTEGRATION_KEYS or set(raw) != set(INTEGRATION_KEYS):
        raise _invalid()
    target = raw["target"]
    module = raw["module"]
    if not isinstance(target, str) or target not in REQUIRED_TARGETS:
        raise _invalid()
    if not isinstance(module, str) or module not in MODULES:
        raise _invalid()
    return (module, target)


def _validate_check(raw) -> dict:
    if not isinstance(raw, dict):
        raise _invalid()
    _scan_forbidden(raw)
    if set(raw) - CHECK_KEYS or {"check_id", "result"} - set(raw):
        raise _invalid()
    check_id = _check_shape(raw["check_id"])
    if raw["result"] not in CHECK_RESULTS:
        raise _invalid()
    sha = raw.get("receipt_sha256")
    if sha is not None and (not isinstance(sha, str) or not SHA64.fullmatch(sha)):
        raise _invalid()
    return {"check_id": check_id, "result": raw["result"], "receipt_sha256": sha}


def _validate_feature(raw) -> dict:
    if not isinstance(raw, dict):
        raise _invalid()
    _scan_forbidden(raw)
    if set(raw) - FEATURE_KEYS or {"feature", "integrations"} - set(raw):
        raise _invalid()
    feature = raw["feature"]
    if not isinstance(feature, str) or not FEATURE_SHAPE.fullmatch(feature):
        raise _invalid()
    integrations = raw["integrations"]
    if not isinstance(integrations, list) or not integrations or len(integrations) > MAX_INTEGRATIONS:
        raise _invalid()
    pairs = set()
    for entry in integrations:
        pair = _validate_integration(entry)
        if pair in pairs:
            raise _invalid()  # one integration per (module, target) per feature
        pairs.add(pair)
    checks = raw.get("checks", [])
    if not isinstance(checks, list) or len(checks) > MAX_CHECKS:
        raise _invalid()
    validated_checks = [_validate_check(check) for check in checks]
    ids = set()
    for check in validated_checks:
        if check["check_id"] in ids:
            raise _invalid()  # one entry per check id, never two competing ones
        ids.add(check["check_id"])
    return {
        "feature": feature,
        "integrations": sorted(pairs),
        "checks": sorted(validated_checks, key=lambda check: check["check_id"]),
    }


def _validate_receipt(key, raw, as_of: int) -> dict:
    if not isinstance(key, str) or not SHA64.fullmatch(key):
        raise _invalid()
    if not isinstance(raw, dict):
        raise _invalid()
    _scan_forbidden(raw)
    if set(raw) != set(RECEIPT_KEYS):
        raise _invalid()
    feature = raw["feature"]
    if not isinstance(feature, str) or not FEATURE_SHAPE.fullmatch(feature):
        raise _invalid()
    check_id = _check_shape(raw["check_id"])
    if raw["result"] not in RECEIPT_RESULTS:
        raise _invalid()
    issued = raw["issued"]
    if not _is_int(issued) or issued < 0 or issued > as_of:
        raise _invalid()  # future or malformed issue times are never "fresh"
    return {
        "feature": feature,
        "check_id": check_id,
        "result": raw["result"],
        "issued": issued,
    }


def _validate_external(raw) -> dict:
    if not isinstance(raw, dict):
        raise _invalid()
    _scan_forbidden(raw)
    if set(raw) - EXTERNAL_KEYS or "channel" not in raw:
        raise _invalid()
    channel = raw["channel"]
    if not isinstance(channel, str) or channel not in EXTERNAL_CHANNELS:
        raise _invalid()
    status = raw.get("status")
    if status is not None and not isinstance(status, str):
        raise _invalid()
    return {"channel": channel, "status": status}


def _receipt_age_is_stale(receipt: dict, as_of: int) -> bool:
    return as_of - receipt["issued"] > STALE_AFTER_SECONDS


def build(bundle) -> Bundle:
    """Validate one local readiness bundle and render it deterministically.

    Raises ``Refusal`` with the first reason in the documented precedence
    order. Never executes a check, never touches state, never qualifies the
    product.
    """
    if not isinstance(bundle, dict):
        raise _invalid()
    _scan_forbidden(bundle)
    if set(bundle) - BUNDLE_KEYS or "features" not in bundle or "as_of" not in bundle:
        raise _invalid()
    as_of = bundle["as_of"]
    if not _is_int(as_of) or as_of < 0:
        raise _invalid()

    raw_features = bundle["features"]
    if not isinstance(raw_features, list) or not raw_features or len(raw_features) > MAX_FEATURES:
        raise _invalid()
    features = [_validate_feature(feature) for feature in raw_features]
    features.sort(key=lambda feature: feature["feature"])

    raw_receipts = bundle.get("receipts", {})
    if not isinstance(raw_receipts, dict) or len(raw_receipts) > MAX_RECEIPTS:
        raise _invalid()
    receipts = {}
    for key in sorted(raw_receipts):
        receipts[key] = _validate_receipt(key, raw_receipts[key], as_of)

    raw_external = bundle.get("external", [])
    if not isinstance(raw_external, list) or len(raw_external) > len(EXTERNAL_CHANNELS):
        raise _invalid()
    external = [_validate_external(entry) for entry in raw_external]
    external.sort(key=lambda entry: entry["channel"])
    seen_channels = set()
    for entry in external:
        if entry["channel"] in seen_channels:
            raise _invalid()  # one entry per external channel
        seen_channels.add(entry["channel"])

    present = [feature["feature"] for feature in features]
    if len(set(present)) != len(present):
        raise _invalid()  # duplicate features are malformed, not missing
    missing_features = [c for c in REQUIRED_FEATURES if c not in present]
    if missing_features:
        raise Refusal(MISSING_FEATURE)

    covered = set()
    for feature in features:
        for _module, target in feature["integrations"]:
            covered.add(target)
    if set(REQUIRED_TARGETS) - covered:
        raise Refusal(MISSING_TARGET)

    for entry in external:
        if entry["status"] is not None and entry["status"] != EXTERNAL_UNRESOLVED:
            raise Refusal(EXTERNAL_EVIDENCE_NOT_ADMITTED)

    referenced = set()
    rendered_features = []
    missing_receipt_checks = []
    stale_receipt_checks = []
    counts = {RECEIPT_OK: 0, RECEIPT_MISSING: 0, RECEIPT_STALE: 0, RECEIPT_ABSENT: 0}

    for feature in features:  # required order == sorted order == deterministic
        rendered_checks = []
        for check in feature["checks"]:
            sha = check["receipt_sha256"]
            receipt = receipts.get(sha) if sha is not None else None
            if sha is not None and sha in receipts:
                referenced.add(sha)
                if (
                    receipt["feature"] != feature["feature"]
                    or receipt["check_id"] != check["check_id"]
                ):
                    raise _invalid()  # receipt attached to the wrong check
            if check["result"] == RESULT_PASS:
                # A pass claim is evidence: it needs a fresh local pass
                # receipt for this exact feature and check - anything else
                # (absent reference, missing entry, stale, fail) is refused.
                if (
                    receipt is None
                    or receipt["result"] != RESULT_PASS
                    or _receipt_age_is_stale(receipt, as_of)
                ):
                    raise Refusal(PASS_WITHOUT_RECEIPT_NOT_ADMITTED)
            if sha is None:
                # A failure is self-evident; an "unknown" without a receipt
                # is recorded as a missing-receipt check, never as verified.
                status = RECEIPT_ABSENT if check["result"] == RESULT_FAIL else RECEIPT_MISSING
            elif receipt is None:
                status = RECEIPT_MISSING
            elif _receipt_age_is_stale(receipt, as_of):
                status = RECEIPT_STALE
            else:
                status = RECEIPT_OK
            counts[status] += 1
            label = f"{feature['feature']}::{check['check_id']}"
            if status == RECEIPT_MISSING:
                missing_receipt_checks.append(label)
            elif status == RECEIPT_STALE:
                stale_receipt_checks.append(label)
            if check["result"] == RESULT_FAIL:
                effective = STATUS_FAIL
            elif check["result"] == RESULT_PASS:
                effective = STATUS_VERIFIED_PASS
            else:
                effective = STATUS_UNVERIFIED
            rendered_checks.append(
                {
                    "check_id": check["check_id"],
                    "declared_result": check["result"],
                    "receipt": status,
                    "status": effective,
                }
            )
        rendered_features.append(
            {
                "feature": feature["feature"],
                "integrations": [
                    {"module": module, "target": target}
                    for module, target in feature["integrations"]
                ],
                "checks": rendered_checks,
            }
        )

    target_coverage = {
        target: sorted(
            feature["feature"]
            for feature in features
            if any(entry[1] == target for entry in feature["integrations"])
        )
        for target in REQUIRED_TARGETS
    }

    document = {
        "schema": SCHEMA,
        "scope": SCOPE,
        "as_of": as_of,
        "product_qualification": "not_asserted",
        "required_targets": list(REQUIRED_TARGETS),
        "target_coverage": target_coverage,
        "features": rendered_features,
        "receipt_status_counts": {
            RECEIPT_OK: counts[RECEIPT_OK],
            RECEIPT_MISSING: counts[RECEIPT_MISSING],
            RECEIPT_STALE: counts[RECEIPT_STALE],
            RECEIPT_ABSENT: counts[RECEIPT_ABSENT],
        },
        "missing_receipt_checks": sorted(missing_receipt_checks),
        "stale_receipt_checks": sorted(stale_receipt_checks),
        "unmatched_receipts": sorted(set(receipts) - referenced),
        "external": [
            {
                "channel": channel,
                "status": EXTERNAL_UNRESOLVED,
                "reason": EXTERNAL_UNRESOLVED_REASON,
            }
            for channel in EXTERNAL_CHANNELS
        ],
    }
    digest = hashlib.sha256(
        json.dumps(
            document, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    ).hexdigest()
    return Bundle(document=document, digest=digest)


def default_input(as_of: int) -> dict:
    """Canonical minimal input: one fresh pass, one stale, one missing check.

    Pure data, no I/O - provided so consumers and tests start from one
    deterministic mapping of F01-F03 onto the M02/M03 integration targets.
    """
    fresh_sha = "f0" * 32
    stale_sha = "57" * 32
    gone_sha = "0d" * 32
    checks = {
        "PRODUCT:F01": [
            {
                "check_id": "f01-profile-load",
                "result": RESULT_PASS,
                "receipt_sha256": fresh_sha,
            }
        ],
        "PRODUCT:F02": [
            {
                "check_id": "f02-queue-replay",
                "result": RESULT_UNKNOWN,
                "receipt_sha256": stale_sha,
            }
        ],
        "PRODUCT:F03": [
            {
                "check_id": "f03-proof-review",
                "result": RESULT_UNKNOWN,
                "receipt_sha256": gone_sha,
            }
        ],
    }
    return {
        "as_of": as_of,
        "features": [
            {
                "feature": feature,
                "integrations": [
                    {"target": REQUIRED_TARGETS[0], "module": "M02"},
                    {"target": REQUIRED_TARGETS[1], "module": "M03"},
                ],
                "checks": checks[feature],
            }
            for feature in REQUIRED_FEATURES
        ],
        "receipts": {
            fresh_sha: {
                "feature": "PRODUCT:F01",
                "check_id": "f01-profile-load",
                "result": RESULT_PASS,
                "issued": as_of - 60,
            },
            stale_sha: {
                "feature": "PRODUCT:F02",
                "check_id": "f02-queue-replay",
                "result": RESULT_PASS,
                "issued": as_of - STALE_AFTER_SECONDS - 1,
            },
        },
    }
