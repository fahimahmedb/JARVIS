import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))
import unittest
import candidate_next.m01.v27_m01_release_inventory_key_conflict_guard as guard
import candidate_next.m01.release_inventory as inv


def _valid_payload(**over):
    p = {"schema": "inv/v1", "source_version": "1.0.0",
         "files": [{"path": "a.txt", "sha256": "a" * 64, "size": 1,
                    "containment": "package-contained"}]}
    p.update(over)
    return p


class WiringTests(unittest.TestCase):
    def test_payload_hash_uses_release_inventory_canonical(self):
        p = _valid_payload()
        self.assertEqual(guard._payload_hash(p), inv.digest(inv.canonical(dict(p)).encode("utf-8")))

    def test_build_inventory_called_for_manifest_validation(self):
        s = guard.initial_state()
        bad = _valid_payload(files=[{"path": "../evil", "sha256": "a"*64, "size": 1, "containment": "package-contained"}])
        with self.assertRaises(guard.ConflictGuardError) as cm:
            guard.submit(s, "k1", bad)
        self.assertEqual(cm.exception.reason, guard.REASON_MANIFEST_INVALID)

    def test_duplicate_path_in_files_rejected(self):
        s = guard.initial_state()
        dup = _valid_payload(files=[
            {"path": "a.txt", "sha256": "a"*64, "size": 1, "containment": "package-contained"},
            {"path": "a.txt", "sha256": "b"*64, "size": 2, "containment": "package-contained"},
        ])
        with self.assertRaises(guard.ConflictGuardError) as cm:
            guard.submit(s, "k1", dup)
        self.assertEqual(cm.exception.reason, guard.REASON_MANIFEST_INVALID)

    def test_invalid_entry_not_mapping_rejected(self):
        s = guard.initial_state()
        with self.assertRaises(guard.ConflictGuardError) as cm:
            guard.submit(s, "k1", _valid_payload(files=["not_a_mapping"]))
        self.assertEqual(cm.exception.reason, guard.REASON_MANIFEST_INVALID)


class NominalTests(unittest.TestCase):
    def test_first_submit_commits(self):
        s = guard.initial_state()
        r = guard.submit(s, "k1", _valid_payload())
        self.assertEqual(r["status"], guard.STATUS_COMMITTED)
        self.assertTrue(r["changed"])

    def test_identical_replay_is_idempotent(self):
        s = guard.initial_state()
        p = _valid_payload()
        guard.submit(s, "k1", p)
        r = guard.submit(s, "k1", p)
        self.assertEqual(r["status"], guard.STATUS_IDEMPOTENT)
        self.assertFalse(r["changed"])

    def test_conflicting_payload_rejected(self):
        s = guard.initial_state()
        guard.submit(s, "k1", _valid_payload())
        with self.assertRaises(guard.ConflictGuardError) as cm:
            guard.submit(s, "k1", _valid_payload(source_version="2.0.0"))
        self.assertEqual(cm.exception.reason, guard.REASON_KEY_CONFLICT)

    def test_conflict_preserves_committed(self):
        s = guard.initial_state()
        original = _valid_payload()
        guard.submit(s, "k1", original)
        try:
            guard.submit(s, "k1", _valid_payload(source_version="9.9.9"))
        except guard.ConflictGuardError:
            pass
        self.assertEqual(s["committed"]["k1"]["payload"], original)


class BoundaryTests(unittest.TestCase):
    def test_empty_files_valid(self):
        r = guard.submit(guard.initial_state(), "k1", _valid_payload(files=[]))
        self.assertEqual(r["status"], guard.STATUS_COMMITTED)

    def test_single_char_key(self):
        r = guard.submit(guard.initial_state(), "a", _valid_payload())
        self.assertEqual(r["status"], guard.STATUS_COMMITTED)

    def test_multiple_keys_independent(self):
        s = guard.initial_state()
        guard.submit(s, "k1", _valid_payload())
        guard.submit(s, "k2", _valid_payload(source_version="2.0.0"))
        self.assertIn("k1", s["committed"])
        self.assertIn("k2", s["committed"])


class NegativeTests(unittest.TestCase):
    def test_unknown_field_rejected(self):
        with self.assertRaises(guard.ConflictGuardError) as cm:
            guard.submit(guard.initial_state(), "k1", _valid_payload(bogus="x"))
        self.assertEqual(cm.exception.reason, guard.REASON_SCHEMA_INVALID)

    def test_missing_required_rejected(self):
        p = _valid_payload(); del p["schema"]
        with self.assertRaises(guard.ConflictGuardError):
            guard.submit(guard.initial_state(), "k1", p)

    def test_non_mapping_rejected(self):
        with self.assertRaises(guard.ConflictGuardError):
            guard.submit(guard.initial_state(), "k1", [1, 2])

    def test_empty_key_rejected(self):
        with self.assertRaises(guard.ConflictGuardError):
            guard.submit(guard.initial_state(), "", _valid_payload())

    def test_inf_in_files_rejected_via_serialization(self):
        # inf inside a valid-schema payload triggers canonical serialization error
        s = guard.initial_state()
        bad = {"schema": "inv/v1", "source_version": "1.0", "files": [], "extra_inf": float("inf")}
        with self.assertRaises(guard.ConflictGuardError) as cm:
            guard.submit(s, "k1", bad)
        self.assertEqual(cm.exception.reason, guard.REASON_SCHEMA_INVALID)
        self.assertIn("serializable", cm.exception.detail)

    def test_pending_blocks_submit(self):
        s = guard.initial_state()
        guard.submit(s, "k1", _valid_payload(), crash_at="after_reservation")
        with self.assertRaises(guard.ConflictGuardError) as cm:
            guard.submit(s, "k2", _valid_payload())
        self.assertEqual(cm.exception.reason, guard.REASON_PENDING)


class CrashRecoveryTests(unittest.TestCase):
    def test_crash_recovery_completes(self):
        s = guard.initial_state()
        guard.submit(s, "k1", _valid_payload(), crash_at="after_reservation")
        self.assertNotIn("k1", s["committed"])
        r = guard.recover(s)
        self.assertEqual(r["status"], guard.STATUS_COMMITTED)
        self.assertIn("k1", s["committed"])

    def test_recovery_idempotent(self):
        s = guard.initial_state()
        guard.submit(s, "k1", _valid_payload(), crash_at="after_reservation")
        guard.recover(s)
        r = guard.recover(s)
        self.assertEqual(r["status"], guard.STATUS_IDEMPOTENT)
        self.assertFalse(r["changed"])

    def test_crash_no_partial_committed(self):
        s = guard.initial_state()
        guard.submit(s, "k1", _valid_payload(), crash_at="after_reservation")
        self.assertNotIn("k1", s["committed"])


class RollbackTests(unittest.TestCase):
    def test_rollback_clears_pending_reports_changed(self):
        s = guard.initial_state()
        guard.submit(s, "k1", _valid_payload(), crash_at="after_reservation")
        r = guard.rollback(s)
        self.assertEqual(r["status"], guard.STATUS_ROLLED_BACK)
        self.assertTrue(r["changed"])
        self.assertIsNone(s["pending"])

    def test_rollback_no_pending_noop(self):
        s = guard.initial_state()
        r = guard.rollback(s)
        self.assertEqual(r["status"], guard.STATUS_ROLLED_BACK)
        self.assertFalse(r["changed"])

    def test_rollback_preserves_committed(self):
        s = guard.initial_state()
        guard.submit(s, "k1", _valid_payload())
        before = dict(s["committed"])
        guard.submit(s, "k2", _valid_payload(source_version="9.9.9"), crash_at="after_reservation")
        guard.rollback(s)
        self.assertEqual(s["committed"], before)
        self.assertIsNone(s["pending"])


if __name__ == "__main__":
    unittest.main()
