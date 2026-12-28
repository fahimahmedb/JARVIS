"""Acceptance tests for the M03 -> M05 cockpit turn-order receipt guard.

Dimensions matching the SFD acceptance exactly:

* N1 nominal   -- the real ``deploy/conversation/chat.py`` retry path emits a
  turn sequence and the cockpit projection preserves it across replay
  (PRODUCT:F19, PRODUCT:F20).
* R1 regression-- the cockpit projection rejects a receipt ordering that
  disagrees with the conversation turn sequence and records a measurable
  regression fixture.
* N2 nominal   -- a deterministic end-to-end test covers the journey from chat
  retry to cockpit display.
* X1 negative  -- a duplicate turn id neither reorders nor duplicates cockpit
  receipts.
* X2 negative  -- a missing turn sequence fails closed instead of falling back
  to the receipt timestamp.
* B  boundary  -- sequence/byte/timestamp bounds, bounded streams, rowid-style
  (non-contiguous) sequences, empty and single-receipt streams.
* A  adversarial -- tampered bindings, malformed markers, non-mapping
  receipts, untrusted extra keys, mixed conversations, retries that try to
  renumber / swap ids / re-answer an admitted turn.

Interfaces are matched against the real repository, inspected read-only:
``deploy/conversation/chat.py`` (caller, retry path ``submit`` lost-ack
resend + ``reconcile_interrupted`` recovery) and the M05 projection target
``deploy/cockpit/projection.py`` (absent at this base SHA, so the module under
test states the contract it must satisfy).

Zero skips by design. DEV_CANDIDATE_ONLY: local fixture tests, not product
qualification.
"""

import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m03_m05_cockpit_turn_order_receipt_guard as m  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
CHAT_PY = REPO_ROOT / "deploy" / "conversation" / "chat.py"
PROJECTION_PY = REPO_ROOT / "deploy" / "cockpit" / "projection.py"

CONV = "a" * 32
OTHER_CONV = "f" * 32

QUESTION = "Où en est le tour retenté du fil de conversation ?"
ANSWER = "Le tour 5 a été retenté et reste à sa place dans le fil."


def tid(n):
    """Unique 32-hex turn id (chat.py ``valid_id``) derived from ``n``."""
    return format(n, "032x")


def make_turn(
    turn_seq=1,
    *,
    request="auto",
    conversation=CONV,
    question=QUESTION,
    answer=ANSWER,
    created=1_000,
    completed=1_005,
    attempts=1,
):
    if request == "auto":
        request = tid(turn_seq) if type(turn_seq) is int else tid(999)
    return {
        "conversation": conversation,
        "request": request,
        "turn_seq": turn_seq,
        "question": question,
        "answer": answer,
        "created": created,
        "completed": completed,
        "attempts": attempts,
    }


def receipt_for(turn):
    return m.caller_turn_receipt(turn)


def two_turn_stream():
    """A chat.py-shaped stream: turn 5 then turn 9 (rowids, gap is legal)."""
    first = receipt_for(make_turn(5, request=tid(5)))
    second = receipt_for(make_turn(9, request=tid(9)))
    return [first, second]


class NominalTests(unittest.TestCase):
    """N1: retry path emits a turn sequence, projection preserves it."""

    def test_caller_receipt_binds_identity_sequence_and_integrity(self):
        receipt = receipt_for(make_turn(5, request=tid(5)))
        self.assertEqual(
            sorted(receipt),
            sorted(
                (
                    "conversation",
                    "request",
                    "turn_seq",
                    "turn_order",
                    "question_sha256",
                    "answer_sha256",
                    "created",
                    "completed",
                    "attempts",
                )
            ),
        )
        self.assertEqual(receipt["conversation"], CONV)
        self.assertEqual(receipt["request"], tid(5))
        self.assertEqual(receipt["turn_seq"], 5)
        self.assertEqual(receipt["question_sha256"], m.sha(QUESTION))
        self.assertEqual(receipt["answer_sha256"], m.sha(ANSWER))
        self.assertEqual(
            receipt["turn_order"],
            m.turn_order_binding(
                CONV, tid(5), 5, m.sha(QUESTION), m.sha(ANSWER)
            ),
        )
        self.assertTrue(m.is_valid_turn_order(receipt["turn_order"]))

    def test_projection_preserves_the_caller_turn_sequence_in_display_rows(self):
        first, second = two_turn_stream()
        result = m.project_receipts([first, second], conversation=CONV)
        self.assertEqual(result["verdict"], m.PROJECTION_PROJECTED)
        self.assertEqual([row["turn_seq"] for row in result["rows"]], [5, 9])
        for row, source in zip(result["rows"], (first, second)):
            self.assertEqual(row["turn_seq"], source["turn_seq"])
            self.assertEqual(row["turn_order"], source["turn_order"])
            self.assertEqual(row["request"], source["request"])
            self.assertEqual(row["conversation"], source["conversation"])
        self.assertEqual([row["position"] for row in result["rows"]], [0, 1])

    def test_retry_path_re_emission_preserves_turn_sequence_and_binding(self):
        # chat.py retry path: the admitted turn is acknowledged as-is, with its
        # original conversation turn sequence (turns.n), never renumbered.
        turn = make_turn(5, request=tid(5))
        original = receipt_for(turn)
        late_ack_turn = make_turn(
            5, request=tid(5), created=2_000, completed=2_009, attempts=1
        )
        retried = m.caller_retry_receipt(late_ack_turn, original)
        self.assertEqual(retried["turn_seq"], original["turn_seq"])
        self.assertEqual(retried["turn_order"], original["turn_order"])
        self.assertEqual(retried["question_sha256"], original["question_sha256"])
        self.assertEqual(retried["answer_sha256"], original["answer_sha256"])
        self.assertNotEqual(retried["completed"], original["completed"])

    def test_projection_preserves_turn_sequence_across_replay(self):
        first, second = two_turn_stream()
        retried = m.caller_retry_receipt(
            make_turn(5, request=tid(5), completed=9_999), first
        )
        result = m.project_receipts([first, second, retried], conversation=CONV)
        self.assertEqual(result["verdict"], m.PROJECTION_PROJECTED)
        rows = result["rows"]
        self.assertEqual([row["request"] for row in rows], [tid(5), tid(9)])
        self.assertEqual([row["turn_seq"] for row in rows], [5, 9])
        self.assertEqual([row["position"] for row in rows], [0, 1])
        self.assertEqual([row["replays"] for row in rows], [1, 0])
        counts = result["regression"]["counts"]
        self.assertEqual(counts["projected"], 2)
        self.assertEqual(counts["duplicate_replays"], 1)
        # Replaying the whole stream reproduces the cockpit byte for byte.
        again = m.project_receipts([first, second, retried], conversation=CONV)
        self.assertEqual(m.canonical(result), m.canonical(again))

    def test_end_to_end_journey_from_chat_retry_to_cockpit_display(self):
        turns = [
            make_turn(5, request=tid(5)),
            make_turn(9, request=tid(9)),
            make_turn(12, request=tid(12)),
        ]
        journey = m.run_retry_journey(turns, retry_index=1)
        self.assertEqual(len(journey["emissions"]), 3)
        retried = journey["retried"]
        self.assertEqual(retried["turn_seq"], 9)
        self.assertEqual(retried["turn_order"], journey["emissions"][1]["turn_order"])
        projection = journey["projection"]
        self.assertEqual(projection["verdict"], m.PROJECTION_PROJECTED)
        self.assertEqual(
            [row["turn_seq"] for row in projection["rows"]], [5, 9, 12]
        )
        self.assertEqual(
            [row["replays"] for row in projection["rows"]], [0, 1, 0]
        )
        self.assertEqual(projection["regression"]["counts"]["events"], 4)
        # Deterministic and JSON-safe end to end.
        json.loads(m.canonical(journey))
        self.assertEqual(
            m.canonical(journey), m.canonical(m.run_retry_journey(turns, retry_index=1))
        )

    def test_rows_are_ordered_by_turn_sequence_not_receipt_timestamp(self):
        # Newer receipt timestamps on an earlier turn never move it.
        early = receipt_for(make_turn(5, request=tid(5), created=9_000, completed=9_500))
        later = receipt_for(make_turn(9, request=tid(9), created=100, completed=150))
        rows = m.project_receipts([early, later], conversation=CONV)["rows"]
        self.assertEqual([row["turn_seq"] for row in rows], [5, 9])
        self.assertEqual([row["request"] for row in rows], [tid(5), tid(9)])

    def test_rows_carry_no_timestamp_derived_order(self):
        first, second = two_turn_stream()
        rows = m.project_receipts([first, second])["rows"]
        for row in rows:
            self.assertEqual(
                sorted(row),
                sorted(m.ROW_FIELDS),
                "a cockpit row must not expose timestamp/attempt fields",
            )
        # Streams differing only in traceability timestamps project identically.
        tweaked = [
            receipt_for(make_turn(5, request=tid(5), created=7, completed=8, attempts=3)),
            receipt_for(make_turn(9, request=tid(9), created=1, completed=2)),
        ]
        self.assertEqual(
            m.canonical(m.project_receipts([first, second])),
            m.canonical(m.project_receipts(tweaked)),
        )

    def test_projection_result_is_json_safe(self):
        result = m.project_receipts(two_turn_stream())
        json.loads(m.canonical(result))
        self.assertEqual(
            sorted(result), sorted(("verdict", "reason", "conversation", "rows", "regression"))
        )


class RegressionTests(unittest.TestCase):
    """R1: order disagreement is rejected and recorded measurably."""

    def test_order_disagreement_is_rejected_and_recorded(self):
        first = receipt_for(make_turn(5, request=tid(5)))
        offending = receipt_for(make_turn(4, request=tid(4)))
        result = m.project_receipts([first, offending], conversation=CONV)
        self.assertEqual(result["verdict"], m.PROJECTION_REJECTED)
        self.assertEqual(result["reason"], "TURN_ORDER_DISAGREEMENT")
        self.assertEqual([row["request"] for row in result["rows"]], [tid(5)])
        fixture = result["regression"]
        self.assertEqual(fixture["id"], m.REGRESSION_FIXTURE_ID)
        self.assertEqual(fixture["counts"]["order_violations"], 1)
        self.assertEqual(fixture["counts"]["projected"], 1)
        self.assertEqual(fixture["counts"]["events"], 2)
        self.assertEqual(fixture["events"][1]["reason"], "TURN_ORDER_DISAGREEMENT")
        self.assertEqual(fixture["events"][1]["request"], tid(4))
        self.assertEqual(fixture["events"][1]["turn_seq"], 4)
        self.assertEqual(fixture["events"][1]["min_turn_seq"], 6)
        self.assertTrue(m.HEX64_RE.fullmatch(fixture["sha256"]))

    def test_regression_fixture_counts_are_measurable(self):
        first, second = two_turn_stream()
        retried = m.caller_retry_receipt(make_turn(5, request=tid(5)), first)
        bad_order = receipt_for(make_turn(6, request=tid(6)))
        conflicted = dict(first, turn_seq=77, turn_order=m.turn_order_binding(
            CONV, tid(5), 77, m.sha(QUESTION), m.sha(ANSWER)
        ))
        broken = {"conversation": CONV, "request": tid(8)}  # no turn_seq
        result = m.project_receipts(
            [first, second, retried, bad_order, conflicted, broken], conversation=CONV
        )
        counts = result["regression"]["counts"]
        self.assertEqual(
            counts,
            {
                "events": 6,
                "projected": 2,
                "duplicate_replays": 1,
                "duplicate_conflicts": 1,
                "order_violations": 1,
                "fail_closed": 1,
            },
        )
        self.assertEqual(
            sum(
                counts[key]
                for key in (
                    "projected",
                    "duplicate_replays",
                    "duplicate_conflicts",
                    "order_violations",
                    "fail_closed",
                )
            ),
            counts["events"],
        )

    def test_regression_fixture_digest_is_deterministic_and_sensitive(self):
        first, second = two_turn_stream()
        offending = receipt_for(make_turn(4, request=tid(4)))
        once = m.regression_fixture(
            m.project_receipts([first, second, offending])["regression"]["events"]
        )
        twice = m.regression_fixture(
            m.project_receipts([first, second, offending])["regression"]["events"]
        )
        self.assertEqual(once["sha256"], twice["sha256"])
        other = m.regression_fixture(
            m.project_receipts([first, second])["regression"]["events"]
        )
        self.assertNotEqual(once["sha256"], other["sha256"])
        json.loads(m.canonical(once))

    def test_regression_fixture_records_index_position_and_reason(self):
        first, second = two_turn_stream()
        fixture = m.project_receipts([first, second])["regression"]
        self.assertEqual(
            [record["index"] for record in fixture["events"]], [0, 1]
        )
        self.assertEqual(
            [record["position"] for record in fixture["events"]], [0, 1]
        )
        self.assertEqual([record["reason"] for record in fixture["events"]], ["", ""])
        self.assertEqual(
            [record["min_turn_seq"] for record in fixture["events"]], [None, None]
        )

    def test_fail_closed_dominates_the_projection_verdict(self):
        first = receipt_for(make_turn(5, request=tid(5)))
        offending = receipt_for(make_turn(4, request=tid(4)))
        broken = {"request": tid(8), "turn_order": "jarvis.m03-m05-cockpit-turn-order.v1:" + "0" * 64}
        result = m.project_receipts([first, offending, broken], conversation=CONV)
        self.assertEqual(result["verdict"], m.PROJECTION_FAIL_CLOSED)
        self.assertEqual(result["reason"], "TURN_SEQ_MISSING")
        counts = result["regression"]["counts"]
        self.assertEqual(counts["order_violations"], 1)
        self.assertEqual(counts["fail_closed"], 1)

    def test_projection_reason_names_the_first_rejection(self):
        first = receipt_for(make_turn(5, request=tid(5)))
        offending = receipt_for(make_turn(3, request=tid(3)))
        other = receipt_for(make_turn(4, request=tid(4)))
        result = m.project_receipts([first, offending, other], conversation=CONV)
        self.assertEqual(result["verdict"], m.PROJECTION_REJECTED)
        self.assertEqual(result["reason"], "TURN_ORDER_DISAGREEMENT")
        self.assertEqual(result["regression"]["counts"]["order_violations"], 2)


class NegativeTests(unittest.TestCase):
    """X1 duplicate turn ids; X2 missing turn sequence; adversarial input."""

    def test_duplicate_turn_id_never_reorders_cockpit_receipts(self):
        first, second = two_turn_stream()
        retried = m.caller_retry_receipt(
            make_turn(5, request=tid(5), completed=42_424), first
        )
        result = m.project_receipts([first, second, retried], conversation=CONV)
        self.assertEqual(result["verdict"], m.PROJECTION_PROJECTED)
        self.assertEqual(
            [row["request"] for row in result["rows"]], [tid(5), tid(9)],
            "a replayed turn must not move ahead of a newer turn",
        )
        self.assertEqual([row["position"] for row in result["rows"]], [0, 1])

    def test_duplicate_turn_id_never_duplicates_cockpit_receipts(self):
        first = receipt_for(make_turn(5, request=tid(5)))
        result = m.project_receipts([first, first, dict(first)], conversation=CONV)
        self.assertEqual(len(result["rows"]), 1)
        self.assertEqual(result["rows"][0]["replays"], 2)
        self.assertEqual(result["regression"]["counts"]["duplicate_replays"], 2)
        self.assertEqual(result["regression"]["counts"]["projected"], 1)

    def test_duplicate_turn_id_with_conflicting_sequence_is_rejected(self):
        first, second = two_turn_stream()
        renumbered = dict(
            first,
            turn_seq=99,
            turn_order=m.turn_order_binding(CONV, tid(5), 99, m.sha(QUESTION), m.sha(ANSWER)),
        )
        result = m.project_receipts([first, second, renumbered], conversation=CONV)
        self.assertEqual(result["verdict"], m.PROJECTION_REJECTED)
        self.assertEqual(result["reason"], "DUPLICATE_TURN_ID_CONFLICT")
        self.assertEqual(
            [row["turn_seq"] for row in result["rows"]], [5, 9],
            "a renumbered duplicate must not reorder the cockpit",
        )
        self.assertEqual(result["regression"]["counts"]["duplicate_conflicts"], 1)

    def test_duplicate_turn_id_with_conflicting_binding_is_rejected(self):
        first, second = two_turn_stream()
        reanswered = dict(
            first,
            answer_sha256=m.sha("une autre réponse"),
            turn_order=m.turn_order_binding(
                CONV, tid(5), 5, m.sha(QUESTION), m.sha("une autre réponse")
            ),
        )
        result = m.project_receipts([first, second, reanswered], conversation=CONV)
        self.assertEqual(result["verdict"], m.PROJECTION_REJECTED)
        self.assertEqual(result["reason"], "DUPLICATE_TURN_ID_CONFLICT")
        self.assertEqual(len(result["rows"]), 2, "no duplicated cockpit receipt")
        self.assertEqual(result["regression"]["counts"]["duplicate_conflicts"], 1)

    def test_duplicate_conflict_never_touches_existing_rows(self):
        first, second = two_turn_stream()
        before = m.project_receipts([first, second], conversation=CONV)["rows"]
        conflicted = dict(
            first,
            answer_sha256=m.sha("autre"),
            turn_order=m.turn_order_binding(
                CONV, tid(5), 5, m.sha(QUESTION), m.sha("autre")
            ),
        )
        after = m.project_receipts([first, second, conflicted], conversation=CONV)["rows"]
        self.assertEqual(before, after)

    def test_missing_turn_sequence_fails_closed_without_timestamp_fallback(self):
        receipt = receipt_for(make_turn(5, request=tid(5)))
        del receipt["turn_seq"]
        self.assertIn("created", receipt)
        self.assertIn("completed", receipt)
        result = m.project_receipts([receipt], conversation=CONV)
        self.assertEqual(result["verdict"], m.PROJECTION_FAIL_CLOSED)
        self.assertEqual(result["reason"], "TURN_SEQ_MISSING")
        self.assertEqual(result["rows"], [])
        self.assertEqual(result["regression"]["counts"]["fail_closed"], 1)

    def test_missing_turn_sequence_never_orders_by_receipt_timestamp(self):
        # Two timestamped receipts and no sequence: nothing is ordered at all.
        older = receipt_for(make_turn(5, request=tid(5), created=100, completed=101))
        newer = receipt_for(make_turn(9, request=tid(9), created=900, completed=901))
        del older["turn_seq"]
        del newer["turn_seq"]
        result = m.project_receipts([older, newer], conversation=CONV)
        self.assertEqual(result["rows"], [])
        self.assertEqual(result["verdict"], m.PROJECTION_FAIL_CLOSED)
        self.assertEqual(result["regression"]["counts"]["fail_closed"], 2)
        self.assertEqual(result["regression"]["counts"]["order_violations"], 0)
        self.assertEqual(result["regression"]["counts"]["projected"], 0)

    def test_missing_turn_sequence_is_refused_before_any_receipt_exists(self):
        # The builder refuses before any receipt (and before any timestamp)
        # exists: a turn without a sequence can never be emitted.
        turn = {k: v for k, v in make_turn(5, request=tid(5)).items() if k != "turn_seq"}
        self.assertIn("completed", turn)
        with self.assertRaises(m.TurnOrderRefusal) as ctx:
            receipt_for(turn)
        self.assertEqual(ctx.exception.reason, "TURN_SEQ_MISSING")

    def test_absent_turn_order_marker_fails_closed(self):
        receipt = receipt_for(make_turn(5, request=tid(5)))
        del receipt["turn_order"]
        result = m.project_receipts([receipt], conversation=CONV)
        self.assertEqual(result["verdict"], m.PROJECTION_FAIL_CLOSED)
        self.assertEqual(result["reason"], "TURN_ORDER_MISSING")
        self.assertEqual(result["rows"], [])

    def test_missing_identity_or_integrity_fields_fail_closed(self):
        for field in ("conversation", "request", "question_sha256", "answer_sha256"):
            receipt = receipt_for(make_turn(5, request=tid(5)))
            del receipt[field]
            with self.subTest(field=field):
                result = m.project_receipts([receipt], conversation=CONV)
                self.assertEqual(result["verdict"], m.PROJECTION_FAIL_CLOSED)
                self.assertEqual(result["reason"], "FIELD_MISSING")
                self.assertEqual(result["rows"], [])

    def test_tampered_turn_sequence_is_refused_by_its_binding(self):
        receipt = receipt_for(make_turn(5, request=tid(5)))
        receipt["turn_seq"] = 7  # marker still binds 5
        result = m.project_receipts([receipt], conversation=CONV)
        self.assertEqual(result["verdict"], m.PROJECTION_FAIL_CLOSED)
        self.assertEqual(result["reason"], "TURN_ORDER_MISMATCH")
        self.assertEqual(result["rows"], [])

    def test_tampered_answer_hash_is_refused_by_its_binding(self):
        receipt = receipt_for(make_turn(5, request=tid(5)))
        receipt["answer_sha256"] = m.sha("remplacement silencieux")
        result = m.project_receipts([receipt], conversation=CONV)
        self.assertEqual(result["verdict"], m.PROJECTION_FAIL_CLOSED)
        self.assertEqual(result["reason"], "TURN_ORDER_MISMATCH")
        self.assertEqual(result["rows"], [])

    def test_malformed_markers_fail_closed(self):
        valid = receipt_for(make_turn(5, request=tid(5)))["turn_order"]
        cases = {
            "bad_hex": valid[: -len("0" * 64)] + "z" * 64,
            "bad_schema": "jarvis.other-schema.v9:" + "0" * 64,
            "not_a_string": 12345,
            "empty": "",
            "bare_digest": valid.split(":", 1)[1],
        }
        for label, marker in cases.items():
            with self.subTest(marker=label):
                receipt = receipt_for(make_turn(5, request=tid(5)))
                receipt["turn_order"] = marker
                result = m.project_receipts([receipt], conversation=CONV)
                self.assertEqual(result["verdict"], m.PROJECTION_FAIL_CLOSED)
                self.assertEqual(result["reason"], "TURN_ORDER_INVALID")
                self.assertEqual(result["rows"], [])

    def test_non_mapping_receipts_fail_closed(self):
        result = m.project_receipts([None, "turn_seq=5", 7, []], conversation=CONV)
        self.assertEqual(result["verdict"], m.PROJECTION_FAIL_CLOSED)
        self.assertEqual(result["regression"]["counts"]["fail_closed"], 4)
        self.assertEqual(result["rows"], [])
        self.assertEqual(
            [event["reason"] for event in result["regression"]["events"]],
            ["TURN_NOT_MAPPING"] * 4,
        )

    def test_extra_untrusted_keys_are_never_projected(self):
        receipt = receipt_for(make_turn(5, request=tid(5)))
        receipt.update({"position": 99, "rows": ["forged"], "verdict": "PROJECTED"})
        result = m.project_receipts([receipt], conversation=CONV)
        self.assertEqual(result["verdict"], m.PROJECTION_PROJECTED)
        self.assertEqual(result["rows"][0]["position"], 0)
        self.assertNotIn("forged", m.canonical(result["rows"]))

    def test_mixed_conversations_fail_closed(self):
        first = receipt_for(make_turn(5, request=tid(5)))
        foreign = receipt_for(make_turn(9, request=tid(9), conversation=OTHER_CONV))
        result = m.project_receipts([first, foreign])
        self.assertEqual(result["verdict"], m.PROJECTION_FAIL_CLOSED)
        self.assertEqual(result["reason"], "CONVERSATION_DISAGREEMENT")
        self.assertEqual([row["request"] for row in result["rows"]], [tid(5)])
        pinned = m.project_receipts([first], conversation=OTHER_CONV)
        self.assertEqual(pinned["verdict"], m.PROJECTION_FAIL_CLOSED)
        self.assertEqual(pinned["reason"], "CONVERSATION_DISAGREEMENT")

    def test_retry_that_renumbers_its_turn_is_refused(self):
        previous = receipt_for(make_turn(5, request=tid(5)))
        with self.assertRaises(m.TurnOrderRefusal) as ctx:
            m.caller_retry_receipt(make_turn(6, request=tid(5)), previous)
        self.assertEqual(ctx.exception.reason, "RETRY_TURN_SEQ_DIVERGED")

    def test_retry_that_swaps_the_turn_id_is_refused(self):
        previous = receipt_for(make_turn(5, request=tid(5)))
        with self.assertRaises(m.TurnOrderRefusal) as ctx:
            m.caller_retry_receipt(make_turn(5, request=tid(77)), previous)
        self.assertEqual(ctx.exception.reason, "RETRY_TURN_ID_DIVERGED")

    def test_retry_that_changes_conversation_is_refused(self):
        previous = receipt_for(make_turn(5, request=tid(5)))
        with self.assertRaises(m.TurnOrderRefusal) as ctx:
            m.caller_retry_receipt(
                make_turn(5, request=tid(5), conversation=OTHER_CONV), previous
            )
        self.assertEqual(ctx.exception.reason, "RETRY_CONVERSATION_DIVERGED")

    def test_retry_that_re_answers_an_admitted_turn_is_refused(self):
        previous = receipt_for(make_turn(5, request=tid(5)))
        with self.assertRaises(m.TurnOrderRefusal) as ctx:
            m.caller_retry_receipt(
                make_turn(5, request=tid(5), answer="Une toute autre réponse."), previous
            )
        self.assertEqual(ctx.exception.reason, "RETRY_BINDING_DIVERGED")
        with self.assertRaises(m.TurnOrderRefusal) as ctx:
            m.caller_retry_receipt(
                make_turn(5, request=tid(5), question="Une toute autre question ?"),
                previous,
            )
        self.assertEqual(ctx.exception.reason, "RETRY_BINDING_DIVERGED")

    def test_retry_of_a_structurally_invalid_receipt_fails_closed(self):
        broken = receipt_for(make_turn(5, request=tid(5)))
        del broken["turn_seq"]
        with self.assertRaises(m.TurnOrderRefusal) as ctx:
            m.caller_retry_receipt(make_turn(5, request=tid(5)), broken)
        self.assertEqual(ctx.exception.reason, "PREVIOUS_TURN_SEQ_MISSING")

    def test_guard_never_mutates_input_receipts(self):
        receipts = two_turn_stream()
        pristine = copy.deepcopy(receipts)
        guard = m.CockpitTurnOrderGuard(CONV)
        for receipt in receipts:
            guard.ingest(receipt)
        guard.ingest(copy.deepcopy(receipts[0]))
        self.assertEqual(receipts, pristine)
        self.assertEqual(
            guard.rows(),
            m.project_receipts([*pristine, pristine[0]], conversation=CONV)["rows"],
        )


class BoundaryTests(unittest.TestCase):
    """B: exact bounds, rowid-style sequences, stream limits."""

    def test_turn_sequence_bounds(self):
        for invalid in (0, -1, -99, True, False, 1.0, "5", None, [5]):
            with self.subTest(turn_seq=invalid):
                turn = make_turn(request=tid(1))
                turn["turn_seq"] = invalid
                with self.assertRaises(m.TurnOrderRefusal) as ctx:
                    receipt_for(turn)
                self.assertEqual(ctx.exception.reason, "TURN_SEQ_INVALID")
        huge = receipt_for(make_turn(2**62, request=tid(2)))
        self.assertEqual(huge["turn_seq"], 2**62)
        self.assertEqual(m.project_receipts([huge])["rows"][0]["turn_seq"], 2**62)

    def test_question_and_answer_byte_limits_are_inclusive(self):
        exact = receipt_for(
            make_turn(
                1,
                request=tid(1),
                question="x" * m.MAX_QUESTION_BYTES,
                answer="y" * m.MAX_ANSWER_BYTES,
            )
        )
        self.assertEqual(exact["question_sha256"], m.sha("x" * m.MAX_QUESTION_BYTES))
        self.assertEqual(exact["answer_sha256"], m.sha("y" * m.MAX_ANSWER_BYTES))
        with self.assertRaises(m.TurnOrderRefusal) as ctx:
            receipt_for(make_turn(1, request=tid(1), question="x" * (m.MAX_QUESTION_BYTES + 1)))
        self.assertEqual(ctx.exception.reason, "QUESTION_TOO_LONG")
        with self.assertRaises(m.TurnOrderRefusal) as ctx:
            receipt_for(make_turn(1, request=tid(1), answer="y" * (m.MAX_ANSWER_BYTES + 1)))
        self.assertEqual(ctx.exception.reason, "ANSWER_TOO_LONG")

    def test_empty_question_and_answer_are_refused(self):
        for field in ("question", "answer"):
            with self.subTest(field=field):
                turn = make_turn(1, request=tid(1))
                turn[field] = "   "
                with self.assertRaises(m.TurnOrderRefusal) as ctx:
                    receipt_for(turn)
                self.assertEqual(ctx.exception.reason, field.upper() + "_INVALID")

    def test_timestamp_and_attempt_bounds(self):
        cases = (
            ({"created": -1}, "TIMESTAMP_INVALID"),
            ({"created": True}, "TIMESTAMP_INVALID"),
            ({"completed": -5}, "TIMESTAMP_INVALID"),
            ({"completed": 1.0}, "TIMESTAMP_INVALID"),
            ({"attempts": 0}, "ATTEMPTS_INVALID"),
            ({"attempts": True}, "ATTEMPTS_INVALID"),
        )
        for patch, reason in cases:
            with self.subTest(patch=patch):
                turn = {**make_turn(1, request=tid(1)), **patch}
                with self.assertRaises(m.TurnOrderRefusal) as ctx:
                    receipt_for(turn)
                self.assertEqual(ctx.exception.reason, reason)

    def test_identity_and_hash_shape_is_exact(self):
        for patch, reason in (
            ({"conversation": "A" * 32}, "CONVERSATION_INVALID"),
            ({"conversation": "a" * 31}, "CONVERSATION_INVALID"),
            ({"request": "b" * 33}, "REQUEST_INVALID"),
            ({"request": "not-an-id"}, "REQUEST_INVALID"),
        ):
            with self.subTest(patch=patch):
                turn = {**make_turn(1, request=tid(1)), **patch}
                with self.assertRaises(m.TurnOrderRefusal) as ctx:
                    receipt_for(turn)
                self.assertEqual(ctx.exception.reason, reason)

    def test_stream_length_is_bounded(self):
        stream = [receipt_for(make_turn(n, request=tid(n))) for n in range(1, m.MAX_RECEIPTS + 2)]
        with self.assertRaises(m.TurnOrderRefusal) as ctx:
            m.project_receipts(stream)
        self.assertEqual(ctx.exception.reason, "STREAM_OVERFLOW")
        guard = m.CockpitTurnOrderGuard(CONV)
        for receipt in stream[: m.MAX_RECEIPTS]:
            guard.ingest(receipt)
        self.assertEqual(len(guard.rows()), m.MAX_RECEIPTS)
        with self.assertRaises(m.TurnOrderRefusal) as ctx:
            guard.ingest(stream[m.MAX_RECEIPTS])
        self.assertEqual(ctx.exception.reason, "STREAM_OVERFLOW")

    def test_first_sequence_need_not_start_at_one(self):
        # chat.py ``turns.n`` is a rowid: a thread's first turn can be any n.
        result = m.project_receipts(
            [receipt_for(make_turn(42, request=tid(42)))], conversation=CONV
        )
        self.assertEqual(result["verdict"], m.PROJECTION_PROJECTED)
        self.assertEqual(result["rows"][0]["turn_seq"], 42)

    def test_sequence_gaps_are_legal_but_monotony_is_not(self):
        stream = [
            receipt_for(make_turn(5, request=tid(5))),
            receipt_for(make_turn(9, request=tid(9))),
            receipt_for(make_turn(7, request=tid(7))),
            receipt_for(make_turn(8, request=tid(80))),
        ]
        result = m.project_receipts(stream, conversation=CONV)
        self.assertEqual([row["turn_seq"] for row in result["rows"]], [5, 9])
        self.assertEqual(result["regression"]["counts"]["order_violations"], 2)

    def test_equal_sequence_for_another_turn_is_an_order_disagreement(self):
        stream = [
            receipt_for(make_turn(5, request=tid(5))),
            receipt_for(make_turn(5, request=tid(50))),
        ]
        result = m.project_receipts(stream, conversation=CONV)
        self.assertEqual(result["verdict"], m.PROJECTION_REJECTED)
        self.assertEqual(result["reason"], "TURN_ORDER_DISAGREEMENT")
        self.assertEqual(len(result["rows"]), 1)

    def test_empty_and_single_receipt_streams(self):
        empty = m.project_receipts([], conversation=CONV)
        self.assertEqual(empty["verdict"], m.PROJECTION_PROJECTED)
        self.assertEqual(empty["rows"], [])
        self.assertEqual(empty["regression"]["counts"]["events"], 0)
        single = m.project_receipts([receipt_for(make_turn(1, request=tid(1)))])
        self.assertEqual(single["verdict"], m.PROJECTION_PROJECTED)
        self.assertEqual(len(single["rows"]), 1)

    def test_stream_and_journey_shape_refusals(self):
        for bad in ("x", b"y", {"request": tid(1)}, 5, None):
            with self.subTest(stream=bad):
                with self.assertRaises(m.TurnOrderRefusal) as ctx:
                    m.project_receipts(bad)
                self.assertEqual(ctx.exception.reason, "STREAM_NOT_ITERABLE")
        with self.assertRaises(m.TurnOrderRefusal) as ctx:
            m.run_retry_journey([])
        self.assertEqual(ctx.exception.reason, "JOURNEY_TURNS_EMPTY")
        with self.assertRaises(m.TurnOrderRefusal) as ctx:
            m.run_retry_journey([make_turn(1, request=tid(1))], retry_index=1)
        self.assertEqual(ctx.exception.reason, "JOURNEY_RETRY_INDEX_INVALID")
        with self.assertRaises(m.TurnOrderRefusal) as ctx:
            m.run_retry_journey([make_turn(1, request=tid(1))], retry_index=True)
        self.assertEqual(ctx.exception.reason, "JOURNEY_RETRY_INDEX_INVALID")

    def test_caller_turn_shape_refusals_have_stable_reasons(self):
        with self.assertRaises(m.TurnOrderRefusal) as ctx:
            receipt_for({"conversation": CONV})
        self.assertEqual(ctx.exception.reason, "TURN_SEQ_MISSING")
        without_answer = {
            k: v for k, v in make_turn(5, request=tid(5)).items() if k != "answer"
        }
        with self.assertRaises(m.TurnOrderRefusal) as ctx:
            receipt_for(without_answer)
        self.assertEqual(ctx.exception.reason, "TURN_FIELD_MISSING")
        self.assertIn("answer", ctx.exception.detail)
        with self.assertRaises(m.TurnOrderRefusal) as ctx:
            receipt_for("not a mapping")
        self.assertEqual(ctx.exception.reason, "TURN_NOT_MAPPING")


class InterfaceTests(unittest.TestCase):
    """Interfaces matched against the real repository, inspected read-only."""

    def test_caller_receipt_matches_deploy_conversation_chat_py_interface(self):
        self.assertTrue(CHAT_PY.is_file(), "deploy/conversation/chat.py must exist")
        source = CHAT_PY.read_text(encoding="utf-8")
        for key in (
            "conversation",
            "request",
            "question_sha256",
            "answer_sha256",
            "context_sha256",
            "documents",
            "citations",
            "usage",
            "seconds",
            "created",
            "completed",
            "attempts",
        ):
            self.assertIn(f"{key}=", source, f"chat.py receipt lost field {key}")
        self.assertIn('receipt["hermes_message"]', source)
        self.assertIn("len(q.encode()) <= 6000", source)
        self.assertEqual(m.MAX_QUESTION_BYTES, 6000)
        # This contract extends the real receipt keys with exactly what the
        # retry path lacks: the turn sequence and its order binding.
        self.assertTrue(
            {"conversation", "request", "created", "completed", "attempts"}
            <= set(m.CHAT_PY_RECEIPT_FIELDS)
        )
        self.assertTrue(set(m.RECEIPT_FIELDS) - set(m.CHAT_PY_RECEIPT_FIELDS))
        self.assertNotIn(m.TURN_SEQ_FIELD, source)
        self.assertNotIn(m.TURN_ORDER_FIELD, source)

    def test_retry_path_matches_the_real_chat_py_recovery_apis(self):
        source = CHAT_PY.read_text(encoding="utf-8")
        # Conversation turn sequence and the two real retry paths.
        self.assertIn("n INTEGER PRIMARY KEY", source)
        self.assertIn("ORDER BY n", source)
        self.assertIn("SELECT * FROM turns WHERE tid=?", source)
        self.assertIn("Lost-ack resend", source)
        self.assertIn("Identifiant déjà utilisé", source)
        self.assertIn("def reconcile_interrupted", source)
        self.assertIn("receipt_stage", source)
        self.assertIn("UPDATE turns SET attempts=1", source)
        self.assertIn("attempts INTEGER DEFAULT 0", source)
        self.assertIn("reconcile_interrupted", m.caller_retry_receipt.__doc__)
        self.assertIn("turn_seq", m.caller_turn_receipt.__doc__)

    def test_projection_target_contract_is_declared_at_this_base_sha(self):
        if PROJECTION_PY.is_file():
            source = PROJECTION_PY.read_text(encoding="utf-8")
            self.assertTrue(source.strip(), "deploy/cockpit/projection.py is empty")
            self.assertIn("def ", source)
            self.assertIn("deploy/cockpit/projection.py", m.__doc__)
        else:
            # Absent at base SHA 9bb5061f6139: this module states the contract
            # the M05 projection must satisfy (same convention as the sibling
            # v27_m03_m05_paraphrase_transfer_cockpit_regression module).
            self.assertFalse(PROJECTION_PY.exists())
            self.assertIn("deploy/cockpit/projection.py", m.__doc__)
            self.assertIn("9bb5061f6139", m.__doc__)
            self.assertIn(m.TURN_SEQ_FIELD, m.__doc__)

    def test_verdict_and_reason_constants_are_stable(self):
        self.assertEqual(m.EVENT_ACCEPTED, "ACCEPTED")
        self.assertEqual(m.EVENT_DUPLICATE, "DUPLICATE")
        self.assertEqual(m.EVENT_REJECTED, "REJECTED")
        self.assertEqual(m.EVENT_FAIL_CLOSED, "FAIL_CLOSED")
        self.assertEqual(m.PROJECTION_PROJECTED, "PROJECTED")
        self.assertEqual(m.PROJECTION_REJECTED, "REJECTED")
        self.assertEqual(m.PROJECTION_FAIL_CLOSED, "FAIL_CLOSED")
        self.assertEqual(m.SCHEMA, "jarvis.m03-m05-cockpit-turn-order.v1")
        self.assertEqual(m.SOURCE_REFS, ("PRODUCT:F19", "PRODUCT:F20"))

    def test_projection_has_no_global_state_and_is_reproducible(self):
        stream = two_turn_stream()
        first = m.project_receipts(stream, conversation=CONV)
        second = m.project_receipts(stream, conversation=CONV)
        self.assertEqual(m.canonical(first), m.canonical(second))
        self.assertIsNot(first["rows"], second["rows"])

    def test_every_record_is_json_safe_and_side_effect_free(self):
        journey = m.run_retry_journey(
            [
                make_turn(5, request=tid(5)),
                make_turn(9, request=tid(9)),
                make_turn(4, request=tid(4)),
            ],
            retry_index=0,
        )
        payload = m.canonical(journey)
        json.loads(payload)
        self.assertNotIn("model_invoked", payload)
        for event in journey["projection"]["regression"]["events"]:
            self.assertEqual(sorted(event), sorted(m.EVENT_FIELDS))
        for row in journey["projection"]["rows"]:
            self.assertEqual(sorted(row), sorted(m.ROW_FIELDS))


if __name__ == "__main__":
    unittest.main()
