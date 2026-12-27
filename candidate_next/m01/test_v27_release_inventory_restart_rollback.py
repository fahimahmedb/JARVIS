"""Tests for M01 V27 release-inventory restart/rollback hardening.

Covers the four V27 acceptance dimensions:

* nominal  -- an interrupted scan resumes from its persisted checkpoint with no
              duplicate entries and produces the exact release_inventory hash.
* nominal  -- a failed inventory update rolls back to the prior snapshot and
              reports an explicit ``ROLLED_BACK`` outcome.
* negative -- a corrupt checkpoint is rejected without any partial state
              mutation (bytes and directory listing unchanged).
* negative -- concurrent restart attempts are serialized and the second attempt
              is idempotent.

DEV_CANDIDATE_ONLY: local fixture tests, not product/native qualification.
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import threading
import unittest
from pathlib import Path

_HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

import release_inventory as ri  # noqa: E402
import v27_release_inventory_restart_rollback as rr  # noqa: E402


def _sha(data: bytes) -> str:
    return ri.digest(data)


def _entry(path: str, data: bytes, containment: str = "package-contained") -> dict:
    return {
        "path": path,
        "sha256": _sha(data),
        "size": len(data),
        "containment": containment,
    }


def _entries(n: int = 4) -> list[dict]:
    out = []
    for i in range(n):
        data = f"artifact-{i}\n".encode("utf-8")
        containment = "external-ref" if i % 3 == 2 else "package-contained"
        out.append(_entry(f"pkg/art-{i:02d}.bin", data, containment))
    return out


def _snapshot_dir(root: Path) -> dict:
    return {
        p.name: p.read_bytes()
        for p in sorted(root.iterdir(), key=lambda x: x.name)
    }


class RestartRollbackTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="v27-relinv-")
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    # ------------------------------------------------------------------
    # Nominal: resume from checkpoint without duplicate entries
    # ------------------------------------------------------------------
    def test_nominal_interrupted_scan_resumes_without_duplicates(self):
        entries = _entries(4)
        first = rr.run_scan(self.root, "2.0.0", entries, max_entries=2)
        self.assertEqual(first["outcome"], rr.OUTCOME_INTERRUPTED)
        self.assertEqual(first["next_index"], 2)
        self.assertEqual(first["processed_this_run"], 2)
        self.assertEqual(first["entry_count"], 2)
        self.assertTrue((self.root / rr.CHECKPOINT_NAME).exists())
        self.assertFalse((self.root / rr.SNAPSHOT_NAME).exists())

        second = rr.run_scan(self.root, "2.0.0", entries)
        self.assertEqual(second["outcome"], rr.OUTCOME_COMPLETED)
        self.assertTrue(second["resumed"])
        self.assertEqual(second["processed_this_run"], 2)
        self.assertEqual(second["next_index"], 4)
        self.assertEqual(second["entry_count"], 4)
        self.assertEqual(second["duplicate_entries"], 0)

        snap = rr.load_snapshot(self.root)
        expected = ri.build_inventory({"source_version": "2.0.0", "files": entries})
        self.assertEqual(snap["inventory"], expected)
        self.assertEqual(second["inventory_sha256"], expected["inventory_sha256"])
        self.assertEqual(second["snapshot_sha256"], snap["snapshot_sha256"])
        # no duplicates: every path appears exactly once in sorted order
        paths = [f["path"] for f in snap["inventory"]["files"]]
        self.assertEqual(len(paths), len(set(paths)))
        self.assertEqual(paths, sorted(paths))

    def test_nominal_multiple_interruptions_and_zero_budget(self):
        entries = _entries(5)
        r0 = rr.run_scan(self.root, "v1", entries, max_entries=0)
        self.assertEqual(r0["outcome"], rr.OUTCOME_INTERRUPTED)
        self.assertEqual(r0["next_index"], 0)
        self.assertEqual(r0["processed_this_run"], 0)

        r1 = rr.run_scan(self.root, "v1", entries, max_entries=2)
        self.assertEqual(r1["outcome"], rr.OUTCOME_INTERRUPTED)
        self.assertEqual(r1["next_index"], 2)

        r2 = rr.run_scan(self.root, "v1", entries, max_entries=2)
        self.assertEqual(r2["outcome"], rr.OUTCOME_INTERRUPTED)
        self.assertTrue(r2["resumed"])
        self.assertEqual(r2["next_index"], 4)
        self.assertEqual(r2["processed_this_run"], 2)

        r3 = rr.run_scan(self.root, "v1", entries, max_entries=10)
        # last entry fits in the budget => completes directly
        self.assertEqual(r3["outcome"], rr.OUTCOME_COMPLETED)
        self.assertEqual(r3["processed_this_run"], 1)
        self.assertEqual(r3["entry_count"], 5)
        snap = rr.load_snapshot(self.root)
        self.assertEqual(snap["inventory"], ri.build_inventory({"source_version": "v1", "files": entries}))

    def test_nominal_checkpoint_exact_progress_persisted(self):
        entries = _entries(3)
        rr.run_scan(self.root, "v1", entries, max_entries=1)
        ckpt = rr.load_checkpoint(self.root)
        self.assertEqual(ckpt["next_index"], 1)
        self.assertEqual(ckpt["total_entries"], 3)
        self.assertFalse(ckpt["completed"])
        self.assertEqual(ckpt["manifest_digest"], rr.manifest_digest("v1", entries))
        self.assertEqual([r["path"] for r in ckpt["committed_entries"]], ["pkg/art-00.bin"])

    def test_boundary_empty_manifest_completes_valid_inventory(self):
        res = rr.run_scan(self.root, "v1", [])
        self.assertEqual(res["outcome"], rr.OUTCOME_COMPLETED)
        self.assertEqual(res["entry_count"], 0)
        snap = rr.load_snapshot(self.root)
        expected = ri.build_inventory({"source_version": "v1", "files": []})
        self.assertEqual(snap["inventory"], expected)
        self.assertEqual(res["inventory_sha256"], expected["inventory_sha256"])

    def test_boundary_inline_content_validated_and_not_stored(self):
        data = b"inline\n"
        entries = [{
            "path": "pkg/inline.txt",
            "sha256": _sha(data),
            "size": len(data),
            "containment": "package-contained",
            "content": data,
        }]
        res = rr.run_scan(self.root, "v1", entries)
        self.assertEqual(res["outcome"], rr.OUTCOME_COMPLETED)
        snap = rr.load_snapshot(self.root)
        self.assertNotIn("content", snap["inventory"]["files"][0])
        self.assertEqual(snap["inventory"]["files"][0]["sha256"], _sha(data))

    # ------------------------------------------------------------------
    # Nominal: failed update rolls back to prior snapshot
    # ------------------------------------------------------------------
    def test_nominal_failed_update_rolls_back_to_prior_snapshot(self):
        entries = _entries(3)
        base = rr.run_scan(self.root, "1.0.0", entries)
        self.assertEqual(base["outcome"], rr.OUTCOME_COMPLETED)
        prior_snapshot_bytes = (self.root / rr.SNAPSHOT_NAME).read_bytes()
        prior_checkpoint_bytes = (self.root / rr.CHECKPOINT_NAME).read_bytes()

        updated = list(entries) + [_entry("pkg/art-03.bin", b"new\n")]
        failed = rr.run_scan(self.root, "1.0.0", updated, fail_at=3)
        self.assertEqual(failed["outcome"], rr.OUTCOME_ROLLED_BACK)
        self.assertTrue(failed["rolled_back"])
        self.assertEqual(failed["error"], rr.REASON_INJECTED_FAILURE)
        self.assertEqual(failed["snapshot_sha256"], base["snapshot_sha256"])
        self.assertEqual(failed["inventory_sha256"], base["inventory_sha256"])
        self.assertEqual(failed["entry_count"], 3)
        # exact prior snapshot and checkpoint bytes preserved, no stray files
        self.assertEqual((self.root / rr.SNAPSHOT_NAME).read_bytes(), prior_snapshot_bytes)
        self.assertEqual((self.root / rr.CHECKPOINT_NAME).read_bytes(), prior_checkpoint_bytes)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()),
                         [rr.CHECKPOINT_NAME, rr.SNAPSHOT_NAME])

    def test_nominal_failed_update_with_invalid_entry_rolls_back(self):
        entries = _entries(2)
        base = rr.run_scan(self.root, "1.0.0", entries)
        prior_snapshot_bytes = (self.root / rr.SNAPSHOT_NAME).read_bytes()

        bad = list(entries) + [{
            "path": "pkg/bad.bin",
            "sha256": "not-a-digest",
            "size": 3,
            "containment": "package-contained",
        }]
        failed = rr.run_scan(self.root, "1.0.0", bad)
        self.assertEqual(failed["outcome"], rr.OUTCOME_ROLLED_BACK)
        self.assertTrue(failed["rolled_back"])
        self.assertEqual(failed["error"], ri.REASON_INCONSISTENT_DIGEST)
        self.assertEqual(failed["snapshot_sha256"], base["snapshot_sha256"])
        self.assertEqual((self.root / rr.SNAPSHOT_NAME).read_bytes(), prior_snapshot_bytes)

    def test_nominal_failed_update_with_duplicate_path_rolls_back(self):
        entries = _entries(2)
        base = rr.run_scan(self.root, "1.0.0", entries)
        dup = _entry("./pkg/art-00.bin", b"artifact-0\n")
        failed = rr.run_scan(self.root, "1.0.0", list(entries) + [dup])
        self.assertEqual(failed["outcome"], rr.OUTCOME_ROLLED_BACK)
        self.assertEqual(failed["error"], ri.REASON_DUPLICATE_PATH)
        self.assertEqual(failed["snapshot_sha256"], base["snapshot_sha256"])
        self.assertEqual(rr.load_snapshot(self.root)["inventory_sha256"], base["inventory_sha256"])

    def test_nominal_failed_fresh_scan_leaves_no_state(self):
        bad = [{
            "path": "../escape.txt",
            "sha256": _sha(b"x"),
            "size": 1,
            "containment": "package-contained",
        }]
        failed = rr.run_scan(self.root, "1.0.0", bad)
        self.assertEqual(failed["outcome"], rr.OUTCOME_ROLLED_BACK)
        self.assertTrue(failed["rolled_back"])
        self.assertEqual(failed["error"], ri.REASON_INVALID_PATH)
        self.assertIsNone(failed["snapshot_sha256"])
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertIsNone(rr.load_checkpoint(self.root))
        self.assertIsNone(rr.load_snapshot(self.root))

    def test_nominal_failure_after_interruption_restores_intermediate_checkpoint(self):
        entries = _entries(4)
        first = rr.run_scan(self.root, "v1", entries, max_entries=2)
        self.assertEqual(first["outcome"], rr.OUTCOME_INTERRUPTED)
        prior_ckpt = (self.root / rr.CHECKPOINT_NAME).read_bytes()

        failed = rr.run_scan(self.root, "v1", entries, fail_at=3)
        self.assertEqual(failed["outcome"], rr.OUTCOME_ROLLED_BACK)
        self.assertEqual(failed["error"], rr.REASON_INJECTED_FAILURE)
        self.assertEqual(failed["next_index"], 2)
        self.assertEqual((self.root / rr.CHECKPOINT_NAME).read_bytes(), prior_ckpt)
        self.assertFalse((self.root / rr.SNAPSHOT_NAME).exists())
        # resumed checkpoint still usable after rollback
        resumed = rr.run_scan(self.root, "v1", entries)
        self.assertEqual(resumed["outcome"], rr.OUTCOME_COMPLETED)
        self.assertEqual(resumed["processed_this_run"], 2)

    def test_nominal_fail_at_zero_on_new_update_keeps_prior_snapshot(self):
        entries = _entries(2)
        base = rr.run_scan(self.root, "v1", entries)
        prior = (self.root / rr.SNAPSHOT_NAME).read_bytes()
        updated = list(entries) + [_entry("pkg/art-02.bin", b"new\n")]
        failed = rr.run_scan(self.root, "v1", updated, fail_at=0)
        self.assertEqual(failed["outcome"], rr.OUTCOME_ROLLED_BACK)
        self.assertEqual(failed["error"], rr.REASON_INJECTED_FAILURE)
        self.assertEqual(failed["snapshot_sha256"], base["snapshot_sha256"])
        self.assertEqual((self.root / rr.SNAPSHOT_NAME).read_bytes(), prior)

    # ------------------------------------------------------------------
    # Negative: corrupt checkpoint rejected without mutation
    # ------------------------------------------------------------------
    def _assert_corrupt_rejected(self, raw_bytes: bytes):
        ckpt_path = self.root / rr.CHECKPOINT_NAME
        ckpt_path.write_bytes(raw_bytes)
        before = _snapshot_dir(self.root)
        with self.assertRaises(rr.RestartError) as ctx:
            rr.run_scan(self.root, "v1", _entries(3))
        self.assertEqual(ctx.exception.reason, rr.REASON_CORRUPT_CHECKPOINT)
        self.assertEqual(_snapshot_dir(self.root), before)

    def test_negative_corrupt_checkpoint_rejected_without_mutation(self):
        rr.run_scan(self.root, "v1", _entries(2))
        self._assert_corrupt_rejected(b"{not valid json")
        self._assert_corrupt_rejected(b"[]")
        self._assert_corrupt_rejected(b"{}")

    def test_negative_tampered_checkpoint_checksum_rejected_without_mutation(self):
        entries = _entries(3)
        rr.run_scan(self.root, "v1", entries, max_entries=1)
        data = json.loads((self.root / rr.CHECKPOINT_NAME).read_text(encoding="utf-8"))
        data["committed_entries"] = []
        data["next_index"] = 0
        tampered = rr.canonical(data).encode("utf-8")
        self._assert_corrupt_rejected(tampered)

    def test_negative_checkpoint_with_valid_checksum_but_inconsistent_body(self):
        entries = _entries(3)
        rr.run_scan(self.root, "v1", entries, max_entries=1)
        data = json.loads((self.root / rr.CHECKPOINT_NAME).read_text(encoding="utf-8"))
        # Remove checksum, mutate a field, recompute valid checksum: body is
        # structurally inconsistent with committed entries.
        data.pop("checkpoint_sha256")
        data["next_index"] = 2
        data["checkpoint_sha256"] = rr.digest(rr.canonical(data).encode("utf-8"))
        self._assert_corrupt_rejected(rr.canonical(data).encode("utf-8"))

    def test_negative_corrupt_checkpoint_with_existing_snapshot_untouched(self):
        entries = _entries(2)
        rr.run_scan(self.root, "v1", entries)
        snap_bytes = (self.root / rr.SNAPSHOT_NAME).read_bytes()
        ckpt_path = self.root / rr.CHECKPOINT_NAME
        ckpt_path.write_bytes(b'{"schema":"wrong"}')
        before = _snapshot_dir(self.root)
        with self.assertRaises(rr.RestartError) as ctx:
            rr.run_scan(self.root, "v1", entries)
        self.assertEqual(ctx.exception.reason, rr.REASON_CORRUPT_CHECKPOINT)
        self.assertEqual(_snapshot_dir(self.root), before)
        self.assertEqual((self.root / rr.SNAPSHOT_NAME).read_bytes(), snap_bytes)

    def test_negative_in_progress_checkpoint_mismatch_raises_without_mutation(self):
        entries = _entries(3)
        rr.run_scan(self.root, "v1", entries, max_entries=1)
        before = _snapshot_dir(self.root)
        with self.assertRaises(rr.RestartError) as ctx:
            rr.run_scan(self.root, "v1", _entries(4))
        self.assertEqual(ctx.exception.reason, rr.REASON_CHECKPOINT_MISMATCH)
        self.assertEqual(_snapshot_dir(self.root), before)

    # ------------------------------------------------------------------
    # Negative: concurrent restart attempts serialized, second idempotent
    # ------------------------------------------------------------------
    def test_negative_concurrent_restart_serialized_second_idempotent(self):
        entries = _entries(4)
        entered = threading.Event()
        release = threading.Event()

        def on_progress(index: int):
            if index == 1 and not entered.is_set():
                entered.set()
                release.wait(timeout=5.0)

        first_result = {}
        first_error = {}

        def first_call():
            try:
                first_result["value"] = rr.run_scan(self.root, "v1", entries, on_progress=on_progress)
            except BaseException as exc:  # pragma: no cover - surfaced below
                first_error["exc"] = exc

        second_result = {}
        second_error = {}
        second_started = threading.Event()

        def second_call():
            second_started.set()
            try:
                second_result["value"] = rr.run_scan(self.root, "v1", entries)
            except BaseException as exc:  # pragma: no cover - surfaced below
                second_error["exc"] = exc

        t1 = threading.Thread(target=first_call)
        t2 = threading.Thread(target=second_call)
        t1.start()
        self.assertTrue(entered.wait(timeout=5.0))
        t2.start()
        self.assertTrue(second_started.wait(timeout=5.0))
        # Second attempt must remain blocked while the first holds the lock.
        t2.join(timeout=0.2)
        self.assertTrue(t2.is_alive(), "second concurrent attempt was not serialized")
        self.assertNotIn("value", second_result)

        release.set()
        t1.join(timeout=5.0)
        t2.join(timeout=5.0)
        self.assertFalse(t1.is_alive())
        self.assertFalse(t2.is_alive())
        self.assertNotIn("exc", first_error)
        self.assertNotIn("exc", second_error)

        self.assertEqual(first_result["value"]["outcome"], rr.OUTCOME_COMPLETED)
        self.assertEqual(second_result["value"]["outcome"], rr.OUTCOME_IDEMPOTENT)
        self.assertTrue(second_result["value"]["already_complete"])
        self.assertEqual(second_result["value"]["processed_this_run"], 0)
        self.assertEqual(second_result["value"]["inventory_sha256"],
                         first_result["value"]["inventory_sha256"])
        snap = rr.load_snapshot(self.root)
        self.assertEqual(snap["inventory"],
                         ri.build_inventory({"source_version": "v1", "files": entries}))
        paths = [f["path"] for f in snap["inventory"]["files"]]
        self.assertEqual(len(paths), len(set(paths)))
        self.assertEqual(sorted(p.name for p in self.root.iterdir()),
                         [rr.CHECKPOINT_NAME, rr.SNAPSHOT_NAME])

    def test_negative_sequential_restart_is_idempotent_no_rewrite(self):
        entries = _entries(3)
        first = rr.run_scan(self.root, "v1", entries)
        self.assertEqual(first["outcome"], rr.OUTCOME_COMPLETED)
        before = _snapshot_dir(self.root)
        second = rr.run_scan(self.root, "v1", entries)
        self.assertEqual(second["outcome"], rr.OUTCOME_IDEMPOTENT)
        self.assertTrue(second["already_complete"])
        self.assertEqual(second["inventory_sha256"], first["inventory_sha256"])
        self.assertEqual(second["snapshot_sha256"], first["snapshot_sha256"])
        self.assertEqual(_snapshot_dir(self.root), before)

    # ------------------------------------------------------------------
    # Boundary/adversarial: argument validation and read-only helpers
    # ------------------------------------------------------------------
    def test_argument_validation_does_not_create_files(self):
        entries = _entries(1)
        with self.assertRaises(rr.RestartError) as ctx:
            rr.run_scan(self.root, "", entries)
        self.assertEqual(ctx.exception.reason, rr.REASON_INVALID_ARGUMENT)
        with self.assertRaises(rr.RestartError) as ctx:
            rr.run_scan(self.root, "v1", entries, max_entries=True)
        self.assertEqual(ctx.exception.reason, rr.REASON_INVALID_ARGUMENT)
        with self.assertRaises(rr.RestartError) as ctx:
            rr.run_scan(self.root, "v1", "not-a-list")
        self.assertEqual(ctx.exception.reason, rr.REASON_INVALID_ARGUMENT)
        missing = self.root / "does-not-exist"
        with self.assertRaises(rr.RestartError) as ctx:
            rr.run_scan(missing, "v1", entries)
        self.assertEqual(ctx.exception.reason, rr.REASON_INVALID_ARGUMENT)
        self.assertFalse(missing.exists())
        self.assertEqual(list(self.root.iterdir()), [])

    def test_corrupt_snapshot_detected_by_loader_and_scan(self):
        entries = _entries(2)
        rr.run_scan(self.root, "v1", entries)
        snap_path = self.root / rr.SNAPSHOT_NAME
        data = json.loads(snap_path.read_text(encoding="utf-8"))
        data["inventory"]["files"][0]["size"] = 999999
        snap_path.write_bytes(rr.canonical(data).encode("utf-8"))
        with self.assertRaises(rr.RestartError) as ctx:
            rr.load_snapshot(self.root)
        self.assertEqual(ctx.exception.reason, rr.REASON_CORRUPT_SNAPSHOT)
        before = _snapshot_dir(self.root)
        with self.assertRaises(rr.RestartError) as ctx2:
            rr.run_scan(self.root, "v1", _entries(3))
        self.assertEqual(ctx2.exception.reason, rr.REASON_CORRUPT_SNAPSHOT)
        self.assertEqual(_snapshot_dir(self.root), before)

    def test_result_never_claims_go_or_qualification(self):
        res = rr.run_scan(self.root, "v1", _entries(1))
        self.assertFalse(res["go"])
        self.assertFalse(res["product_qualified"])
        self.assertEqual(res["scope_state"], "DEV_CANDIDATE_ONLY_NOT_QUALIFIED")


if __name__ == "__main__":
    unittest.main()
