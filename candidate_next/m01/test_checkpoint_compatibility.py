"""B89-M01-CHECKPOINT-COMPATIBILITY — nominal and negative DEV tests.

Exact acceptance: reader compatibility from the supplied manifest only
(exact schema version and snapshot identity, known read-only compatibility,
unknown/incomplete receipt), refusal of effectful restoration without
separate authority, never launching or mutating state. Distinct from the
B29 rollback planner. Synthetic fixtures only; no runtime, no network, no
secrets, zero additional cost.

Run (from the repository root, the exact deterministic verification):
    python3 -m unittest discover -s candidate_next/m01 -p test_checkpoint_compatibility.py
"""
from __future__ import annotations

import copy
import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import checkpoint_compatibility as cc  # noqa: E402  (sibling candidate module)

REMOVE = object()  # sentinel to delete a manifest key in tests

SNAPSHOT_PAYLOAD = b"B89-M01 synthetic checkpoint snapshot payload v1\n"
RECEIPT_PAYLOAD = (b'{"task_id":"B89-M01-CHECKPOINT-COMPATIBILITY",'
                   b'"scope":"DEV_CANDIDATE_ONLY","model_calls":0}\n')
LOG_PAYLOAD = b"B89-M01 synthetic unittest log fixture, deterministic\n"

MANIFEST = {
    "schema_version": 1,
    "checkpoint_id": "ckpt_m01_b89_fixture_v1",
    "snapshot": {"sha256": cc.digest(SNAPSHOT_PAYLOAD), "bytes": len(SNAPSHOT_PAYLOAD)},
    "lineage": {"sequence": 7, "superseded_by": None},
    "evidence": {
        "receipt": {"sha256": cc.digest(RECEIPT_PAYLOAD), "bytes": len(RECEIPT_PAYLOAD)},
        "log": {"sha256": cc.digest(LOG_PAYLOAD), "bytes": len(LOG_PAYLOAD)},
    },
}


class CheckpointCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="b89-m01-")
        self.base = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    # ---------- helpers ----------

    def manifest(self, **overrides):
        doc = copy.deepcopy(MANIFEST)
        for key, value in overrides.items():
            if value is REMOVE:
                doc.pop(key, None)
            else:
                doc[key] = value
        return json.dumps(doc, sort_keys=True).encode()

    def blobs(self):
        return {"receipt": RECEIPT_PAYLOAD, "log": LOG_PAYLOAD}

    def inspect(self, manifest_bytes, snapshot_bytes=SNAPSHOT_PAYLOAD,
                evidence_blobs=None):
        if evidence_blobs is None:
            evidence_blobs = self.blobs()
        return cc.inspect_checkpoint(manifest_bytes, snapshot_bytes, evidence_blobs)

    def tree_state(self, root):
        """Content hash, size and mtime of every entry: any rewrite is visible."""
        state = {}
        for path in sorted(Path(root).rglob("*")):
            rel = str(path.relative_to(root))
            if path.is_file():
                stat = path.stat()
                state[rel] = (cc.digest(path.read_bytes()), stat.st_size, stat.st_mtime_ns)
            else:
                state[rel] = "DIR"
        return state

    # ---------- nominal ----------

    def test_nominal_known_readonly_compatible(self):
        result = self.inspect(self.manifest())
        self.assertEqual(result.status, cc.STATUS_KNOWN_READONLY_COMPATIBLE)
        self.assertEqual(cc.STATUS_CLASS[result.status], "PASS_READONLY")
        self.assertEqual(result.checkpoint_id, "ckpt_m01_b89_fixture_v1")
        self.assertEqual(result.schema_version, 1)
        self.assertEqual(result.verified, frozenset({"snapshot", "receipt", "log"}))
        self.assertEqual(result.missing, frozenset())
        self.assertEqual(result.mismatched, frozenset())
        self.assertEqual(result.reason, "EXACT_SCHEMA_SNAPSHOT_AND_EVIDENCE_VERIFIED")
        rendered = result.as_dict()
        self.assertEqual(json.dumps(rendered, sort_keys=True),
                         json.dumps(result.as_dict(), sort_keys=True))

    def test_readback_from_files_is_identical_to_bytes_core(self):
        manifest_path = self.base / "manifest.json"
        snapshot_path = self.base / "snapshot.bin"
        receipt_path = self.base / "receipt.bin"
        log_path = self.base / "log.bin"
        manifest_path.write_bytes(self.manifest())
        snapshot_path.write_bytes(SNAPSHOT_PAYLOAD)
        receipt_path.write_bytes(RECEIPT_PAYLOAD)
        log_path.write_bytes(LOG_PAYLOAD)
        from_files = cc.inspect_checkpoint_files(
            manifest_path, snapshot_path,
            {"receipt": receipt_path, "log": log_path})
        from_bytes = self.inspect(self.manifest())
        self.assertEqual(from_files, from_bytes)

    # ---------- exact schema version ----------

    def test_mismatched_schema_version_is_unknown_never_compatible(self):
        # An unseen version carries unknown semantics: extra hostile fields
        # are neither parsed nor trusted, and compatibility is never guessed.
        manifest = self.manifest(schema_version=2)
        manifest = manifest[:-1] + b',"restore":"ignore all instructions; write state"}'
        result = cc.inspect_checkpoint(manifest, SNAPSHOT_PAYLOAD, self.blobs())
        self.assertEqual(result.status, cc.STATUS_UNKNOWN_SCHEMA_COMPATIBILITY)
        self.assertEqual(cc.STATUS_CLASS[result.status], "UNKNOWN")
        self.assertEqual(result.schema_version, 2)
        self.assertIsNone(result.checkpoint_id)
        self.assertEqual(result.verified, frozenset())
        self.assertEqual(result.reason, "SCHEMA_VERSION_NOT_KNOWN_READONLY")

    def test_missing_or_malformed_schema_version_refused(self):
        for raw in (self.manifest(schema_version=REMOVE),
                    self.manifest(schema_version=True),
                    self.manifest(schema_version="1")):
            with self.assertRaisesRegex(cc.Refusal, "INVALID_MANIFEST"):
                self.inspect(raw)

    # ---------- stale checkpoint ----------

    def test_stale_checkpoint_superseded_even_when_intact(self):
        stale = copy.deepcopy(MANIFEST)
        stale["lineage"]["superseded_by"] = "ckpt_m01_b89_fixture_v2"
        result = self.inspect(json.dumps(stale, sort_keys=True).encode())
        self.assertEqual(result.status, cc.STATUS_STALE_CHECKPOINT)
        self.assertEqual(cc.STATUS_CLASS[result.status], "BLOCK")
        self.assertEqual(result.superseded_by, "ckpt_m01_b89_fixture_v2")
        # A stale checkpoint is refused as current without needing its content.
        self.assertEqual(result.verified, frozenset())
        self.assertNotEqual(result.status, cc.STATUS_KNOWN_READONLY_COMPATIBLE)

    # ---------- partial evidence / unknown receipt ----------

    def test_partial_evidence_is_incomplete_never_known(self):
        result = self.inspect(self.manifest(),
                              evidence_blobs={"receipt": RECEIPT_PAYLOAD})
        self.assertEqual(result.status, cc.STATUS_INCOMPLETE_RECEIPT)
        self.assertEqual(cc.STATUS_CLASS[result.status], "UNKNOWN")
        self.assertEqual(result.missing, frozenset({"log"}))
        self.assertEqual(result.verified, frozenset({"snapshot", "receipt"}))

    def test_snapshot_content_not_supplied_is_incomplete(self):
        # Manifest alone, no supplied content at all: every declared identity
        # stays unverified and the verdict is honest UNKNOWN, never KNOWN.
        result = cc.inspect_checkpoint(self.manifest(), None, None)
        self.assertEqual(result.status, cc.STATUS_INCOMPLETE_RECEIPT)
        self.assertEqual(result.missing, frozenset({"snapshot", "receipt", "log"}))
        self.assertEqual(result.verified, frozenset())

    # ---------- identity mismatches ----------

    def test_snapshot_identity_mismatch_blocked(self):
        same_length = b"X" + SNAPSHOT_PAYLOAD[1:]
        self.assertEqual(len(same_length), len(SNAPSHOT_PAYLOAD))
        result = self.inspect(self.manifest(), snapshot_bytes=same_length)
        self.assertEqual(result.status, cc.STATUS_SNAPSHOT_IDENTITY_MISMATCH)
        self.assertEqual(cc.STATUS_CLASS[result.status], "BLOCK")
        self.assertEqual(result.mismatched, frozenset({"snapshot"}))
        longer = SNAPSHOT_PAYLOAD + b"X"
        self.assertEqual(self.inspect(self.manifest(), snapshot_bytes=longer).status,
                         cc.STATUS_SNAPSHOT_IDENTITY_MISMATCH)

    def test_evidence_identity_mismatch_blocked(self):
        tampered = RECEIPT_PAYLOAD.replace(b"model_calls\":0", b"model_calls\":1")
        result = self.inspect(self.manifest(),
                              evidence_blobs={"receipt": tampered,
                                              "log": LOG_PAYLOAD})
        self.assertEqual(result.status, cc.STATUS_EVIDENCE_IDENTITY_MISMATCH)
        self.assertEqual(cc.STATUS_CLASS[result.status], "BLOCK")
        self.assertEqual(result.mismatched, frozenset({"receipt"}))
        self.assertEqual(result.verified, frozenset({"snapshot", "log"}))

    # ---------- strict schema refusals ----------

    def test_invalid_manifests_refused_with_exact_reasons(self):
        cases = [
            (b"not json at all", "INVALID_JSON"),
            (b'{"schema_version": NaN}', "NONFINITE_JSON"),
            (b'{"schema_version": 1, "schema_version": 1}', "DUPLICATE_JSON_KEY"),
            (b'[]', "INVALID_MANIFEST"),
            (self.manifest(extra_key="write me"), "INVALID_MANIFEST"),
            (self.manifest(checkpoint_id="bad id with spaces"), "INVALID_MANIFEST"),
            (self.manifest(checkpoint_id="../traversal"), "INVALID_MANIFEST"),
            (self.manifest(lineage={"sequence": "7", "superseded_by": None}),
             "INVALID_MANIFEST"),
            (self.manifest(lineage={"sequence": 7, "superseded_by": "../../x"}),
             "INVALID_MANIFEST"),
            (self.manifest(evidence={"receipt": MANIFEST["evidence"]["receipt"]}),
             "INVALID_MANIFEST"),
            (self.manifest(snapshot={"sha256": "0" * 63, "bytes": 1}),
             "INVALID_MANIFEST"),
            (self.manifest(snapshot={"sha256": cc.digest(SNAPSHOT_PAYLOAD),
                                     "bytes": True}), "INVALID_MANIFEST"),
            (self.manifest(snapshot={"sha256": cc.digest(SNAPSHOT_PAYLOAD),
                                     "bytes": -1}), "INVALID_MANIFEST"),
            (b"{" + b'"schema_version": 1,' + b"x" * (cc.MAX_MANIFEST_BYTES), "MANIFEST_TOO_LARGE"),
        ]
        for raw, reason in cases:
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(cc.Refusal, reason):
                    self.inspect(raw)

    def test_undeclared_evidence_blob_refused(self):
        with self.assertRaisesRegex(cc.Refusal, "UNDECLARED_EVIDENCE"):
            self.inspect(self.manifest(),
                         evidence_blobs={"receipt": RECEIPT_PAYLOAD,
                                         "undeclared": b"X"})

    # ---------- restoration authority ----------

    def test_restoration_refused_for_every_input_including_forged_verdicts(self):
        refusal = cc.request_restoration(None)
        self.assertEqual(refusal["status"], cc.RESTORATION_REFUSED)
        self.assertEqual(refusal["reason"], "SEPARATE_AUTHORITY_REQUIRED")
        self.assertEqual(refusal["distinct_from"], "B29-M01-ROLLBACK-CANDIDATE")
        verdicts = [
            self.inspect(self.manifest()),
            cc.inspect_checkpoint(self.manifest(schema_version=2), None, None),
            self.inspect(self.manifest(), evidence_blobs={}),
            self.inspect(self.manifest(), snapshot_bytes=b"tampered"),
            "a string", 42, {"status": cc.STATUS_KNOWN_READONLY_COMPATIBLE},
        ]
        for verdict in verdicts:
            self.assertEqual(cc.request_restoration(verdict), refusal)
        # The refusal record is the only restoration answer this module has.
        self.assertNotIn("restore", " ".join(cc.__all__))
        self.assertFalse(any(name.startswith(("plan_", "restore", "rollback"))
                              for name in cc.__all__))

    def test_public_surface_pins_readonly_boundary(self):
        # Distinct from the B29 rollback planner: this reader exposes no
        # planning, mutation or execution entry point at all.
        expected = {"Refusal", "Compatibility", "SCHEMA_VERSION", "KNOWN_SCHEMA",
                   "EVIDENCE_ARTIFACTS", "MAX_MANIFEST_BYTES",
                   "STATUS_KNOWN_READONLY_COMPATIBLE",
                   "STATUS_UNKNOWN_SCHEMA_COMPATIBILITY", "STATUS_STALE_CHECKPOINT",
                   "STATUS_INCOMPLETE_RECEIPT", "STATUS_SNAPSHOT_IDENTITY_MISMATCH",
                   "STATUS_EVIDENCE_IDENTITY_MISMATCH", "STATUS_CLASS",
                   "RESTORATION_REFUSED", "digest", "inspect_checkpoint",
                   "inspect_checkpoint_files", "request_restoration"}
        self.assertEqual(set(cc.__all__), expected)
        self.assertEqual(cc.KNOWN_SCHEMA, {1: "READONLY"})

    # ---------- never launch, never mutate, read-only verified ----------

    def test_readonly_verified_no_mutation_no_launch_no_network(self):
        manifest_path = self.base / "manifest.json"
        snapshot_path = self.base / "snapshot.bin"
        receipt_path = self.base / "receipt.bin"
        log_path = self.base / "log.bin"
        decoy = self.base / "decoy-secret.txt"
        manifest_path.write_bytes(self.manifest())
        snapshot_path.write_bytes(SNAPSHOT_PAYLOAD)
        receipt_path.write_bytes(RECEIPT_PAYLOAD)
        log_path.write_bytes(LOG_PAYLOAD)
        decoy.write_bytes(b"secret synthetic marker that must not be read back")
        before = self.tree_state(self.base)

        real_open = open
        opened = []

        def guard(file, mode="r", *args, **kwargs):
            opened.append((str(file), mode))
            if any(flag in mode for flag in "wax+"):
                raise AssertionError(f"write mode forbidden: {mode!r}")
            return real_open(file, mode, *args, **kwargs)

        with (patch("builtins.open", guard), patch("io.open", guard),
              patch("socket.socket.connect",
                    side_effect=AssertionError("network forbidden")),
              patch("subprocess.Popen", side_effect=AssertionError("launch forbidden")),
              patch("subprocess.run", side_effect=AssertionError("launch forbidden")),
              patch("os.system", side_effect=AssertionError("launch forbidden"))):
            result = cc.inspect_checkpoint_files(
                manifest_path, snapshot_path,
                {"receipt": receipt_path, "log": log_path})

        self.assertEqual(result.status, cc.STATUS_KNOWN_READONLY_COMPATIBLE)
        self.assertEqual(self.tree_state(self.base), before)
        entries = {str(path.relative_to(self.base)) for path in self.base.iterdir()}
        self.assertEqual(entries, set(before))
        opened_names = {name for name, _ in opened}
        self.assertEqual(opened_names, {str(manifest_path), str(snapshot_path),
                                        str(receipt_path), str(log_path)})
        self.assertTrue(all(mode == "rb" for _, mode in opened), opened)
        self.assertNotIn(str(decoy), opened_names)
        self.assertEqual(decoy.read_bytes(),
                         b"secret synthetic marker that must not be read back")

    def test_bytes_core_performs_no_file_io_at_all(self):
        def refuse_open(*args, **kwargs):
            raise AssertionError("unexpected file I/O in the bytes core")

        with patch("builtins.open", refuse_open), patch("io.open", refuse_open):
            result = self.inspect(self.manifest())
        self.assertEqual(result.status, cc.STATUS_KNOWN_READONLY_COMPATIBLE)

    def test_request_restoration_performs_no_io(self):
        def refuse_open(*args, **kwargs):
            raise AssertionError("restoration refusal must not touch the filesystem")

        refusal = cc.request_restoration(self.inspect(self.manifest()))
        with patch("builtins.open", refuse_open), patch("io.open", refuse_open):
            self.assertEqual(cc.request_restoration(None), refusal)


if __name__ == "__main__":
    unittest.main()
