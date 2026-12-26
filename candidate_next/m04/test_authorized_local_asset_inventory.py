"""Component tests for the read-only authorized local asset inventory (DEV).

Real synthetic regular files in a temporary sandbox root, exact SHA checks,
partial supply and missing files, current rights, and every refusal class.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import authorized_local_asset_inventory as alai  # noqa: E402

ROOT_ID = "sandbox-b144"
MARKER = "PRIVATE-SYNTHETIC-MARKER-7f3a"


class InventoryHarness(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="b144-assets-")
        self.sandbox = Path(self.temp.name) / "assets"
        self.sandbox.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def put(self, relative, data, mode=0o644):
        path = self.sandbox / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.chmod(path, mode)
        return path

    def descriptor(self, relative, data=b"synthetic fixture body\n", **overrides):
        asset_id = overrides.pop("asset_id", relative.replace("/", "__"))
        record = {
            "asset_id": asset_id,
            "path": relative,
            "root": ROOT_ID,
            "source": f"synthetic://{relative}",
            "revision": "rev-1",
            "coverage": ["fixture", "B79-D2"],
            "sha256": hashlib.sha256(data).hexdigest(),
            "size": len(data),
            "authorization": f"auth-{asset_id}",
            "data_class": "synthetic",
        }
        record.update(overrides)
        return record

    def build(self, descriptors, **kwargs):
        return alai.build_inventory(self.sandbox, ROOT_ID, descriptors, **kwargs)

    def refusal(self, descriptors, code, **kwargs):
        with self.assertRaises(alai.Refusal) as caught:
            self.build(descriptors, **kwargs)
        self.assertEqual(caught.exception.code, code)
        return caught.exception


class RealFileInventoryTests(InventoryHarness):
    def test_real_synthetic_regular_files_report_identity_and_rights(self):
        alpha = self.put("alpha.txt", b"alpha\nbeta\n")
        nested = self.put("sub/beta.txt", b"one\n", mode=0o600)
        inventory = self.build([
            self.descriptor("sub/beta.txt", b"one\n"),
            self.descriptor("alpha.txt", b"alpha\nbeta\n"),
        ])
        self.assertEqual(alai.KIND, inventory["kind"])
        self.assertEqual(alai.SCHEMA, inventory["schema"])
        self.assertEqual(ROOT_ID, inventory["root_id"])
        self.assertEqual(2, inventory["asset_count"])
        # Stable ordering by path, whatever the supply order.
        self.assertEqual(["alpha.txt", "sub/beta.txt"],
                         [entry["path"] for entry in inventory["assets"]])
        first, second = inventory["assets"]
        self.assertEqual(hashlib.sha256(b"alpha\nbeta\n").hexdigest(), first["sha256"])
        self.assertEqual(len(b"alpha\nbeta\n"), first["size"])
        self.assertEqual("synthetic://alpha.txt", first["source"])
        self.assertEqual("rev-1", first["revision"])
        self.assertEqual(["fixture", "B79-D2"], first["coverage"])
        self.assertEqual({"mode": "0o0644", "mode_int": 0o644, "user_readable": True,
                          "user_writable": True, "user_executable": False}, first["rights"])
        self.assertEqual({"mode": "0o0600", "mode_int": 0o600, "user_readable": True,
                          "user_writable": True, "user_executable": False}, second["rights"])
        self.assertEqual(alpha.stat().st_size, first["size"])
        self.assertEqual(stat.S_IMODE(nested.stat().st_mode), second["rights"]["mode_int"])

    def test_inventory_is_deterministic_for_identical_state(self):
        self.put("alpha.txt", b"alpha\nbeta\n")
        descriptors = [self.descriptor("alpha.txt", b"alpha\nbeta\n")]
        once = self.build(descriptors)
        twice = self.build(descriptors)
        self.assertEqual(alai.serialize(once), alai.serialize(twice))
        self.assertEqual(once["identity_digest"], twice["identity_digest"])
        self.assertEqual(once["inventory_digest"], twice["inventory_digest"])
        self.assertEqual(json.loads(alai.serialize(once)), once)

    def test_output_is_a_source_inventory_not_a_packet(self):
        self.put("alpha.txt", b"alpha\n")
        inventory = self.build([self.descriptor("alpha.txt", b"alpha\n")])
        self.assertEqual(set(alai.INVENTORY_FIELDS), set(inventory))
        self.assertEqual(set(alai.ASSET_FIELDS), set(inventory["assets"][0]))
        self.assertEqual(set(alai.IDENTITY_FIELDS),
                         set(inventory["assets"][0]) - {"rights"})
        self.assertEqual("source_inventory", inventory["kind"])
        self.assertTrue(inventory["schema"].endswith("/1"))
        # Consumable by the B79/D2 native loader: no document packet payload.
        text = alai.serialize(inventory)
        for packetish in ("sections", "body", "paragraphs", "packet", "proposal"):
            self.assertNotIn(f'"{packetish}"', text)

    def test_no_private_data_or_content_in_the_output(self):
        data = f"{MARKER}\nonly this line\n".encode()
        self.put("alpha.txt", data)
        inventory = self.build([self.descriptor("alpha.txt", data)])
        text = alai.serialize(inventory)
        self.assertNotIn(MARKER, text)
        self.assertNotIn("only this line", text)
        self.assertEqual(hashlib.sha256(data).hexdigest(), inventory["assets"][0]["sha256"])


class ExplicitSupplyOnlyTests(InventoryHarness):
    def test_partial_supply_is_never_completed_by_an_automatic_scan(self):
        self.put("listed.txt", b"listed\n")
        self.put("unlisted.txt", b"unlisted\n")
        self.put("hidden_dir/inner.txt", b"inner\n")
        inventory = self.build([self.descriptor("listed.txt", b"listed\n")])
        self.assertEqual(1, inventory["asset_count"])
        self.assertEqual(["listed.txt"], [entry["path"] for entry in inventory["assets"]])
        self.assertNotIn("unlisted", alai.serialize(inventory))
        self.assertNotIn("inner", alai.serialize(inventory))

    def test_empty_explicit_supply_yields_empty_inventory_without_scanning(self):
        self.put("present.txt", b"present\n")
        inventory = self.build([])
        self.assertEqual([], inventory["assets"])
        self.assertEqual(0, inventory["asset_count"])

    def test_scan_descriptors_are_refused(self):
        self.put("bundle/inner.txt", b"inner\n")
        self.refusal([self.descriptor("bundle/inner.txt", b"inner\n", path="bundle")],
                     "SCAN_REFUSED")
        self.refusal([self.descriptor("report/*.txt", b"", asset_id="report_glob")],
                     "SCAN_REFUSED")
        self.refusal([self.descriptor("bundle", b"")], "SCAN_REFUSED")

    def test_missing_file_is_refused_and_no_inventory_is_produced(self):
        self.put("good.txt", b"good\n")
        descriptors = [self.descriptor("good.txt", b"good\n"),
                       self.descriptor("gone.txt", b"gone\n")]
        self.refusal(descriptors, "MISSING")


class IdentityTests(InventoryHarness):
    def test_exact_sha_is_enforced_not_the_proposal(self):
        data = b"exact body\n"
        self.put("alpha.txt", data)
        wrong = self.descriptor("alpha.txt", data, sha256="0" * 64)
        self.refusal([wrong], "IDENTITY_MISMATCH")
        right = self.descriptor("alpha.txt", data)
        self.assertEqual(hashlib.sha256(data).hexdigest(), right["sha256"])
        self.build([right])

    def test_same_size_drift_is_refused(self):
        self.put("alpha.txt", b"aaaa\n")
        stale = self.descriptor("alpha.txt", b"aaaa\n")
        self.put("alpha.txt", b"bbbb\n")
        self.refusal([stale], "IDENTITY_MISMATCH")

    def test_size_mismatch_is_refused(self):
        data = b"alpha\nbeta\n"
        self.put("alpha.txt", data)
        self.refusal([self.descriptor("alpha.txt", data, size=len(data) + 1)],
                     "IDENTITY_MISMATCH")

    def test_unmatched_root_is_refused(self):
        self.put("alpha.txt", b"alpha\n")
        self.refusal([self.descriptor("alpha.txt", b"alpha\n", root="sandbox-other")],
                     "ROOT_MISMATCH")
        with self.assertRaises(alai.Refusal) as caught:
            alai.build_inventory(self.sandbox / "absent", ROOT_ID,
                                 [self.descriptor("alpha.txt", b"alpha\n")])
        self.assertEqual("ROOT_MISMATCH", caught.exception.code)

    def test_revoked_authorization_is_refused(self):
        self.put("alpha.txt", b"alpha\n")
        admitted = self.descriptor("alpha.txt", b"alpha\n", authorization="auth-1")
        self.build([admitted])
        self.refusal([admitted], "REVOKED", revoked=["auth-1"])


class RightsTests(InventoryHarness):
    def test_current_rights_are_reported_and_tracked(self):
        data = b"alpha\n"
        self.put("alpha.txt", data, mode=0o644)
        descriptor = self.descriptor("alpha.txt", data)
        first = self.build([descriptor])
        self.assertEqual("0o0644", first["assets"][0]["rights"]["mode"])
        os.chmod(self.sandbox / "alpha.txt", 0o600)
        second = self.build([descriptor])
        self.assertEqual("0o0600", second["assets"][0]["rights"]["mode"])
        self.assertEqual({"mode": "0o0600", "mode_int": 0o600, "user_readable": True,
                          "user_writable": True, "user_executable": False},
                         second["assets"][0]["rights"])
        # Rights are current state: identity stays stable, the full snapshot does not.
        self.assertEqual(first["identity_digest"], second["identity_digest"])
        self.assertNotEqual(first["inventory_digest"], second["inventory_digest"])

    def test_declared_current_rights_are_enforced(self):
        data = b"alpha\n"
        self.put("alpha.txt", data, mode=0o600)
        self.build([self.descriptor("alpha.txt", data, rights="0o0600")])
        self.build([self.descriptor("alpha.txt", data, rights=0o600)])
        self.refusal([self.descriptor("alpha.txt", data, rights="0o0644")], "RIGHTS_MISMATCH")


class ConfinementTests(InventoryHarness):
    def test_symlinked_files_and_components_are_refused(self):
        outside = Path(self.temp.name) / "outside.txt"
        outside.write_bytes(b"outside\n")
        self.put("real.txt", b"real\n")
        (self.sandbox / "link.txt").symlink_to(self.sandbox / "real.txt")
        (self.sandbox / "away.txt").symlink_to(outside)
        self.put("sub/inner.txt", b"inner\n")
        (self.sandbox / "alias").symlink_to(self.sandbox / "sub")
        self.refusal([self.descriptor("link.txt", b"real\n")], "SYMLINK_REFUSED")
        self.refusal([self.descriptor("away.txt", b"outside\n")], "SYMLINK_REFUSED")
        self.refusal([self.descriptor("alias/inner.txt", b"inner\n")], "SYMLINK_REFUSED")

    def test_outside_traversal_is_refused(self):
        outside = Path(self.temp.name) / "outside.txt"
        data = b"outside\n"
        outside.write_bytes(data)
        self.refusal([self.descriptor("../outside.txt", data)], "OUTSIDE_ROOT")
        self.refusal([self.descriptor(str(outside), data, asset_id="outside_absolute")],
                     "OUTSIDE_ROOT")
        self.refusal([self.descriptor("sub/../../outside.txt", data)], "OUTSIDE_ROOT")

    def test_non_regular_files_are_refused_without_hanging(self):
        os.mkfifo(self.sandbox / "fifo")
        self.refusal([self.descriptor("fifo", b"")], "NOT_REGULAR")

    def test_private_or_real_data_class_is_refused(self):
        self.put("alpha.txt", b"alpha\n")
        self.refusal([self.descriptor("alpha.txt", b"alpha\n", data_class="private")],
                     "PRIVATE_DATA")
        self.refusal([self.descriptor("alpha.txt", b"alpha\n", data_class="production")],
                     "PRIVATE_DATA")
        self.refusal([self.descriptor("alpha.txt", b"alpha\n", data_class="real")],
                     "PRIVATE_DATA")

    def test_ambiguous_identities_are_refused(self):
        self.put("alpha.txt", b"alpha\n")
        self.put("beta.txt", b"beta\n")
        self.refusal([self.descriptor("alpha.txt", b"alpha\n", asset_id="same"),
                      self.descriptor("beta.txt", b"beta\n", asset_id="same")],
                     "AMBIGUOUS")
        self.refusal([self.descriptor("alpha.txt", b"alpha\n", asset_id="one"),
                      self.descriptor("alpha.txt", b"alpha\n", asset_id="two")],
                     "AMBIGUOUS")

    def test_partial_or_inconsistent_descriptors_are_refused(self):
        self.put("alpha.txt", b"alpha\n")
        partial = self.descriptor("alpha.txt", b"alpha\n")
        del partial["revision"]
        self.refusal([partial], "INVALID_DESCRIPTOR")
        unknown = self.descriptor("alpha.txt", b"alpha\n", note="extra")
        self.refusal([unknown], "INVALID_DESCRIPTOR")
        self.refusal([self.descriptor("alpha.txt", b"alpha\n", sha256="abc")],
                     "INVALID_DESCRIPTOR")
        self.refusal([self.descriptor("alpha.txt", b"alpha\n", size=True)],
                     "INVALID_DESCRIPTOR")
        self.refusal([self.descriptor("alpha.txt", b"alpha\n", coverage=[])],
                     "INVALID_DESCRIPTOR")
        self.refusal([self.descriptor("alpha.txt", b"alpha\n", asset_id="a/b")],
                     "INVALID_DESCRIPTOR")
        self.refusal([self.descriptor("alpha.txt", b"alpha\n", path="./alpha.txt")],
                     "INVALID_DESCRIPTOR")

    def test_inventory_is_read_only(self):
        data = b"alpha\n"
        self.put("alpha.txt", data, mode=0o644)
        before_listing = sorted(path.name for path in self.sandbox.iterdir())
        before = (self.sandbox / "alpha.txt").stat()
        self.build([self.descriptor("alpha.txt", data)])
        self.refusal([self.descriptor("alpha.txt", data, sha256="0" * 64)], "IDENTITY_MISMATCH")
        after = (self.sandbox / "alpha.txt").stat()
        self.assertEqual(before_listing, sorted(path.name for path in self.sandbox.iterdir()))
        self.assertEqual(data, (self.sandbox / "alpha.txt").read_bytes())
        self.assertEqual((before.st_size, before.st_mtime_ns, before.st_mode),
                         (after.st_size, after.st_mtime_ns, after.st_mode))


if __name__ == "__main__":
    unittest.main()
