"""Controller-facing diagnostics only; never admits a task or certifies completion."""
import hashlib
import json
import re

TEXT_RECEIPT_SHA256 = "d3a65bcf7b260b932964c96989d9735a6c206900885569175450c32b71a6aa32"
TEXT_RECEIPT_COMMIT = "6d2a08df3c0e3a35c9cb7cff09901c79462a8520"
HERMES_MOCK_COMMIT = "5794006af6e647742ccf53699a61725dcb6cec81"
HERMES_MOCK_RECEIPT_SHA256 = "9d93093ffe29d536fc9538ec547130e44935633a6ce5430b81fe56dec3d56893"
TOOL_KIT_COMMIT = "51ac8cab3baf77e74dd34a9ce7d2b3877954cd13"
HEX64 = re.compile(r"[0-9a-f]{64}")
MAX_RECEIPT = 48_000


class DiagnosticRejected(ValueError):
    pass


def _check(test, reason):
    if not test:
        raise DiagnosticRejected(reason)


def _members(pairs):
    out = {}
    for key, value in pairs:
        _check(key not in out, "ambiguous receipt")
        out[key] = value
    return out


def _nonfinite(_):
    raise DiagnosticRejected("nonfinite JSON value")


def _digest(raw):
    _check(isinstance(raw, bytes) and 0 < len(raw) <= MAX_RECEIPT, "invalid diagnostic size")
    return hashlib.sha256(raw).hexdigest()


def _decode(raw):
    try:
        row = json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=_members, parse_constant=_nonfinite)
    except (UnicodeError, ValueError, RecursionError) as error:
        raise DiagnosticRejected("not unambiguous UTF-8 JSON") from error
    _check(type(row) is dict, "receipt must be an object")
    return row


def verified_text_reference(raw):
    """Recognize only the official exact-byte historical text receipt, never self-asserted live evidence."""
    sha = _digest(raw)
    _check(sha == TEXT_RECEIPT_SHA256, "not the pinned Oracle text receipt")
    _decode(raw)
    return {
        "schema": "jarvis.m02.engineering-evidence-reference.v1",
        "evidence_kind": "PINNED_HISTORICAL_ORACLE_TEXT",
        "source_commit": TEXT_RECEIPT_COMMIT,
        "receipt_sha256": sha,
        "text_roundtrip_observed": True,
        "wire_calls": 1,
        "tool_calls": 0,
        "eligible_as_mission_result": False,
        "authority": "NONE",
    }


def verified_hermes_mock_reference(raw):
    """Recognize the pinned real-Hermes/simulated-provider tool contract, not model inference."""
    sha = _digest(raw)
    _check(sha == HERMES_MOCK_RECEIPT_SHA256, "not the pinned Hermes mock-provider report")
    _decode(raw)
    return {
        "schema": "jarvis.m02.engineering-evidence-reference.v1",
        "evidence_kind": "PINNED_NATIVE_HERMES_TOOL_WITH_MOCK_PROVIDER",
        "source_commit": HERMES_MOCK_COMMIT,
        "receipt_sha256": sha,
        "hermes_tool_handler_observed": True,
        "model_executed": False,
        "tool_cycle_validated_on_oracle": False,
        "independent_cases": 2,
        "stale_or_forged_result_refused": True,
        "wire_calls_per_case": 2,
        "tool_calls_per_case": 1,
        "eligible_as_mission_result": False,
        "authority": "NONE",
    }


def dev_tool_reference(raw):
    """Summarize DEV tool diagnostics, never infer host/model provenance or admit cleanup."""
    sha = _digest(raw)
    row = _decode(raw)
    _check(set(row) == {"scope", "identity", "server", "native", "production_qualified"}
           and row["scope"] == "tool canary evidence, cleanup pending"
           and row["production_qualified"] is False, "not the bounded DEV tool diagnostic")
    x, s = row["native"], row["server"]
    _check(type(x) is dict and type(s) is dict, "invalid diagnostic sections")
    _check(set(x) == {"scope", "wire_calls", "tool_calls", "final_equals_tool_result", "fixture_sha256", "wire_sha256"}
           and x["scope"] == "tool canary observations only"
           and type(x["wire_calls"]) is int and x["wire_calls"] == 2
           and type(x["tool_calls"]) is int and x["tool_calls"] == 1
           and x["final_equals_tool_result"] is True, "tool witness mismatch")
    w = x["wire_sha256"]
    _check(type(w) is list and len(w) == 2 and all(type(pair) is list and len(pair) == 2 for pair in w),
           "need two request/response pairs")
    hashes = [x["fixture_sha256"], *w[0], *w[1]]
    _check(all(isinstance(value, str) and HEX64.fullmatch(value) for value in hashes)
           and len(set(hashes)) == len(hashes), "missing or repeated payload fingerprints")
    _check(s.get("scope") == "server generation observations only" and type(s.get("completed_tasks")) is int
           and s["completed_tasks"] == 2 and type(s.get("generations")) is list and len(s["generations"]) == 2,
           "expected two synthetic generations")
    return {
        "schema": "jarvis.m02.engineering-evidence-reference.v1",
        "evidence_kind": "DEV_TOOL_DIAGNOSTIC_NOT_LIVE",
        "schema_basis_commit": TOOL_KIT_COMMIT,
        "receipt_sha256": sha,
        "wire_calls": 2,
        "tool_calls": 1,
        "tool_cycle_validated_on_oracle": False,
        "cleanup_attested": False,
        "eligible_as_mission_result": False,
        "authority": "NONE",
    }
