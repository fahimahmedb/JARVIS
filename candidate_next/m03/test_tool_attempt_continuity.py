"""B77/M03 DEV candidate -- nominal and negative tests of the tool-attempt
transition validator (``candidate_next/m03/tool_attempt_continuity.py``).

Every expectation is exact: refusal codes are matched byte for byte, log
trails (seq/action/from/to/result/code) are compared to literal tuples, counts
are literal, and the fixture source/result/record digests are pinned as
literal SHA-256 strings so an independent recipe can re-check them.

Run (the deterministic verification command of this batch):

    python3 -m unittest discover -s candidate_next/m03 -p test_tool_attempt_continuity.py
"""

from __future__ import annotations

import ast
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import tool_attempt_continuity as tac

# --- pinned fixture digests (sha256 of the exact bytes below) ---------------
SOURCE = b"jarvis-b77-m03/tool-attempt-source-fixture\n"
SOURCE_SHA256 = "c2ea31ed2a157d4c8ef3c6a6f402fa9f25dc1fa86d0e6d5fe289c74f24bc851f"
RESULT = b"jarvis-b77-m03/tool-attempt-result-fixture\n"
RESULT_SHA256 = "43e554fe08a2191c0497fd705a33d27c8a67e13a74ece38ba4f7f2b9a980471b"
ADMISSION = b"jarvis-b77-m03/job-admission-source-fixture\n"
ADMISSION_SHA256 = "4ebe8236b9e77a8807817509cf408249ee786fdc9e81ae3d41af972868e7b2f4"

JOB = "job-b77-fixture"
MISSION = "mission-b77-fixture"
ATTEMPT = "attempt-1"
SCOPE = "DEV_CANDIDATE_ONLY"
SCOPE_V2 = "DEV_CANDIDATE_ONLY_V2"
MODEL = "model-fixture"
BUDGET = "ZERO_ADDITIONAL_COST"
UNKNOWN_REASON = "send outcome ambiguous fixture"
WITHDRAW_REASON = "owner signed withdrawal fixture"

# Self-digest of the two admission fixtures (canonical payload sha256).
RECEIPT_SHA256 = "453d5cb7de6c7548db72aa4c023a5acd6b65ab4b52bd1ac40c5125a5928976a4"
RECEIPT_V2_SHA256 = "87af98cdb23cc0ba4c269fed5d1b13617db17e7dcb982149b279e4df567ae9a7"

TERMINAL_RECORD = {"outcome": "DONE", "result_sha256": RESULT_SHA256}


def receipt(**overrides):
    fields = dict(job_id=JOB, mission_id=MISSION, scope=SCOPE, scope_revision=1,
                  admitted_model=MODEL, admitted_budget=BUDGET, source_sha256=ADMISSION_SHA256)
    fields.update(overrides)
    return tac.JobReceipt.admit(**fields)


def register(ledger, attempt_id=ATTEMPT, source_sha256=SOURCE_SHA256, mission_id=MISSION,
             scope=SCOPE, scope_revision=1, retry_of=None):
    return ledger.register(mission_id=mission_id, attempt_id=attempt_id,
                           source_sha256=source_sha256, scope=scope,
                           scope_revision=scope_revision, retry_of=retry_of)


def send(ledger, attempt_id=ATTEMPT, scope=SCOPE, scope_revision=1, model=MODEL, budget=BUDGET):
    return ledger.send(attempt_id=attempt_id, scope=scope, scope_revision=scope_revision,
                       model=model, budget=budget)


def resend(ledger, attempt_id=ATTEMPT, scope=SCOPE, scope_revision=1, model=MODEL, budget=BUDGET):
    return ledger.resend(attempt_id=attempt_id, scope=scope, scope_revision=scope_revision,
                        model=model, budget=budget)


def complete(ledger, attempt_id=ATTEMPT, scope=SCOPE, scope_revision=1, outcome="DONE",
             result_sha256=RESULT_SHA256, source_sha256=SOURCE_SHA256):
    return ledger.complete(attempt_id=attempt_id, scope=scope, scope_revision=scope_revision,
                           outcome=outcome, result_sha256=result_sha256, source_sha256=source_sha256)


def withdraw(ledger, attempt_id=ATTEMPT, scope=SCOPE, scope_revision=1, reason=WITHDRAW_REASON):
    return ledger.withdraw(attempt_id=attempt_id, scope=scope, scope_revision=scope_revision, reason=reason)


def mark_unknown(ledger, attempt_id=ATTEMPT, scope=SCOPE, scope_revision=1, reason=UNKNOWN_REASON):
    return ledger.mark_unknown(attempt_id=attempt_id, scope=scope, scope_revision=scope_revision, reason=reason)


class ContinuityCase(unittest.TestCase):
    def setUp(self):
        self.job = receipt()
        self.ledger = tac.ToolAttemptContinuity(self.job)

    def refusal(self, code, fn, *args, **kwargs):
        """Assert an exact refusal code, both as ``str(exc)`` and ``exc.code``."""
        with self.assertRaises(tac.Refusal) as ctx:
            fn(*args, **kwargs)
        self.assertEqual(str(ctx.exception), code)
        self.assertEqual(ctx.exception.code, code)
        return ctx.exception

    def trail(self, ledger=None):
        return [(e["seq"], e["action"], e["attempt_id"], e["from_state"], e["to_state"],
                 e["result"], e["code"]) for e in (ledger or self.ledger).log()]

    def results(self, ledger=None):
        return [entry[5] for entry in self.trail(ledger)]


class NominalTests(ContinuityCase):
    def test_nominal_propose_send_complete_readback(self):
        self.assertEqual(register(self.ledger),
                         {"status": "PROPOSED", "mission_id": MISSION, "attempt_id": ATTEMPT, "retry_of": None})
        self.assertEqual(send(self.ledger),
                         {"status": "LOCAL_PROCESSING", "mission_id": MISSION,
                          "attempt_id": ATTEMPT, "send_count": 1})
        self.assertEqual(complete(self.ledger),
                         {"status": "TERMINAL", "mission_id": MISSION,
                          "attempt_id": ATTEMPT, "terminal": dict(TERMINAL_RECORD)})
        self.assertEqual(self.ledger.readback(ATTEMPT), {
            "schema": "B77-M03-TOOL-ATTEMPT-CONTINUITY/1",
            "job_id": JOB,
            "mission_id": MISSION,
            "attempt_id": ATTEMPT,
            "retry_of": None,
            "source_sha256": SOURCE_SHA256,
            "scope": SCOPE,
            "scope_revision": 1,
            "state": "TERMINAL",
            "send_count": 1,
            "terminal": dict(TERMINAL_RECORD),
            "unknown_reason": None,
            "withdrawn_reason": None,
            "resend_refusal_code": "RESEND_TERMINAL_REFUSED",
            "transitions": (
                {"seq": 1, "action": "register", "from_state": None, "to_state": "PROPOSED"},
                {"seq": 2, "action": "send", "from_state": "PROPOSED", "to_state": "LOCAL_PROCESSING"},
                {"seq": 3, "action": "complete", "from_state": "LOCAL_PROCESSING", "to_state": "TERMINAL"},
            ),
        })
        self.assertEqual(len(self.ledger), 1)
        self.assertEqual(self.ledger.attempts(), (ATTEMPT,))
        self.assertEqual(self.trail(), [
            (1, "register", ATTEMPT, None, "PROPOSED", "APPLIED", None),
            (2, "send", ATTEMPT, "PROPOSED", "LOCAL_PROCESSING", "APPLIED", None),
            (3, "complete", ATTEMPT, "LOCAL_PROCESSING", "TERMINAL", "APPLIED", None),
            (4, "readback", ATTEMPT, "TERMINAL", "TERMINAL", "READBACK", None),
        ])

    def test_nominal_local_processing_to_unknown(self):
        register(self.ledger)
        send(self.ledger)
        self.assertEqual(mark_unknown(self.ledger),
                         {"status": "UNKNOWN", "mission_id": MISSION, "attempt_id": ATTEMPT})
        snapshot = self.ledger.readback(ATTEMPT)
        self.assertEqual(snapshot["state"], "UNKNOWN")
        self.assertEqual(snapshot["unknown_reason"], UNKNOWN_REASON)
        self.assertEqual(snapshot["terminal"], None)
        self.assertEqual(snapshot["resend_refusal_code"], "RESEND_UNKNOWN_REFUSED")
        self.assertEqual(snapshot["transitions"], (
            {"seq": 1, "action": "register", "from_state": None, "to_state": "PROPOSED"},
            {"seq": 2, "action": "send", "from_state": "PROPOSED", "to_state": "LOCAL_PROCESSING"},
            {"seq": 3, "action": "mark_unknown", "from_state": "LOCAL_PROCESSING", "to_state": "UNKNOWN"},
        ))

    def test_nominal_withdraw_before_send(self):
        register(self.ledger)
        self.assertEqual(withdraw(self.ledger),
                         {"status": "WITHDRAWN", "mission_id": MISSION, "attempt_id": ATTEMPT})
        snapshot = self.ledger.readback(ATTEMPT)
        self.assertEqual(snapshot["state"], "WITHDRAWN")
        self.assertEqual(snapshot["withdrawn_reason"], WITHDRAW_REASON)
        self.assertEqual(snapshot["send_count"], 0)
        self.assertEqual(snapshot["resend_refusal_code"], "RESEND_WITHDRAWN_REFUSED")
        self.assertEqual(len(snapshot["transitions"]), 2)
        self.refusal("RESEND_WITHDRAWN_REFUSED", send, self.ledger)
        self.assertEqual(snapshot, self.ledger.readback(ATTEMPT))

    def test_nominal_continuity_successor_after_unknown(self):
        register(self.ledger)
        send(self.ledger)
        mark_unknown(self.ledger)
        self.assertEqual(register(self.ledger, attempt_id="attempt-2", retry_of=ATTEMPT),
                         {"status": "PROPOSED", "mission_id": MISSION,
                          "attempt_id": "attempt-2", "retry_of": ATTEMPT})
        send(self.ledger, attempt_id="attempt-2")
        complete(self.ledger, attempt_id="attempt-2")
        successor = self.ledger.readback("attempt-2")
        self.assertEqual(successor["retry_of"], ATTEMPT)
        self.assertEqual(successor["state"], "TERMINAL")
        self.assertEqual(successor["terminal"], dict(TERMINAL_RECORD))
        predecessor = self.ledger.readback(ATTEMPT)
        self.assertEqual((predecessor["state"], predecessor["send_count"]), ("UNKNOWN", 1))
        self.assertEqual(predecessor["unknown_reason"], UNKNOWN_REASON)
        self.assertEqual(len(self.ledger), 2)
        self.assertEqual(self.ledger.attempts(), (ATTEMPT, "attempt-2"))

    def test_nominal_register_dedupe_and_complete_idempotent(self):
        register(self.ledger)
        self.assertEqual(register(self.ledger),
                         {"status": "NO_CHANGE_REQUIRED", "mission_id": MISSION,
                          "attempt_id": ATTEMPT, "state": "PROPOSED"})
        send(self.ledger)
        complete(self.ledger)
        self.assertEqual(complete(self.ledger),
                         {"status": "NO_CHANGE_REQUIRED", "mission_id": MISSION,
                          "attempt_id": ATTEMPT, "terminal": dict(TERMINAL_RECORD)})
        self.assertEqual(len(self.ledger), 1)
        self.assertEqual(self.results(), ["APPLIED", "NO_CHANGE_REQUIRED", "APPLIED",
                                          "APPLIED", "NO_CHANGE_REQUIRED"])
        self.assertEqual(len(self.ledger.readback(ATTEMPT)["transitions"]), 3)

    def test_nominal_readback_claim_confirms_record(self):
        register(self.ledger)
        send(self.ledger)
        complete(self.ledger)
        claim = {
            "job_id": JOB, "mission_id": MISSION, "attempt_id": ATTEMPT, "retry_of": None,
            "source_sha256": SOURCE_SHA256, "scope": SCOPE, "scope_revision": 1,
            "state": "TERMINAL", "send_count": 1, "terminal": dict(TERMINAL_RECORD),
            "unknown_reason": None, "withdrawn_reason": None,
            "resend_refusal_code": "RESEND_TERMINAL_REFUSED",
        }
        self.assertEqual(sorted(claim), sorted(tac.CLAIM_FIELDS))
        self.assertEqual(len(claim), 13)
        confirmed = self.ledger.readback(ATTEMPT, claim)
        self.assertEqual(confirmed, self.ledger.readback(ATTEMPT))
        self.assertEqual(self.trail()[-1], (5, "readback", ATTEMPT, "TERMINAL", "TERMINAL",
                                            "READBACK", None))
        self.assertEqual(len(self.trail()), 5)


class NegativeTests(ContinuityCase):
    def test_negative_resend_unknown_refused(self):
        register(self.ledger)
        send(self.ledger)
        mark_unknown(self.ledger)
        self.refusal("RESEND_UNKNOWN_REFUSED", send, self.ledger)
        self.refusal("RESEND_UNKNOWN_REFUSED", resend, self.ledger)
        self.assertEqual(self.trail(), [
            (1, "register", ATTEMPT, None, "PROPOSED", "APPLIED", None),
            (2, "send", ATTEMPT, "PROPOSED", "LOCAL_PROCESSING", "APPLIED", None),
            (3, "mark_unknown", ATTEMPT, "LOCAL_PROCESSING", "UNKNOWN", "APPLIED", None),
            (4, "send", ATTEMPT, "UNKNOWN", "UNKNOWN", "REFUSED", "RESEND_UNKNOWN_REFUSED"),
            (5, "resend", ATTEMPT, "UNKNOWN", "UNKNOWN", "REFUSED", "RESEND_UNKNOWN_REFUSED"),
        ])
        snapshot = self.ledger.readback(ATTEMPT)
        self.assertEqual(snapshot["state"], "UNKNOWN")
        self.assertEqual(snapshot["send_count"], 1)
        self.assertEqual(snapshot["terminal"], None)
        self.assertEqual(len(snapshot["transitions"]), 3)

    def test_negative_resend_refused_in_every_state(self):
        observed = {}
        for state in ("PROPOSED", "LOCAL_PROCESSING", "TERMINAL", "UNKNOWN", "WITHDRAWN"):
            ledger = tac.ToolAttemptContinuity(receipt())
            register(ledger)
            if state == "LOCAL_PROCESSING":
                send(ledger)
            elif state == "TERMINAL":
                send(ledger)
                complete(ledger)
            elif state == "UNKNOWN":
                mark_unknown(ledger)
            elif state == "WITHDRAWN":
                withdraw(ledger)
            self.assertEqual(ledger.readback(ATTEMPT)["state"], state)
            self.refusal(tac.RESEND_REFUSAL[state], resend, ledger)
            observed[state] = tac.RESEND_REFUSAL[state]
        self.assertEqual(observed, {
            "PROPOSED": "RESEND_NOT_SENT_REFUSED",
            "LOCAL_PROCESSING": "RESEND_IN_FLIGHT_REFUSED",
            "TERMINAL": "RESEND_TERMINAL_REFUSED",
            "UNKNOWN": "RESEND_UNKNOWN_REFUSED",
            "WITHDRAWN": "RESEND_WITHDRAWN_REFUSED",
        })

    def test_negative_mismatched_terminal_refused(self):
        register(self.ledger)
        send(self.ledger)
        complete(self.ledger)
        self.refusal("MISMATCHED_TERMINAL", complete, self.ledger, outcome="FAILED")
        self.refusal("MISMATCHED_TERMINAL", complete, self.ledger, result_sha256=SOURCE_SHA256)
        self.refusal("MISMATCHED_TERMINAL", complete, self.ledger, source_sha256=RESULT_SHA256)
        self.refusal("MISMATCHED_TERMINAL", self.ledger.readback, ATTEMPT,
                     {"terminal": {"outcome": "DONE", "result_sha256": SOURCE_SHA256}})
        self.assertEqual(self.ledger.readback(ATTEMPT)["terminal"], dict(TERMINAL_RECORD))
        other = tac.ToolAttemptContinuity(receipt())
        register(other)
        self.refusal("MISMATCHED_TERMINAL", other.readback, ATTEMPT,
                     {"state": "TERMINAL", "terminal": None})
        self.refusal("MISMATCHED_TERMINAL", other.readback, ATTEMPT,
                     {"terminal": dict(TERMINAL_RECORD)})
        self.assertEqual(self.results(), ["APPLIED", "APPLIED", "APPLIED", "REFUSED",
                                          "REFUSED", "REFUSED", "REFUSED", "READBACK"])
        self.assertEqual([e[-1] for e in self.trail() if e[5] == "REFUSED"],
                         ["MISMATCHED_TERMINAL"] * 4)

    def test_negative_stale_scope_refused(self):
        register(self.ledger)
        self.refusal("STALE_SCOPE", send, self.ledger, scope="OTHER_SCOPE")
        self.refusal("STALE_SCOPE", send, self.ledger, scope_revision=2)
        self.refusal("STALE_SCOPE", send, self.ledger, scope=None)
        self.refusal("STALE_SCOPE", register, self.ledger, attempt_id="attempt-2",
                     scope=SCOPE, scope_revision=2)
        self.assertEqual(send(self.ledger)["status"], "LOCAL_PROCESSING")
        next_receipt = receipt(scope=SCOPE_V2, scope_revision=2)
        self.assertEqual(self.ledger.supersede(next_receipt),
                         {"status": "SUPERSEDED", "job_id": JOB, "scope": SCOPE_V2, "scope_revision": 2})
        self.refusal("STALE_SCOPE", complete, self.ledger, scope=SCOPE, scope_revision=1)
        self.refusal("STALE_SCOPE", complete, self.ledger, scope=SCOPE_V2, scope_revision=2)
        frozen = self.ledger.readback(ATTEMPT)
        self.assertEqual((frozen["state"], frozen["send_count"]), ("LOCAL_PROCESSING", 1))
        self.assertEqual(register(self.ledger, attempt_id="attempt-3", scope=SCOPE_V2,
                                  scope_revision=2)["status"], "PROPOSED")
        self.refusal("STALE_SCOPE", self.ledger.supersede, next_receipt)
        self.refusal("STALE_SCOPE", self.ledger.supersede,
                     receipt(scope="DEV_CANDIDATE_ONLY_V4", scope_revision=4))
        self.refusal("IMMUTABLE_ID_CONFLICT", self.ledger.supersede,
                     receipt(mission_id="mission-other", scope=SCOPE_V2, scope_revision=2))
        self.refusal("RECEIPT_DRIFT", self.ledger.supersede,
                     replace(next_receipt, admitted_budget="PAID"))
        self.assertEqual(self.ledger.receipt.receipt_sha256, RECEIPT_V2_SHA256)

    def test_negative_immutable_mission_attempt_binding(self):
        register(self.ledger)
        self.refusal("IMMUTABLE_ID_CONFLICT", register, self.ledger, source_sha256=RESULT_SHA256)
        self.refusal("IMMUTABLE_ID_CONFLICT", register, self.ledger, retry_of="attempt-0")
        self.refusal("MISSION_NOT_ADMITTED", register, self.ledger,
                     attempt_id="attempt-2", mission_id="mission-other")
        self.refusal("IMMUTABLE_ID_MISMATCH", self.ledger.readback, ATTEMPT,
                     {"mission_id": "mission-other"})
        self.refusal("IMMUTABLE_ID_MISMATCH", self.ledger.readback, ATTEMPT,
                     {"attempt_id": "attempt-2"})
        self.refusal("IMMUTABLE_ID_MISMATCH", self.ledger.readback, ATTEMPT,
                     {"source_sha256": RESULT_SHA256})
        self.refusal("IMMUTABLE_ID_MISMATCH", self.ledger.readback, ATTEMPT,
                     {"job_id": "job-other"})
        self.refusal("IMMUTABLE_ID_MISMATCH", self.ledger.readback, ATTEMPT,
                     {"retry_of": "attempt-0"})
        self.refusal("ATTEMPT_NOT_REGISTERED", self.ledger.readback, "attempt-ghost")
        self.assertEqual(len(self.ledger), 1)
        self.assertEqual(self.results(), ["APPLIED"] + ["REFUSED"] * 9)

    def test_negative_authority_is_never_implicit(self):
        register(self.ledger)
        self.refusal("AUTHORITY_NOT_EXPLICIT", send, self.ledger, model=None)
        self.refusal("AUTHORITY_NOT_EXPLICIT", send, self.ledger, budget=None)
        self.refusal("MODEL_NOT_ADMITTED", send, self.ledger, model="model-other")
        self.refusal("BUDGET_NOT_ADMITTED", send, self.ledger, budget="PAID")
        self.refusal("AUTHORITY_NOT_EXPLICIT", receipt, admitted_model=None)
        self.refusal("AUTHORITY_NOT_EXPLICIT", receipt, admitted_budget=None)
        drift = replace(self.job, admitted_budget="PAID")
        self.refusal("RECEIPT_DRIFT", drift.verify)
        self.refusal("RECEIPT_DRIFT", tac.ToolAttemptContinuity, drift)
        self.assertEqual(self.results(), ["APPLIED", "REFUSED", "REFUSED", "REFUSED", "REFUSED"])
        snapshot = self.ledger.readback(ATTEMPT)
        self.assertEqual((snapshot["state"], snapshot["send_count"]), ("PROPOSED", 0))

    def test_negative_terminal_rules(self):
        register(self.ledger)
        self.refusal("TERMINAL_WITHOUT_SEND_REFUSED", complete, self.ledger)
        send(self.ledger)
        self.refusal("TERMINAL_OUTCOME_REFUSED", complete, self.ledger, outcome="MAYBE")
        self.refusal("DIGEST_FORMAT", complete, self.ledger, result_sha256="ZZ" * 32)
        self.refusal("DIGEST_FORMAT", complete, self.ledger, source_sha256=None)
        mark_unknown(self.ledger)
        self.refusal("UNKNOWN_UNRESOLVABLE", complete, self.ledger)
        withdrawn = tac.ToolAttemptContinuity(receipt())
        register(withdrawn)
        withdraw(withdrawn)
        self.refusal("TRANSITION_REFUSED", complete, withdrawn)
        self.refusal("TRANSITION_REFUSED", withdraw, self.ledger)
        self.refusal("TRANSITION_REFUSED", mark_unknown, self.ledger)
        self.assertEqual(self.ledger.readback(ATTEMPT)["state"], "UNKNOWN")
        self.assertEqual(withdrawn.readback(ATTEMPT)["state"], "WITHDRAWN")

    def test_negative_reason_required(self):
        register(self.ledger)
        self.refusal("REASON_REQUIRED", withdraw, self.ledger, reason="")
        self.refusal("REASON_REQUIRED", mark_unknown, self.ledger, reason=None)
        self.assertEqual(self.ledger.readback(ATTEMPT)["state"], "PROPOSED")

    def test_negative_retry_chain_rules(self):
        register(self.ledger)
        self.refusal("RETRY_CHAIN_INVALID", register, self.ledger,
                     attempt_id="attempt-2", retry_of="attempt-ghost")
        self.refusal("RETRY_CHAIN_INVALID", register, self.ledger,
                     attempt_id="attempt-2", retry_of="attempt-2")
        send(self.ledger)
        self.refusal("RETRY_IN_FLIGHT_REFUSED", register, self.ledger,
                     attempt_id="attempt-3", retry_of=ATTEMPT)
        mark_unknown(self.ledger)
        self.assertEqual(register(self.ledger, attempt_id="attempt-4", retry_of=ATTEMPT)["status"],
                         "PROPOSED")
        self.refusal("RETRY_ALREADY_LINKED", register, self.ledger,
                     attempt_id="attempt-5", retry_of=ATTEMPT)
        self.assertEqual(self.ledger.attempts(), (ATTEMPT, "attempt-4"))

    def test_negative_readback_claim_mismatches(self):
        register(self.ledger)
        send(self.ledger)
        complete(self.ledger)
        self.refusal("CLAIM_FIELD_UNKNOWN", self.ledger.readback, ATTEMPT, {"answer": "texte"})
        self.refusal("CLAIM_FIELD_UNKNOWN", self.ledger.readback, ATTEMPT, ["state"])
        self.refusal("STALE_SCOPE", self.ledger.readback, ATTEMPT, {"scope": "OTHER_SCOPE"})
        self.refusal("STALE_SCOPE", self.ledger.readback, ATTEMPT, {"scope_revision": 2})
        self.refusal("READBACK_MISMATCH", self.ledger.readback, ATTEMPT, {"state": "UNKNOWN"})
        self.refusal("READBACK_MISMATCH", self.ledger.readback, ATTEMPT, {"send_count": 0})
        self.refusal("READBACK_MISMATCH", self.ledger.readback, ATTEMPT,
                     {"unknown_reason": UNKNOWN_REASON})
        self.assertEqual(self.ledger.readback(ATTEMPT)["state"], "TERMINAL")


class BoundaryTests(ContinuityCase):
    def test_states_and_transition_table_are_exact(self):
        self.assertEqual(tac.STATES, ("PROPOSED", "LOCAL_PROCESSING", "TERMINAL", "UNKNOWN", "WITHDRAWN"))
        self.assertEqual(tac.ABSORBING_STATES, ("TERMINAL", "UNKNOWN", "WITHDRAWN"))
        self.assertEqual(tac.TERMINAL_OUTCOMES, ("DONE", "FAILED", "REFUSED"))
        self.assertEqual(tac.TRANSITIONS, {
            ("PROPOSED", "send"): "LOCAL_PROCESSING",
            ("PROPOSED", "withdraw"): "WITHDRAWN",
            ("PROPOSED", "mark_unknown"): "UNKNOWN",
            ("LOCAL_PROCESSING", "complete"): "TERMINAL",
            ("LOCAL_PROCESSING", "mark_unknown"): "UNKNOWN",
        })
        self.assertEqual(len(tac.TRANSITIONS), 5)
        self.assertEqual(tac.REFUSAL_CODES, tuple(sorted(set(tac.REFUSAL_CODES))))
        self.assertEqual(len(tac.REFUSAL_CODES), 27)

    def test_readback_is_attempt_continuity_not_answer_or_mission_result(self):
        register(self.ledger)
        snapshot = self.ledger.readback(ATTEMPT)
        self.assertEqual(sorted(snapshot), [
            "attempt_id", "job_id", "mission_id", "resend_refusal_code", "retry_of", "schema",
            "scope", "scope_revision", "send_count", "source_sha256", "state", "terminal",
            "transitions", "unknown_reason", "withdrawn_reason",
        ])
        self.assertEqual(len(snapshot), 15)
        for foreign in ("answer", "whole_answer", "text", "content", "payload", "messages",
                        "mission_result", "mission_status", "mission_outcome", "model", "budget"):
            self.assertNotIn(foreign, snapshot)
        self.assertEqual(snapshot["schema"], "B77-M03-TOOL-ATTEMPT-CONTINUITY/1")

    def test_module_is_pure_no_scheduler_no_tool_calls(self):
        source = Path(tac.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        roots = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                roots.add((node.module or "").split(".")[0])
        self.assertEqual(roots, {"__future__", "dataclasses", "functools", "hashlib", "json", "typing"})
        calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
        forbidden_calls = [node for node in calls if isinstance(node.func, ast.Name)
                           and node.func.id in {"open", "exec", "eval", "compile", "__import__", "input"}]
        self.assertEqual(forbidden_calls, [])
        forbidden_attrs = [node for node in ast.walk(tree) if isinstance(node, ast.Attribute)
                           and node.attr in {"system", "popen", "Popen", "run", "connect", "urlopen",
                                             "check_output", "call"}]
        self.assertEqual(forbidden_attrs, [])
        self.assertEqual(len([node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                              and node.module == "subprocess"]), 0)

    def test_fixture_source_and_receipt_sha256_are_exact(self):
        self.assertEqual(tac.digest(SOURCE), "c2ea31ed2a157d4c8ef3c6a6f402fa9f25dc1fa86d0e6d5fe289c74f24bc851f")
        self.assertEqual(SOURCE_SHA256,
                         "c2ea31ed2a157d4c8ef3c6a6f402fa9f25dc1fa86d0e6d5fe289c74f24bc851f")
        self.assertEqual(tac.digest(RESULT), "43e554fe08a2191c0497fd705a33d27c8a67e13a74ece38ba4f7f2b9a980471b")
        self.assertEqual(tac.digest(ADMISSION),
                         "4ebe8236b9e77a8807817509cf408249ee786fdc9e81ae3d41af972868e7b2f4")
        self.assertEqual(self.job.receipt_sha256, RECEIPT_SHA256)
        self.assertEqual(receipt(scope=SCOPE_V2, scope_revision=2).receipt_sha256, RECEIPT_V2_SHA256)
        self.job.verify()
        self.assertEqual(self.job.source_sha256, ADMISSION_SHA256)
        register(self.ledger)
        send(self.ledger)
        complete(self.ledger)
        snapshot = self.ledger.readback(ATTEMPT, {"source_sha256": SOURCE_SHA256,
                                                  "terminal": dict(TERMINAL_RECORD)})
        self.assertEqual(snapshot["source_sha256"], SOURCE_SHA256)
        self.assertEqual(snapshot["terminal"]["result_sha256"], RESULT_SHA256)


if __name__ == "__main__":
    unittest.main()
