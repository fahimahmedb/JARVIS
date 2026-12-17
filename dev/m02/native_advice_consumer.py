"""The single outward boundary for a native closed-facts suggestion.

A controller may ask for an opinion after it has verified a terminal receipt,
the same-task source and its current right. This code cannot itself grant that
right, attest a server, persist an opinion, or send a notification.
"""
from hashlib import sha256
import json

from closed_evidence_gate import InvalidEvidence, review, _unique_pairs

MAX_FACT_BYTES = 16384
MAX_CAPTURE_BYTES = 131072


def _blocked(reason):
    # No raw response, sources or diagnostics in an outward refusal.
    return {"status": reason, "advice": None, "authority_granted": False}


def _allowed(check):
    if not callable(check):
        return False
    try:
        return check() is True
    except Exception:
        return False


def conditional_suggestion(
    *, facts_bytes, immutable_capture_bytes, expected_facts_sha256,
    expected_capture_sha256, may_release,
):
    """Check a released terminal against controller-held pins, not model claims.

    `may_release` must retest the current independent scope, project, task,
    attempt, verified terminal and rights. A truthy token is insufficient.
    The controller must recheck its rights again at the actual delivery.
    """
    if not _allowed(may_release):
        return _blocked("NO_CURRENT_RELEASE")
    if (type(facts_bytes) is not bytes or type(immutable_capture_bytes) is not bytes
            or len(facts_bytes) > MAX_FACT_BYTES or len(immutable_capture_bytes) > MAX_CAPTURE_BYTES
            or sha256(facts_bytes).hexdigest() != expected_facts_sha256
            or sha256(immutable_capture_bytes).hexdigest() != expected_capture_sha256):
        return _blocked("PIN_MISMATCH")
    try:
        frozen = json.loads(immutable_capture_bytes, object_pairs_hook=_unique_pairs)
        facts = json.loads(facts_bytes, object_pairs_hook=_unique_pairs)
        candidate = frozen["capture"]
        if (frozen.get("outcome") != "ATTESTED_OUTPUT_NOT_SCORED"
                or candidate.get("schema") != "JARVIS-M02-SABLE-NATIVE-CAPTURE/1"
                or candidate.get("status") != "CAPTURED_NOT_SCORED"
                or candidate.get("input_sha256") != expected_facts_sha256
                or candidate.get("authority_granted") is not False):
            return _blocked("NO_MATCHED_NATIVE_TERMINAL")
        verdict = review(candidate.get("native_final"), facts["cases"])
    except (InvalidEvidence, ValueError, UnicodeError, RecursionError, KeyError, TypeError, AttributeError):
        return _blocked("INVALID_FACTS_OR_TERMINAL")
    advice = verdict["validated_suggestion"]
    if advice is None:
        return _blocked("MODEL_PROPOSAL_BLOCKED")
    if not _allowed(may_release):
        return _blocked("NO_CURRENT_RELEASE")
    return {"status": "NON_AUTHORIZING_SUGGESTION", "advice": advice, "authority_granted": False}
