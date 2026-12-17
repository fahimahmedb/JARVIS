"""Controller-facing diagnostics only; never admits a task or certifies completion."""
import hashlib
import json
import re

TEXT_RECEIPT_SHA256 = "d3a65bcf7b260b932964c96989d9735a6c206900885569175450c32b71a6aa32"
TEXT_RECEIPT_COMMIT = "6d2a08df3c0e3a35c9cb7cff09901c79462a8520"
HERMES_MOCK_COMMIT = "5794006af6e647742ccf53699a61725dcb6cec81"
HERMES_MOCK_RECEIPT_SHA256 = "9d93093ffe29d536fc9538ec547130e44935633a6ce5430b81fe56dec3d56893"
ORACLE_NATIVE_TOOL_COMMIT = "6bb56c221ce0989dc4b1e47ed421b1837f770f8f"
ORACLE_NATIVE_TOOL_RECEIPT_SHA256 = "cb934970497993311db8a14abf5672136652e6685042b31a973d465256341448"
NATIVE_RECEIPT_FILE = "oracle-arm-pure-tool-canary-20261217.json"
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


def verified_oracle_native_tool_reference(raw):
    """Recognize the archived Oracle ARM proof, never import capability from it."""
    sha = _digest(raw)
    _check(sha == ORACLE_NATIVE_TOOL_RECEIPT_SHA256, "not the pinned Oracle native-tool receipt")
    row = _decode(raw)
    try:
        attempt, cleanup = row["second_attempt"], row["cleanup_recheck"]
        proof = attempt["proof"]
        _check(row["schema"] == "JARVIS-M01-M02-ARM-PURE-TOOL-CANARY/1" and row["verdict"] == "PASS"
               and row["base_kit_commit"] == TOOL_KIT_COMMIT
               and row["legacy_launcher_or_c2_used"] is False
               and row["production_or_quant_changed"] is False
               and row["real_document_or_mobile_delivery_proven"] is False,
               "Oracle receipt has another scope")
        _check(type(attempt["exit_code"]) is int and attempt["exit_code"] == 0
               and attempt["tool_canary"] == "PASS"
               and all(attempt[k] is True for k in ("native_actual_hermes", "model_used", "non_admin",
                                                     "external_ip_sockets_blocked", "process_terminated",
                                                     "socket_removed"))
               and attempt["restoration_or_production_validated"] is False
               and all(type(cleanup[k]) is int and cleanup[k] == 0 for k in
                       ("test_sockets", "llama_server_processes", "hermes_source_tracked_changes")),
               "Oracle runtime or cleanup proof incomplete")
        verified = dev_tool_reference(json.dumps(proof, sort_keys=True, allow_nan=False).encode())
        identity = proof["identity"]
        _check(verified["wire_calls"] == 2 and verified["tool_calls"] == 1
               and identity["verified_model_is_mapped_by_process"] is True
               and identity["private_socket_peer_matches_process"] is True
               and all(type(identity[k]) is str and HEX64.fullmatch(identity[k]) for k in
                       ("model_sha256", "runtime_sha256")),
               "Oracle result not bound to the proven process/model")
        responses = attempt["verified_reply_shapes"]
        _check(type(responses) is list and responses == [
            {"content_bytes": 0, "finish_reason": "tool_calls", "native_tool_calls": 1, "status": 200},
            {"content_bytes": 49, "finish_reason": "stop", "native_tool_calls": 0, "status": 200},
        ], "wrong Oracle response sequence")
        first, second = proof["server"]["generations"]
        _check(first["slot"] == second["slot"] and first["task"] != second["task"]
               and all(g["truncated"] is False and type(g["generated_tokens"]) is int
                       and g["generated_tokens"] > 0 for g in (first, second)),
               "missing two complete native generations")
    except (KeyError, TypeError, AttributeError) as error:
        raise DiagnosticRejected("invalid pinned Oracle receipt shape") from error
    return {
        "schema": "jarvis.m02.engineering-evidence-reference.v1",
        "evidence_kind": "PINNED_HISTORICAL_ORACLE_NATIVE_TOOL",
        "source_commit": ORACLE_NATIVE_TOOL_COMMIT,
        "receipt_sha256": sha,
        "model_executed": True,
        "hermes_tool_handler_observed": True,
        "tool_cycle_validated_on_oracle": True,
        "isolated_single_memory_fixture_only": True,
        "wire_calls": 2,
        "tool_calls": 1,
        "final_equals_tool_result": True,
        "cleanup_attested": True,
        "production_qualified": False,
        "eligible_as_mission_result": False,
        "authority": "NONE",
    }
