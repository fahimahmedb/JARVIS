"""Functional state acceptance tests for the contextual scene state reducer.

No visual design, no app code, no media or message effects, no actual playback.
Synthetic metadata only. Isolated DEV, local fixtures only.
"""
from __future__ import annotations

import unittest

from contextual_scene_state import (
    CALM,
    MAIL_PRIMARY,
    STOPPED,
    UNKNOWN,
    VIDEO_PRIMARY,
    ContextDescriptor,
    SceneState,
    apply_events,
    describe,
    reduce,
)


class SceneStateTests(unittest.TestCase):
    def setUp(self):
        self.state = SceneState()

    # --- transitions -----------------------------------------------------
    def test_calm_to_authorized_relevant_video_context_primary(self):
        state = reduce(self.state, "VIDEO_CONTEXT", context_id="c1", position=42)
        self.assertEqual(state.scene, VIDEO_PRIMARY)
        self.assertEqual(state.primary, ContextDescriptor("c1", 42))
        self.assertIsNone(state.secondary_mail)

    def test_unauthorized_or_irrelevant_context_does_not_become_primary(self):
        for payload in (
            {"context_id": "c1", "authorized": False},
            {"context_id": "c1", "relevant": False},
        ):
            state = reduce(self.state, "VIDEO_CONTEXT", **payload)
            self.assertEqual(state.scene, CALM)
            self.assertIsNone(state.primary)

    def test_incoming_mail_from_calm_is_separate(self):
        state = reduce(self.state, "MAIL_INCOMING", mail_id="m1")
        self.assertEqual(state.scene, CALM)
        self.assertIsNone(state.primary)
        self.assertEqual(state.secondary_mail, "m1")

    def test_incoming_mail_secondary_if_non_interrupting(self):
        state = reduce(self.state, "VIDEO_CONTEXT", context_id="c1", position=7)
        state = reduce(state, "MAIL_INCOMING", mail_id="m1", interrupting=False)
        self.assertEqual(state.scene, VIDEO_PRIMARY)
        self.assertEqual(state.primary, ContextDescriptor("c1", 7))
        self.assertEqual(state.secondary_mail, "m1")

    def test_interrupting_mail_outside_policy_is_inert(self):
        state = reduce(self.state, "VIDEO_CONTEXT", context_id="c1")
        state = reduce(state, "MAIL_INCOMING", mail_id="m9", interrupting=True)
        self.assertIsNone(state.secondary_mail)
        self.assertEqual(state.scene, VIDEO_PRIMARY)

    def test_mail_discussion_and_tap_switch_primary(self):
        for event in ("MAIL_DISCUSS", "MAIL_TAP"):
            state = apply_events(
                self.state,
                [
                    ("VIDEO_CONTEXT", {"context_id": "c1", "position": 5}),
                    ("MAIL_INCOMING", {"mail_id": "m1"}),
                    (event, {"mail_id": "m1"}),
                ],
            )
            self.assertEqual(state.scene, MAIL_PRIMARY)
            self.assertEqual(state.primary_mail, "m1")
            self.assertIsNone(state.primary)
            self.assertEqual(state.saved_context, ContextDescriptor("c1", 5))

    def test_dismiss_restores_prior_exact_context_and_position(self):
        state = apply_events(
            self.state,
            [
                ("VIDEO_CONTEXT", {"context_id": "c1", "position": 123}),
                ("MAIL_INCOMING", {"mail_id": "m1"}),
                ("MAIL_DISCUSS", {"mail_id": "m1"}),
                ("DISMISS", {}),
            ],
        )
        self.assertEqual(state.scene, VIDEO_PRIMARY)
        self.assertEqual(state.primary, ContextDescriptor("c1", 123))
        self.assertIsNone(state.saved_context)
        self.assertIsNone(state.primary_mail)

    def test_dismiss_without_prior_context_restores_calm(self):
        state = apply_events(
            self.state,
            [("MAIL_INCOMING", {"mail_id": "m1"}), ("MAIL_TAP", {"mail_id": "m1"}), ("DISMISS", {})],
        )
        self.assertEqual(state.scene, CALM)
        self.assertIsNone(state.primary)

    # --- deny / revoke ---------------------------------------------------
    def test_deny_and_revoke_hide_content(self):
        state = reduce(self.state, "VIDEO_CONTEXT", context_id="c1")
        state = reduce(state, "AUTH_REVOKE", context_id="c1")
        self.assertEqual(state.scene, CALM)
        self.assertIsNone(state.primary)
        self.assertEqual(state.revoked, ("c1",))
        state = reduce(state, "AUTH_DENY", context_id="c2")
        self.assertIn("c2", state.revoked)

    def test_revoked_context_never_resumes(self):
        state = apply_events(
            self.state,
            [
                ("VIDEO_CONTEXT", {"context_id": "c1", "position": 9}),
                ("MAIL_INCOMING", {"mail_id": "m1"}),
                ("MAIL_DISCUSS", {"mail_id": "m1"}),
                ("AUTH_REVOKE", {"context_id": "c1"}),
                ("DISMISS", {}),
                ("VIDEO_CONTEXT", {"context_id": "c1", "position": 99}),
            ],
        )
        self.assertEqual(state.scene, CALM)
        self.assertIsNone(state.primary)
        self.assertIsNone(state.saved_context)

    def test_revoke_of_saved_context_blocks_restore(self):
        state = apply_events(
            self.state,
            [
                ("VIDEO_CONTEXT", {"context_id": "c1", "position": 3}),
                ("MAIL_INCOMING", {"mail_id": "m1"}),
                ("MAIL_TAP", {"mail_id": "m1"}),
                ("AUTH_REVOKE", {"context_id": "c1"}),
            ],
        )
        # The mail stays primary and dismissable while its saved context is gone.
        self.assertEqual(state.scene, MAIL_PRIMARY)
        self.assertEqual(state.primary_mail, "m1")
        self.assertIsNone(state.saved_context)
        state = reduce(state, "DISMISS")
        self.assertEqual(state.scene, CALM)
        self.assertIsNone(state.primary)
        self.assertIsNone(state.saved_context)
        self.assertIsNone(state.primary_mail)
        # The inaccessible context never resumes.
        state = reduce(state, "VIDEO_CONTEXT", context_id="c1", position=30)
        self.assertEqual(state.scene, CALM)
        self.assertIsNone(state.primary)

    def test_revoke_of_saved_context_keeps_mail_dismissable_without_stacking(self):
        state = apply_events(
            self.state,
            [
                ("VIDEO_CONTEXT", {"context_id": "c1", "position": 8}),
                ("MAIL_INCOMING", {"mail_id": "m1"}),
                ("MAIL_DISCUSS", {"mail_id": "m1"}),
                ("AUTH_REVOKE", {"context_id": "c1"}),
            ],
        )
        view = describe(state)
        self.assertEqual(view["scene"], MAIL_PRIMARY)
        self.assertEqual(view["primary_mail"], "m1")
        self.assertIsNone(view["saved_context"])
        self.assertIsNone(view["secondary_mail"])
        # A later incoming mail does not stack behind an undismissed primary mail.
        view = describe(reduce(state, "MAIL_INCOMING", mail_id="m2"))
        self.assertEqual(view["scene"], MAIL_PRIMARY)
        self.assertEqual(view["primary_mail"], "m1")
        self.assertIsNone(view["secondary_mail"])
        # Dismiss is possible and lands on calm without resurrecting the context.
        view = describe(reduce(state, "DISMISS"))
        self.assertEqual(view["scene"], CALM)
        self.assertIsNone(view["primary_mail"])
        self.assertIsNone(view["secondary_mail"])
        self.assertIsNone(view["saved_context"])
        self.assertIsNone(view["primary"])
        # describe() never shows calm carrying mail residue.
        self.assertFalse(view["scene"] == CALM and view["primary_mail"] is not None)

    def test_calm_event_returns_to_calm_without_replay(self):
        state = apply_events(
            self.state,
            [
                ("VIDEO_CONTEXT", {"context_id": "c1", "position": 6}),
                ("MAIL_INCOMING", {"mail_id": "m1"}),
                ("CALM", {}),
            ],
        )
        view = describe(state)
        self.assertEqual(view["scene"], CALM)
        self.assertIsNone(view["primary"])
        self.assertIsNone(view["secondary_mail"])
        self.assertIsNone(view["saved_context"])
        # Calm also clears a primary mail and its saved context, without replay.
        state = apply_events(
            self.state,
            [("MAIL_TAP", {"mail_id": "m1"}), ("CALM", {})],
        )
        view = describe(state)
        self.assertEqual(view["scene"], CALM)
        self.assertIsNone(view["primary_mail"])
        self.assertIsNone(view["saved_context"])
        # Already calm: the event is inert.
        before = describe(state)
        after = describe(reduce(state, "CALM"))
        self.assertEqual(after["scene"], before["scene"])
        self.assertEqual(after["changes"], before["changes"])

    def test_calm_event_neither_lifts_stop_nor_leaves_unknown(self):
        stopped = reduce(self.state, "STOP")
        state = reduce(stopped, "CALM")
        self.assertEqual(state.scene, STOPPED)
        self.assertTrue(state.stopped)
        self.assertEqual(state.changes, stopped.changes)
        unknown = reduce(self.state, "NOT_A_KNOWN_EVENT")
        state = reduce(unknown, "CALM")
        self.assertTrue(state.unknown)
        self.assertEqual(state.scene, UNKNOWN)

    def test_anonymous_context_events_are_inert_like_empty_mail(self):
        for event, payload in (
            ("AUTH_REVOKE", {}),
            ("AUTH_DENY", {}),
            ("AUTH_REVOKE", {"context_id": ""}),
            ("VIDEO_CONTEXT", {}),
            ("VIDEO_CONTEXT", {"context_id": ""}),
            ("MAIL_INCOMING", {"mail_id": ""}),
            ("MAIL_TAP", {"mail_id": ""}),
        ):
            view = describe(reduce(self.state, event, **payload))
            self.assertEqual(view["revoked"], [], (event, payload))
            self.assertEqual(view["changes"], 0, (event, payload))
            self.assertEqual(view["scene"], CALM, (event, payload))
        # No phantom empty-id revocation can block a later context.
        view = describe(reduce(self.state, "AUTH_REVOKE"))
        self.assertEqual(view["revoked"], [])
        view = describe(reduce(self.state, "VIDEO_CONTEXT", context_id="c1"))
        self.assertEqual(view["scene"], VIDEO_PRIMARY)

    def test_apply_events_payload_contract(self):
        # A missing/None payload is accepted as an empty mapping.
        state = apply_events(self.state, [("CALM", None), ("VIDEO_CONTEXT", None), ("CALM",)])
        self.assertEqual(describe(state)["scene"], CALM)
        # A non-mapping payload is refused deterministically, not by TypeError.
        for events in (
            [("VIDEO_CONTEXT", ["c1"])],
            [("CALM", 42)],
            [("DISMISS", "payload")],
        ):
            with self.assertRaises(ValueError):
                apply_events(self.state, events)

    # --- STOP / Reduce Motion -------------------------------------------
    def test_stop_and_reduce_motion_state_equivalent_no_replay(self):
        for event in ("STOP", "REDUCE_MOTION"):
            state = reduce(self.state, "VIDEO_CONTEXT", context_id="c1", position=4)
            state = reduce(state, event)
            self.assertEqual(state.scene, STOPPED)
            self.assertIsNone(state.primary)
            self.assertIsNone(state.secondary_mail)
            self.assertTrue(state.stopped or state.reduce_motion)
            after = reduce(state, "VIDEO_CONTEXT", context_id="c1", position=4)
            self.assertIsNone(after.primary)  # no replay
            after = reduce(state, "MAIL_INCOMING", mail_id="m1")
            self.assertIsNone(after.secondary_mail)
            after = reduce(state, "DISMISS")
            self.assertIsNone(after.primary)

    # --- inactive / duplicate / unknown ----------------------------------
    def test_inactive_and_duplicate_events_are_inert(self):
        state = reduce(self.state, "VIDEO_CONTEXT", context_id="c1", position=1)
        before = describe(state)
        for event, payload in (
            ("INACTIVE", {}),
            ("DUPLICATE", {}),
            ("VIDEO_CONTEXT", {"context_id": "c1", "position": 1, "duplicate": True}),
        ):
            after = describe(reduce(state, event, **payload))
            self.assertEqual(after["scene"], before["scene"])
            self.assertEqual(after["primary"], before["primary"])
            self.assertEqual(after["changes"], before["changes"])

    def test_unknown_state_remains_unknown(self):
        state = reduce(self.state, "NOT_A_KNOWN_EVENT")
        self.assertTrue(state.unknown)
        self.assertEqual(describe(state)["scene"], UNKNOWN)
        for event in ("VIDEO_CONTEXT", "MAIL_INCOMING", "DISMISS", "STOP"):
            state = reduce(state, event, context_id="c1", mail_id="m1")
            self.assertTrue(state.unknown)
            self.assertEqual(state.scene, UNKNOWN)

    def test_state_is_pure_and_describe_is_read_only(self):
        frozen = SceneState()
        snapshot = describe(frozen)
        state = reduce(frozen, "VIDEO_CONTEXT", context_id="c1", position=2)
        self.assertEqual(snapshot, describe(frozen))
        self.assertNotEqual(snapshot["scene"], describe(state)["scene"])


if __name__ == "__main__":
    unittest.main()
