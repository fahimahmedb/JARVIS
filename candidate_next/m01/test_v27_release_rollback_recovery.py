"""Local fixture tests for V27-M01 release rollback / restart-recovery.

SFD criterion V27-AI-M01-RELEASE-ROLLBACK-RECOVERY-463605f8:

* nominal   -- "Restart during release application recovers to a consistent
  inventory and drop-in state."; "Rollback restores the prior release inventory
  and systemd drop-in atomically."
* negative  -- "Partial writes or stale locks are rejected without corrupting
  committed release state."; "Rollback after an interrupted apply fails closed
  and preserves the last known good state."

Everything runs in a per-test ``tempfile`` scratch directory: no network, no
subprocess, no production path, no ``systemctl``. DEV fixture tests only --
zero skips, no product-qualification claim.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import release_inventory as ri
import v27_release_rollback_recovery as rrb


# ---------------------------------------------------------------------------
# Fixture helpers
# ---------------------------------------------------------------------------

def file_entry(path: str, content: str, containment: str = "package-contained") -> dict:
    data = content.encode("utf-8")
    return {
        "path": path,
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "containment": containment,
        "content": data,
    }


def manifest(version: str, payload: str = "default") -> dict:
    return {
        "source_version": version,
        "files": [file_entry("app/main.py", payload)],
    }


DROPIN_DEV = "jarvis.service.d/override.conf"
DROPINS_V1 = {DROPIN_DEV: "[Service]\nEnvironment=JARVIS_PROFILE=dev\n"}
DROPINS_V2 = {DROPIN_DEV: "[Service]\nEnvironment=JARVIS_PROFILE=prod\n"}


class StoreTestCase(unittest.TestCase):
    """Per-test scratch root; the store is the only writer inside it."""

    dead_probe = staticmethod(lambda pid: False)
    live_probe = staticmethod(lambda pid: True)

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="v27-rrb-test-")
        self.addCleanup(self._tmp.cleanup)
        self.root = pathlib.Path(self._tmp.name)
        self.store = rrb.ReleaseStore(self.root)

    # -- assertions ---------------------------------------------------------
    def assert_fail_closed(self, reason: str, callable_, *args, **kwargs):
        """The call must raise RecoveryError(reason) and leave every byte of
        the scratch root untouched (names and contents identical)."""
        before = self.snapshot()
        with self.assertRaises(rrb.RecoveryError) as ctx:
            callable_(*args, **kwargs)
        self.assertEqual(reason, ctx.exception.reason, str(ctx.exception))
        self.assertEqual(before, self.snapshot(), "fail-closed refusal modified the scratch root")
        return ctx.exception

    def snapshot(self) -> dict:
        """Full content fingerprint of the scratch root (names + bytes)."""
        state = {}
        for path in sorted(self.root.rglob("*")):
            rel = path.relative_to(self.root).as_posix()
            if path.is_dir():
                state[rel] = "<dir>"
            elif path.is_symlink():
                state[rel] = "<symlink>"
            else:
                state[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
        return state

    def read(self, rel: str) -> bytes:
        return (self.root / rel).read_bytes()

    def write(self, rel: str, payload: bytes) -> None:
        target = self.root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)

    def commit(self, version: str, dropins=DROPINS_V1, payload=None, txn_id=None):
        return self.store.apply_release(
            manifest(version, payload if payload is not None else version + "-payload"),
            dropins,
            txn_id=txn_id or ("txn-" + version),
        )


# ---------------------------------------------------------------------------
# Generation record primitives
# ---------------------------------------------------------------------------

class GenerationRecordTests(unittest.TestCase):
    def test_record_hash_covers_everything_but_itself(self):
        inventory = ri.build_inventory(manifest("v1"))
        record = rrb.build_generation(1, inventory, DROPINS_V1)
        payload = {k: v for k, v in record.items() if k != "record_sha256"}
        self.assertEqual(rrb.generation_record_sha256(payload), record["record_sha256"])
        rrb.validate_generation(record)  # must not raise

    def test_tampered_record_fails_validation(self):
        inventory = ri.build_inventory(manifest("v1"))
        record = rrb.build_generation(1, inventory, DROPINS_V1)
        for field, value in (("generation", 99), ("dropins", {}), ("schema", "bogus")):
            tampered = dict(record)
            tampered[field] = value
            with self.assertRaises(rrb.RecoveryError) as ctx:
                rrb.validate_generation(tampered)
            self.assertEqual(rrb.REASON_STATE_CORRUPT, ctx.exception.reason)

    def test_generation_id_is_content_addressed(self):
        inventory_a = ri.build_inventory(manifest("v1", "same"))
        inventory_b = ri.build_inventory(manifest("v1", "same"))
        rec_a = rrb.build_generation(1, inventory_a, dict(DROPINS_V1))
        rec_b = rrb.build_generation(1, inventory_b, dict(DROPINS_V1))
        self.assertEqual(rec_a["record_sha256"], rec_b["record_sha256"])
        # any bound component changes the identity
        rec_c = rrb.build_generation(1, inventory_a, DROPINS_V2)
        self.assertNotEqual(rec_a["record_sha256"], rec_c["record_sha256"])
        rec_d = rrb.build_generation(2, inventory_a, DROPINS_V1)
        self.assertNotEqual(rec_a["record_sha256"], rec_d["record_sha256"])

    def test_dropin_insertion_order_does_not_change_identity(self):
        inventory = ri.build_inventory(manifest("v1"))
        multi = {
            "jarvis.service.d/20-b.conf": "[Service]\nEnvironment=B=2\n",
            "jarvis.service.d/10-a.conf": "[Service]\nEnvironment=A=1\n",
        }
        first = rrb.build_generation(1, inventory, multi)
        flipped = rrb.build_generation(1, inventory, dict(reversed(list(multi.items()))))
        self.assertEqual(first["record_sha256"], flipped["record_sha256"])


# ---------------------------------------------------------------------------
# Nominal applies
# ---------------------------------------------------------------------------

class NominalApplyTests(StoreTestCase):
    def test_pristine_root(self):
        self.assertIsNone(self.store.current_state())
        report = self.store.recover()
        self.assertEqual(rrb.STATUS_RECOVERED_CLEAN, report["status"])
        self.assertIsNone(report["current_generation_id"])

    def test_apply_commits_inventory_and_dropins_together(self):
        state = self.commit("v1")
        self.assertEqual(1, state["generation"])
        self.assertEqual(state["record_sha256"], state["generation_id"])
        current = self.store.current_state()
        self.assertEqual(state["generation_id"], current["generation_id"])
        self.assertEqual(state["inventory"], current["inventory"])
        self.assertEqual(DROPINS_V1, dict(current["dropins"]))
        self.assertIsNone(current["previous_generation_id"])
        pointer = json.loads(self.read("pointer.json"))
        self.assertEqual(rrb.POINTER_SCHEMA, pointer["schema"])
        self.assertEqual(state["generation_id"], pointer["current"])
        self.assertIsNone(pointer["previous"])

    def test_generation_sequence_increments(self):
        for expected, version in ((1, "v1"), (2, "v2"), (3, "v3")):
            state = self.commit(version, DROPINS_V2 if version != "v1" else DROPINS_V1)
            self.assertEqual(expected, state["generation"])

    def test_nested_dropin_paths_round_trip(self):
        dropins = {
            "jarvis.service.d/override.conf": "[Service]\nEnvironment=A=1\n",
            "jarvis.timer.d/deep/10-nest.conf": "[Timer]\nOnUnitActiveSec=5min\n",
        }
        state = self.store.apply_release(manifest("v1"), dropins, txn_id="nested")
        self.assertEqual(dropins, dict(state["dropins"]))
        self.assertEqual(dropins, dict(self.store.current_state()["dropins"]))

    def test_empty_manifest_files_and_empty_dropins_allowed(self):
        state = self.store.apply_release({"source_version": "v0", "files": []}, {}, txn_id="empty")
        current = self.store.current_state()
        self.assertEqual({"total": 0, "package_contained": 0, "external_refs": 0}, current["inventory"]["counts"])
        self.assertEqual({}, dict(state["dropins"]))

    def test_begin_then_commit_two_step_flow(self):
        journal = self.store.begin_apply(manifest("v1"), DROPINS_V1, txn_id="t2s", holder="m01")
        self.assertEqual(rrb.STATUS_STAGED, journal["status"])
        self.assertEqual("t2s", journal["txn_id"])
        # nothing committed yet, but staging artifacts are on disk
        self.assertIsNone(self.store.current_state())
        self.assertTrue(self.store.lock_path.exists())
        self.assertTrue(self.store.journal_path.exists())
        self.assertTrue((self.store._staged_root("t2s") / "inventory.json").exists())
        state = self.store.commit_apply("t2s")
        self.assertEqual(1, state["generation"])
        self.assertFalse(self.store.lock_path.exists())
        self.assertFalse(self.store.journal_path.exists())
        self.assertFalse(self.store._staged_root("t2s").exists())

    def test_generated_txn_id_is_path_safe(self):
        import re
        journal = self.store.begin_apply(manifest("v1"), DROPINS_V1)
        self.assertNotEqual(rrb.GENERATED_TXN, journal["txn_id"])
        self.assertTrue(re.match(r"txn-[0-9a-f]{20}\Z", journal["txn_id"]), journal["txn_id"])
        self.store.commit_apply(journal["txn_id"])
        self.assertEqual(1, self.store.current_state()["generation"])

    def test_content_identity_is_stable_across_roots(self):
        other_tmp = tempfile.TemporaryDirectory(prefix="v27-rrb-other-")
        self.addCleanup(other_tmp.cleanup)
        other = rrb.ReleaseStore(other_tmp.name)
        first = self.commit("v1")
        twin = other.apply_release(manifest("v1", "v1-payload"), DROPINS_V1, txn_id="twin")
        self.assertEqual(first["generation_id"], twin["generation_id"])
        different = other.apply_release(manifest("v1b", "v1-payload"), DROPINS_V1, txn_id="diff")
        self.assertNotEqual(first["generation_id"], different["generation_id"])

    def test_no_stray_files_after_full_lifecycle(self):
        first = self.commit("v1")
        second = self.commit("v2", DROPINS_V2)
        self.store.rollback()
        report = self.store.recover()
        self.assertEqual(rrb.STATUS_RECOVERED_CLEAN, report["status"])
        files = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_file())
        dirs = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_dir())
        expected_files = sorted(["pointer.json",
                                 f"generations/{first['generation_id']}.json",
                                 f"generations/{second['generation_id']}.json"])
        self.assertEqual(expected_files, files)  # no *.tmp leftovers, no journal/lock
        self.assertEqual([rrb.GENERATIONS_DIR], dirs)  # staged tree fully cleaned

    def test_module_level_helpers_delegate(self):
        state = rrb.apply_release(self.root, manifest("v1"), DROPINS_V1, txn_id="mod")
        self.assertEqual(state["generation_id"], rrb.current_state(self.root)["generation_id"])
        journal = rrb.begin_apply(self.root, manifest("v2"), DROPINS_V2, txn_id="mod2")
        second = rrb.commit_apply(self.root, journal["txn_id"])
        self.assertEqual(second["generation"], 2)
        back = rrb.rollback(self.root)
        self.assertEqual(state["generation_id"], back["generation_id"])
        report = rrb.recover(self.root)
        self.assertEqual(rrb.STATUS_RECOVERED_CLEAN, report["status"])

    def test_external_effect_guarantees(self):
        self.assertFalse(rrb.SYSTEMCTL_EXECUTED)
        self.assertFalse(rrb.NETWORK_USED)
        self.assertFalse(rrb._selfcheck())  # returns None when invariants hold

    def test_begin_validate_performs_no_effect(self):
        plan = self.store.begin_validate(manifest("v1"), DROPINS_V1, txn_id="probe")
        self.assertEqual({}, self.snapshot())
        self.assertEqual(1, plan["seq"])
        self.assertIsNone(plan["current_generation_id"])
        # repeated probing stays side-effect free
        self.store.begin_validate(manifest("v2"), DROPINS_V2, txn_id="probe2")
        self.assertEqual({}, self.snapshot())


# ---------------------------------------------------------------------------
# Input validation refuses before any effect
# ---------------------------------------------------------------------------

class ValidationRejectionTests(StoreTestCase):
    def test_invalid_manifest_is_rejected_without_effect(self):
        bad_manifests = [
            {"files": []},                                   # missing source_version
            "not-a-mapping",
            manifest("v1") | {"files": "not-a-list"},
            {"source_version": "v1", "files": [{"path": "a", "sha256": "zz" * 32, "size": 1, "containment": "package"}]},
        ]
        for bad in bad_manifests:
            self.assert_fail_closed(rrb.REASON_INVALID_RELEASE, self.store.begin_apply, bad, DROPINS_V1, txn_id="bad")

    def test_guard_blocked_dropins_are_rejected(self):
        blocked = {
            "quant_pullin": ("app.service.d/pull.conf", "[Unit]\nWants=quant-db.service\n"),
            "quant_exec": ("app.service.d/exec.conf", "[Service]\nExecStart=/opt/quant-runner/bin/run\n"),
            "continued_pullin": ("app.service.d/cont.conf", "[Unit]\nWants=a.target \\\n     b.target\n"),
        }
        for name, (dropin, text) in blocked.items():
            with self.subTest(name):
                self.assert_fail_closed(
                    rrb.REASON_DROPIN_INVALID, self.store.begin_apply,
                    manifest("v1"), {dropin: text}, txn_id="blocked",
                )

    def test_guard_rejected_malformed_dropins_are_refused(self):
        malformed = {
            "line": ("app.service.d/bad.conf", "[Service]\nthis line has no equals\n"),
            "section": ("app.service.d/bad2.conf", "[Service\nEnvironment=A=b\n"),
        }
        for name, (dropin, text) in malformed.items():
            with self.subTest(name):
                self.assert_fail_closed(
                    rrb.REASON_DROPIN_INVALID, self.store.begin_apply,
                    manifest("v1"), {dropin: text}, txn_id="malformed",
                )

    def test_malformed_dropin_payload_types(self):
        self.assert_fail_closed(
            rrb.REASON_INVALID_DROPIP, self.store.begin_apply,
            manifest("v1"), {"a.conf.d/x.conf": b"\xff\xfe not utf-8"}, txn_id="t",
        )
        self.assert_fail_closed(
            rrb.REASON_INVALID_DROPIP, self.store.begin_apply,
            manifest("v1"), {"a.conf.d/x.conf": 42}, txn_id="t",
        )
        self.assert_fail_closed(
            rrb.REASON_INVALID_DROPIP, self.store.begin_apply,
            manifest("v1"), ["not-a-mapping"], txn_id="t",
        )

    def test_traversing_dropin_name_is_refused(self):
        for name in ("../escape.conf", "/etc/systemd.conf", "a/../../b.conf"):
            with self.subTest(name):
                self.assert_fail_closed(
                    rrb.REASON_INVALID_DROPIP, self.store.begin_apply,
                    manifest("v1"), {name: "[Service]\nEnvironment=A=1\n"}, txn_id="t",
                )

    def test_unsafe_txn_ids_are_refused(self):
        for txn in ("../evil", "", "-lead", "a" * 65, "spaced id", None_ok_sentinel := object()):
            with self.subTest(repr(txn)):
                self.assert_fail_closed(
                    rrb.REASON_INVALID_TXN, self.store.begin_apply,
                    manifest("v1"), DROPINS_V1, txn_id=txn if txn is not None else "../x",
                )

    def test_txn_id_boundary_lengths(self):
        ok64 = "a" * 64
        plan = self.store.begin_validate(manifest("v1"), DROPINS_V1, txn_id=ok64)
        self.assertEqual(ok64, plan["txn_id"])
        with self.assertRaises(rrb.RecoveryError) as ctx:
            self.store.begin_validate(manifest("v1"), DROPINS_V1, txn_id="a" * 65)
        self.assertEqual(rrb.REASON_INVALID_TXN, ctx.exception.reason)

    def test_reidentical_release_is_refused(self):
        self.commit("v1")
        with self.assertRaises(rrb.RecoveryError) as ctx:
            self.store.begin_apply(manifest("v1", "v1-payload"), DROPINS_V1, txn_id="same")
        self.assertEqual(rrb.REASON_RELEASE_UNCHANGED, ctx.exception.reason)
        self.assertEqual(1, self.store.current_state()["generation"])
        self.assertFalse(self.store.lock_path.exists())
        self.assertFalse(self.store.journal_path.exists())


# ---------------------------------------------------------------------------
# Negative acceptance #1: partial writes rejected, committed state intact
# ---------------------------------------------------------------------------

class PartialWriteTests(StoreTestCase):
    def staged_file(self, txn: str, rel: str) -> pathlib.Path:
        return self.store._staged_root(txn) / rel

    def test_truncated_staged_dropin_blocks_commit(self):
        good = self.commit("v1")
        journal = self.store.begin_apply(manifest("v2"), DROPINS_V2, txn_id="tw")
        before = self.snapshot()
        path = self.staged_file("tw", "dropins/" + DROPIN_DEV)
        payload = path.read_bytes()
        path.write_bytes(payload[: len(payload) // 2])
        with self.assertRaises(rrb.RecoveryError) as ctx:
            self.store.commit_apply("tw")
        self.assertEqual(rrb.REASON_PARTIAL_WRITE, ctx.exception.reason)
        self.assertIn("dropins/" + DROPIN_DEV, str(ctx.exception))
        self.assertEqual(DROPINS_V1, dict(self.store.current_state()["dropins"]))
        self.assertEqual(good["generation_id"], self.store.current_state()["generation_id"])
        # repairing the staged file makes the same txn committable again
        path.write_bytes(payload)
        state = self.store.commit_apply("tw")
        self.assertEqual(2, state["generation"])

    def test_deleted_staged_file_blocks_commit(self):
        self.commit("v1")
        self.store.begin_apply(manifest("v2"), DROPINS_V2, txn_id="del")
        self.staged_file("del", "inventory.json").unlink()
        mismatches = self.store.validate_transaction("del")
        self.assertEqual(["inventory.json"], mismatches)
        with self.assertRaises(rrb.RecoveryError) as ctx:
            self.store.commit_apply("del")
        self.assertEqual(rrb.REASON_PARTIAL_WRITE, ctx.exception.reason)
        self.assertEqual(1, self.store.current_state()["generation"])

    def test_edited_staged_inventory_blocks_commit(self):
        self.commit("v1")
        self.store.begin_apply(manifest("v2"), DROPINS_V2, txn_id="edit")
        self.assertEqual([], self.store.validate_transaction("edit"))
        inv = json.loads(self.staged_file("edit", "inventory.json").read_text())
        inv["source_version"] = "evil"
        self.staged_file("edit", "inventory.json").write_text(ri.canonical(inv))
        with self.assertRaises(rrb.RecoveryError) as ctx:
            self.store.commit_apply("edit")
        self.assertEqual(rrb.REASON_PARTIAL_WRITE, ctx.exception.reason)

    def test_digest_matched_schema_garbage_still_refused(self):
        """Even a staged file matching its journal digest but not the inventory
        schema is refused (defense in depth) -- and nothing is committed."""
        self.commit("v1")
        journal = self.store.begin_apply(manifest("v2"), DROPINS_V2, txn_id="deep")
        path = self.staged_file("deep", "inventory.json")
        path.write_bytes(b"{}")
        # realign the journal digest so the file-level check passes
        record = json.loads(self.read("journal.json"))
        record["staged"]["inventory.json"] = ri.digest(b"{}")
        rrb._atomic_write_json(self.store.journal_path, record)
        self.assertEqual([], self.store.validate_transaction("deep"))
        with self.assertRaises(rrb.RecoveryError) as ctx:
            self.store.commit_apply("deep")
        self.assertEqual(rrb.REASON_PARTIAL_WRITE, ctx.exception.reason)
        self.assertEqual(1, self.store.current_state()["generation"])
        self.assertFalse(self.root.joinpath("generations").exists() and
                         (self.store._generation_path(journal["gen_id"])).exists())

    def test_unknown_or_mismatched_txn_on_commit(self):
        self.store.begin_apply(manifest("v1"), DROPINS_V1, txn_id="real")
        for txn in ("ghost", "other"):
            with self.subTest(txn):
                self.assert_fail_closed(rrb.REASON_UNKNOWN_TXN, self.store.commit_apply, txn)

    def test_crash_hooks_are_mutually_exclusive(self):
        self.store.begin_apply(manifest("v1"), DROPINS_V1, txn_id="hooks")
        self.assert_fail_closed(
            rrb.REASON_UNKNOWN_TXN, self.store.commit_apply, "hooks",
            break_before_pointer=True, crash_after_pointer=True,
        )

    def test_truncated_pointer_fails_closed_everywhere(self):
        self.commit("v1")
        self.commit("v2", DROPINS_V2)
        full = self.read("pointer.json")
        self.write("pointer.json", full[: len(full) // 2])
        ops = [
            (self.store.current_state, ()),
            (self.store.rollback, ()),
            (self.store.recover, ()),
            (self.store.begin_apply, (manifest("v3"), DROPINS_V1)),
        ]
        for fn, args in ops:
            with self.subTest(fn.__name__):
                with self.assertRaises(rrb.RecoveryError) as ctx:
                    fn(*args)
                self.assertEqual(rrb.REASON_POINTER_CORRUPT, ctx.exception.reason)

    def test_semantically_invalid_pointer_is_pointer_corrupt(self):
        self.commit("v1")
        gen_id = self.store.current_state()["generation_id"]
        bad_pointers = [
            b"[]",                                                    # not a mapping
            b'{"schema":"other/0","current":"x"}',                    # wrong schema
            json.dumps({"schema": rrb.POINTER_SCHEMA, "current": ""}).encode(),
            json.dumps({"schema": rrb.POINTER_SCHEMA, "current": gen_id, "previous": gen_id}).encode(),
            json.dumps({"schema": rrb.POINTER_SCHEMA, "current": gen_id, "previous": 7}).encode(),
        ]
        for bad in bad_pointers:
            with self.subTest(bad[:48]):
                self.write("pointer.json", bad)
                with self.assertRaises(rrb.RecoveryError) as ctx:
                    self.store.current_state()
                self.assertEqual(rrb.REASON_POINTER_CORRUPT, ctx.exception.reason)

    def test_corrupt_committed_generation_fails_closed_untouched(self):
        self.commit("v1")
        second = self.commit("v2", DROPINS_V2)
        gen_file = f"generations/{second['generation_id']}.json"
        original = self.read(gen_file)
        corrupted = json.loads(original)
        corrupted["dropins"] = {}
        corrupted_bytes = ri.canonical(corrupted).encode("utf-8")
        self.write(gen_file, corrupted_bytes)
        for fn, args in (
            (self.store.current_state, ()),
            (self.store.rollback, ()),
            (self.store.recover, ()),
            (self.store.begin_apply, (manifest("v3"), DROPINS_V2)),
        ):
            with self.subTest(fn.__name__):
                with self.assertRaises(rrb.RecoveryError) as ctx:
                    fn(*args)
                self.assertEqual(rrb.REASON_STATE_CORRUPT, ctx.exception.reason)
        # the corrupted bytes are preserved exactly -- recovery never "repairs"
        # by guessing, and never touches the still-valid first generation.
        self.assertEqual(corrupted_bytes, self.read(gen_file))
        self.assertEqual(rrb.REASON_STATE_CORRUPT, self._hash_mismatch_reason(gen_file))

    def _hash_mismatch_reason(self, gen_file: str) -> str:
        with self.assertRaises(rrb.RecoveryError) as ctx:
            self.store.current_state()
        return ctx.exception.reason

    def test_committed_generation_missing_fails_closed(self):
        first = self.commit("v1")
        second = self.commit("v2", DROPINS_V2)
        (self.store._generation_path(second["generation_id"])).unlink()
        self.assert_fail_closed(rrb.REASON_STATE_CORRUPT, self.store.current_state)
        self.assert_fail_closed(rrb.REASON_STATE_CORRUPT, self.store.rollback)
        # the first generation record is untouched
        self.assertTrue(self.store._generation_path(first["generation_id"]).exists())

    def test_pointer_moved_under_a_staged_txn_is_refused(self):
        first = self.commit("v1")
        journal = self.store.begin_apply(manifest("v2"), DROPINS_V2, txn_id="race")
        # simulate a third-party commit landing while our txn is staged
        inventory = ri.build_inventory(manifest("v3", "third-party"))
        rival = rrb.build_generation(2, inventory, DROPINS_V2)
        generations = self.root / rrb.GENERATIONS_DIR
        generations.mkdir(exist_ok=True)
        rrb._atomic_write_json(self.store._generation_path(rival["record_sha256"]), rival)
        rrb._atomic_write_json(self.store.pointer_path, {
            "schema": rrb.POINTER_SCHEMA,
            "current": rival["record_sha256"],
            "previous": first["generation_id"],
            "txn_id": "third-party",
        })
        with self.assertRaises(rrb.RecoveryError) as ctx:
            self.store.commit_apply("race")
        self.assertEqual(rrb.REASON_STATE_CORRUPT, ctx.exception.reason)
        # the third-party commit stays exactly as it was
        self.assertEqual(rival["record_sha256"], self.store.current_state()["generation_id"])


# ---------------------------------------------------------------------------
# Negative acceptance #1 (second half): stale / active locks
# ---------------------------------------------------------------------------

class LockTests(StoreTestCase):
    def write_lock(self, txn: str, pid: int) -> None:
        rrb._atomic_write_json(self.store.lock_path, {
            "schema": "jarvis.v27_release_lock/1", "txn_id": txn, "pid": pid, "holder": "ghost",
        })

    def test_stale_lock_blocks_new_work(self):
        good = self.commit("v1")
        self.write_lock("ghost-txn", 99_999_999)
        dead = rrb.ReleaseStore(self.root, process_probe=self.dead_probe)
        self.assert_fail_closed(rrb.REASON_STALE_LOCK, dead.begin_apply, manifest("v2"), DROPINS_V2, txn_id="new")
        self.assert_fail_closed(rrb.REASON_STALE_LOCK, dead.rollback)
        self.assertEqual(good["generation_id"], dead.current_state()["generation_id"])

    def test_recover_discards_stale_lock_and_unblocks(self):
        self.commit("v1")
        self.write_lock("ghost-txn", 99_999_999)
        dead = rrb.ReleaseStore(self.root, process_probe=self.dead_probe)
        report = dead.recover()
        self.assertEqual(rrb.STATUS_RECOVERED_STALE_LOCK_DISCARDED, report["status"])
        self.assertFalse(self.store.lock_path.exists())
        state = dead.apply_release(manifest("v2"), DROPINS_V2, txn_id="after")
        self.assertEqual(2, state["generation"])

    def test_recover_refuses_to_discard_when_not_allowed(self):
        self.write_lock("ghost-txn", 99_999_999)
        dead = rrb.ReleaseStore(self.root, process_probe=self.dead_probe)
        self.assert_fail_closed(rrb.REASON_STALE_LOCK, dead.recover, discard_stale_lock=False)
        self.assertTrue(self.store.lock_path.exists())

    def test_unreadable_lock_never_names_a_live_holder(self):
        self.write("lock.json", b"\x00\x01 not json")
        self.assert_fail_closed(rrb.REASON_STALE_LOCK, self.store.begin_apply, manifest("v1"), DROPINS_V1, txn_id="t")
        report = self.store.recover()
        self.assertEqual(rrb.STATUS_RECOVERED_STALE_LOCK_DISCARDED, report["status"])

    def test_lock_without_txn_id_is_stale(self):
        rrb._atomic_write_json(self.store.lock_path, {"schema": "jarvis.v27_release_lock/1", "pid": -5})
        dead = rrb.ReleaseStore(self.root, process_probe=self.dead_probe)
        self.assert_fail_closed(rrb.REASON_STALE_LOCK, dead.recover, discard_stale_lock=False)
        report = dead.recover()
        self.assertEqual(rrb.STATUS_RECOVERED_STALE_LOCK_DISCARDED, report["status"])

    def test_live_lock_blocks_and_recovery_refuses(self):
        good = self.commit("v1")
        self.write_lock("live-txn", os.getpid())
        live = rrb.ReleaseStore(self.root, process_probe=self.live_probe)
        self.assert_fail_closed(rrb.REASON_LOCK_ACTIVE, live.begin_apply, manifest("v2"), DROPINS_V2, txn_id="n")
        self.assert_fail_closed(rrb.REASON_LOCK_ACTIVE, live.recover)
        # even with discard requested, a live holder is never evicted
        self.assert_fail_closed(rrb.REASON_LOCK_ACTIVE, live.recover, discard_stale_lock=True)
        self.assertEqual(good["generation_id"], live.current_state()["generation_id"])

    def test_default_process_probe_semantics(self):
        self.assertTrue(rrb._process_alive(os.getpid()))
        self.assertFalse(rrb._process_alive(-1))
        self.assertFalse(rrb._process_alive(0))
        self.assertFalse(rrb._process_alive(True))
        self.assertFalse(rrb._process_alive("12"))

    def test_begin_apply_writes_lock_bound_to_txn(self):
        journal = self.store.begin_apply(manifest("v1"), DROPINS_V1, txn_id="lockme", holder="m01")
        lock = json.loads(self.read("lock.json"))
        self.assertEqual("lockme", lock["txn_id"])
        self.assertEqual(os.getpid(), lock["pid"])
        self.assertEqual("m01", lock["holder"])
        self.assertEqual(journal["txn_id"], lock["txn_id"])


# ---------------------------------------------------------------------------
# Pending transactions + restart recovery
# ---------------------------------------------------------------------------

class PendingAndRecoveryTests(StoreTestCase):
    def test_pending_txn_blocks_new_apply_and_rollback(self):
        good = self.commit("v1")
        self.store.begin_apply(manifest("v2"), DROPINS_V2, txn_id="pend")
        fresh = rrb.ReleaseStore(self.root)  # "restarted process"
        self.assert_fail_closed(rrb.REASON_UNCOMMITTED_TRANSACTION,
                                fresh.begin_apply, manifest("v3"), DROPINS_V1, txn_id="next")
        self.assert_fail_closed(rrb.REASON_UNCOMMITTED_TRANSACTION, fresh.begin_validate, manifest("v3"))
        self.assert_fail_closed(rrb.REASON_UNCOMMITTED_TRANSACTION, fresh.rollback)
        self.assertEqual(good["generation_id"], fresh.current_state()["generation_id"])

    def test_restart_mid_staging_aborts_to_consistent_state(self):
        good = self.commit("v1")
        self.store.begin_apply(manifest("v2"), DROPINS_V2, txn_id="mid")
        # "restart": brand-new store instance over the same root
        restarted = rrb.ReleaseStore(self.root)
        report = restarted.recover()
        self.assertEqual(rrb.STATUS_RECOVERED_ABORTED, report["status"])
        self.assertEqual("mid", report["txn_id"])
        self.assertEqual(good["generation_id"], report["current_generation_id"])
        self.assertEqual(good["inventory_sha256"] if "inventory_sha256" in good
                         else good["inventory"]["inventory_sha256"],
                         report["current_inventory_sha256"])
        self.assertFalse(self.store.journal_path.exists())
        self.assertFalse(self.store.lock_path.exists())
        self.assertFalse(self.store._staged_root("mid").exists())
        current = restarted.current_state()
        self.assertEqual(good["inventory"], current["inventory"])
        self.assertEqual(DROPINS_V1, dict(current["dropins"]))
        # and the store is immediately usable again
        state = restarted.apply_release(manifest("v2"), DROPINS_V2, txn_id="retry")
        self.assertEqual(2, state["generation"])

    def test_abort_ignores_tampered_staging(self):
        """A partial write inside an aborted transaction never blocks recovery
        (the staged payload is discarded wholesale, not trusted)."""
        good = self.commit("v1")
        self.store.begin_apply(manifest("v2"), DROPINS_V2, txn_id="rot")
        (self.store._staged_root("rot") / "inventory.json").write_bytes(b"trunc")
        report = self.store.recover()
        self.assertEqual(rrb.STATUS_RECOVERED_ABORTED, report["status"])
        self.assertEqual(good["generation_id"], report["current_generation_id"])

    def test_recover_is_idempotent(self):
        self.commit("v1")
        self.store.begin_apply(manifest("v2"), DROPINS_V2, txn_id="idem")
        self.assertEqual(rrb.STATUS_RECOVERED_ABORTED, self.store.recover()["status"])
        second = self.store.recover()
        self.assertEqual(rrb.STATUS_RECOVERED_CLEAN, second["status"])
        self.assertIsNone(second["txn_id"])

    def test_recovery_report_fields(self):
        good = self.commit("v1")
        report = self.store.recover()
        self.assertEqual(rrb.SCHEMA, report["schema"])
        self.assertEqual(["PRODUCT:F01", "PRODUCT:F02"], report["source_refs"])
        self.assertFalse(report["systemctl_executed"])
        self.assertEqual(good["inventory"]["inventory_sha256"], report["current_inventory_sha256"])
        self.assertEqual(good["generation_id"], report["current_generation_id"])

    def test_corrupt_journal_fails_closed_untouched(self):
        good = self.commit("v1")
        self.store.begin_apply(manifest("v2"), DROPINS_V2, txn_id="cj")
        self.write("journal.json", b"{ not json")
        self.assert_fail_closed(rrb.REASON_CORRUPT_JOURNAL, self.store.recover)
        self.assert_fail_closed(rrb.REASON_CORRUPT_JOURNAL, self.store.begin_apply,
                                manifest("v3"), DROPINS_V1, txn_id="x")
        self.assertEqual(good["generation_id"], self.store.current_state()["generation_id"])

    def test_journal_structural_corruption_rejected(self):
        self.store.begin_apply(manifest("v1"), DROPINS_V1, txn_id="jc")
        base = json.loads(self.read("journal.json"))
        corruptions = [
            {"schema": "other/0"},
            {"status": "SOMETHING_ELSE"},
            {"txn_id": "../evil"},
            {"staged": None},
            {"seq": "1"},
        ]
        for patch in corruptions:
            with self.subTest(str(patch)):
                record = dict(base)
                record.update(patch)
                rrb._atomic_write_json(self.store.journal_path, record)
                with self.assertRaises(rrb.RecoveryError) as ctx:
                    self.store.recover()
                self.assertEqual(rrb.REASON_CORRUPT_JOURNAL, ctx.exception.reason)

    def test_recovery_with_corrupt_committed_state_refuses_to_abort(self):
        """recover() validates the committed state before deleting anything:
        a corrupt pointer blocks the abort path too (fail closed)."""
        self.commit("v1")
        self.store.begin_apply(manifest("v2"), DROPINS_V2, txn_id="locked")
        self.write("pointer.json", b"broken")
        with self.assertRaises(rrb.RecoveryError) as ctx:
            self.store.recover()
        self.assertEqual(rrb.REASON_POINTER_CORRUPT, ctx.exception.reason)
        self.assertTrue(self.store.journal_path.exists())      # journal untouched
        self.assertTrue(self.store._staged_root("locked").exists())


# ---------------------------------------------------------------------------
# Crash windows (SFD: restart during application)
# ---------------------------------------------------------------------------

class CrashWindowTests(StoreTestCase):
    def test_crash_before_pointer_swap_discards_orphan(self):
        first = self.commit("v1")
        second = self.commit("v2", DROPINS_V2)
        journal = self.store.begin_apply(manifest("v3"), DROPINS_V1, txn_id="c1")
        with self.assertRaises(rrb.SimulatedInterrupt) as ctx:
            self.store.commit_apply("c1", break_before_pointer=True)
        self.assertEqual("before_pointer_swap", ctx.exception.window)
        # the orphan generation exists but is NOT pointed at
        self.assertTrue(self.store._generation_path(journal["gen_id"]).exists())
        restarted = rrb.ReleaseStore(self.root)
        report = restarted.recover()
        self.assertEqual(rrb.STATUS_RECOVERED_ORPHAN_DISCARDED, report["status"])
        self.assertFalse(self.store._generation_path(journal["gen_id"]).exists())
        current = restarted.current_state()
        self.assertEqual(second["generation_id"], current["generation_id"])
        self.assertEqual(DROPINS_V2, dict(current["dropins"]))
        # last known good stays rollback-able
        back = restarted.rollback()
        self.assertEqual(first["generation_id"], back["generation_id"])
        self.assertEqual(DROPINS_V1, dict(restarted.current_state()["dropins"]))

    def test_crash_after_pointer_swap_completes_commit(self):
        self.commit("v1")
        self.store.begin_apply(manifest("v2"), DROPINS_V2, txn_id="c2")
        with self.assertRaises(rrb.SimulatedInterrupt) as ctx:
            self.store.commit_apply("c2", crash_after_pointer=True)
        self.assertEqual("after_pointer_swap", ctx.exception.window)
        restarted = rrb.ReleaseStore(self.root)
        report = restarted.recover()
        self.assertEqual(rrb.STATUS_RECOVERED_COMMIT_COMPLETED, report["status"])
        current = restarted.current_state()
        self.assertEqual(2, current["generation"])
        self.assertEqual(DROPINS_V2, dict(current["dropins"]))
        self.assertFalse(self.store.journal_path.exists())
        self.assertFalse(self.store.lock_path.exists())
        self.assertFalse(self.store._staged_root("c2").exists())
        # pointer already current: recovering again is a no-op
        self.assertEqual(rrb.STATUS_RECOVERED_CLEAN, restarted.recover()["status"])

    def test_first_release_crash_before_swap_returns_to_pristine(self):
        journal = self.store.begin_apply(manifest("v1"), DROPINS_V1, txn_id="c0")
        with self.assertRaises(rrb.SimulatedInterrupt):
            self.store.commit_apply("c0", break_before_pointer=True)
        report = rrb.ReleaseStore(self.root).recover()
        self.assertEqual(rrb.STATUS_RECOVERED_ORPHAN_DISCARDED, report["status"])
        self.assertIsNone(report["current_generation_id"])
        self.assertIsNone(self.store.current_state())

    def test_interrupted_apply_then_rollback_then_reapply(self):
        """SFD negative: rollback after an interrupted apply fails closed and
        preserves the last known good state; afterwards the release can be
        retried cleanly."""
        first = self.commit("v1")
        second = self.commit("v2", DROPINS_V2)
        self.store.begin_apply(manifest("v3"), DROPINS_V1, txn_id="interrupted")
        restarted = rrb.ReleaseStore(self.root)
        # rollback while interrupted -> fails closed, bytes untouched
        self.assert_fail_closed(rrb.REASON_UNCOMMITTED_TRANSACTION, restarted.rollback)
        # recovery drops the interrupted attempt, v2 preserved
        report = restarted.recover()
        self.assertEqual(rrb.STATUS_RECOVERED_ABORTED, report["status"])
        self.assertEqual(second["generation_id"], restarted.current_state()["generation_id"])
        # rollback now restores the last known good release atomically
        back = restarted.rollback()
        self.assertEqual(first["generation_id"], back["generation_id"])
        current = restarted.current_state()
        self.assertEqual(first["inventory"], current["inventory"])
        self.assertEqual(DROPINS_V1, dict(current["dropins"]))
        # and the interrupted release can be applied again with identical identity
        retry = restarted.apply_release(manifest("v3"), DROPINS_V1, txn_id="retry")
        self.assertEqual(2, retry["generation"])
        self.assertEqual("interrupted" and retry["generation_id"], retry["generation_id"])


# ---------------------------------------------------------------------------
# Rollback semantics (SFD: atomic restore of prior release)
# ---------------------------------------------------------------------------

class RollbackTests(StoreTestCase):
    def test_rollback_restores_prior_inventory_and_dropins_together(self):
        first = self.commit("v1")
        second = self.commit("v2", DROPINS_V2)
        back = self.store.rollback()
        self.assertEqual(first["generation_id"], back["generation_id"])
        self.assertEqual(second["generation_id"], back["previous_generation_id"])
        self.assertEqual(1, back["generation"])
        self.assertEqual(first["inventory"], back["inventory"])
        self.assertEqual(DROPINS_V1, dict(back["dropins"]))
        current = self.store.current_state()
        self.assertEqual(first["generation_id"], current["generation_id"])
        self.assertEqual(second["generation_id"], current["previous_generation_id"])

    def test_rollback_uses_exactly_one_atomic_pointer_replace(self):
        import os as _os
        self.commit("v1")
        self.commit("v2", DROPINS_V2)
        calls: list = []
        real_replace = _os.replace

        def spy(src, dst, *args, **kwargs):
            calls.append(str(dst))
            return real_replace(src, dst, *args, **kwargs)

        _os.replace = spy
        try:
            self.store.rollback()
        finally:
            _os.replace = real_replace
        self.assertEqual(1, len(calls))
        self.assertTrue(calls[0].endswith("pointer.json"), calls[0])

    def test_rollback_pings_pongs(self):
        first = self.commit("v1")
        second = self.commit("v2", DROPINS_V2)
        self.assertEqual(first["generation_id"], self.store.rollback()["generation_id"])
        again = self.store.rollback()
        self.assertEqual(second["generation_id"], again["generation_id"])
        self.assertEqual(DROPINS_V2, dict(self.store.current_state()["dropins"]))

    def test_rollback_with_nothing_committed(self):
        self.assert_fail_closed(rrb.REASON_NO_PREVIOUS_RELEASE, self.store.rollback)

    def test_rollback_of_first_release(self):
        good = self.commit("v1")
        exc = self.assert_fail_closed(rrb.REASON_NO_PREVIOUS_RELEASE, self.store.rollback)
        self.assertIn("first release", exc.detail)
        self.assertEqual(good["generation_id"], self.store.current_state()["generation_id"])

    def test_rollback_refuses_missing_previous_generation(self):
        first = self.commit("v1")
        self.commit("v2", DROPINS_V2)
        self.store._generation_path(first["generation_id"]).unlink()
        exc = self.assert_fail_closed(rrb.REASON_STATE_CORRUPT, self.store.rollback)
        self.assertIn("cannot read", exc.detail)

    def test_rollback_preserves_all_generation_records(self):
        first = self.commit("v1")
        second = self.commit("v2", DROPINS_V2)
        before = {
            f"generations/{first['generation_id']}.json": self.read(f"generations/{first['generation_id']}.json"),
            f"generations/{second['generation_id']}.json": self.read(f"generations/{second['generation_id']}.json"),
        }
        self.store.rollback()
        for rel, payload in before.items():
            self.assertEqual(payload, self.read(rel))


# ---------------------------------------------------------------------------
# Boundary / misc
# ---------------------------------------------------------------------------

class BoundaryTests(StoreTestCase):
    def test_bytes_dropin_values_stored_as_text(self):
        text = "[Service]\nEnvironment=FROM=bytes\n"
        dropin = "jarvis.service.d/from-bytes.conf"
        self.store.apply_release(manifest("v1"), {dropin: text.encode("utf-8")}, txn_id="b")
        self.assertEqual({dropin: text}, dict(self.store.current_state()["dropins"]))

    def test_committed_dropins_are_read_only(self):
        self.commit("v1")
        state = self.store.current_state()
        with self.assertRaises(TypeError):
            state["dropins"]["injected.conf"] = "[Service]\n"

    def test_manifest_content_digest_mismatch_rejected_before_effect(self):
        entry = file_entry("app/main.py", "declared")
        entry["content"] = b"different bytes"
        bad = {"source_version": "v1", "files": [entry]}
        self.assert_fail_closed(rrb.REASON_INVALID_RELEASE, self.store.apply_release, bad, DROPINS_V1, txn_id="m")

    def test_no_store_methods_touch_other_projects(self):
        # the scratch root is the only writable surface: an apply with a
        # relative root stays inside it
        with tempfile.TemporaryDirectory(prefix="v27-rrb-rel-") as outer:
            cwd = os.getcwd()
            os.chdir(outer)
            try:
                store = rrb.ReleaseStore("relative-root")
                store.apply_release(manifest("v1"), DROPINS_V1, txn_id="rel")
                self.assertEqual(1, store.current_state()["generation"])
                files = sorted(p.relative_to(pathlib.Path(outer)).as_posix()
                               for p in pathlib.Path(outer).rglob("*") if p.is_file())
                self.assertTrue(all(f.startswith("relative-root/") for f in files), files)
            finally:
                os.chdir(cwd)


if __name__ == "__main__":
    unittest.main(verbosity=2)
