"""Nominal, crash, concurrency and adversarial tests for R08 snapshots."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import hashlib
import json
import multiprocessing
import signal
import subprocess
import tempfile
import unittest
from unittest import mock

import v27_r08_restart_rollback_release_inventory as snapshots

MODULE_DIRECTORY = pathlib.Path(__file__).resolve().parent
BASE_REVISION = "527acf6262726463641c7149b698bf893e519408"


def make_inventory(marker: str) -> dict:
    """Return an M01-shaped synthetic inventory with deterministic hashes."""
    content = f"portable artifact: {marker}".encode("utf-8")
    artifact = {
        "path": f"artifacts/{marker}.txt",
        "sha256": hashlib.sha256(content).hexdigest(),
        "size": len(content),
        "source_version": "1.0.0",
        "containment": "package-contained",
    }
    return {
        "schema": "jarvis.release_inventory/1",
        "source_version": "1.0.0",
        "files": [artifact],
        "package_contained": [artifact],
        "external_refs": [],
        "counts": {"total": 1, "package_contained": 1, "external_refs": 0},
        "total_bytes": len(content),
        "inventory_sha256": hashlib.sha256(marker.encode("utf-8")).hexdigest(),
    }


def concurrent_publish_worker(active_path, epoch, marker, start, results):
    """Multiprocessing target: report typed refusals rather than hiding them."""
    try:
        store = snapshots.ReleaseInventoryStore(active_path)
        start.wait(10)
        published = store.publish(make_inventory(marker), epoch, BASE_REVISION)
    except snapshots.SnapshotError as err:
        results.put(("refused", err.reason, marker))
    except Exception as err:  # Surface unexpected worker failures to the parent.
        results.put(("fatal", repr(err), marker))
    else:
        results.put(("published", published["checksum"], marker))


class SnapshotStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory(
            prefix="r08-release-inventory-"
        )
        self.root = pathlib.Path(self.temporary_directory.name)
        self.active_path = self.root / "active.json"
        self.store = snapshots.ReleaseInventoryStore(self.active_path)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def assert_refusal(self, reason, callable_, *args, **kwargs):
        with self.assertRaises(snapshots.SnapshotError) as caught:
            callable_(*args, **kwargs)
        self.assertEqual(reason, caught.exception.reason)
        return caught.exception

    def assert_no_temporary_files(self):
        self.assertEqual([], list(self.root.glob("*.tmp")))
        self.assertEqual([], list(self.root.glob(".*.tmp")))

    def test_snapshot_is_deterministic_detached_and_m01_compatible(self):
        inventory = make_inventory("alpha")
        snapshot = snapshots.build_snapshot(inventory, 0, BASE_REVISION)
        same = snapshots.build_snapshot(make_inventory("alpha"), 0, BASE_REVISION)

        self.assertEqual(snapshot, same)
        self.assertEqual(
            snapshot["checksum"], snapshots.snapshot_checksum(snapshot)
        )
        self.assertEqual(
            snapshots.serialize_snapshot(snapshot),
            snapshots.serialize_snapshot(same),
        )
        self.assertEqual(snapshots.SNAPSHOT_SCHEMA, snapshot["schema"])
        self.assertEqual("jarvis.release_inventory/1", snapshot["inventory"]["schema"])

        inventory["files"][0]["path"] = "mutated-after-build"
        inventory["new"] = "not-in-snapshot"
        self.assertEqual(
            "artifacts/alpha.txt", snapshot["inventory"]["files"][0]["path"]
        )
        self.assertNotIn("new", snapshot["inventory"])

    def test_initial_publish_restart_and_module_level_api(self):
        self.assertIsNone(self.store.recover())
        published = snapshots.publish_snapshot(
            self.active_path, make_inventory("one"), 1, BASE_REVISION
        )
        restarted = snapshots.recover_snapshot(
            self.active_path,
            expected_epoch=1,
            minimum_epoch=1,
            expected_base_revision=BASE_REVISION,
        )
        self.assertEqual(published, restarted)
        self.assertEqual(published, self.store.recover())

        snapshots.publish_snapshot(
            self.active_path,
            make_inventory("two"),
            2,
            BASE_REVISION,
            expected_epoch=1,
            expected_base_revision=BASE_REVISION,
        )
        restored = snapshots.rollback_snapshot(
            self.active_path,
            expected_epoch=2,
            expected_base_revision=BASE_REVISION,
        )
        self.assertEqual(published, restored)
        self.assertEqual(published, self.store.recover())

    def test_second_publish_preserves_last_known_good_and_rollback(self):
        first = self.store.publish(make_inventory("one"), 1, BASE_REVISION)
        second = self.store.publish(make_inventory("two"), 2, BASE_REVISION)

        self.assertEqual(second, self.store.recover())
        self.assertEqual(
            snapshots.serialize_snapshot(first),
            self.store.rollback_path.read_bytes(),
        )
        active_before = self.active_path.read_bytes()
        known_good_before = self.store.rollback_path.read_bytes()

        restored = self.store.rollback(
            expected_epoch=2, expected_base_revision=BASE_REVISION
        )
        self.assertEqual(first, restored)
        self.assertEqual(first, self.store.recover())
        self.assertNotEqual(active_before, self.active_path.read_bytes())
        # The rejected newer state must not become the new known-good state.
        self.assertEqual(known_good_before, self.store.rollback_path.read_bytes())

        # Repeating the stale rollback request cannot change the restored state.
        restored_bytes = self.active_path.read_bytes()
        self.assert_refusal(
            snapshots.REASON_EPOCH_MISMATCH,
            self.store.rollback,
            expected_epoch=2,
            expected_base_revision=BASE_REVISION,
        )
        self.assertEqual(restored_bytes, self.active_path.read_bytes())

    def test_restart_epoch_and_base_guards_fail_closed(self):
        self.store.publish(make_inventory("four"), 4, BASE_REVISION)
        original = self.active_path.read_bytes()

        self.assert_refusal(
            snapshots.REASON_STALE_EPOCH,
            self.store.recover,
            expected_epoch=5,
        )
        self.assert_refusal(
            snapshots.REASON_EPOCH_MISMATCH,
            self.store.recover,
            expected_epoch=3,
        )
        self.assert_refusal(
            snapshots.REASON_STALE_EPOCH,
            self.store.recover,
            minimum_epoch=5,
        )
        self.assert_refusal(
            snapshots.REASON_BASE_REVISION_MISMATCH,
            self.store.recover,
            expected_base_revision="different-base",
        )
        self.assertEqual(original, self.active_path.read_bytes())

        accepted = self.store.recover(minimum_epoch=0, expected_epoch=4)
        self.assertEqual(4, accepted["epoch"])

    def test_equal_or_older_publication_never_mutates_either_snapshot(self):
        self.store.publish(make_inventory("one"), 2, BASE_REVISION)
        self.store.publish(make_inventory("two"), 3, BASE_REVISION)
        active_before = self.active_path.read_bytes()
        known_good_before = self.store.rollback_path.read_bytes()

        for epoch in (0, 2, 3):
            with self.subTest(epoch=epoch):
                self.assert_refusal(
                    snapshots.REASON_STALE_EPOCH,
                    self.store.publish,
                    make_inventory(f"stale-{epoch}"),
                    epoch,
                    BASE_REVISION,
                )
                self.assertEqual(active_before, self.active_path.read_bytes())
                self.assertEqual(
                    known_good_before, self.store.rollback_path.read_bytes()
                )

    def test_optimistic_publication_guards_reject_mismatch(self):
        self.assert_refusal(
            snapshots.REASON_ACTIVE_NOT_FOUND,
            self.store.publish,
            make_inventory("missing"),
            1,
            BASE_REVISION,
            expected_epoch=0,
        )
        self.assertFalse(self.active_path.exists())

        self.store.publish(make_inventory("one"), 1, BASE_REVISION)
        original = self.active_path.read_bytes()
        cases = (
            (snapshots.REASON_STALE_EPOCH, 0, BASE_REVISION),
            (snapshots.REASON_EPOCH_MISMATCH, 2, BASE_REVISION),
            (snapshots.REASON_BASE_REVISION_MISMATCH, 1, "wrong-base"),
        )
        for reason, expected_epoch, expected_base in cases:
            with self.subTest(reason=reason):
                self.assert_refusal(
                    reason,
                    self.store.publish,
                    make_inventory("rejected"),
                    2,
                    BASE_REVISION,
                    expected_epoch=expected_epoch,
                    expected_base_revision=expected_base,
                )
                self.assertEqual(original, self.active_path.read_bytes())

        self.assert_refusal(
            snapshots.REASON_BASE_REVISION_MISMATCH,
            self.store.publish,
            make_inventory("wrong-lineage"),
            2,
            "new-base",
            expected_epoch=1,
            expected_base_revision=BASE_REVISION,
        )
        self.assertEqual(original, self.active_path.read_bytes())

        published = self.store.publish(
            make_inventory("accepted"),
            2,
            BASE_REVISION,
            expected_epoch=1,
            expected_base_revision=BASE_REVISION,
        )
        self.assertEqual(BASE_REVISION, published["base_revision"])
        self.assertEqual(
            published,
            self.store.recover(expected_base_revision=BASE_REVISION),
        )

    def test_truncated_or_trailing_garbage_active_is_rejected_without_mutation(self):
        self.store.publish(make_inventory("one"), 1, BASE_REVISION)
        complete = self.active_path.read_bytes()
        malformed_inputs = (b"", b"{", complete[:-1], complete + b"trailing")

        for index, malformed in enumerate(malformed_inputs):
            with self.subTest(case=index):
                self.active_path.write_bytes(malformed)
                self.assert_refusal(
                    snapshots.REASON_INVALID_SNAPSHOT, self.store.recover
                )
                self.assertEqual(malformed, self.active_path.read_bytes())
                # A corrupt active file is not silently replaced by known-good.
                self.assertFalse(self.store.rollback_path.exists())

    def test_checksum_mismatch_is_rejected_without_mutation_or_recovery_write(self):
        self.store.publish(make_inventory("one"), 1, BASE_REVISION)
        value = self.store.recover()
        value["inventory"]["source_version"] = "tampered"
        malformed = snapshots.canonical(value).encode("utf-8")
        self.active_path.write_bytes(malformed)

        self.assert_refusal(snapshots.REASON_CHECKSUM_MISMATCH, self.store.recover)
        self.assert_refusal(
            snapshots.REASON_CHECKSUM_MISMATCH,
            self.store.publish,
            make_inventory("two"),
            2,
            BASE_REVISION,
        )
        self.assertEqual(malformed, self.active_path.read_bytes())
        self.assertFalse(self.store.rollback_path.exists())

    def test_noncanonical_checksum_encoding_is_rejected(self):
        snapshot = snapshots.build_snapshot(make_inventory("one"), 1, BASE_REVISION)
        snapshot["checksum"] = snapshot["checksum"].upper()
        self.assert_refusal(
            snapshots.REASON_CHECKSUM_MISMATCH,
            snapshots.validate_snapshot,
            snapshot,
        )
        snapshot["checksum"] = "not-a-sha256"
        self.assert_refusal(
            snapshots.REASON_CHECKSUM_MISMATCH,
            snapshots.validate_snapshot,
            snapshot,
        )

    def test_duplicate_keys_unknown_fields_and_wrong_schema_are_rejected(self):
        snapshot = snapshots.build_snapshot(make_inventory("one"), 1, BASE_REVISION)
        complete = snapshots.serialize_snapshot(snapshot)
        duplicated = complete.replace(
            b'"epoch":1', b'"epoch":1,"epoch":1', 1
        )
        self.active_path.write_bytes(duplicated)
        self.assert_refusal(snapshots.REASON_INVALID_SNAPSHOT, self.store.recover)
        self.assertEqual(duplicated, self.active_path.read_bytes())

        with_extra = dict(snapshot)
        with_extra["unsigned"] = "malleable"
        self.assert_refusal(
            snapshots.REASON_INVALID_SNAPSHOT,
            snapshots.validate_snapshot,
            with_extra,
        )
        wrong_schema = dict(snapshot)
        wrong_schema["schema"] = "other-schema"
        self.assert_refusal(
            snapshots.REASON_INVALID_SNAPSHOT,
            snapshots.validate_snapshot,
            wrong_schema,
        )

    def test_invalid_inventory_epoch_and_base_inputs_are_typed_refusals(self):
        for epoch in (-1, True, 1.0, "1", None):
            with self.subTest(epoch=epoch):
                self.assert_refusal(
                    snapshots.REASON_INVALID_EPOCH,
                    snapshots.build_snapshot,
                    make_inventory("invalid"),
                    epoch,
                    BASE_REVISION,
                )
        for base in ("", "  ", None, 42, "bad\nbase"):
            with self.subTest(base=base):
                self.assert_refusal(
                    snapshots.REASON_INVALID_BASE_REVISION,
                    snapshots.build_snapshot,
                    make_inventory("invalid"),
                    1,
                    base,
                )
        invalid_inventories = (
            [],
            {"nan": float("nan")},
            {"set": {1, 2}},
            {"object": object()},
            {1: "integer key", "1": "string key"},
        )
        for inventory in invalid_inventories:
            with self.subTest(inventory=repr(inventory)):
                self.assert_refusal(
                    snapshots.REASON_INVALID_INVENTORY,
                    snapshots.build_snapshot,
                    inventory,
                    1,
                    BASE_REVISION,
                )

    def test_stale_rollback_cannot_overwrite_newer_active_state(self):
        self.store.publish(make_inventory("one"), 1, BASE_REVISION)
        self.store.publish(make_inventory("two"), 2, BASE_REVISION)
        self.store.publish(make_inventory("three"), 3, BASE_REVISION)
        active_before = self.active_path.read_bytes()
        known_good_before = self.store.rollback_path.read_bytes()

        self.assert_refusal(
            snapshots.REASON_STALE_EPOCH,
            self.store.rollback,
            expected_epoch=2,
            expected_base_revision=BASE_REVISION,
        )
        self.assert_refusal(
            snapshots.REASON_EPOCH_MISMATCH,
            self.store.rollback,
            expected_epoch=4,
            expected_base_revision=BASE_REVISION,
        )
        self.assertEqual(active_before, self.active_path.read_bytes())
        self.assertEqual(known_good_before, self.store.rollback_path.read_bytes())

    def test_rollback_base_mismatch_never_mutates_active_state(self):
        self.store.publish(make_inventory("one"), 1, BASE_REVISION)
        self.store.publish(make_inventory("two"), 2, BASE_REVISION)
        # Fixture for an imported or externally replaced active lineage: it is
        # internally valid, but its known-good predecessor has another base.
        other_lineage = snapshots.build_snapshot(
            make_inventory("other-lineage"), 2, "new-base"
        )
        self.active_path.write_bytes(snapshots.serialize_snapshot(other_lineage))
        active_before = self.active_path.read_bytes()

        self.assert_refusal(
            snapshots.REASON_BASE_REVISION_MISMATCH,
            self.store.rollback,
            expected_epoch=2,
            expected_base_revision=BASE_REVISION,
        )
        # The active guard accepts new-base, but the older known-good does not:
        # cross-base rollback remains fail-closed as well.
        self.assert_refusal(
            snapshots.REASON_BASE_REVISION_MISMATCH,
            self.store.rollback,
            expected_epoch=2,
            expected_base_revision="new-base",
        )
        self.assertEqual(active_before, self.active_path.read_bytes())

    def test_missing_corrupt_or_nonolder_known_good_blocks_rollback(self):
        self.store.publish(make_inventory("one"), 1, BASE_REVISION)
        active_initial = self.active_path.read_bytes()
        self.assert_refusal(
            snapshots.REASON_ROLLBACK_NOT_FOUND,
            self.store.rollback,
            expected_epoch=1,
            expected_base_revision=BASE_REVISION,
        )
        self.assertEqual(active_initial, self.active_path.read_bytes())

        self.store.publish(make_inventory("two"), 2, BASE_REVISION)
        active_before = self.active_path.read_bytes()
        corrupt = b'{"truncated":'
        self.store.rollback_path.write_bytes(corrupt)
        self.assert_refusal(
            snapshots.REASON_INVALID_SNAPSHOT,
            self.store.rollback,
            expected_epoch=2,
            expected_base_revision=BASE_REVISION,
        )
        self.assertEqual(active_before, self.active_path.read_bytes())
        self.assertEqual(corrupt, self.store.rollback_path.read_bytes())

        nonolder = snapshots.build_snapshot(make_inventory("future"), 2, BASE_REVISION)
        self.store.rollback_path.write_bytes(snapshots.serialize_snapshot(nonolder))
        self.assert_refusal(
            snapshots.REASON_ROLLBACK_NOT_OLDER,
            self.store.rollback,
            expected_epoch=2,
            expected_base_revision=BASE_REVISION,
        )
        self.assertEqual(active_before, self.active_path.read_bytes())

    def test_orphaned_known_good_blocks_initial_publication(self):
        orphan = snapshots.build_snapshot(make_inventory("orphan"), 1, BASE_REVISION)
        self.store.rollback_path.write_bytes(snapshots.serialize_snapshot(orphan))

        self.assert_refusal(
            snapshots.REASON_ORPHANED_ROLLBACK,
            self.store.publish,
            make_inventory("new"),
            2,
            BASE_REVISION,
        )
        self.assertFalse(self.active_path.exists())
        self.assertEqual(orphan["checksum"], snapshots.snapshot_checksum(orphan))

    def test_replace_failure_before_active_swap_leaves_prior_complete_snapshot(self):
        first = self.store.publish(make_inventory("one"), 1, BASE_REVISION)
        active_before = self.active_path.read_bytes()
        original_replace = snapshots.os.replace

        def fail_before_active_replace(source, destination):
            if pathlib.Path(destination) == self.active_path:
                raise OSError("simulated failure before atomic replacement")
            return original_replace(source, destination)

        with mock.patch.object(
            snapshots.os, "replace", side_effect=fail_before_active_replace
        ):
            with self.assertRaisesRegex(OSError, "before atomic"):
                self.store.publish(make_inventory("two"), 2, BASE_REVISION)

        self.assertEqual(active_before, self.active_path.read_bytes())
        self.assertEqual(first, self.store.recover())
        self.assert_no_temporary_files()

    def test_failure_after_active_swap_leaves_complete_new_snapshot(self):
        self.store.publish(make_inventory("one"), 1, BASE_REVISION)
        original_replace = snapshots.os.replace

        def fail_after_active_replace(source, destination):
            original_replace(source, destination)
            if pathlib.Path(destination) == self.active_path:
                raise OSError("simulated failure after atomic replacement")

        with mock.patch.object(
            snapshots.os, "replace", side_effect=fail_after_active_replace
        ):
            with self.assertRaisesRegex(OSError, "after atomic"):
                self.store.publish(make_inventory("two"), 2, BASE_REVISION)

        recovered = self.store.recover()
        self.assertEqual(2, recovered["epoch"])
        self.assertEqual(
            "artifacts/two.txt", recovered["inventory"]["files"][0]["path"]
        )
        self.assert_no_temporary_files()

    def test_rollback_replace_failure_keeps_active_and_known_good_unchanged(self):
        self.store.publish(make_inventory("one"), 1, BASE_REVISION)
        self.store.publish(make_inventory("two"), 2, BASE_REVISION)
        active_before = self.active_path.read_bytes()
        known_good_before = self.store.rollback_path.read_bytes()

        with mock.patch.object(
            snapshots.os, "replace", side_effect=OSError("rollback write failed")
        ):
            with self.assertRaisesRegex(OSError, "rollback write failed"):
                self.store.rollback(
                    expected_epoch=2, expected_base_revision=BASE_REVISION
                )

        self.assertEqual(active_before, self.active_path.read_bytes())
        self.assertEqual(known_good_before, self.store.rollback_path.read_bytes())
        self.assert_no_temporary_files()

    def run_sigkill_publication(self, after_replace):
        case = "after" if after_replace else "before"
        directory = self.root / f"sigkill-{case}"
        directory.mkdir()
        active = directory / "active.json"
        store = snapshots.ReleaseInventoryStore(active)
        store.publish(make_inventory("prior"), 1, BASE_REVISION)

        child_code = f"""
import os
import pathlib
import signal
import sys
sys.path.insert(0, {str(MODULE_DIRECTORY)!r})
import v27_r08_restart_rollback_release_inventory as module
active = {str(active)!r}
original_replace = module.os.replace
after_replace = {after_replace!r}
def crashing_replace(source, destination):
    is_active = os.path.abspath(destination) == os.path.abspath(active)
    if is_active and not after_replace:
        os.kill(os.getpid(), signal.SIGKILL)
    original_replace(source, destination)
    if is_active and after_replace:
        os.kill(os.getpid(), signal.SIGKILL)
module.os.replace = crashing_replace
store = module.ReleaseInventoryStore(active)
inventory = {{'schema': 'jarvis.release_inventory/1', 'source_version': '2', 'files': []}}
store.publish(inventory, 2, {BASE_REVISION!r})
"""
        completed = subprocess.run(
            ["python3", "-c", child_code],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=15,
            check=False,
        )
        self.assertEqual(
            -signal.SIGKILL,
            completed.returncode,
            completed.stderr.decode("utf-8", errors="replace"),
        )

        restarted = snapshots.ReleaseInventoryStore(active)
        recovered = restarted.recover()
        expected_epoch = 2 if after_replace else 1
        self.assertEqual(expected_epoch, recovered["epoch"])
        known_good = restarted.rollback_path.read_bytes()
        known_good_snapshot = snapshots.validate_snapshot(
            json.loads(known_good.decode("utf-8"))
        )
        self.assertEqual(1, known_good_snapshot["epoch"])

        # SIGKILL cannot leave flock held: a subsequent publisher must proceed.
        restarted.publish(make_inventory("after-restart"), 3, BASE_REVISION)
        self.assertEqual(3, restarted.recover()["epoch"])

    def test_sigkill_immediately_before_active_replace_preserves_prior_snapshot(self):
        self.run_sigkill_publication(after_replace=False)

    def test_sigkill_immediately_after_active_replace_exposes_complete_new_snapshot(self):
        self.run_sigkill_publication(after_replace=True)

    def run_concurrent_round(self, epoch, worker_count=6):
        context = multiprocessing.get_context("fork")
        start = context.Event()
        results = context.Queue()
        processes = [
            context.Process(
                target=concurrent_publish_worker,
                args=(
                    str(self.active_path),
                    epoch,
                    f"epoch-{epoch}-writer-{index}",
                    start,
                    results,
                ),
            )
            for index in range(worker_count)
        ]
        for process in processes:
            process.start()
        start.set()
        for process in processes:
            process.join(15)
        alive = [process for process in processes if process.is_alive()]
        for process in alive:
            process.terminate()
            process.join(5)
        self.assertEqual([], alive, "concurrent publisher did not terminate")
        self.assertTrue(all(process.exitcode == 0 for process in processes))

        outcomes = [results.get(timeout=2) for _ in processes]
        results.close()
        results.join_thread()
        return outcomes

    def test_concurrent_process_publishers_have_one_winner_and_coherent_history(self):
        first_round = self.run_concurrent_round(epoch=1)
        self.assertEqual(
            1, len([result for result in first_round if result[0] == "published"])
        )
        self.assertEqual(
            5, len([result for result in first_round if result[0] == "refused"])
        )
        self.assertFalse(any(result[0] == "fatal" for result in first_round), first_round)
        self.assertTrue(
            all(
                result[1] == snapshots.REASON_STALE_EPOCH
                for result in first_round
                if result[0] == "refused"
            )
        )
        first_active = self.store.recover()
        self.assertEqual(1, first_active["epoch"])

        second_round = self.run_concurrent_round(epoch=2)
        self.assertEqual(
            1, len([result for result in second_round if result[0] == "published"])
        )
        self.assertFalse(any(result[0] == "fatal" for result in second_round), second_round)
        self.assertTrue(
            all(
                result[0] == "published"
                or result[1] == snapshots.REASON_STALE_EPOCH
                for result in second_round
            )
        )
        second_active = self.store.recover()
        self.assertEqual(2, second_active["epoch"])
        self.assertNotEqual(first_active["checksum"], second_active["checksum"])
        self.assertEqual(
            snapshots.serialize_snapshot(first_active),
            self.store.rollback_path.read_bytes(),
        )

        # The complete pre-publication state, never a mixture of two writers,
        # is what guarded rollback restores.
        restored = self.store.rollback(
            expected_epoch=2, expected_base_revision=BASE_REVISION
        )
        self.assertEqual(first_active, restored)

    def test_distinct_sidecar_paths_are_mandatory(self):
        with self.assertRaisesRegex(ValueError, "must be distinct"):
            snapshots.ReleaseInventoryStore(
                self.active_path, rollback_path=self.active_path
            )
        with self.assertRaisesRegex(ValueError, "must be distinct"):
            snapshots.ReleaseInventoryStore(
                self.active_path, lock_path=self.active_path
            )
        with self.assertRaisesRegex(ValueError, "must be distinct"):
            snapshots.ReleaseInventoryStore(
                self.active_path,
                rollback_path=self.root / "same",
                lock_path=self.root / "same",
            )


if __name__ == "__main__":
    unittest.main()
