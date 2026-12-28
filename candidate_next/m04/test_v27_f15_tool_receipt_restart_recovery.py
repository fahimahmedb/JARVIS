"""Nominal, boundary and adversarial tests for v27_f15_tool_receipt_restart_recovery (DEV candidate).

Run: python3 -m unittest discover -s candidate_next/m04 -p test_v27_f15_tool_receipt_restart_recovery.py
Scope: local bounded fixtures only, no model call, no network call, no
external effect, zero skipped tests.
"""
import copy
import io
import json
import os
import pathlib
import socket
import sys
import tempfile
import unittest
import urllib.request
from contextlib import redirect_stdout
from unittest.mock import patch

sys_path_root = str(pathlib.Path(__file__).resolve().parent)
sys.path.insert(0, sys_path_root)
import v27_f15_tool_receipt_restart_recovery as recovery

NOW = 1766100000
MISSING = object()
DECISION_KEYS = {"schema", "verdict", "reason", "fingerprint", "receipt_id",
                 "status", "receipt", "result", "effect_count", "next_action",
                 "defects", "envelope_sha256"}


def make_call(**over):
    call = {"call_id": "send-1", "tool": "F15", "args": {"channel": "local", "n": 1}}
    call.update(over)
    return call


class Recorder:
    """Executor double that counts invocations and optionally fails."""

    def __init__(self, result=MISSING, error=None):
        self.calls = []
        self.result = {"delivered": 1} if result is MISSING else result
        self.error = error

    def __call__(self, call):
        self.calls.append(copy.deepcopy(call))
        if self.error is not None:
            raise self.error
        return copy.deepcopy(self.result)

    @property
    def count(self):
        return len(self.calls)


def pending_fixture(call, at=NOW):
    return recovery.intent_receipt(recovery.fingerprint_call(call), call, at)


def completed_fixture(call, at=NOW, result=None, reinjected=0):
    rec = pending_fixture(call, at)
    rec["status"] = recovery.COMPLETED
    rec["result"] = recovery.bound_result({"ok": True} if result is None else result)
    rec["reinjected"] = reinjected
    return rec


def unknown_fixture(call, at=NOW, reason="EXECUTOR_FAILED"):
    rec = pending_fixture(call, at)
    rec["status"] = recovery.UNKNOWN
    rec["reason"] = reason
    return rec


def ledger_of(*records):
    return {"schema": recovery.LEDGER_SCHEMA, "receipts": list(records)}


def blob_call(size):
    """Call whose canonical form is exactly ``size`` bytes."""
    overhead = len(recovery.canonical(make_call(args={"blob": ""})).encode("utf-8"))
    return make_call(args={"blob": "x" * (size - overhead)})


class LedgerCase(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.dir = holder.name
        self.ledger_path = os.path.join(self.dir, "ledger.json")

    def env(self, call=None, now=NOW, path=None):
        return {"schema": recovery.REQUEST,
                "ledger_path": self.ledger_path if path is None else path,
                "call": make_call() if call is None else call,
                "now_epoch": now}

    def save(self, ledger):
        with open(self.ledger_path, "w", encoding="utf-8") as handle:
            handle.write(recovery.canonical(ledger))

    def load(self):
        with open(self.ledger_path, encoding="utf-8") as handle:
            return json.load(handle)

    def raw(self):
        with open(self.ledger_path, "rb") as handle:
            return handle.read()

    def receipts(self):
        return self.load()["receipts"]

    def records_for(self, call):
        fingerprint = recovery.fingerprint_call(call)
        return [rec for rec in self.receipts() if rec["fingerprint"] == fingerprint]

    def run_replay(self, executor=None, **kwargs):
        return recovery.replay(self.env(**kwargs), executor)


class FreshExecutionTest(LedgerCase):
    def test_fresh_call_executes_once_and_persists_completed(self):
        recorder = Recorder(result={"delivered": "ok"})
        doc = self.run_replay(executor=recorder)
        self.assertEqual(doc["verdict"], recovery.EXECUTED)
        self.assertEqual(doc["reason"], "EFFECT_EXECUTED_ONCE")
        self.assertEqual(recorder.count, 1)
        self.assertEqual(doc["effect_count"], 1)
        self.assertEqual(doc["next_action"], recovery.NEXT_NONE)
        self.assertEqual(doc["result"], {"delivered": "ok"})
        stored = self.receipts()[0]
        self.assertEqual(stored["status"], recovery.COMPLETED)
        self.assertEqual(stored["result"], {"delivered": "ok"})
        self.assertEqual(stored["reinjected"], 0)
        self.assertEqual(doc["receipt_id"], stored["receipt_id"])

    def test_absent_ledger_file_is_created_on_first_send(self):
        self.assertFalse(os.path.exists(self.ledger_path))
        doc = self.run_replay(executor=Recorder())
        self.assertEqual(doc["verdict"], recovery.EXECUTED)
        self.assertTrue(os.path.exists(self.ledger_path))
        self.assertEqual(self.load()["schema"], recovery.LEDGER_SCHEMA)

    def test_executor_none_on_fresh_call_refuses_without_creating_ledger(self):
        doc = self.run_replay(executor=None)
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(doc["reason"], "EXECUTOR_REQUIRED")
        self.assertEqual(doc["next_action"], recovery.NEXT_PROVIDE_EXECUTOR)
        self.assertEqual(doc["effect_count"], 0)
        self.assertFalse(os.path.exists(self.ledger_path))

    def test_unwritable_ledger_path_refuses_before_execution(self):
        recorder = Recorder()
        path = os.path.join(self.dir, "missing", "ledger.json")
        doc = self.run_replay(executor=recorder, path=path)
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(doc["reason"], "LEDGER_WRITE_FAILED")
        self.assertEqual(recorder.count, 0)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "missing")))

    def test_completed_effect_is_never_reexecuted_on_restart(self):
        first = Recorder(result={"n": 1})
        self.assertEqual(self.run_replay(executor=first)["verdict"], recovery.EXECUTED)
        second = Recorder()
        doc = self.run_replay(executor=second)
        self.assertEqual(doc["verdict"], recovery.REINJECTED)
        self.assertEqual(second.count, 0)

    def test_restart_reloads_persisted_receipt_state(self):
        self.assertEqual(self.run_replay(executor=Recorder())["verdict"],
                         recovery.EXECUTED)
        persisted = self.load()["receipts"][0]
        self.assertEqual(persisted["status"], recovery.COMPLETED)
        doc = self.run_replay(executor=Recorder())
        self.assertEqual(doc["receipt_id"], persisted["receipt_id"])
        self.assertEqual(doc["status"], recovery.COMPLETED)
        self.assertEqual(doc["fingerprint"], persisted["fingerprint"])

    def test_module_does_not_mutate_input_envelope(self):
        envelope = self.env()
        before = recovery.canonical(envelope)
        recovery.replay(envelope, executor=Recorder())
        self.assertEqual(recovery.canonical(envelope), before)

    def test_no_network_or_socket_during_replay(self):
        with patch.object(socket, "socket",
                          side_effect=AssertionError("socket")), \
                patch.object(urllib.request, "urlopen",
                             side_effect=AssertionError("fetch")):
            doc = self.run_replay(executor=Recorder())
        self.assertEqual(doc["verdict"], recovery.EXECUTED)


class RestartReplayTest(LedgerCase):
    def test_result_is_reinjected_exactly_once_then_refused(self):
        self.assertEqual(self.run_replay(executor=Recorder(result={"n": 7}))["verdict"],
                         recovery.EXECUTED)
        first = self.run_replay(executor=Recorder())
        self.assertEqual(first["verdict"], recovery.REINJECTED)
        self.assertEqual(first["result"], {"n": 7})
        self.assertEqual(self.receipts()[0]["reinjected"], 1)
        second = self.run_replay(executor=Recorder())
        self.assertEqual(second["verdict"], recovery.REFUSE)
        self.assertEqual(second["reason"], "RESULT_ALREADY_REINJECTED")
        self.assertIsNone(second["result"])
        self.assertEqual(second["effect_count"], 1)
        self.assertEqual(second["next_action"], recovery.NEXT_NONE)
        self.assertEqual(self.receipts()[0]["reinjected"], 1)

    def test_reinjected_flag_survives_a_further_restart(self):
        self.run_replay(executor=Recorder())
        self.run_replay(executor=Recorder())
        third = self.run_replay(executor=Recorder())
        self.assertEqual(third["verdict"], recovery.REFUSE)
        self.assertEqual(third["reason"], "RESULT_ALREADY_REINJECTED")

    def test_completed_json_null_result_is_still_a_completion(self):
        self.assertEqual(self.run_replay(executor=Recorder(result=None))["verdict"],
                         recovery.EXECUTED)
        stored = self.receipts()[0]
        self.assertIn("result", stored)
        self.assertIsNone(stored["result"])
        doc = self.run_replay(executor=Recorder())
        self.assertEqual(doc["verdict"], recovery.REINJECTED)
        self.assertIsNone(doc["result"])

    def test_atomic_write_leaves_no_temporary_files(self):
        self.run_replay(executor=Recorder())
        self.assertEqual(sorted(os.listdir(self.dir)), ["ledger.json"])

    def test_receipt_boundaries_do_not_leave_stray_files_after_refusal(self):
        recorder = Recorder()
        path = os.path.join(self.dir, "missing", "ledger.json")
        self.run_replay(executor=recorder, path=path)
        self.assertEqual(os.listdir(self.dir), [])


class ReconciliationTest(LedgerCase):
    def test_pending_receipt_reconciles_to_single_effect_record(self):
        self.save(ledger_of(pending_fixture(make_call())))
        recorder = Recorder()
        doc = self.run_replay(executor=recorder)
        self.assertEqual(doc["verdict"], recovery.RECONCILED)
        self.assertEqual(doc["reason"], "RECEIPT_PENDING_RECONCILED")
        self.assertEqual(recorder.count, 0)
        self.assertEqual(doc["effect_count"], 1)
        self.assertEqual(doc["next_action"], recovery.NEXT_CONFIRM_EFFECT)
        self.assertIsNone(doc["result"])
        stored = self.receipts()
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["status"], recovery.UNKNOWN)
        self.assertEqual(stored[0]["reconciled_at_epoch"], NOW)

    def test_unknown_receipt_reconciles_and_exposes_next_action(self):
        self.save(ledger_of(unknown_fixture(make_call())))
        recorder = Recorder()
        doc = self.run_replay(executor=recorder)
        self.assertEqual(doc["verdict"], recovery.RECONCILED)
        self.assertEqual(doc["reason"], "RECEIPT_UNKNOWN_RECONCILED")
        self.assertEqual(doc["next_action"], recovery.NEXT_CONFIRM_EFFECT)
        self.assertEqual(recorder.count, 0)
        self.assertEqual(len(self.receipts()), 1)
        self.assertEqual(self.receipts()[0]["status"], recovery.UNKNOWN)

    def test_repeated_reconciliation_keeps_one_effect_record(self):
        self.save(ledger_of(pending_fixture(make_call())))
        first = self.run_replay(executor=Recorder())
        second = self.run_replay(executor=Recorder(), now=NOW + 60)
        self.assertEqual(first["verdict"], recovery.RECONCILED)
        self.assertEqual(second["verdict"], recovery.RECONCILED)
        records = self.records_for(make_call())
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["reconciled_at_epoch"], NOW + 60)
        self.assertEqual(second["effect_count"], 1)

    def test_receipt_created_equal_to_now_is_not_from_the_future(self):
        self.save(ledger_of(pending_fixture(make_call(), at=NOW)))
        doc = self.run_replay(executor=Recorder(), now=NOW)
        self.assertEqual(doc["verdict"], recovery.RECONCILED)

    def test_receipt_from_future_is_refused_without_execution(self):
        fixture = pending_fixture(make_call(), at=NOW + 60)
        self.save(ledger_of(fixture))
        before = self.raw()
        recorder = Recorder()
        doc = self.run_replay(executor=recorder, now=NOW)
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(doc["reason"], "RECEIPT_FROM_FUTURE")
        self.assertEqual(recorder.count, 0)
        self.assertEqual(self.raw(), before)


class CrashRecoveryTest(LedgerCase):
    def test_executor_failure_marks_unknown_and_never_resends(self):
        recorder = Recorder(error=ValueError("boom"))
        doc = self.run_replay(executor=recorder)
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(doc["reason"], "TOOL_EXECUTION_FAILED")
        self.assertEqual(doc["next_action"], recovery.NEXT_CONFIRM_EFFECT)
        self.assertEqual(recorder.count, 1)
        stored = self.receipts()[0]
        self.assertEqual(stored["status"], recovery.UNKNOWN)
        self.assertEqual(stored["reason"], "EXECUTOR_FAILED")
        retry = Recorder()
        second = self.run_replay(executor=retry)
        self.assertEqual(second["verdict"], recovery.RECONCILED)
        self.assertEqual(retry.count, 0)
        self.assertEqual(recorder.count, 1)

    def test_keyboard_interrupt_leaves_pending_intent(self):
        def interrupt(call):
            raise KeyboardInterrupt()

        with self.assertRaises(KeyboardInterrupt):
            self.run_replay(executor=interrupt)
        stored = self.receipts()
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["status"], recovery.PENDING)

    def test_replay_after_interrupt_reconciles_without_second_send(self):
        def interrupt(call):
            raise KeyboardInterrupt()

        with self.assertRaises(KeyboardInterrupt):
            self.run_replay(executor=interrupt)
        recorder = Recorder()
        doc = self.run_replay(executor=recorder)
        self.assertEqual(doc["verdict"], recovery.RECONCILED)
        self.assertEqual(doc["reason"], "RECEIPT_PENDING_RECONCILED")
        self.assertEqual(recorder.count, 0)
        self.assertEqual(len(self.records_for(make_call())), 1)
        self.assertEqual(doc["receipt"]["status"], recovery.UNKNOWN)

    def test_unserializable_result_refuses_then_reconciles_on_replay(self):
        recorder = Recorder(result=object())
        doc = self.run_replay(executor=recorder)
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(doc["reason"], "RESULT_NOT_SERIALIZABLE")
        self.assertEqual(doc["next_action"], recovery.NEXT_CONFIRM_EFFECT)
        self.assertEqual(recorder.count, 1)
        self.assertEqual(self.receipts()[0]["status"], recovery.PENDING)
        retry = Recorder()
        second = self.run_replay(executor=retry)
        self.assertEqual(second["verdict"], recovery.RECONCILED)
        self.assertEqual(retry.count, 0)

    def test_crash_between_execution_and_persist_never_duplicates_effect(self):
        real_write = recovery.write_ledger
        state = {"calls": 0}

        def flaky(path, ledger):
            state["calls"] += 1
            if state["calls"] >= 2:
                raise OSError("crash before receipt persistence")
            return real_write(path, ledger)

        recorder = Recorder()
        with patch.object(recovery, "write_ledger", side_effect=flaky):
            doc = self.run_replay(executor=recorder)
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(doc["reason"], "RESULT_PERSIST_FAILED")
        self.assertEqual(recorder.count, 1)
        self.assertEqual(self.receipts()[0]["status"], recovery.PENDING)
        retry = Recorder()
        second = self.run_replay(executor=retry)
        self.assertEqual(second["verdict"], recovery.RECONCILED)
        self.assertEqual(retry.count, 0)
        self.assertEqual(recorder.count, 1)
        self.assertEqual(len(self.records_for(make_call())), 1)


class BoundaryTest(LedgerCase):
    def test_result_exactly_at_bound_is_stored_verbatim(self):
        value = "x" * (recovery.MAX_RESULT - 2)
        self.assertEqual(len(recovery.canonical(value).encode("utf-8")),
                         recovery.MAX_RESULT)
        self.assertEqual(self.run_replay(executor=Recorder(result=value))["verdict"],
                         recovery.EXECUTED)
        self.assertEqual(self.receipts()[0]["result"], value)
        doc = self.run_replay(executor=Recorder())
        self.assertEqual(doc["verdict"], recovery.REINJECTED)
        self.assertEqual(doc["result"], value)

    def test_result_one_byte_over_bound_is_bounded_not_dropped(self):
        value = "x" * (recovery.MAX_RESULT - 1)
        self.assertEqual(self.run_replay(executor=Recorder(result=value))["verdict"],
                         recovery.EXECUTED)
        stored = self.receipts()[0]["result"]
        self.assertIs(stored["_bounded"], True)
        self.assertEqual(stored["bytes"], recovery.MAX_RESULT + 1)
        self.assertEqual(stored["sha256"], recovery.digest_str(recovery.canonical(value)))
        self.assertLessEqual(len(recovery.canonical(stored).encode("utf-8")),
                             recovery.MAX_RESULT)
        doc = self.run_replay(executor=Recorder())
        self.assertEqual(doc["verdict"], recovery.REINJECTED)
        self.assertEqual(doc["result"], stored)

    def test_ledger_accepts_receipts_up_to_bound(self):
        records = [completed_fixture(make_call(call_id=f"other-{index}"))
                   for index in range(recovery.MAX_RECEIPTS - 1)]
        self.save(ledger_of(*records))
        doc = self.run_replay(executor=Recorder())
        self.assertEqual(doc["verdict"], recovery.EXECUTED)
        self.assertEqual(len(self.receipts()), recovery.MAX_RECEIPTS)

    def test_full_ledger_refuses_without_execution(self):
        records = [completed_fixture(make_call(call_id=f"other-{index}"))
                   for index in range(recovery.MAX_RECEIPTS)]
        self.save(ledger_of(*records))
        before = self.raw()
        recorder = Recorder()
        doc = self.run_replay(executor=recorder)
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(doc["reason"], "LEDGER_FULL")
        self.assertEqual(doc["next_action"], recovery.NEXT_ROTATE_LEDGER)
        self.assertEqual(recorder.count, 0)
        self.assertEqual(self.raw(), before)

    def test_ledger_over_receipt_bound_is_corrupt(self):
        records = [completed_fixture(make_call(call_id=f"other-{index}"))
                   for index in range(recovery.MAX_RECEIPTS + 1)]
        self.save(ledger_of(*records))
        recorder = Recorder()
        doc = self.run_replay(executor=recorder)
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(doc["reason"], "LEDGER_INVALID")
        self.assertIn("receipts_over_bound", doc["defects"])
        self.assertEqual(recorder.count, 0)

    def test_call_exactly_at_size_bound_executes(self):
        recorder = Recorder()
        doc = self.run_replay(executor=recorder, call=blob_call(recovery.MAX_CALL))
        self.assertEqual(doc["verdict"], recovery.EXECUTED)
        self.assertEqual(recorder.count, 1)

    def test_call_one_byte_over_size_bound_is_refused(self):
        recorder = Recorder()
        doc = self.run_replay(executor=recorder,
                              call=blob_call(recovery.MAX_CALL + 1))
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(doc["reason"], "CALL_INVALID")
        self.assertIn("call_over_bound", doc["defects"])
        self.assertEqual(recorder.count, 0)
        self.assertFalse(os.path.exists(self.ledger_path))

    def test_call_id_length_boundary(self):
        ok = make_call(call_id="a" * 32)
        self.assertEqual(self.run_replay(executor=Recorder(), call=ok)["verdict"],
                         recovery.EXECUTED)
        recorder = Recorder()
        doc = self.run_replay(executor=recorder, call=make_call(call_id="a" * 33))
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertIn("call_id_pattern", doc["defects"])
        self.assertEqual(recorder.count, 0)

    def test_tool_pattern_boundaries(self):
        for tool in ("f15", "", "F15_X", "X" * 17):
            recorder = Recorder()
            doc = self.run_replay(executor=recorder, call=make_call(tool=tool))
            self.assertEqual(doc["verdict"], recovery.REFUSE, tool)
            self.assertEqual(doc["reason"], "CALL_INVALID", tool)
            self.assertEqual(recorder.count, 0)
            self.assertFalse(os.path.exists(self.ledger_path), tool)
        self.assertEqual(self.run_replay(executor=Recorder(),
                                         call=make_call(tool="F15"))["verdict"],
                         recovery.EXECUTED)

    def test_ledger_at_exact_byte_bound_is_readable(self):
        self.save(ledger_of(pending_fixture(make_call())))
        padding = recovery.MAX_LEDGER - len(self.raw())
        with open(self.ledger_path, "ab") as handle:
            handle.write(b" " * padding)
        self.assertEqual(len(self.raw()), recovery.MAX_LEDGER)
        doc = self.run_replay(executor=Recorder())
        self.assertEqual(doc["verdict"], recovery.RECONCILED)

    def test_ledger_one_byte_over_byte_bound_is_refused(self):
        self.save(ledger_of(pending_fixture(make_call())))
        padding = recovery.MAX_LEDGER + 1 - len(self.raw())
        with open(self.ledger_path, "ab") as handle:
            handle.write(b" " * padding)
        recorder = Recorder()
        doc = self.run_replay(executor=recorder)
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(doc["reason"], "LEDGER_TOO_LARGE")
        self.assertEqual(recorder.count, 0)

    def test_empty_ledger_file_is_refused(self):
        with open(self.ledger_path, "wb"):
            pass
        recorder = Recorder()
        doc = self.run_replay(executor=recorder)
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(doc["reason"], "LEDGER_UNDECODABLE")
        self.assertEqual(recorder.count, 0)

    def test_directory_as_ledger_path_is_unreadable(self):
        recorder = Recorder()
        doc = self.run_replay(executor=recorder, path=self.dir)
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(doc["reason"], "LEDGER_UNREADABLE")
        self.assertEqual(recorder.count, 0)


class CorruptLedgerTest(LedgerCase):
    def corrupt(self, mutate):
        ledger = ledger_of(completed_fixture(make_call()))
        mutate(ledger["receipts"][0])
        self.save(ledger)

    def refused(self):
        recorder = Recorder()
        doc = self.run_replay(executor=recorder)
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(recorder.count, 0)
        self.assertIsNone(doc["receipt"])
        self.assertIsNone(doc["status"])
        self.assertIsNone(doc["result"])
        self.assertEqual(doc["effect_count"], 0)
        self.assertTrue(doc["defects"])
        return doc

    def test_undecodable_ledger_is_refused_without_execution(self):
        with open(self.ledger_path, "wb") as handle:
            handle.write(b'{"schema":"JARVIS')
        doc = self.refused()
        self.assertEqual(doc["reason"], "LEDGER_UNDECODABLE")
        self.assertEqual(doc["next_action"], recovery.NEXT_REPAIR_LEDGER)

    def test_non_object_ledger_is_refused(self):
        with open(self.ledger_path, "w", encoding="utf-8") as handle:
            handle.write("[]")
        doc = self.refused()
        self.assertEqual(doc["reason"], "LEDGER_INVALID")
        self.assertIn("ledger_not_object", doc["defects"])

    def test_stale_ledger_schema_is_refused(self):
        ledger = ledger_of(completed_fixture(make_call()))
        ledger["schema"] = recovery.LEDGER_SCHEMA + "0"
        self.save(ledger)
        doc = self.refused()
        self.assertEqual(doc["reason"], "STALE_LEDGER_SCHEMA")
        self.assertIn("ledger_schema", doc["defects"])

    def test_stale_receipt_schema_is_refused(self):
        self.corrupt(lambda rec: rec.update(schema=recovery.RECEIPT_SCHEMA + "0"))
        doc = self.refused()
        self.assertIn("receipt[0].stale_receipt_schema", doc["defects"])

    def test_record_missing_required_field_is_refused(self):
        self.corrupt(lambda rec: rec.pop("reinjected"))
        doc = self.refused()
        self.assertIn("receipt[0].missing_fields", doc["defects"])

    def test_unknown_extra_field_in_record_is_refused(self):
        self.corrupt(lambda rec: rec.update(mystery=1))
        doc = self.refused()
        self.assertIn("receipt[0].unknown_fields", doc["defects"])

    def test_invalid_status_is_refused(self):
        self.corrupt(lambda rec: rec.update(status="DONE"))
        doc = self.refused()
        self.assertIn("receipt[0].status_invalid", doc["defects"])

    def test_forged_receipt_id_is_refused(self):
        self.corrupt(lambda rec: rec.update(receipt_id=recovery.digest_str("forged")))
        doc = self.refused()
        self.assertIn("receipt[0].receipt_id_mismatch", doc["defects"])

    def test_completed_without_result_is_refused(self):
        self.corrupt(lambda rec: rec.pop("result"))
        doc = self.refused()
        self.assertIn("receipt[0].result_missing", doc["defects"])

    def test_pending_with_result_is_refused(self):
        ledger = ledger_of(pending_fixture(make_call()))
        ledger["receipts"][0]["result"] = {"ok": True}
        self.save(ledger)
        doc = self.refused()
        self.assertIn("receipt[0].result_unexpected", doc["defects"])

    def test_reason_on_completed_is_refused(self):
        self.corrupt(lambda rec: rec.update(reason="why-not"))
        doc = self.refused()
        self.assertIn("receipt[0].reason_not_admitted", doc["defects"])

    def test_reinjected_flag_out_of_range_is_refused(self):
        self.corrupt(lambda rec: rec.update(reinjected=2))
        doc = self.refused()
        self.assertIn("receipt[0].reinjected_invalid", doc["defects"])

    def test_reinjected_on_pending_is_refused(self):
        ledger = ledger_of(pending_fixture(make_call()))
        ledger["receipts"][0]["reinjected"] = 1
        self.save(ledger)
        doc = self.refused()
        self.assertIn("receipt[0].reinjected_without_completion", doc["defects"])

    def test_oversized_stored_result_is_refused(self):
        self.corrupt(lambda rec: rec.update(result="x" * recovery.MAX_RESULT))
        doc = self.refused()
        self.assertIn("receipt[0].result_over_bound", doc["defects"])

    def test_duplicate_fingerprint_records_are_refused(self):
        first = completed_fixture(make_call())
        second = copy.deepcopy(first)
        second["call_id"] = first["call_id"]
        self.save(ledger_of(first, second))
        recorder = Recorder()
        doc = self.run_replay(executor=recorder)
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertIn("receipt[1].duplicate_fingerprint", doc["defects"])
        self.assertIn("receipt[1].duplicate_receipt_id", doc["defects"])
        self.assertEqual(recorder.count, 0)

    def test_corrupt_foreign_record_still_refuses_the_whole_ledger(self):
        own = completed_fixture(make_call())
        foreign = copy.deepcopy(own)
        foreign["fingerprint"] = recovery.digest_str("other-fingerprint")
        foreign["receipt_id"] = recovery.digest_value(
            {"fingerprint": foreign["fingerprint"], "kind": "receipt"})
        foreign["call_id"] = "other-call"
        foreign["status"] = "DONE"
        self.save(ledger_of(own, foreign))
        recorder = Recorder()
        doc = self.run_replay(executor=recorder)
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(doc["reason"], "LEDGER_INVALID")
        self.assertIn("receipt[1].status_invalid", doc["defects"])
        self.assertEqual(recorder.count, 0)


class EnvelopeGuardsTest(LedgerCase):
    def test_stale_request_schema_is_refused(self):
        envelope = self.env()
        envelope["schema"] = recovery.REQUEST + "0"
        doc = recovery.replay(envelope, executor=Recorder())
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(doc["reason"], "STALE_REQUEST_SCHEMA")
        self.assertEqual(doc["next_action"], recovery.NEXT_PROVIDE_CALL)

    def test_missing_request_schema_is_refused(self):
        envelope = self.env()
        envelope.pop("schema")
        doc = recovery.replay(envelope, executor=Recorder())
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(doc["reason"], "STALE_REQUEST_SCHEMA")

    def test_extra_envelope_key_is_refused(self):
        envelope = self.env()
        envelope["extra"] = 1
        doc = recovery.replay(envelope, executor=Recorder())
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(doc["reason"], "ENVELOPE_INVALID")
        self.assertIn("envelope_keys", doc["defects"])

    def test_negative_now_epoch_is_refused(self):
        envelope = self.env()
        envelope["now_epoch"] = -1
        doc = recovery.replay(envelope, executor=Recorder())
        self.assertEqual(doc["reason"], "ENVELOPE_INVALID")
        self.assertIn("now_epoch_invalid", doc["defects"])

    def test_boolean_now_epoch_is_refused(self):
        envelope = self.env()
        envelope["now_epoch"] = True
        doc = recovery.replay(envelope, executor=Recorder())
        self.assertEqual(doc["reason"], "ENVELOPE_INVALID")
        self.assertIn("now_epoch_invalid", doc["defects"])

    def test_empty_ledger_path_is_refused(self):
        doc = self.run_replay(executor=Recorder(), path="")
        self.assertEqual(doc["reason"], "ENVELOPE_INVALID")
        self.assertIn("ledger_path_invalid", doc["defects"])

    def test_non_object_call_is_refused(self):
        doc = self.run_replay(executor=Recorder(), call="not-a-call")
        self.assertEqual(doc["reason"], "CALL_INVALID")
        self.assertIn("call_not_object", doc["defects"])
        self.assertIsNone(doc["fingerprint"])

    def test_non_serializable_call_is_refused(self):
        doc = self.run_replay(executor=Recorder(), call=make_call(args={"bad": object()}))
        self.assertEqual(doc["reason"], "CALL_INVALID")
        self.assertIn("call_not_serializable", doc["defects"])

    def test_refused_call_leaves_existing_ledger_untouched(self):
        self.save(ledger_of(completed_fixture(make_call())))
        before = self.raw()
        recorder = Recorder()
        doc = self.run_replay(executor=recorder, call=make_call(call_id="Bad-Id"))
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertIn("call_id_pattern", doc["defects"])
        self.assertEqual(recorder.count, 0)
        self.assertEqual(self.raw(), before)

    def test_decision_shape_is_stable_for_every_verdict(self):
        executed = self.run_replay(executor=Recorder())
        reinjected = self.run_replay(executor=Recorder())
        self.save(ledger_of(pending_fixture(make_call())))
        reconciled = self.run_replay(executor=Recorder())
        self.save(ledger_of(completed_fixture(make_call(), reinjected=1)))
        refused = self.run_replay(executor=Recorder())
        for doc in (executed, reinjected, reconciled, refused):
            self.assertEqual(set(doc), DECISION_KEYS)
            self.assertEqual(doc["schema"], recovery.OUTPUT)
            self.assertIn(doc["verdict"],
                          {recovery.EXECUTED, recovery.REINJECTED,
                           recovery.RECONCILED, recovery.REFUSE})
            self.assertTrue(doc["envelope_sha256"] in {recovery.UNKNOWN}
                            or len(doc["envelope_sha256"]) == 64)


class CliTest(LedgerCase):
    def run_main(self, envelope=None, source=None, raw=None):
        if source is None:
            payload = raw if raw is not None else recovery.canonical(
                envelope if envelope is not None else self.env()).encode("utf-8")
            source = io.BytesIO(payload)
        out = io.StringIO()
        with redirect_stdout(out):
            code = recovery.main([], source=source)
        return code, json.loads(out.getvalue())

    def test_cli_reinjects_and_exits_zero(self):
        self.run_replay(executor=Recorder(result={"n": 9}))
        code, doc = self.run_main()
        self.assertEqual(code, recovery.EXIT_OK)
        self.assertEqual(doc["verdict"], recovery.REINJECTED)
        self.assertEqual(doc["result"], {"n": 9})

    def test_cli_reconcile_exits_three(self):
        self.save(ledger_of(pending_fixture(make_call())))
        code, doc = self.run_main()
        self.assertEqual(code, recovery.EXIT_RECONCILED)
        self.assertEqual(doc["verdict"], recovery.RECONCILED)
        self.assertEqual(doc["next_action"], recovery.NEXT_CONFIRM_EFFECT)

    def test_cli_corrupt_ledger_exits_two(self):
        with open(self.ledger_path, "wb") as handle:
            handle.write(b"not-json")
        code, doc = self.run_main()
        self.assertEqual(code, recovery.EXIT_REFUSED)
        self.assertEqual(doc["verdict"], recovery.REFUSE)
        self.assertEqual(doc["reason"], "LEDGER_UNDECODABLE")

    def test_cli_fresh_ledger_without_executor_exits_two(self):
        code, doc = self.run_main()
        self.assertEqual(code, recovery.EXIT_REFUSED)
        self.assertEqual(doc["reason"], "EXECUTOR_REQUIRED")
        self.assertFalse(os.path.exists(self.ledger_path))

    def test_cli_undecodable_input_exits_two(self):
        code, doc = self.run_main(raw=b"{oops")
        self.assertEqual(code, recovery.EXIT_REFUSED)
        self.assertEqual(doc["reason"], "INPUT_UNDECODABLE")
        self.assertIn("input_undecodable", doc["defects"])

    def test_cli_oversized_input_exits_two(self):
        code, doc = self.run_main(raw=b"x" * (recovery.MAX_ENVELOPE + 1))
        self.assertEqual(code, recovery.EXIT_REFUSED)
        self.assertEqual(doc["reason"], "INPUT_TOO_LARGE")
        self.assertEqual(doc["next_action"], recovery.NEXT_PROVIDE_CALL)

    def test_cli_uses_stdin_when_no_source_is_given(self):
        self.save(ledger_of(completed_fixture(make_call(), reinjected=1)))
        payload = recovery.canonical(self.env()).encode("utf-8")

        class FakeStdin:
            buffer = io.BytesIO(payload)

        out = io.StringIO()
        with patch.object(sys, "stdin", FakeStdin()):
            with redirect_stdout(out):
                code = recovery.main([])
        doc = json.loads(out.getvalue())
        self.assertEqual(code, recovery.EXIT_REFUSED)
        self.assertEqual(doc["reason"], "RESULT_ALREADY_REINJECTED")


if __name__ == "__main__":
    unittest.main()
