import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m03_m05_cockpit_edit_replay_quarantine import (
    ConversationToCockpitBridge, DuplicateProposalError, EditReplayQuarantine,
    RegressionGateError, ReplayStatus, compute_digest,
)


class TestDigest(unittest.TestCase):
    def test_full_sha256_length(self):
        self.assertEqual(len(compute_digest("x")), 64)

    def test_deterministic(self):
        self.assertEqual(compute_digest("abc"), compute_digest("abc"))

    def test_different_inputs(self):
        self.assertNotEqual(compute_digest("a"), compute_digest("b"))


class TestRegistration(unittest.TestCase):
    def test_duplicate_raises(self):
        q = EditReplayQuarantine()
        q.register_proposal("p1", 0, "a")
        with self.assertRaises(DuplicateProposalError):
            q.register_proposal("p1", 1, "b")


class TestNominalReplay(unittest.TestCase):
    def test_unedited_replay_accepted(self):
        q = EditReplayQuarantine(max_stale=99, max_clarification=99)
        q.register_proposal("p1", 0, "deploy")
        self.assertEqual(q.replay("p1", "deploy", 0), ReplayStatus.ACCEPTED)

    def test_edited_replay_accepted(self):
        q = EditReplayQuarantine(max_stale=99, max_clarification=99)
        q.register_proposal("p1", 0, "v2")
        q.apply_cockpit_edit("p1", "v3")
        self.assertEqual(q.replay("p1", "v3", 1), ReplayStatus.ACCEPTED)

    def test_multiple_edits(self):
        q = EditReplayQuarantine(max_stale=99, max_clarification=99)
        q.register_proposal("p1", 0, "A")
        q.apply_cockpit_edit("p1", "B")
        q.apply_cockpit_edit("p1", "C")
        self.assertEqual(q.replay("p1", "C", 2), ReplayStatus.ACCEPTED)


class TestStaleRejection(unittest.TestCase):
    def test_pre_edit_replay_stale(self):
        q = EditReplayQuarantine(max_stale=99, max_clarification=99)
        q.register_proposal("p1", 0, "orig")
        q.apply_cockpit_edit("p1", "edit")
        self.assertEqual(q.replay("p1", "orig", 0), ReplayStatus.REJECTED_STALE)

    def test_future_revision_stale(self):
        q = EditReplayQuarantine(max_stale=99, max_clarification=99)
        q.register_proposal("p1", 0, "X")
        q.apply_cockpit_edit("p1", "Y")
        self.assertEqual(q.replay("p1", "Y", 5), ReplayStatus.REJECTED_STALE)

    def test_stale_cannot_overwrite(self):
        q = EditReplayQuarantine(max_stale=99, max_clarification=99)
        q.register_proposal("p1", 0, "A")
        q.apply_cockpit_edit("p1", "B")
        q.replay("p1", "A", 0)
        self.assertEqual(q._proposals["p1"].action_target, "B")


class TestQuarantine(unittest.TestCase):
    def test_paraphrase_quarantined(self):
        q = EditReplayQuarantine(max_stale=99, max_clarification=99)
        q.register_proposal("p1", 0, "deploy_api")
        q.apply_cockpit_edit("p1", "deploy_api_prod")
        self.assertEqual(q.replay("p1", "deploy_api_staging", 1), ReplayStatus.QUARANTINED)

    def test_quarantine_blocks_confirm(self):
        q = EditReplayQuarantine(max_stale=99, max_clarification=99)
        q.register_proposal("p1", 0, "a")
        q.apply_cockpit_edit("p1", "b")
        q.replay("p1", "c", 1)
        self.assertFalse(q.confirm("p1"))


class TestRegressionGate(unittest.TestCase):
    def test_stale_exceeds_baseline_raises(self):
        q = EditReplayQuarantine(max_stale=1, max_clarification=99)
        q.register_proposal("p1", 0, "A")
        q.apply_cockpit_edit("p1", "B")
        q.replay("p1", "A", 0)  # first stale ok
        with self.assertRaises(RegressionGateError):
            q.replay("p1", "A", 0)  # second exceeds

    def test_clarification_exceeds_baseline_raises(self):
        q = EditReplayQuarantine(max_stale=99, max_clarification=0)
        q.register_proposal("p1", 0, "a")
        with self.assertRaises(RegressionGateError):
            q.replay("p1", "evil", 0)


class TestBridge(unittest.TestCase):
    def test_full_flow(self):
        b = ConversationToCockpitBridge(max_stale=99, max_clarification=99)
        b.submit_conversation_turn("t1", "deploy_v1")
        b.cockpit_edit("t1", "deploy_v2")
        self.assertEqual(b.replay_turn("t1", "deploy_v2", 1), ReplayStatus.ACCEPTED)
        self.assertTrue(b.confirm("t1"))

    def test_bridge_stale_rejected(self):
        b = ConversationToCockpitBridge(max_stale=99, max_clarification=99)
        b.submit_conversation_turn("t1", "orig")
        b.cockpit_edit("t1", "edit")
        self.assertEqual(b.replay_turn("t1", "orig", 0), ReplayStatus.REJECTED_STALE)

    def test_bridge_quarantine_blocks_confirm(self):
        b = ConversationToCockpitBridge(max_stale=99, max_clarification=99)
        b.submit_conversation_turn("t1", "a")
        b.replay_turn("t1", "b", 0)
        self.assertFalse(b.confirm("t1"))


class TestBoundary(unittest.TestCase):
    def test_empty_target(self):
        q = EditReplayQuarantine(max_stale=99, max_clarification=99)
        q.register_proposal("p1", 0, "")
        q.apply_cockpit_edit("p1", "")
        self.assertEqual(q.replay("p1", "", 1), ReplayStatus.ACCEPTED)

    def test_unknown_proposal_raises(self):
        q = EditReplayQuarantine()
        with self.assertRaises(KeyError):
            q.replay("no", "x", 0)

    def test_edit_history(self):
        q = EditReplayQuarantine()
        q.register_proposal("p1", 0, "A")
        q.apply_cockpit_edit("p1", "B")
        self.assertEqual(len(q.get_edit_history("p1")), 1)


if __name__ == "__main__":
    unittest.main()
