"""Nominal, restart-window, boundary, and adversarial tests for the M03 gate.

All persistence is an in-memory snapshot fixture and the dispatch port is a
local counting stub; no filesystem write, network, subprocess, clock, model
call, production mutation, or product-qualification claim is involved.

Acceptance under test
---------------------
* A user turn persisted before crash is replayed after restart with exactly
  one dispatch and one transcript append.
* Transcript hash and turn sequence remain stable across replay and recovery.
* Duplicate turn id with mismatched payload is rejected and quarantined
  without overwriting transcript.
* Crash between dispatch and ack leaves no duplicate side effect or orphan
  pending turn.
"""

import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m03_conversation_restart_replay_idempotency_gate as m  # noqa: E402

CID = "a" * 32
CID_B = "b" * 32
TID = "0123456789abcdef0123456789abcdef"
TID2 = "fedcba9876543210fedcba9876543210"
TID3 = "11111111111111111111111111111111"
EPOCH = 7
ANSWER = "Réponse locale générée une seule fois."


class CountingDispatcher:
    """Callable dispatch port with an observable, ordered call journal."""

    def __init__(self, answer=ANSWER):
        self.calls = []
        self.answer = answer

    def __call__(self, payload):
        self.calls.append(copy.deepcopy(payload))
        return self.answer


def make_turn(tid=TID, cid=CID, epoch=EPOCH, question="Question de test", docs=None, after=None):
    turn = {
        "schema": m.SCHEMA,
        "cid": cid,
        "tid": tid,
        "epoch": epoch,
        "question": question,
        "docs": [] if docs is None else list(docs),
    }
    if after is not None:
        turn["after"] = after
    return turn


def doc(name="piece.txt", text="contenu"):
    return {"name": name, "text": text}


def new_gate(dispatcher=None, *, epoch=EPOCH, crash_at=None):
    return m.RestartReplayGate(
        dispatcher if dispatcher is not None else CountingDispatcher(),
        epoch=epoch,
        crash_at=crash_at,
    )


def restart(gate, dispatcher, *, epoch=None, crash_at=None):
    """Rebuild every durable component, retaining no coordinator state."""
    return m.RestartReplayGate.from_snapshot(
        gate.snapshot(), dispatcher, epoch=epoch, crash_at=crash_at
    )


class NominalReplayTests(unittest.TestCase):
    def test_persisted_turn_replays_after_restart_with_exactly_one_dispatch_and_one_append(self):
        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher, crash_at=m.CRASH_AFTER_PERSIST)
        with self.assertRaises(m.SimulatedCrash):
            gate.submit(make_turn())
        # The intent is durable before any dispatch; nothing else ran.
        self.assertEqual(list(gate.ledger.turns), [TID])
        self.assertEqual(gate.ledger.turns[TID]["status"], m.TURN_QUEUED)
        self.assertEqual(dispatcher.calls, [])
        self.assertEqual(gate.transcript.messages, [])

        restarted = restart(gate, dispatcher)
        self.assertEqual(restarted.recover(), [])
        self.assertTrue(restarted.pump())

        ack = restarted.submit(make_turn())
        self.assertEqual(ack["status"], m.STATUS_ACKNOWLEDGED)
        self.assertEqual(ack["turn_status"], m.TURN_DONE)
        self.assertEqual(ack["receipt"]["dispatches"], 1)
        self.assertEqual(ack["receipt"]["attempts"], 1)
        self.assertEqual(list(ack["receipt"]["source_refs"]), list(m.SOURCE_REFS))
        self.assertEqual(m.receipt_digest(ack["receipt"]), ack["receipt"]["receipt_sha256"])
        # Exactly one dispatch and exactly one append of each native message.
        self.assertEqual(len(dispatcher.calls), 1)
        self.assertEqual(dispatcher.calls[0]["question"], "Question de test")
        self.assertEqual(restarted.dispatch_count(TID), 1)
        self.assertEqual(restarted.transcript.count("u" + TID), 1)
        self.assertEqual(restarted.transcript.count("a" + TID), 1)
        self.assertEqual(restarted.turn_sequence, [TID])

        digest = restarted.transcript.digest()
        replay = restarted.submit(make_turn())
        self.assertEqual(replay, ack)
        self.assertEqual(restarted.ledger.replay_count, 2)
        self.assertEqual(len(dispatcher.calls), 1)
        self.assertEqual(restarted.transcript.digest(), digest)
        self.assertEqual(restarted.transcript.count("u" + TID), 1)
        self.assertEqual(restarted.transcript.count("a" + TID), 1)

    def test_completed_replay_after_clean_restart_is_byte_identical_and_detached(self):
        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher)
        gate.submit(make_turn())
        gate.pump()
        restarted = restart(gate, dispatcher)
        self.assertEqual(restarted.recover(), [])

        first = restarted.submit(make_turn())
        reordered = dict(reversed(list(make_turn().items())))
        second = restarted.submit(reordered)
        self.assertEqual(m.canonical_json(first), m.canonical_json(second))
        self.assertEqual(first["status"], m.STATUS_ACKNOWLEDGED)
        self.assertEqual(restarted.ledger.replay_count, 2)
        self.assertEqual(len(dispatcher.calls), 1)

        # The returned acknowledgement is detached from the durable record.
        first["receipt"]["request"] = "tampered"
        third = restarted.submit(make_turn())
        self.assertEqual(third["receipt"]["request"], TID)
        self.assertEqual(restarted.ledger.turns[TID]["receipt"]["request"], TID)

    def test_transcript_hash_and_turn_sequence_stable_across_crash_recovery_and_replay(self):
        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher)
        gate.submit(make_turn())
        gate.pump()
        digest_before = gate.transcript.digest()
        self.assertEqual(gate.turn_sequence, [TID])

        gate.crash_at = m.CRASH_AFTER_TRANSCRIPT_APPEND
        gate.submit(make_turn(tid=TID2, after=TID))
        with self.assertRaises(m.SimulatedCrash):
            gate.pump()
        digest_after_crash = gate.transcript.digest()
        self.assertEqual(gate.turn_sequence, [TID])

        restarted = restart(gate, dispatcher)
        actions = restarted.recover()
        self.assertEqual(actions, [{"tid": TID2, "action": "finalized"}])
        self.assertEqual(restarted.ledger.turns[TID2]["status"], m.TURN_DONE)
        self.assertEqual(restarted.transcript.digest(), digest_after_crash)
        self.assertEqual(restarted.turn_sequence, [TID, TID2])

        ack_first = restarted.submit(make_turn())
        ack_second = restarted.submit(make_turn(tid=TID2, after=TID))
        self.assertEqual(ack_first["status"], m.STATUS_ACKNOWLEDGED)
        self.assertEqual(ack_second["status"], m.STATUS_ACKNOWLEDGED)
        self.assertEqual(restarted.transcript.digest(), digest_after_crash)
        self.assertEqual(restarted.turn_sequence, [TID, TID2])
        self.assertEqual(len(dispatcher.calls), 2)
        for tid in (TID, TID2):
            self.assertEqual(restarted.dispatch_count(tid), 1)
            self.assertEqual(restarted.transcript.count("u" + tid), 1)
            self.assertEqual(restarted.transcript.count("a" + tid), 1)
        self.assertNotEqual(digest_before, digest_after_crash)


class CrashWindowTests(unittest.TestCase):
    def test_recover_after_running_before_attempt_requeues_then_dispatches_once(self):
        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher, crash_at=m.CRASH_AFTER_RUNNING)
        gate.submit(make_turn())
        with self.assertRaises(m.SimulatedCrash):
            gate.pump()
        self.assertEqual(gate.ledger.turns[TID]["status"], m.TURN_RUNNING)
        self.assertEqual(gate.ledger.turns[TID]["attempts"], 0)
        self.assertEqual(gate.transcript.messages, [])

        restarted = restart(gate, dispatcher)
        actions = restarted.recover()
        self.assertEqual(actions, [{"tid": TID, "action": "requeued"}])
        self.assertEqual(restarted.ledger.turns[TID]["status"], m.TURN_QUEUED)
        # Recovery is idempotent: a second pass changes nothing.
        before = m.canonical_json(restarted.snapshot())
        self.assertEqual(restarted.recover(), [])
        self.assertEqual(m.canonical_json(restarted.snapshot()), before)

        self.assertTrue(restarted.pump())
        self.assertEqual(restarted.ledger.turns[TID]["status"], m.TURN_DONE)
        self.assertEqual(len(dispatcher.calls), 1)
        self.assertEqual(restarted.dispatch_count(TID), 1)
        self.assertEqual(restarted.transcript.count("u" + TID), 1)
        self.assertEqual(restarted.transcript.count("a" + TID), 1)
        self.assertEqual(restarted.turn_sequence, [TID])

    def test_crash_before_dispatch_recovers_conservatively_without_retry(self):
        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher, crash_at=m.CRASH_BEFORE_DISPATCH)
        gate.submit(make_turn())
        with self.assertRaises(m.SimulatedCrash):
            gate.pump()
        self.assertEqual(dispatcher.calls, [])
        self.assertEqual(gate.transcript.count("u" + TID), 1)
        self.assertEqual(gate.transcript.count("a" + TID), 0)
        digest_at_crash = gate.transcript.digest()

        restarted = restart(gate, dispatcher)
        actions = restarted.recover()
        self.assertEqual(
            actions,
            [{"tid": TID, "action": "quarantined", "reason": m.REASON_AMBIGUOUS_CRASH}],
        )
        self.assertEqual(restarted.ledger.turns[TID]["status"], m.TURN_UNKNOWN)
        records = restarted.quarantine_for(TID)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["kind"], m.KIND_AMBIGUOUS_CRASH)
        self.assertEqual(records[0]["reason"], m.REASON_AMBIGUOUS_CRASH)
        self.assertEqual(restarted.pending_tids(), [])
        self.assertEqual(restarted.turn_sequence, [])
        self.assertEqual(restarted.transcript.digest(), digest_at_crash)

        ack = restarted.submit(make_turn())
        self.assertEqual(ack["status"], m.STATUS_UNRESOLVED)
        self.assertEqual(ack["reason"], m.REASON_AMBIGUOUS_CRASH)
        self.assertIsNone(ack["receipt"])
        self.assertEqual(dispatcher.calls, [])
        self.assertEqual(restarted.dispatch_count(TID), 0)
        self.assertEqual(restarted.transcript.digest(), digest_at_crash)

    def test_crash_after_dispatch_leaves_no_duplicate_side_effect_or_pending_turn(self):
        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher, crash_at=m.CRASH_AFTER_DISPATCH)
        gate.submit(make_turn())
        with self.assertRaises(m.SimulatedCrash):
            gate.pump()
        self.assertEqual(len(dispatcher.calls), 1)
        self.assertEqual(gate.ledger.dispatches, [TID])
        self.assertEqual(gate.transcript.count("u" + TID), 1)
        self.assertEqual(gate.transcript.count("a" + TID), 0)
        digest_at_crash = gate.transcript.digest()

        restarted = restart(gate, dispatcher)
        actions = restarted.recover()
        self.assertEqual(
            actions,
            [{"tid": TID, "action": "quarantined", "reason": m.REASON_AMBIGUOUS_CRASH}],
        )
        self.assertEqual(restarted.ledger.turns[TID]["status"], m.TURN_UNKNOWN)
        self.assertEqual(restarted.pending_tids(), [])
        self.assertEqual(restarted.transcript.digest(), digest_at_crash)
        self.assertEqual(restarted.quarantine_for(TID)[0]["kind"], m.KIND_AMBIGUOUS_CRASH)

        for _ in range(2):
            ack = restarted.submit(make_turn())
            self.assertEqual(ack["status"], m.STATUS_UNRESOLVED)
        self.assertEqual(len(dispatcher.calls), 1)
        self.assertEqual(restarted.dispatch_count(TID), 1)
        self.assertEqual(restarted.transcript.count("u" + TID), 1)
        self.assertEqual(restarted.transcript.count("a" + TID), 0)
        self.assertEqual(restarted.transcript.digest(), digest_at_crash)
        self.assertEqual(restarted.turn_sequence, [])

    def test_crash_after_transcript_append_before_ack_finalizes_without_second_append(self):
        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher, crash_at=m.CRASH_AFTER_TRANSCRIPT_APPEND)
        gate.submit(make_turn())
        with self.assertRaises(m.SimulatedCrash):
            gate.pump()
        self.assertEqual(gate.ledger.turns[TID]["status"], m.TURN_RUNNING)
        self.assertIsNone(gate.ledger.turns[TID]["receipt"])
        digest_at_crash = gate.transcript.digest()

        restarted = restart(gate, dispatcher)
        actions = restarted.recover()
        self.assertEqual(actions, [{"tid": TID, "action": "finalized"}])
        self.assertEqual(restarted.ledger.turns[TID]["status"], m.TURN_DONE)
        self.assertEqual(restarted.pending_tids(), [])
        self.assertEqual(restarted.transcript.digest(), digest_at_crash)
        self.assertEqual(len(dispatcher.calls), 1)
        self.assertEqual(restarted.transcript.count("u" + TID), 1)
        self.assertEqual(restarted.transcript.count("a" + TID), 1)

        ack = restarted.submit(make_turn())
        self.assertEqual(ack["status"], m.STATUS_ACKNOWLEDGED)
        self.assertEqual(ack["receipt"]["dispatches"], 1)
        replay = restarted.submit(make_turn())
        self.assertEqual(m.canonical_json(replay), m.canonical_json(ack))
        self.assertEqual(len(dispatcher.calls), 1)
        self.assertEqual(restarted.transcript.digest(), digest_at_crash)

    def test_recovered_receipt_is_byte_identical_to_clean_completion(self):
        clean_dispatcher = CountingDispatcher()
        clean = new_gate(clean_dispatcher)
        clean.submit(make_turn())
        clean.pump()
        clean_receipt = clean.ledger.turns[TID]["receipt"]

        crashed_dispatcher = CountingDispatcher()
        crashed = new_gate(crashed_dispatcher, crash_at=m.CRASH_AFTER_TRANSCRIPT_APPEND)
        crashed.submit(make_turn())
        with self.assertRaises(m.SimulatedCrash):
            crashed.pump()
        restarted = restart(crashed, crashed_dispatcher)
        restarted.recover()
        recovered_receipt = restarted.ledger.turns[TID]["receipt"]

        self.assertEqual(
            m.canonical_json(recovered_receipt), m.canonical_json(clean_receipt)
        )
        clean_ack = clean.submit(make_turn())
        recovered_ack = restarted.submit(make_turn())
        self.assertEqual(
            m.canonical_json(clean_ack), m.canonical_json(recovered_ack)
        )
        self.assertEqual(m.receipt_digest(recovered_receipt), recovered_receipt["receipt_sha256"])


class IdempotencyConflictTests(unittest.TestCase):
    def test_duplicate_tid_mismatched_payload_quarantined_without_overwriting_transcript(self):
        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher)
        gate.submit(make_turn())
        gate.pump()
        record_before = copy.deepcopy(gate.ledger.turns[TID])
        digest_before = gate.transcript.digest()
        self.assertEqual(gate.ledger.turns[TID]["status"], m.TURN_DONE)

        mismatches = [
            ("question", make_turn(question="Autre question")),
            ("cid", make_turn(cid=CID_B)),
            ("docs", make_turn(docs=[doc("piece.txt", "contenu modifié")])),
        ]
        for label, attempt in mismatches:
            with self.subTest(mismatch=label):
                ack = gate.submit(attempt)
                self.assertEqual(ack["status"], m.STATUS_REJECTED)
                self.assertEqual(ack["reason"], m.REASON_DUPLICATE_PAYLOAD)
                self.assertIsNone(ack["receipt"])
                # The stored turn and the transcript are never overwritten.
                self.assertEqual(gate.ledger.turns[TID], record_before)
                self.assertEqual(gate.transcript.digest(), digest_before)
                self.assertEqual(gate.transcript.count("u" + TID), 1)
                self.assertEqual(gate.transcript.count("a" + TID), 1)
                self.assertEqual(gate.turn_sequence, [TID])
                self.assertEqual(len(dispatcher.calls), 1)

        records = gate.quarantine_for(TID)
        self.assertEqual(len(records), 3)
        for record in records:
            self.assertEqual(record["kind"], m.KIND_PAYLOAD_MISMATCH)
            self.assertEqual(record["reason"], m.REASON_DUPLICATE_PAYLOAD)
            self.assertNotEqual(
                record["stored_payload_sha256"], record["offered_payload_sha256"]
            )
        self.assertEqual(gate.transcript.digest(), digest_before)

    def test_duplicate_tid_mismatch_while_original_pending_leaves_original_intact(self):
        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher)
        gate.submit(make_turn())
        ack = gate.submit(make_turn(question="Tentative piratée"))
        self.assertEqual(ack["status"], m.STATUS_REJECTED)
        self.assertEqual(ack["reason"], m.REASON_DUPLICATE_PAYLOAD)
        self.assertEqual(len(gate.quarantine_for(TID)), 1)
        self.assertEqual(gate.ledger.turns[TID]["status"], m.TURN_QUEUED)
        self.assertEqual(gate.ledger.turns[TID]["question"], "Question de test")
        self.assertEqual(dispatcher.calls, [])

        self.assertTrue(gate.pump())
        self.assertEqual(len(dispatcher.calls), 1)
        self.assertEqual(dispatcher.calls[0]["question"], "Question de test")
        self.assertEqual(gate.transcript.get("u" + TID)["content"], "Question de test")
        self.assertEqual(gate.transcript.count("u" + TID), 1)
        self.assertEqual(gate.transcript.count("a" + TID), 1)

    def test_identical_duplicate_submission_admits_once_and_dispatches_once(self):
        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher)
        first = gate.submit(make_turn())
        second = gate.submit(make_turn())
        self.assertEqual(first["status"], m.STATUS_PENDING)
        self.assertEqual(second["status"], m.STATUS_PENDING)
        self.assertEqual(list(gate.ledger.turns), [TID])
        self.assertEqual(dispatcher.calls, [])
        self.assertEqual(gate.quarantine_for(TID), [])

        self.assertTrue(gate.pump())
        third = gate.submit(make_turn())
        self.assertEqual(third["status"], m.STATUS_ACKNOWLEDGED)
        self.assertEqual(len(dispatcher.calls), 1)
        self.assertEqual(gate.transcript.count("u" + TID), 1)
        self.assertEqual(gate.transcript.count("a" + TID), 1)
        self.assertEqual(gate.ledger.replay_count, 1)
        self.assertEqual(gate.ledger.quarantine, [])


class AdmissionBoundaryTests(unittest.TestCase):
    def test_stale_epoch_is_refused_without_mutation(self):
        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher)
        ack = gate.submit(make_turn(epoch=EPOCH - 1))
        self.assertEqual(ack["status"], m.STATUS_REJECTED)
        self.assertEqual(ack["reason"], m.REASON_STALE_EPOCH)
        self.assertEqual(gate.ledger.turns, {})
        self.assertEqual(gate.transcript.messages, [])

        gate.submit(make_turn())
        gate.pump()
        bumped = restart(gate, dispatcher, epoch=EPOCH + 1)
        replay = bumped.submit(make_turn())
        self.assertEqual(replay["status"], m.STATUS_REJECTED)
        self.assertEqual(replay["reason"], m.REASON_STALE_EPOCH)
        self.assertEqual(bumped.ledger.turns[TID]["status"], m.TURN_DONE)
        fresh = bumped.submit(make_turn(tid=TID2, cid=CID_B, epoch=EPOCH + 1))
        self.assertEqual(fresh["status"], m.STATUS_PENDING)

    def test_stale_epoch_queued_turn_is_skipped_by_the_worker(self):
        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher)
        gate.submit(make_turn())
        bumped = restart(gate, dispatcher, epoch=EPOCH + 1)
        self.assertFalse(bumped.pump())
        self.assertEqual(bumped.ledger.turns[TID]["status"], m.TURN_QUEUED)
        self.assertEqual(dispatcher.calls, [])
        self.assertEqual(bumped.pending_tids(), [TID])

    def test_malformed_envelopes_are_refused_at_validation_boundary(self):
        cases = [
            ("not_object", "nope"),
            ("list_object", []),
            ("none_object", None),
            ("missing_docs", None),
            ("missing_question", None),
            ("missing_tid", None),
            ("extra_field", None),
            ("wrong_schema", None),
            ("cid_not_hex", None),
            ("cid_too_short", None),
            ("tid_uppercase", None),
            ("tid_integer", None),
            ("epoch_bool", None),
            ("epoch_negative", None),
            ("epoch_float", None),
            ("epoch_string", None),
            ("question_empty", None),
            ("question_blank", None),
            ("question_bytes", None),
            ("question_too_long", None),
            ("question_surrogate", None),
            ("after_invalid", None),
            ("docs_not_list", None),
            ("docs_too_many", None),
            ("docs_extra_key", None),
            ("docs_missing_key", None),
            ("docs_empty_name", None),
            ("docs_long_name", None),
            ("docs_blank_text", None),
            ("docs_duplicate_name", None),
            ("docs_text_not_str", None),
            ("docs_too_large", None),
        ]

        def build(label):
            turn = make_turn()
            if label == "not_object":
                return "nope"
            if label == "list_object":
                return []
            if label == "none_object":
                return None
            if label == "missing_docs":
                turn.pop("docs")
                return turn
            if label == "missing_question":
                turn.pop("question")
                return turn
            if label == "missing_tid":
                turn.pop("tid")
                return turn
            if label == "extra_field":
                turn["bogus"] = 1
                return turn
            if label == "wrong_schema":
                turn["schema"] = "jarvis.other.v1"
                return turn
            if label == "cid_not_hex":
                turn["cid"] = "z" * 32
                return turn
            if label == "cid_too_short":
                turn["cid"] = "a" * 31
                return turn
            if label == "tid_uppercase":
                turn["tid"] = "A" * 32
                return turn
            if label == "tid_integer":
                turn["tid"] = 7
                return turn
            if label == "epoch_bool":
                turn["epoch"] = True
                return turn
            if label == "epoch_negative":
                turn["epoch"] = -1
                return turn
            if label == "epoch_float":
                turn["epoch"] = 1.5
                return turn
            if label == "epoch_string":
                turn["epoch"] = "7"
                return turn
            if label == "question_empty":
                turn["question"] = ""
                return turn
            if label == "question_blank":
                turn["question"] = " \t "
                return turn
            if label == "question_bytes":
                turn["question"] = b"octets"
                return turn
            if label == "question_too_long":
                turn["question"] = "x" * (m.MAX_QUESTION_BYTES + 1)
                return turn
            if label == "question_surrogate":
                turn["question"] = "ab\ud800cd"
                return turn
            if label == "after_invalid":
                turn["after"] = "not-a-tid"
                return turn
            if label == "docs_not_list":
                turn["docs"] = "piece"
                return turn
            if label == "docs_too_many":
                turn["docs"] = [doc(f"f{i}.txt", "t") for i in range(m.MAX_DOCS + 1)]
                return turn
            if label == "docs_extra_key":
                turn["docs"] = [{"name": "a.txt", "text": "t", "size": 1}]
                return turn
            if label == "docs_missing_key":
                turn["docs"] = [{"name": "a.txt"}]
                return turn
            if label == "docs_empty_name":
                turn["docs"] = [doc("", "t")]
                return turn
            if label == "docs_long_name":
                turn["docs"] = [doc("x" * (m.MAX_DOC_NAME + 1), "t")]
                return turn
            if label == "docs_blank_text":
                turn["docs"] = [doc("a.txt", "  ")]
                return turn
            if label == "docs_duplicate_name":
                turn["docs"] = [doc("a.txt", "un"), doc("a.txt", "deux")]
                return turn
            if label == "docs_text_not_str":
                turn["docs"] = [{"name": "a.txt", "text": 123}]
                return turn
            if label == "docs_too_large":
                turn["docs"] = [doc("a.txt", "y" * 7000), doc("b.txt", "z" * 7000)]
                return turn
            raise AssertionError(f"unhandled case {label}")

        for label, _ in cases:
            with self.subTest(case=label):
                gate = new_gate()
                ack = gate.submit(build(label))
                self.assertEqual(ack["status"], m.STATUS_REJECTED)
                self.assertEqual(ack["reason"], m.REASON_SCHEMA_INVALID)
                self.assertEqual(gate.ledger.turns, {})
                self.assertEqual(gate.transcript.messages, [])
                self.assertEqual(gate.ledger.quarantine, [])

    def test_document_boundaries_match_chat_contract(self):
        normalized = m.validate_turn(make_turn(docs=[doc("b.txt", "deux"), doc("a.txt", "un")]))
        self.assertEqual([d["name"] for d in normalized["docs"]], ["a.txt", "b.txt"])
        self.assertEqual(normalized["docs"][0]["sha256"], m.sha256_hex("un"))
        self.assertIsInstance(normalized["payload_sha256"], str)
        self.assertEqual(len(normalized["payload_sha256"]), 64)
        # Deterministic hash for an equivalent envelope with reordered keys.
        reordered = dict(reversed(list(make_turn(docs=[doc("b.txt", "deux"), doc("a.txt", "un")]).items())))
        self.assertEqual(m.validate_turn(reordered)["payload_sha256"], normalized["payload_sha256"])

        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher)
        gate.submit(make_turn(docs=[doc("b.txt", "deux"), doc("a.txt", "un")]))
        gate.pump()
        stored_docs = gate.ledger.turns[TID]["docs"]
        self.assertEqual([d["name"] for d in stored_docs], ["a.txt", "b.txt"])
        receipt_docs = gate.ledger.turns[TID]["receipt"]["documents"]
        self.assertEqual(receipt_docs, [{"name": "a.txt", "sha256": m.sha256_hex("un")},
                                        {"name": "b.txt", "sha256": m.sha256_hex("deux")}])
        # The dispatcher receives a detached copy of the stored documents.
        dispatcher.calls[0]["docs"][0]["text"] = "tampered"
        self.assertEqual(gate.ledger.turns[TID]["docs"][0]["text"], "un")
        # Exactly the maximum question size is still admissible.
        boundary = new_gate()
        ack = boundary.submit(make_turn(question="x" * m.MAX_QUESTION_BYTES))
        self.assertEqual(ack["status"], m.STATUS_PENDING)

    def test_thread_continuity_and_single_pending_boundaries(self):
        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher)
        # A fresh thread cannot claim a predecessor.
        ack = gate.submit(make_turn(after=TID))
        self.assertEqual(ack["status"], m.STATUS_REJECTED)
        self.assertEqual(ack["reason"], m.REASON_THREAD_CONTINUITY)
        self.assertEqual(gate.ledger.turns, {})

        self.assertEqual(gate.submit(make_turn())["status"], m.STATUS_PENDING)
        # Only one pending turn per conversation (the one_pending index).
        ack = gate.submit(make_turn(tid=TID2))
        self.assertEqual(ack["status"], m.STATUS_REJECTED)
        self.assertEqual(ack["reason"], m.REASON_ONE_PENDING)
        self.assertEqual(list(gate.ledger.turns), [TID])

        self.assertTrue(gate.pump())
        # A completed thread needs the exact predecessor id.
        ack = gate.submit(make_turn(tid=TID2))
        self.assertEqual(ack["reason"], m.REASON_THREAD_CONTINUITY)
        ack = gate.submit(make_turn(tid=TID2, after="f" * 32))
        self.assertEqual(ack["reason"], m.REASON_THREAD_CONTINUITY)
        ack = gate.submit(make_turn(tid=TID2, after=TID))
        self.assertEqual(ack["status"], m.STATUS_PENDING)
        self.assertTrue(gate.pump())
        self.assertEqual(gate.turn_sequence, [TID, TID2])

    def test_quarantined_predecessor_blocks_the_next_turn_of_the_thread(self):
        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher, crash_at=m.CRASH_BEFORE_DISPATCH)
        gate.submit(make_turn())
        with self.assertRaises(m.SimulatedCrash):
            gate.pump()
        restarted = restart(gate, dispatcher)
        restarted.recover()
        self.assertEqual(restarted.ledger.turns[TID]["status"], m.TURN_UNKNOWN)

        ack = restarted.submit(make_turn(tid=TID2, after=TID))
        self.assertEqual(ack["status"], m.STATUS_REJECTED)
        self.assertEqual(ack["reason"], m.REASON_THREAD_CONTINUITY)
        self.assertEqual(list(restarted.ledger.turns), [TID])

    def test_queue_full_boundary_at_four_pending_turns(self):
        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher)
        for index in range(m.MAX_PENDING_TURNS):
            ack = gate.submit(make_turn(tid=f"{index:032x}", cid=f"{index:032x}"))
            self.assertEqual(ack["status"], m.STATUS_PENDING)
        self.assertEqual(len(gate.pending_tids()), m.MAX_PENDING_TURNS)

        overflow = make_turn(tid=f"{m.MAX_PENDING_TURNS:032x}", cid=f"{m.MAX_PENDING_TURNS:032x}")
        ack = gate.submit(overflow)
        self.assertEqual(ack["status"], m.STATUS_REJECTED)
        self.assertEqual(ack["reason"], m.REASON_QUEUE_FULL)
        self.assertEqual(len(gate.ledger.turns), m.MAX_PENDING_TURNS)
        self.assertNotIn(f"{m.MAX_PENDING_TURNS:032x}", gate.ledger.turns)

        self.assertTrue(gate.pump())
        self.assertEqual(len(dispatcher.calls), m.MAX_PENDING_TURNS)
        self.assertEqual(len(gate.turn_sequence), m.MAX_PENDING_TURNS)
        for index in range(m.MAX_PENDING_TURNS):
            self.assertEqual(gate.dispatch_count(f"{index:032x}"), 1)


class AdversarialTests(unittest.TestCase):
    def test_dispatcher_invalid_result_fails_closed_and_recovers_to_terminal_state(self):
        for bad_answer in ("", "   ", 42, None, "x" * (m.MAX_ANSWER_BYTES + 1)):
            with self.subTest(answer=repr(bad_answer)[:32]):
                dispatcher = CountingDispatcher(answer=bad_answer)
                gate = new_gate(dispatcher)
                gate.submit(make_turn())
                with self.assertRaises(m.GateRefusal) as ctx:
                    gate.pump()
                self.assertEqual(ctx.exception.reason, m.REASON_DISPATCHER_RESULT)
                self.assertEqual(len(dispatcher.calls), 1)
                self.assertEqual(gate.ledger.turns[TID]["status"], m.TURN_RUNNING)

                actions = gate.recover()
                self.assertEqual(actions[0]["action"], "quarantined")
                self.assertEqual(gate.ledger.turns[TID]["status"], m.TURN_UNKNOWN)
                self.assertEqual(gate.pending_tids(), [])
                ack = gate.submit(make_turn())
                self.assertEqual(ack["status"], m.STATUS_UNRESOLVED)
                self.assertEqual(len(dispatcher.calls), 1)
                self.assertEqual(gate.transcript.count("u" + TID), 1)
                self.assertEqual(gate.transcript.count("a" + TID), 0)

    def test_transcript_append_is_immutable_per_message_uid(self):
        store = m.TranscriptStore()
        digest_before = store.digest()
        self.assertEqual(store.append("u1", "user", "bonjour"), 0)
        self.assertEqual(store.append("a1", "assistant", "salut"), 1)
        digest = store.digest()
        with self.assertRaises(m.GateRefusal) as ctx:
            store.append("u1", "user", "autre contenu")
        self.assertEqual(ctx.exception.reason, m.REASON_TRANSCRIPT_DUPLICATE)
        self.assertEqual(store.count("u1"), 1)
        self.assertEqual(store.digest(), digest)
        self.assertNotEqual(digest, digest_before)

        for bad in (("", "user", "x"), ("u2", "system", "x"), ("u2", "user", "")):
            with self.subTest(record=bad):
                with self.assertRaises(m.GateRefusal) as ctx:
                    store.append(*bad)
                self.assertEqual(ctx.exception.reason, m.REASON_STORE_INTEGRITY)
        self.assertEqual(store.count("u1"), 1)
        self.assertEqual(store.digest(), digest)

    def test_snapshot_roundtrip_is_exact_detached_and_corruption_detected(self):
        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher)
        gate.submit(make_turn())
        gate.pump()
        gate.submit(make_turn(question="Tentative piratée"))  # quarantine evidence
        snapshot = gate.snapshot()
        self.assertEqual(snapshot["schema"], m.STATE_SCHEMA)

        clone = m.RestartReplayGate.from_snapshot(snapshot, dispatcher)
        self.assertEqual(m.canonical_json(clone.snapshot()), m.canonical_json(snapshot))
        self.assertEqual(len(clone.quarantine_for(TID)), 1)

        # The clone is detached from later mutations of the original gate.
        gate.submit(make_turn(tid=TID2, after=TID))
        self.assertEqual(len(gate.ledger.turns), 2)
        self.assertEqual(len(clone.ledger.turns), 1)
        self.assertEqual(clone.ledger.turns[TID]["question"], "Question de test")

        corruptions = []

        def corrupt_schema(snap):
            snap["schema"] = "jarvis.other.v1"

        def corrupt_turn(snap):
            del snap["ledger"]["turns"][TID]["attempts"]

        def corrupt_sequence(snap):
            snap["transcript"]["messages"][0]["seq"] = 99

        def corrupt_uid(snap):
            duplicated = copy.deepcopy(snap["transcript"]["messages"][1])
            duplicated["seq"] = 2
            snap["transcript"]["messages"].append(duplicated)

        def corrupt_dispatches(snap):
            snap["ledger"]["dispatches"] = ["not-a-tid"]

        corruptions = [corrupt_schema, corrupt_turn, corrupt_sequence, corrupt_uid, corrupt_dispatches]
        for mutate in corruptions:
            with self.subTest(mutation=mutate.__name__):
                bad = copy.deepcopy(snapshot)
                mutate(bad)
                with self.assertRaises(m.GateRefusal) as ctx:
                    m.RestartReplayGate.from_snapshot(bad, dispatcher)
                self.assertEqual(ctx.exception.reason, m.REASON_STORE_INTEGRITY)

    def test_constructor_boundaries(self):
        dispatcher = CountingDispatcher()
        with self.assertRaises(ValueError):
            m.RestartReplayGate(dispatcher, epoch=-1)
        with self.assertRaises(ValueError):
            m.RestartReplayGate(dispatcher, crash_at="not_a_crash_point")
        with self.assertRaises(m.GateRefusal) as ctx:
            m.RestartReplayGate("not-callable")
        self.assertEqual(ctx.exception.reason, m.REASON_DISPATCHER_INVALID)
        # A declared crash point is accepted and arms the fixture.
        armed = m.RestartReplayGate(dispatcher, crash_at=m.CRASH_AFTER_DISPATCH)
        self.assertEqual(armed.crash_at, m.CRASH_AFTER_DISPATCH)
        self.assertIn(m.CRASH_AFTER_DISPATCH, m.CRASH_POINTS)

    def test_receipt_requires_exactly_one_dispatch(self):
        dispatcher = CountingDispatcher()
        gate = new_gate(dispatcher)
        gate.submit(make_turn())
        gate.pump()
        # A forged receipt boundary (no recorded dispatch) fails closed.
        gate.ledger.turns[TID]["status"] = m.TURN_RUNNING
        gate.ledger.turns[TID]["receipt"] = None
        gate.ledger.turn_sequence.clear()
        gate.ledger.dispatches.clear()
        with self.assertRaises(m.GateRefusal) as ctx:
            gate.recover()
        self.assertEqual(ctx.exception.reason, m.REASON_STORE_INTEGRITY)
        self.assertEqual(gate.ledger.turns[TID]["receipt"], None)


if __name__ == "__main__":
    unittest.main()
