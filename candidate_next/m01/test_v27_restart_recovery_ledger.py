"""Tests for the V27-M01 restart-recovery ledger (M01).

Four dimensions plus scratch round-trip:

* D1 nominal  -- pre-restart and post-restart checkpoints persist and bind a
                 deterministic ledger hash.
* D2 nominal  -- an interrupted release inventory resumes with **no duplicate
                 entry**: replayed committed paths are skipped, never re-added.
* D3 nominal  -- deterministic recovery status with a bounded RETRY phase and
                 an explicit terminal failure once the bound is exhausted.
* N1 negative -- corrupted checkpoint (broken digest/shape) is refused with
                 CORRUPTED_CHECKPOINT and release state is not mutated.
* N2 negative -- mismatched epoch is refused with EPOCH_MISMATCH and release
                 state is not mutated.
* N3 negative -- a restart observed mid-write fails closed: the partial
                 snapshot is excluded and the last known good snapshot is
                 preserved.
* N4 negative -- duplicate entries inside one checkpoint are refused.
* B  boundary -- empty ledger, retry bound edge (attempts == bound), single
                 checkpoint kind, zero/odd sizes and path normalization,
                 scratch emit/load round-trip.

DEV_CANDIDATE_ONLY: local fixture tests, not product/native/iPhone qualification.
"""
from __future__ import annotations

import copy
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from pathlib import Path  # noqa: E402

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import v27_restart_recovery_ledger as L  # noqa: E402

_SHA_ZERO = "0" * 64
_SHA_ONE = "1" * 64
_SHA_TWO = "2" * 64
_SHA_THREE = "3" * 64


def _record(path: str, sha: str, size: int, containment: str = "package-contained") -> dict:
    return {
        "path": path,
        "sha256": sha,
        "size": size,
        "source_version": "1.2.3",
        "containment": containment,
    }


def _pre_restart(**overrides) -> dict:
    kwargs = dict(
        run_id="run-1",
        epoch="epoch-1",
        kind=L.KIND_PRE_RESTART,
        attempt=0,
        written_at=1000.0,
        committed_paths=["pkg/a.txt", "pkg/b.txt"],
        records=[_record("pkg/a.txt", _SHA_ZERO, 11), _record("pkg/b.txt", _SHA_ONE, 4)],
        last_good_snapshot={"inventory_sha256": _SHA_TWO, "source_version": "1.2.3"},
    )
    kwargs.update(overrides)
    return L.make_checkpoint(**kwargs)


def _post_restart(**overrides) -> dict:
    kwargs = dict(
        run_id="run-1",
        epoch="epoch-1",
        kind=L.KIND_POST_RESTART,
        attempt=1,
        written_at=2000.0,
        committed_paths=["pkg/a.txt", "pkg/b.txt", "pkg/c.txt"],
        records=[_record("pkg/c.txt", _SHA_THREE, 3)],
        last_good_snapshot={"inventory_sha256": _SHA_TWO, "source_version": "1.2.3"},
    )
    kwargs.update(overrides)
    return L.make_checkpoint(**kwargs)


def _ledger(*checkpoints, epoch: str = "epoch-1") -> dict:
    return L.make_ledger(run_id="run-1", epoch=epoch, checkpoints=list(checkpoints))


class D1NominalPersistCheckpointsTests(unittest.TestCase):
    def test_D1_nominal_pre_and_post_checkpoints_persist_with_stable_hashes(self):
        pre, post = _pre_restart(), _post_restart()
        self.assertEqual(pre["kind"], L.KIND_PRE_RESTART)
        self.assertEqual(post["kind"], L.KIND_POST_RESTART)
        self.assertEqual(pre["record_sha256"], L.checkpoint_hash(pre))
        self.assertEqual(post["record_sha256"], L.checkpoint_hash(post))
        # deterministic: the same inputs rebuild the identical hash
        self.assertEqual(_pre_restart()["record_sha256"], pre["record_sha256"])

    def test_D1_nominal_ledger_binds_checkpoints_deterministically(self):
        ledger = _ledger(_pre_restart(), _post_restart())
        self.assertEqual(ledger["ledger_sha256"], L.ledger_hash(ledger))
        self.assertEqual(ledger["ledger_sha256"], _ledger(_pre_restart(), _post_restart())["ledger_sha256"])
        loaded = L.load_ledger(ledger, epoch="epoch-1")
        self.assertEqual(len(loaded["checkpoints"]), 2)
        self.assertEqual([c["kind"] for c in loaded["checkpoints"]], [L.KIND_PRE_RESTART, L.KIND_POST_RESTART])

    def test_D1_nominal_append_checkpoint_returns_new_ledger_without_aliasing(self):
        ledger = _ledger(_pre_restart())
        before = copy.deepcopy(ledger)
        extended = L.append_checkpoint(ledger, _post_restart())
        self.assertEqual(len(extended["checkpoints"]), 2)
        self.assertEqual(ledger, before, "input ledger must not be mutated")
        self.assertEqual(extended["ledger_sha256"], L.ledger_hash(extended))


class D2NominalResumeWithoutDuplicatesTests(unittest.TestCase):
    def test_D2_nominal_resume_skips_committed_paths_and_keeps_last_good(self):
        ledger = _ledger(_pre_restart(), _post_restart())
        manifest = {
            "run_id": "run-1",
            "epoch": "epoch-1",
            "source_version": "1.2.3",
            "entries": [
                _record("pkg/a.txt", _SHA_ZERO, 11),
                _record("pkg/b.txt", _SHA_ONE, 4),
                _record("pkg/d.txt", _SHA_THREE, 7),
            ],
        }
        result = L.resume_inventory(ledger, epoch="epoch-1", manifest=manifest)
        self.assertEqual(result["phase"], L.PHASE_RECOVERED)
        self.assertEqual(result["duplicate_paths"], ["pkg/a.txt", "pkg/b.txt"])
        self.assertEqual(result["resume"]["record_paths"], ["pkg/d.txt"])
        self.assertEqual(result["resume"]["pre_restart_committed"], ["pkg/a.txt", "pkg/b.txt"])
        self.assertEqual(result["resume"]["last_good_snapshot"]["inventory_sha256"], _SHA_TWO)
        # resumed inventory: no duplicate entry anywhere
        resumed_paths = result["resume"]["pre_restart_committed"] + result["resume"]["record_paths"]
        self.assertEqual(len(resumed_paths), len(set(resumed_paths)))

    def test_D2_nominal_resume_replay_twice_is_idempotent(self):
        ledger = _ledger(_pre_restart(), _post_restart())
        manifest = {
            "run_id": "run-1",
            "epoch": "epoch-1",
            "entries": [_record("pkg/a.txt", _SHA_ZERO, 11), _record("pkg/c.txt", _SHA_THREE, 3)],
        }
        first = L.resume_inventory(ledger, epoch="epoch-1", manifest=manifest)
        second = L.resume_inventory(ledger, epoch="epoch-1", manifest=manifest)
        self.assertEqual(first["duplicate_paths"], second["duplicate_paths"])
        self.assertEqual(first["resume"]["record_paths"], second["resume"]["record_paths"])
        self.assertEqual(first["resume"]["inventory_sha256"], second["resume"]["inventory_sha256"])

    def test_D2_nominal_resume_carries_post_restart_records_without_manifest(self):
        ledger = _ledger(_pre_restart(), _post_restart())
        result = L.resume_inventory(ledger, epoch="epoch-1")
        self.assertEqual(result["resume"]["record_paths"], ["pkg/c.txt"])
        self.assertTrue(result["resume"]["inventory_sha256"])
        self.assertEqual(result["duplicate_paths"], [])

    def test_D2_nominal_resume_inventory_matches_release_inventory_builder(self):
        ledger = _ledger(_pre_restart(), _post_restart())
        manifest = {
            "run_id": "run-1",
            "epoch": "epoch-1",
            "source_version": "1.2.3",
            "entries": [_record("pkg/d.txt", _SHA_THREE, 7), _record("pkg/e.txt", _SHA_ZERO, 1, "external-ref")],
        }
        result = L.resume_inventory(ledger, epoch="epoch-1", manifest=manifest)
        self.assertEqual(
            sorted(result["resume"]["record_paths"]), ["pkg/d.txt", "pkg/e.txt"]
        )
        self.assertEqual(len(result["resume"]["records"]), 2)


class D3NominalRecoveryStatusTests(unittest.TestCase):
    def test_D3_nominal_deterministic_status_with_bounded_retry_and_terminal_failure(self):
        # one post-restart attempt already consumed, bound 2 -> RETRY with 1 left
        ledger = _ledger(_pre_restart(), _post_restart(attempt=1))
        status = L.recovery_status(ledger, epoch="epoch-1", max_retries=2)
        self.assertEqual(status["status"], "RECOVERED")
        self.assertEqual(status["retry"]["attempt"], 1)
        self.assertEqual(status["retry"]["attempts_left"], 1)
        self.assertFalse(status["retry"]["exhausted"])
        # deterministic: identical input, identical verdict
        self.assertEqual(status, L.recovery_status(ledger, epoch="epoch-1", max_retries=2))

    def test_D3_nominal_terminal_failure_when_retry_bound_exhausted(self):
        # exhausted bound with only one checkpoint kind -> explicit terminal failure
        partial = _ledger(_post_restart(attempt=3))
        status = L.recovery_status(partial, epoch="epoch-1", max_retries=3)
        self.assertTrue(status["retry"]["exhausted"])
        self.assertEqual(status["retry"]["attempts_left"], 0)
        self.assertEqual(status["phase"], L.PHASE_TERMINAL_FAILURE)
        with self.assertRaises(L.LedgerError) as ctx:
            L.resume_inventory(partial, epoch="epoch-1", max_retries=3)
        self.assertEqual(ctx.exception.reason, L.REASON_TERMINAL_FAILURE)
        # bound 0 on an empty ledger is terminal immediately (no silent loop)
        with self.assertRaises(L.LedgerError) as ctx:
            L.resume_inventory(L.make_ledger(run_id="run-1", epoch="epoch-1"), epoch="epoch-1", max_retries=0)
        self.assertEqual(ctx.exception.reason, L.REASON_TERMINAL_FAILURE)

    def test_D3_nominal_status_snapshot_is_stable_across_calls(self):
        ledger = _ledger(_pre_restart(), _post_restart())
        first = L.recovery_status(ledger, epoch="epoch-1")
        second = L.recovery_status(ledger, epoch="epoch-1")
        self.assertEqual(L.canonical(first), L.canonical(second))
        self.assertEqual(first["facts"]["run_id"], "run-1")
        self.assertEqual(first["facts"]["epoch"], "epoch-1")


class N1NegativeCorruptedCheckpointTests(unittest.TestCase):
    def test_N1_negative_tampered_checkpoint_digest_is_refused_without_mutation(self):
        ledger = _ledger(_pre_restart(), _post_restart())
        tampered = copy.deepcopy(ledger)
        tampered["checkpoints"][0]["written_at"] = 9999.0  # breaks record_sha256
        before = copy.deepcopy(tampered)
        with self.assertRaises(L.LedgerError) as ctx:
            L.load_ledger(tampered, epoch="epoch-1")
        self.assertEqual(ctx.exception.reason, L.REASON_CORRUPTED_CHECKPOINT)
        self.assertEqual(tampered, before, "release state must not be mutated on refusal")
        with self.assertRaises(L.LedgerError):
            L.resume_inventory(tampered, epoch="epoch-1")
        self.assertEqual(tampered, before)

    def test_N1_negative_structurally_broken_checkpoint_is_refused(self):
        broken = copy.deepcopy(_ledger(_pre_restart()))
        del broken["checkpoints"][0]["record_sha256"]
        before = copy.deepcopy(broken)
        with self.assertRaises(L.LedgerError) as ctx:
            L.load_ledger(broken, epoch="epoch-1")
        self.assertEqual(ctx.exception.reason, L.REASON_CORRUPTED_CHECKPOINT)
        self.assertEqual(broken, before)
        with self.assertRaises(L.LedgerError) as ctx:
            L.validate_checkpoint({"schema": L.SCHEMA})
        self.assertEqual(ctx.exception.reason, L.REASON_CORRUPTED_CHECKPOINT)

    def test_N1_negative_tampered_ledger_hash_is_refused(self):
        ledger = _ledger(_pre_restart(), _post_restart())
        tampered = copy.deepcopy(ledger)
        tampered["checkpoints"] = tampered["checkpoints"][:1]  # drop a checkpoint
        before = copy.deepcopy(tampered)
        with self.assertRaises(L.LedgerError) as ctx:
            L.load_ledger(tampered, epoch="epoch-1")
        self.assertEqual(ctx.exception.reason, L.REASON_CORRUPTED_CHECKPOINT)
        self.assertEqual(tampered, before)


class N2NegativeEpochMismatchTests(unittest.TestCase):
    def test_N2_negative_mismatched_epoch_refused_without_mutation(self):
        ledger = _ledger(_pre_restart(), _post_restart())
        before = copy.deepcopy(ledger)
        with self.assertRaises(L.LedgerError) as ctx:
            L.load_ledger(ledger, epoch="epoch-2")
        self.assertEqual(ctx.exception.reason, L.REASON_EPOCH_MISMATCH)
        with self.assertRaises(L.LedgerError) as ctx:
            L.resume_inventory(ledger, epoch="epoch-2")
        self.assertEqual(ctx.exception.reason, L.REASON_EPOCH_MISMATCH)
        with self.assertRaises(L.LedgerError) as ctx:
            L.recovery_status(ledger, epoch="epoch-2")
        self.assertEqual(ctx.exception.reason, L.REASON_EPOCH_MISMATCH)
        self.assertEqual(ledger, before, "release state must not be mutated on epoch refusal")

    def test_N2_negative_foreign_epoch_checkpoint_cannot_enter_ledger(self):
        ledger = _ledger(_pre_restart())
        before = copy.deepcopy(ledger)
        foreign = _post_restart(epoch="epoch-2")
        with self.assertRaises(L.LedgerError) as ctx:
            L.append_checkpoint(ledger, foreign)
        self.assertEqual(ctx.exception.reason, L.REASON_EPOCH_MISMATCH)
        self.assertEqual(ledger, before)

    def test_N2_negative_manifest_epoch_mismatch_is_refused(self):
        ledger = _ledger(_pre_restart(), _post_restart())
        manifest = {"run_id": "run-1", "epoch": "epoch-9", "entries": [_record("pkg/z.txt", _SHA_ZERO, 1)]}
        with self.assertRaises(L.LedgerError) as ctx:
            L.resume_inventory(ledger, epoch="epoch-1", manifest=manifest)
        self.assertEqual(ctx.exception.reason, L.REASON_EPOCH_MISMATCH)


class N3NegativeMidWriteRestartTests(unittest.TestCase):
    def test_N3_negative_mid_write_restart_fails_closed_and_preserves_last_good(self):
        mid = _pre_restart(interrupted=True, records=[_record("pkg/p.txt", _SHA_ZERO, 2)])
        ledger = _ledger(mid)
        before = copy.deepcopy(ledger)
        status = L.recovery_status(ledger, epoch="epoch-1")
        self.assertEqual(status["status"], "RESTART_MID_WRITE")
        self.assertEqual(status["phase"], L.PHASE_FAIL_CLOSED)
        self.assertTrue(status["facts"]["mid_write_restart"])
        self.assertEqual(status["last_good_snapshot"]["inventory_sha256"], _SHA_TWO)
        with self.assertRaises(L.LedgerError) as ctx:
            L.resume_inventory(ledger, epoch="epoch-1")
        self.assertEqual(ctx.exception.reason, L.REASON_MID_WRITE_RESTART)
        self.assertEqual(ledger, before, "mid-write restart must not mutate release state")

    def test_N3_negative_mid_write_restart_with_exhausted_retry_is_terminal(self):
        mid = _post_restart(interrupted=True, attempt=3)
        ledger = _ledger(_pre_restart(), mid)
        status = L.recovery_status(ledger, epoch="epoch-1", max_retries=3)
        self.assertEqual(status["phase"], L.PHASE_TERMINAL_FAILURE)
        self.assertTrue(status["retry"]["exhausted"])
        with self.assertRaises(L.LedgerError) as ctx:
            L.resume_inventory(ledger, epoch="epoch-1", max_retries=3)
        self.assertIn(
            ctx.exception.reason,
            (L.REASON_MID_WRITE_RESTART, L.REASON_TERMINAL_FAILURE),
        )

    def test_N3_negative_partial_snapshot_is_never_resumed_into(self):
        mid = _pre_restart(interrupted=True, committed_paths=["pkg/a.txt"])
        ledger = _ledger(mid)
        with self.assertRaises(L.LedgerError):
            L.resume_inventory(ledger, epoch="epoch-1", manifest={
                "run_id": "run-1", "epoch": "epoch-1", "entries": [_record("pkg/a.txt", _SHA_ZERO, 11)]
            })
        # the pre-restart committed state is still exactly what was persisted
        self.assertEqual(ledger["checkpoints"][0]["committed_paths"], ["pkg/a.txt"])


class N4NegativeDuplicateEntryTests(unittest.TestCase):
    def test_N4_negative_duplicate_committed_path_in_one_checkpoint_is_refused(self):
        with self.assertRaises(L.LedgerError) as ctx:
            _pre_restart(committed_paths=["pkg/a.txt", "./pkg/a.txt", "pkg/b.txt"])
        self.assertEqual(ctx.exception.reason, L.REASON_DUPLICATE_ENTRY)

    def test_N4_negative_duplicate_record_path_in_one_checkpoint_is_refused(self):
        with self.assertRaises(L.LedgerError) as ctx:
            _pre_restart(records=[_record("pkg/a.txt", _SHA_ZERO, 1), _record("pkg/a.txt", _SHA_ONE, 2)])
        self.assertEqual(ctx.exception.reason, L.REASON_DUPLICATE_ENTRY)

    def test_N4_negative_traversing_path_in_checkpoint_is_refused(self):
        with self.assertRaises(L.LedgerError):
            _pre_restart(committed_paths=["pkg/../../etc/passwd"])
        with self.assertRaises(L.LedgerError):
            _pre_restart(records=[_record("/abs/path", _SHA_ZERO, 1)])


class BoundaryTests(unittest.TestCase):
    def test_B_empty_ledger_reports_retry_then_terminal_failure(self):
        empty = L.make_ledger(run_id="run-1", epoch="epoch-1")
        status = L.recovery_status(empty, epoch="epoch-1", max_retries=1)
        self.assertEqual(status["status"], "NO_CHECKPOINT")
        self.assertEqual(status["phase"], L.PHASE_RETRY)
        self.assertEqual(status["retry"]["attempts_left"], 1)
        self.assertIsNone(status["last_good_snapshot"])
        exhausted = L.recovery_status(empty, epoch="epoch-1", max_retries=0)
        self.assertEqual(exhausted["phase"], L.PHASE_TERMINAL_FAILURE)

    def test_B_single_checkpoint_kind_is_partial_with_bounded_retry(self):
        only_pre = _ledger(_pre_restart())
        status = L.recovery_status(only_pre, epoch="epoch-1", max_retries=2)
        self.assertEqual(status["status"], "PARTIAL")
        self.assertEqual(status["phase"], L.PHASE_RETRY)
        result = L.resume_inventory(only_pre, epoch="epoch-1")
        self.assertEqual(result["resume"]["pre_restart_committed"], ["pkg/a.txt", "pkg/b.txt"])
        self.assertEqual(result["resume"]["record_paths"], [])
        self.assertEqual(result["resume"]["last_good_snapshot"]["inventory_sha256"], _SHA_TWO)

    def test_B_retry_bound_edge_attempts_equals_bound(self):
        ledger = _ledger(_post_restart(attempt=2))
        status = L.recovery_status(ledger, epoch="epoch-1", max_retries=2)
        self.assertEqual(status["retry"]["attempt"], 2)
        self.assertEqual(status["retry"]["attempts_left"], 0)
        self.assertTrue(status["retry"]["exhausted"])
        just_below = L.recovery_status(_ledger(_post_restart(attempt=1)), epoch="epoch-1", max_retries=2)
        self.assertFalse(just_below["retry"]["exhausted"])

    def test_B_invalid_bounds_and_shapes_are_refused(self):
        ledger = _ledger(_pre_restart(), _post_restart())
        for bad in (-1, True, 1.5, "3"):
            with self.assertRaises(L.LedgerError) as ctx:
                L.recovery_status(ledger, epoch="epoch-1", max_retries=bad)
            self.assertEqual(ctx.exception.reason, L.REASON_INVALID_INPUT)
        with self.assertRaises(L.LedgerError) as ctx:
            L.load_ledger(["not", "a", "mapping"], epoch="epoch-1")
        self.assertEqual(ctx.exception.reason, L.REASON_INVALID_LEDGER)
        with self.assertRaises(L.LedgerError) as ctx:
            L.make_checkpoint(run_id="", epoch="e", kind=L.KIND_PRE_RESTART, attempt=0, written_at=0.0)
        self.assertEqual(ctx.exception.reason, L.REASON_INVALID_INPUT)
        with self.assertRaises(L.LedgerError) as ctx:
            L.make_checkpoint(run_id="r", epoch="e", kind="mid_restart", attempt=0, written_at=0.0)
        self.assertEqual(ctx.exception.reason, L.REASON_INVALID_INPUT)

    def test_B_zero_size_entries_and_path_normalization_round_trip(self):
        pre = _pre_restart(
            committed_paths=["pkg//a.txt", "./pkg/b.txt"],
            records=[_record("pkg/a.txt", _SHA_ZERO, 0)],
        )
        self.assertEqual(pre["committed_paths"], ["pkg/a.txt", "pkg/b.txt"])
        ledger = _ledger(pre, _post_restart(records=[]))
        result = L.resume_inventory(ledger, epoch="epoch-1", manifest={
            "run_id": "run-1",
            "epoch": "epoch-1",
            "source_version": "1.2.3",
            "entries": [_record("pkg/a.txt", _SHA_ZERO, 0), _record("pkg/z.txt", _SHA_THREE, 0)],
        })
        self.assertEqual(result["duplicate_paths"], ["pkg/a.txt"])
        self.assertEqual(result["resume"]["record_paths"], ["pkg/z.txt"])

    def test_B_scratch_emit_and_load_round_trip(self):
        ledger = _ledger(_pre_restart(), _post_restart())
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "ledger.json"
            written = L.emit_scratch(ledger, target)
            self.assertEqual(written, L.ledger_hash(ledger))
            reloaded = json.loads(target.read_text(encoding="utf-8"))
            state = L.make_ledger(
                run_id=reloaded["run_id"],
                epoch=reloaded["epoch"],
                checkpoints=reloaded["checkpoints"],
            )
            self.assertEqual(state["ledger_sha256"], ledger["ledger_sha256"])
            loaded = L.load_ledger(state, epoch="epoch-1")
            self.assertEqual(loaded["ledger_sha256"], ledger["ledger_sha256"])
            self.assertEqual(len(loaded["checkpoints"]), 2)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
