"""F15 tool receipt restart recovery: idempotent effect reconciliation (DEV).

A tool call whose side effect must happen exactly once carries a durable
receipt. The intent is persisted as PENDING *before* the tool runs, the bounded
result is persisted as COMPLETED *after* it returns, and any crash in between
leaves the record PENDING or UNKNOWN. After a restart the ledger is reloaded
from disk and the replay decision is a pure, deterministic dictionary:

  REINJECTED a COMPLETED receipt proves the effect already happened, so the
             tool is never called again and the bounded result is reinjected
             exactly once; a later replay refuses instead of re-sending,
  RECONCILED a PENDING or UNKNOWN receipt is reconciled into a single effect
             record that exposes the next admissible action; the tool is never
             called again and no second send happens,
  REFUSE     undecodable, corrupt or stale receipt schema, receipt dated after
             the caller's clock, unrepresentable or oversized result, full or
             oversized ledger, any structural defect -- rejected without
             executing the tool and without claiming success.

No model generation, no network call, no external service. The ledger is one
JSON file at a caller-supplied path, written atomically (sibling temporary
file then os.replace) so a crash cannot tear a receipt. The clock is an
explicit ``now_epoch`` input, never wall time.

Scope: isolated DEV candidate component (candidate_next/m04), consumer R07/M02,
independent check M06. No production, no native qualification, no external
effect. Exit codes: 0 executed/reinjected, 3 reconciled (effect state
unconfirmed), 2 refused or undecodable input.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import sys
import tempfile

REQUEST = "JARVIS-M04-V27-F15-RECOVERY-REQUEST/1"
LEDGER_SCHEMA = "JARVIS-M04-V27-F15-LEDGER/1"
RECEIPT_SCHEMA = "JARVIS-M04-V27-F15-RECEIPT/1"
OUTPUT = "JARVIS-M04-V27-F15-RECOVERY-DECISION/1"
EXECUTED = "EXECUTED"
REINJECTED = "REINJECTED"
RECONCILED = "RECONCILED"
REFUSE = "REFUSE"
COMPLETED = "COMPLETED"
PENDING = "PENDING"
UNKNOWN = "UNKNOWN"
NEXT_NONE = "NONE"
NEXT_CONFIRM_EFFECT = "CONFIRM_EXTERNAL_EFFECT"
NEXT_REPAIR_LEDGER = "REPAIR_RECEIPT_LEDGER"
NEXT_ROTATE_LEDGER = "ROTATE_RECEIPT_LEDGER"
NEXT_PROVIDE_EXECUTOR = "PROVIDE_EXECUTOR"
NEXT_PROVIDE_CALL = "PROVIDE_ADMISSIBLE_CALL"
EXIT_OK = 0
EXIT_RECONCILED = 3
EXIT_REFUSED = 2
HEX64 = re.compile(r"[0-9a-f]{64}")
TOOL_ID = re.compile(r"[A-Z][A-Z0-9-]{0,15}")
CALL_ID = re.compile(r"[a-z][a-z0-9_-]{0,31}")
ENVELOPE_KEYS = {"schema", "ledger_path", "call", "now_epoch"}
CALL_KEYS = {"call_id", "tool", "args"}
LEDGER_KEYS = {"schema", "receipts"}
RECEIPT_REQUIRED = {"schema", "receipt_id", "fingerprint", "tool", "call_id",
                    "status", "created_at_epoch", "reinjected"}
RECEIPT_OPTIONAL = {"result", "reconciled_at_epoch", "reason"}
MAX_CALL = 8192
MAX_RESULT = 4096
MAX_RECEIPTS = 8
MAX_LEDGER = 262144
MAX_ENVELOPE = 262144
MAX_PATH = 512
MAX_REASON = 128
LIMITS = [
    "RECEIPT_IS_THE_ONLY_GUARD: exactly-once holds only while every send goes "
    "through replay(); a side channel outside the ledger stays invisible.",
    "RECONCILE_IS_NOT_A_RETRY: a PENDING or UNKNOWN receipt never re-executes "
    "the tool; the next admissible action is CONFIRM_EXTERNAL_EFFECT.",
    "REINJECTION_HAPPENS_ONCE: a second replay refuses instead of returning "
    "the result again; the effect is never repeated either way.",
    "LEDGER_IS_A_CALLER_PATH: the module writes only the JSON file it is "
    "given, atomically; directory creation and rotation stay the caller's job.",
    "NO_CLOCK_OWNERSHIP: now_epoch is an explicit input; a receipt created "
    "after it is refused, never re-dated.",
]


class Refusal(Exception):
    """Fail closed with a stable code; a verdict is never silently weakened."""

    def __init__(self, code, defects=()):
        super().__init__(code)
        self.code = code
        self.defects = sorted(set(defects))


def need(truth, code="RECOVERY_INPUT", defects=()):
    if not truth:
        raise Refusal(code, defects)
    return True


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest_str(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def digest_value(value):
    return digest_str(canonical(value))


def envelope_sha(envelope):
    if type(envelope) is not dict:
        return UNKNOWN
    try:
        return digest_value(envelope)
    except (TypeError, ValueError, RecursionError):
        return UNKNOWN


def fingerprint_call(call):
    """Idempotency key of a tool call: sha256 of its canonical form."""
    return digest_value(call)


def intent_receipt(fingerprint, call, now_epoch):
    """Single durable intent record; receipt_id derives from the fingerprint."""
    return {
        "schema": RECEIPT_SCHEMA,
        "receipt_id": digest_value({"fingerprint": fingerprint, "kind": "receipt"}),
        "fingerprint": fingerprint,
        "tool": call["tool"],
        "call_id": call["call_id"],
        "status": PENDING,
        "created_at_epoch": now_epoch,
        "reinjected": 0,
    }


def validate_call(call):
    """Admissible call or Refusal with per-field defects."""
    if type(call) is not dict:
        raise Refusal("CALL_INVALID", ["call_not_object"])
    defects = []
    if set(call) != CALL_KEYS:
        defects.append("call_keys")
    tool = call.get("tool")
    if type(tool) is not str or not TOOL_ID.fullmatch(tool or ""):
        defects.append("tool_pattern")
    call_id = call.get("call_id")
    if type(call_id) is not str or not CALL_ID.fullmatch(call_id or ""):
        defects.append("call_id_pattern")
    if type(call.get("args")) is not dict:
        defects.append("args_not_object")
    if not defects:
        try:
            if len(canonical(call).encode("utf-8")) > MAX_CALL:
                defects.append("call_over_bound")
        except (TypeError, ValueError, RecursionError):
            defects.append("call_not_serializable")
    if defects:
        raise Refusal("CALL_INVALID", defects)
    return True


def validate_envelope(envelope):
    """Return (ledger_path, call, now_epoch) or Refusal; stale schema is named."""
    if type(envelope) is not dict:
        raise Refusal("ENVELOPE_INVALID", ["envelope_not_object"])
    defects = []
    if set(envelope) != ENVELOPE_KEYS:
        defects.append("envelope_keys")
    if envelope.get("schema") != REQUEST:
        raise Refusal("STALE_REQUEST_SCHEMA", ["request_schema"])
    path = envelope.get("ledger_path")
    if type(path) is not str or not (0 < len(path) <= MAX_PATH) or "\x00" in path:
        defects.append("ledger_path_invalid")
    now = envelope.get("now_epoch")
    if type(now) is not int or now < 0:
        defects.append("now_epoch_invalid")
    if defects:
        raise Refusal("ENVELOPE_INVALID", defects)
    validate_call(envelope["call"])
    return path, envelope["call"], now


def validate_receipt(rec):
    """Defect list for one receipt record (empty means admissible)."""
    if type(rec) is not dict:
        return ["not_object"]
    defects = []
    keys = set(rec)
    if RECEIPT_REQUIRED - keys:
        defects.append("missing_fields")
    if keys - RECEIPT_REQUIRED - RECEIPT_OPTIONAL:
        defects.append("unknown_fields")
    if rec.get("schema") != RECEIPT_SCHEMA:
        defects.append("stale_receipt_schema")
    status = rec.get("status")
    if status not in (COMPLETED, PENDING, UNKNOWN):
        defects.append("status_invalid")
    fingerprint = rec.get("fingerprint")
    receipt_id = rec.get("receipt_id")
    if type(fingerprint) is not str or not HEX64.fullmatch(fingerprint or ""):
        defects.append("fingerprint_invalid")
    if type(receipt_id) is not str or not HEX64.fullmatch(receipt_id or ""):
        defects.append("receipt_id_invalid")
    elif type(fingerprint) is str and HEX64.fullmatch(fingerprint or ""):
        if receipt_id != digest_value({"fingerprint": fingerprint, "kind": "receipt"}):
            defects.append("receipt_id_mismatch")
    tool = rec.get("tool")
    if type(tool) is not str or not TOOL_ID.fullmatch(tool or ""):
        defects.append("tool_invalid")
    call_id = rec.get("call_id")
    if type(call_id) is not str or not CALL_ID.fullmatch(call_id or ""):
        defects.append("call_id_invalid")
    created = rec.get("created_at_epoch")
    if type(created) is not int or created < 0:
        defects.append("created_at_invalid")
    reinjected = rec.get("reinjected")
    if type(reinjected) is not int or reinjected not in (0, 1):
        defects.append("reinjected_invalid")
    if status == COMPLETED:
        if "result" not in keys:
            defects.append("result_missing")
    else:
        if "result" in keys:
            defects.append("result_unexpected")
        if reinjected == 1:
            defects.append("reinjected_without_completion")
    if "result" in keys:
        try:
            if len(canonical(rec["result"]).encode("utf-8")) > MAX_RESULT:
                defects.append("result_over_bound")
        except (TypeError, ValueError, RecursionError):
            defects.append("result_not_serializable")
    if "reconciled_at_epoch" in keys:
        at = rec["reconciled_at_epoch"]
        if type(at) is not int or at < 0:
            defects.append("reconciled_at_invalid")
        if status != UNKNOWN:
            defects.append("reconciled_without_unknown")
    if "reason" in keys:
        reason = rec["reason"]
        if type(reason) is not str or not reason or len(reason) > MAX_REASON:
            defects.append("reason_invalid")
        if status != UNKNOWN:
            defects.append("reason_not_admitted")
    return defects


def new_ledger():
    return {"schema": LEDGER_SCHEMA, "receipts": []}


def validate_ledger(ledger):
    """Whole-ledger validation: one corrupt record refuses the whole ledger."""
    if type(ledger) is not dict:
        raise Refusal("LEDGER_INVALID", ["ledger_not_object"])
    if ledger.get("schema") != LEDGER_SCHEMA:
        raise Refusal("STALE_LEDGER_SCHEMA", ["ledger_schema"])
    defects = []
    if set(ledger) != LEDGER_KEYS:
        defects.append("ledger_keys")
    receipts = ledger.get("receipts")
    if type(receipts) is not list:
        defects.append("receipts_not_list")
    else:
        if len(receipts) > MAX_RECEIPTS:
            defects.append("receipts_over_bound")
        seen_fingerprints = set()
        seen_ids = set()
        for index, rec in enumerate(receipts):
            for defect in validate_receipt(rec):
                defects.append(f"receipt[{index}].{defect}")
            if type(rec) is dict:
                fingerprint = rec.get("fingerprint")
                if type(fingerprint) is str:
                    if fingerprint in seen_fingerprints:
                        defects.append(f"receipt[{index}].duplicate_fingerprint")
                    seen_fingerprints.add(fingerprint)
                receipt_id = rec.get("receipt_id")
                if type(receipt_id) is str:
                    if receipt_id in seen_ids:
                        defects.append(f"receipt[{index}].duplicate_receipt_id")
                    seen_ids.add(receipt_id)
    if defects:
        raise Refusal("LEDGER_INVALID", defects)
    return True


def read_ledger(path):
    """Reload persisted receipt state; a missing file is a fresh start."""
    try:
        with open(path, "rb") as handle:
            raw = handle.read(MAX_LEDGER + 1)
    except FileNotFoundError:
        return new_ledger()
    except OSError as exc:
        raise Refusal("LEDGER_UNREADABLE", [f"ledger_read:{type(exc).__name__}"])
    if len(raw) > MAX_LEDGER:
        raise Refusal("LEDGER_TOO_LARGE", ["ledger_over_bound"])
    try:
        ledger = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError, RecursionError):
        raise Refusal("LEDGER_UNDECODABLE", ["ledger_not_json"])
    validate_ledger(ledger)
    return ledger


def write_ledger(path, ledger):
    """Atomic persist: sibling temporary file, fsync, then os.replace."""
    payload = (canonical(ledger) + "\n").encode("utf-8")
    if len(payload) > MAX_LEDGER:
        raise Refusal("LEDGER_TOO_LARGE", ["ledger_over_bound"])
    directory = os.path.dirname(os.path.abspath(path))
    descriptor, temporary = tempfile.mkstemp(prefix=".receipt-", dir=directory)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


UNSERIALIZABLE = object()


def bound_result(result):
    """Canonical JSON result bounded by MAX_RESULT, else a bounded digest form.

    Returns UNSERIALIZABLE when the value has no canonical JSON form; a plain
    JSON ``null`` result stays a legitimate stored result (``None``).
    """
    try:
        raw = canonical(result)
    except (TypeError, ValueError, RecursionError):
        return UNSERIALIZABLE
    encoded = raw.encode("utf-8")
    if len(encoded) <= MAX_RESULT:
        try:
            return json.loads(raw)
        except ValueError:
            return UNSERIALIZABLE
    return {"_bounded": True, "sha256": digest_str(raw), "bytes": len(encoded)}


def decision(verdict, reason, *, fingerprint=None, receipt=None, result=None,
             effect_count=0, next_action=NEXT_NONE, defects=(),
             envelope_sha256=UNKNOWN):
    """Stable decision dictionary; one shape for every verdict."""
    return {
        "schema": OUTPUT,
        "verdict": verdict,
        "reason": reason,
        "fingerprint": fingerprint,
        "receipt_id": receipt["receipt_id"] if receipt else None,
        "status": receipt["status"] if receipt else None,
        "receipt": copy.deepcopy(receipt),
        "result": copy.deepcopy(result),
        "effect_count": effect_count,
        "next_action": next_action,
        "defects": sorted(set(defects)),
        "envelope_sha256": envelope_sha256,
    }


def next_action_for(code):
    if code in {"CALL_INVALID", "ENVELOPE_INVALID", "STALE_REQUEST_SCHEMA",
                "INPUT_TOO_LARGE", "INPUT_UNDECODABLE"}:
        return NEXT_PROVIDE_CALL
    if code in {"LEDGER_TOO_LARGE", "LEDGER_FULL"}:
        return NEXT_ROTATE_LEDGER
    return NEXT_REPAIR_LEDGER


def restore(record, snapshot):
    record.clear()
    record.update(snapshot)


def try_write(path, ledger):
    """Persist or return the Refusal explaining why not; never raises."""
    try:
        write_ledger(path, ledger)
        return None
    except Refusal as exc:
        return exc
    except OSError:
        return Refusal("LEDGER_WRITE_FAILED", ["ledger_write_failed"])


def execute_once(path, ledger, call, fingerprint, now, executor, sha):
    """Fresh call: durable intent, single execution, bounded completion."""
    if executor is None:
        return decision(REFUSE, "EXECUTOR_REQUIRED", fingerprint=fingerprint,
                        next_action=NEXT_PROVIDE_EXECUTOR, envelope_sha256=sha)
    record = intent_receipt(fingerprint, call, now)
    if len(ledger["receipts"]) + 1 > MAX_RECEIPTS:
        return decision(REFUSE, "LEDGER_FULL", fingerprint=fingerprint,
                        next_action=NEXT_ROTATE_LEDGER, envelope_sha256=sha)
    ledger["receipts"].append(record)
    failure = try_write(path, ledger)
    if failure is not None:
        ledger["receipts"].remove(record)
        return decision(REFUSE, failure.code, fingerprint=fingerprint,
                        defects=failure.defects, next_action=next_action_for(failure.code),
                        envelope_sha256=sha)
    try:
        result = executor(copy.deepcopy(call))
    except Exception:
        # Effect state is unknown: record it, never resend automatically.
        snapshot = copy.deepcopy(record)
        record["status"] = UNKNOWN
        record["reason"] = "EXECUTOR_FAILED"
        if try_write(path, ledger) is not None:
            restore(record, snapshot)
        return decision(REFUSE, "TOOL_EXECUTION_FAILED", fingerprint=fingerprint,
                        receipt=record, effect_count=1, next_action=NEXT_CONFIRM_EFFECT,
                        envelope_sha256=sha)
    stored = bound_result(result)
    if stored is UNSERIALIZABLE:
        return decision(REFUSE, "RESULT_NOT_SERIALIZABLE", fingerprint=fingerprint,
                        receipt=record, effect_count=1, next_action=NEXT_CONFIRM_EFFECT,
                        envelope_sha256=sha)
    snapshot = copy.deepcopy(record)
    record["status"] = COMPLETED
    record["result"] = stored
    failure = try_write(path, ledger)
    if failure is not None:
        restore(record, snapshot)
        return decision(REFUSE, "RESULT_PERSIST_FAILED", fingerprint=fingerprint,
                        receipt=record, effect_count=1, next_action=NEXT_CONFIRM_EFFECT,
                        envelope_sha256=sha)
    return decision(EXECUTED, "EFFECT_EXECUTED_ONCE", fingerprint=fingerprint,
                    receipt=record, result=stored, effect_count=1,
                    next_action=NEXT_NONE, envelope_sha256=sha)


def replay(envelope, executor=None):
    """Reload persisted receipt state and decide; never re-runs a done effect."""
    sha = envelope_sha(envelope)
    try:
        path, call, now = validate_envelope(envelope)
    except Refusal as exc:
        return decision(REFUSE, exc.code, defects=exc.defects,
                        next_action=next_action_for(exc.code), envelope_sha256=sha)
    fingerprint = fingerprint_call(call)
    try:
        ledger = read_ledger(path)
    except Refusal as exc:
        return decision(REFUSE, exc.code, fingerprint=fingerprint,
                        defects=exc.defects, next_action=next_action_for(exc.code),
                        envelope_sha256=sha)
    record = None
    for candidate in ledger["receipts"]:
        if candidate.get("fingerprint") == fingerprint:
            record = candidate
            break
    if record is None:
        return execute_once(path, ledger, call, fingerprint, now, executor, sha)
    if record["created_at_epoch"] > now:
        return decision(REFUSE, "RECEIPT_FROM_FUTURE", fingerprint=fingerprint,
                        receipt=record, effect_count=1,
                        next_action=NEXT_REPAIR_LEDGER, envelope_sha256=sha)
    if record["status"] == COMPLETED:
        if record["reinjected"] == 1:
            return decision(REFUSE, "RESULT_ALREADY_REINJECTED",
                            fingerprint=fingerprint, receipt=record, effect_count=1,
                            next_action=NEXT_NONE, envelope_sha256=sha)
        snapshot = copy.deepcopy(record)
        record["reinjected"] = 1
        failure = try_write(path, ledger)
        if failure is not None:
            restore(record, snapshot)
            return decision(REFUSE, failure.code, fingerprint=fingerprint,
                            receipt=record, defects=failure.defects,
                            next_action=next_action_for(failure.code),
                            envelope_sha256=sha)
        return decision(REINJECTED, "EFFECT_ALREADY_COMPLETED",
                        fingerprint=fingerprint, receipt=record,
                        result=record["result"], effect_count=1,
                        next_action=NEXT_NONE, envelope_sha256=sha)
    previous = record["status"]
    snapshot = copy.deepcopy(record)
    record["status"] = UNKNOWN
    record["reconciled_at_epoch"] = now
    failure = try_write(path, ledger)
    if failure is not None:
        restore(record, snapshot)
        return decision(REFUSE, failure.code, fingerprint=fingerprint,
                        receipt=record, defects=failure.defects,
                        next_action=next_action_for(failure.code),
                        envelope_sha256=sha)
    return decision(RECONCILED, f"RECEIPT_{previous}_RECONCILED",
                    fingerprint=fingerprint, receipt=record, effect_count=1,
                    next_action=NEXT_CONFIRM_EFFECT, envelope_sha256=sha)


def main(argv=None, *, source=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.parse_args(argv)
    raw = b""
    try:
        raw = (sys.stdin.buffer if source is None else source).read(MAX_ENVELOPE + 1)
        need(0 < len(raw) <= MAX_ENVELOPE, "INPUT_TOO_LARGE", ["envelope_over_bound"])
        envelope = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError, TypeError, RecursionError, OSError, Refusal) as exc:
        code = exc.code if isinstance(exc, Refusal) else "INPUT_UNDECODABLE"
        defects = exc.defects if isinstance(exc, Refusal) else ["input_undecodable"]
        print(canonical(decision(REFUSE, code, defects=defects,
                                 next_action=next_action_for(code))))
        return EXIT_REFUSED
    document = replay(envelope)  # restart recovery never executes a tool
    print(canonical(document))
    if document["verdict"] in (EXECUTED, REINJECTED):
        return EXIT_OK
    if document["verdict"] == RECONCILED:
        return EXIT_RECONCILED
    return EXIT_REFUSED


if __name__ == "__main__":
    raise SystemExit(main())
