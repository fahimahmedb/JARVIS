#!/usr/bin/env python3
"""Tests OWNER-20261227-G — inventory digest consistency (M06, DEV candidat).

Positifs : inventaire nominal coherent avec la source versionnee, identite
posix, taille et empreinte conservees.  Negatifs : suppression, ajout et
changements de contenu rapportes explicitement ; identites/digests invalides
refuses.  Uniquement des arbres synthetiques temporaires ; aucun snapshot
reel, aucun reseau.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import owner_1227g_snapshot_fixture_inventory_digest_consistency as cand  # noqa: E402

ROOT = HERE.parents[1]
VERSIONED = ROOT / "tools" / "m06_f24_snapshot_dev.py"

SPEC = dict(cand.SPEC)


class InventoryFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="m06-1227g-test-")
        self.base = Path(self.temp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        for rel, data in SPEC.items():
            dest = self.home / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        self.expected = cand.expected_from_spec(SPEC)

    def tearDown(self):
        self.temp.cleanup()

    def fresh(self, name="observed"):
        tree = self.base / name
        shutil.copytree(self.home, tree)
        return tree

    def versioned_inventory(self):
        self.assertTrue(VERSIONED.is_file(),
                        "versioned source required: " + str(VERSIONED))
        return cand.load_versioned_inventory(VERSIONED)


class PositiveConsistencyTests(InventoryFixture):
    def test_inventory_matches_versioned_source_on_same_tree(self):
        tree = self.fresh()
        versioned = self.versioned_inventory()
        self.assertEqual(cand.inventory(tree), versioned(tree))
        # Digest parity extended vs digest-only form.
        self.assertEqual({k: v["sha256"] for k, v in cand.entries(tree).items()},
                         cand.inventory(tree))

    def test_inventory_excludes_directories_only(self):
        tree = self.fresh()
        (tree / "empty_dir").mkdir()
        inv = cand.inventory(tree)
        self.assertEqual(set(inv), set(SPEC))
        self.assertNotIn("empty_dir", inv)
        self.assertNotIn("kanban/boards/a", inv)

    def test_nominal_compare_consistent(self):
        tree = self.fresh()
        report = cand.compare(self.expected, cand.entries(tree))
        self.assertTrue(report["consistent"])
        self.assertEqual(report["added"], [])
        self.assertEqual(report["removed"], [])
        self.assertEqual(report["changed"], [])
        self.assertEqual(sorted(report["unchanged"]), sorted(SPEC))
        self.assertEqual(report["counts"]["unchanged"], len(SPEC))

    def test_relative_posix_identity_preserved(self):
        tree = self.fresh()
        for path in cand.entries(tree):
            self.assertFalse(path.startswith("/"))
            self.assertNotIn("\\", path)
            self.assertNotIn("..", path.split("/"))
            self.assertNotIn(".", path.split("/"))
        self.assertIn("kanban/boards/a/metadata.json", cand.entries(tree))

    def test_entry_preserves_size_and_digest_per_file(self):
        tree = self.fresh()
        for rel, data in SPEC.items():
            entry = cand.entries(tree)[rel]
            self.assertEqual(entry["path"], rel)
            self.assertEqual(entry["size"], len(data))
            self.assertEqual(entry["sha256"],
                             hashlib.sha256(data).hexdigest())

    def test_identical_content_two_paths_stay_distinct(self):
        (self.home / "dup2.json").write_bytes(SPEC["cron/jobs.json"])
        tree = self.fresh()
        entries = cand.entries(tree)
        self.assertIn("cron/jobs.json", entries)
        self.assertIn("dup2.json", entries)
        self.assertEqual(entries["cron/jobs.json"]["sha256"],
                         entries["dup2.json"]["sha256"])
        report = cand.compare(cand.expected_from_spec(
            {**SPEC, "dup2.json": SPEC["cron/jobs.json"]}), entries)
        self.assertTrue(report["consistent"])

    def test_manifest_wrapper_and_entry_list_forms_supported(self):
        tree = self.fresh()
        observed = cand.entries(tree)
        wrapped = {"files": {k: v["sha256"] for k, v in observed.items()}}
        self.assertTrue(cand.compare(self.expected, wrapped)["consistent"])
        as_list = list(observed.values())
        self.assertTrue(cand.compare(self.expected, as_list)["consistent"])


class NegativeDetectionTests(InventoryFixture):
    def test_deletion_explicitly_reported(self):
        tree = self.fresh()
        (tree / "kanban/boards/b/metadata.json").unlink()
        report = cand.compare(self.expected, cand.entries(tree))
        self.assertFalse(report["consistent"])
        self.assertEqual([e["path"] for e in report["removed"]],
                         ["kanban/boards/b/metadata.json"])
        self.assertEqual(report["removed"][0]["size"],
                         len(SPEC["kanban/boards/b/metadata.json"]))
        self.assertEqual(report["added"], [])
        self.assertEqual(report["changed"], [])
        self.assertEqual(report["counts"]["removed"], 1)
        self.assertEqual(report["counts"]["unchanged"], len(SPEC) - 1)

    def test_addition_explicitly_reported(self):
        tree = self.fresh()
        payload = b"synthetic unlisted marker\n"
        (tree / "auth.json").write_bytes(payload)
        report = cand.compare(self.expected, cand.entries(tree))
        self.assertFalse(report["consistent"])
        self.assertEqual([e["path"] for e in report["added"]], ["auth.json"])
        self.assertEqual(report["added"][0]["size"], len(payload))
        self.assertEqual(report["added"][0]["sha256"],
                         hashlib.sha256(payload).hexdigest())
        self.assertEqual(report["removed"], [])
        self.assertEqual(report["changed"], [])

    def test_content_change_same_length_reported(self):
        tree = self.fresh()
        original = SPEC["kanban/boards/a/metadata.json"]
        mutated = b'{"board":"Z"}\n'
        self.assertEqual(len(original), len(mutated))
        (tree / "kanban/boards/a/metadata.json").write_bytes(mutated)
        report = cand.compare(self.expected, cand.entries(tree))
        self.assertFalse(report["consistent"])
        self.assertEqual(len(report["changed"]), 1)
        hit = report["changed"][0]
        self.assertEqual(hit["path"], "kanban/boards/a/metadata.json")
        self.assertEqual(hit["expected"]["size"], len(original))
        self.assertEqual(hit["observed"]["size"], len(mutated))
        self.assertEqual(hit["expected"]["sha256"],
                         hashlib.sha256(original).hexdigest())
        self.assertEqual(hit["observed"]["sha256"],
                         hashlib.sha256(mutated).hexdigest())
        self.assertNotEqual(hit["expected"]["sha256"], hit["observed"]["sha256"])
        self.assertEqual(report["added"], [])
        self.assertEqual(report["removed"], [])

    def test_content_change_with_length_change_reported(self):
        tree = self.fresh()
        (tree / "config.yaml").write_bytes(SPEC["config.yaml"] + b"extra\n")
        report = cand.compare(self.expected, cand.entries(tree))
        self.assertFalse(report["consistent"])
        self.assertEqual(len(report["changed"]), 1)
        hit = report["changed"][0]
        self.assertEqual(hit["path"], "config.yaml")
        self.assertEqual(hit["observed"]["size"], hit["expected"]["size"] + 6)
        self.assertNotEqual(hit["expected"]["sha256"], hit["observed"]["sha256"])

    def test_combined_mutations_each_reported(self):
        tree = self.fresh()
        (tree / "kanban/boards/b/metadata.json").unlink()
        (tree / "extra.log").write_bytes(b"synthetic log\n")
        (tree / "cron/jobs.json").write_bytes(b'{"jobs":["x"]}\n')
        report = cand.compare(self.expected, cand.entries(tree))
        self.assertFalse(report["consistent"])
        self.assertEqual([e["path"] for e in report["removed"]],
                         ["kanban/boards/b/metadata.json"])
        self.assertEqual([e["path"] for e in report["added"]], ["extra.log"])
        self.assertEqual([c["path"] for c in report["changed"]],
                         ["cron/jobs.json"])
        self.assertEqual(sorted(report["unchanged"]), ["config.yaml",
                                                       "kanban/boards/a/metadata.json"])
        self.assertEqual(report["counts"]["added"], 1)
        self.assertEqual(report["counts"]["removed"], 1)
        self.assertEqual(report["counts"]["changed"], 1)

    def test_digest_only_versioned_form_detects_all_deltas(self):
        # Forme de la source versionnee : {rel: sha256} sans taille.
        observed = cand.inventory(self.fresh())
        expected = {rel: hashlib.sha256(data).hexdigest()
                    for rel, data in SPEC.items()}
        self.assertTrue(cand.compare(expected, observed)["consistent"])
        observed.pop("config.yaml")                        # suppression
        observed["new.txt"] = hashlib.sha256(b"new\n").hexdigest()  # ajout
        observed["cron/jobs.json"] = hashlib.sha256(b"tampered\n").hexdigest()
        report = cand.compare(expected, observed)
        self.assertFalse(report["consistent"])
        self.assertEqual([e["path"] for e in report["removed"]], ["config.yaml"])
        self.assertEqual([e["path"] for e in report["added"]], ["new.txt"])
        self.assertEqual([c["path"] for c in report["changed"]],
                         ["cron/jobs.json"])
        self.assertIsNone(report["added"][0]["size"])
        self.assertIsNone(report["changed"][0]["expected"]["size"])

    def test_absolute_path_identity_refused(self):
        with self.assertRaises(ValueError):
            cand.compare({"/etc/passwd": "a" * 64}, {})

    def test_traversal_path_identity_refused(self):
        for bad in ("../escape.txt", "a/../b.txt", "./rel.txt", "a//b.txt",
                    "dir/", "", "back\\slash.txt"):
            with self.assertRaises(ValueError):
                cand.compare({bad: "a" * 64}, {})

    def test_malformed_digest_refused(self):
        for bad in ("not-a-digest", "a" * 63, "a" * 65, "z" * 64, 123, None):
            with self.assertRaises(ValueError):
                cand.compare({"f.txt": bad}, {})

    def test_invalid_size_refused(self):
        with self.assertRaises(ValueError):
            cand.compare({"f.txt": {"sha256": "a" * 64, "size": -1}}, {})
        with self.assertRaises(ValueError):
            cand.compare({"f.txt": {"sha256": "a" * 64, "size": "10"}}, {})

    def test_non_inventory_types_refused(self):
        for bad in (None, 42, "f.txt", {"f.txt": {"no_digest": True}},
                    [{"sha256": "a" * 64}]):
            with self.assertRaises(ValueError):
                cand.compare(bad, {})


class ExecutableCandidateTests(unittest.TestCase):
    def test_cli_end_to_end_synthetic(self):
        cmd = [sys.executable,
               str(HERE / "owner_1227g_snapshot_fixture_inventory_digest_consistency.py"),
               "--source", str(VERSIONED)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        lines = [json.loads(line) for line in proc.stdout.splitlines()
                 if line.strip().startswith("{")]
        scenarios = {line["scenario"]: line for line in lines
                     if "scenario" in line}
        expected = {"nominal_consistent", "deletion_reported",
                    "addition_reported", "content_change_same_length_reported",
                    "content_change_length_reported",
                    "versioned_digest_agreement"}
        self.assertEqual(set(scenarios), expected)
        for name, line in scenarios.items():
            self.assertTrue(line["ok"], name)
        summary = [line for line in lines if "SUMMARY" in line]
        self.assertEqual(len(summary), 1)
        self.assertEqual(summary[0]["SUMMARY"]["passed"],
                         summary[0]["SUMMARY"]["total"])

    def test_run_scenarios_all_pass(self):
        self.assertTrue(VERSIONED.is_file(),
                        "versioned source required: " + str(VERSIONED))
        checks = cand.run_scenarios(VERSIONED)
        self.assertGreaterEqual(len(checks), 5)
        for check in checks:
            self.assertTrue(check["ok"], check["scenario"])


if __name__ == "__main__":
    unittest.main()
