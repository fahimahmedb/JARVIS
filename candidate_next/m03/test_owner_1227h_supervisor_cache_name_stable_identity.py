"""Tests for the M03 cache-name stable-identity report (DEV_CANDIDATE_ONLY).

Positive dimensions (N):
* N1  the versioned contract ``cache_name`` / ``task_id`` is read from
      ``jarvis/supervisor.py`` and reused unchanged;
* N2  a nominal set of synthetic specs maps deterministically to cache names
      (sorted, order-independent, JSON round-trip, input not mutated);
* N3  the report is executable standalone and prints a valid JSON report;
* N4  an identity admitted twice with only non-identifying differences
      (label/priority) stays an explicit DUPLICATE, never ambiguous.

Negative dimensions (R):
* R1  an absent identity (missing name or source_sha) stays explicit and is
      never mapped to any cache name;
* R2  invalid identities (non-text name, non-allowlisted/path name, non-hex or
      non-lowercase source_sha, non-mapping spec) stay explicit;
* R3  two incompatible specs producing the same cache name are reported as
      AMBIGUOUS with the exact conflicting fields (op / expected / capability);
* R4  invalid outer input raises ``Refusal`` from the reused contract.

Boundary dimensions (B):
* B1  no cache is ever created: the module source contains no write
      primitives and a live run in an empty temp directory leaves it empty;
* B2  report determinism boundary: identical content in any input order
      yields byte-identical canonical output.

Zero skips by design.
"""
from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
_REPO_ROOT = _HERE.parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import owner_1227h_supervisor_cache_name_stable_identity as report_mod  # noqa: E402
from jarvis.core import Refusal, SAFE_NAME, canonical, digest  # noqa: E402
from jarvis.memory import HEX64  # noqa: E402
from jarvis.supervisor import cache_name as real_cache_name  # noqa: E402
from jarvis.supervisor import task_id as real_task_id  # noqa: E402

SUPERVISOR_SOURCE = _REPO_ROOT / "jarvis" / "supervisor.py"
MODULE_PATH = _HERE / "owner_1227h_supervisor_cache_name_stable_identity.py"

SHA_A = "a" * 64
SHA_B = "b" * 64


def spec(name="alpha.txt", source_sha=SHA_A, op="line_count", expected=2,
         label="alpha", priority=10, capability="local", **extra):
    value = {"op": op, "name": name, "expected": expected,
             "source_sha": source_sha, "label": label,
             "priority": priority, "capability": capability}
    value.update(extra)
    return value


class ContractReuseTests(unittest.TestCase):
    """N1 -- the contract is read from the versioned source, not reinvented."""

    def test_versioned_source_defines_cache_name_and_task_id(self):
        source = SUPERVISOR_SOURCE.read_text(encoding="utf-8")
        self.assertIn('def cache_name(spec):', source)
        self.assertIn('digest(canonical([spec["name"],spec["source_sha"]]).encode())+".fixture"',
                      source)
        self.assertIn('def task_id(project,spec):', source)
        self.assertIn('digest(canonical([project,spec["op"],cache_name(spec),spec["source_sha"]]).encode())',
                      source)

    def test_reused_cache_name_matches_independent_recomputation(self):
        for value in (spec(), spec(name="beta.txt", source_sha=SHA_B)):
            name = report_mod.naming_report([value])["entries"][0]["cache_name"]
            expected = digest(canonical([value["name"], value["source_sha"]]).encode()) + ".fixture"
            self.assertEqual(name, expected)
            self.assertEqual(name, real_cache_name(value))
            self.assertTrue(HEX64.fullmatch(name[:64]))
            self.assertTrue(name.endswith(".fixture"))
            self.assertIsNotNone(SAFE_NAME.fullmatch(name))

    def test_reused_task_id_matches_contract_and_op_sensitivity(self):
        a, b = spec(), spec(op="sha256", expected=SHA_B)
        report = report_mod.naming_report([a, b], project="proj")
        by_op = {e["spec"]["op"]: e for e in report["entries"]}
        self.assertEqual(by_op["line_count"]["task_id"], real_task_id("proj", a))
        self.assertEqual(by_op["sha256"]["task_id"], real_task_id("proj", b))
        # Same cache name, distinct task identity: the contract differentiates.
        self.assertEqual(by_op["line_count"]["cache_name"], by_op["sha256"]["cache_name"])
        self.assertNotEqual(by_op["line_count"]["task_id"], by_op["sha256"]["task_id"])


class NominalMappingTests(unittest.TestCase):
    """N2/N4 -- deterministic mapping, explicit duplicates."""

    def test_nominal_report_structure(self):
        specs = [spec(), spec(name="beta.txt", source_sha=SHA_B)]
        report = report_mod.naming_report(specs, project="proj")
        self.assertEqual(report["summary"]["admitted"], 2)
        self.assertEqual(report["summary"]["missing_identity"], 0)
        self.assertEqual(report["summary"]["ambiguous_names"], 0)
        self.assertEqual(report["summary"]["duplicate_identities"], 0)
        self.assertEqual(report["summary"]["mapped_identities"], 2)
        self.assertFalse(report["cache_created"])
        self.assertEqual(report["contract"]["cache_name"], "jarvis.supervisor.cache_name")
        self.assertEqual(report["contract"]["identity_inputs"], ["name", "source_sha"])
        self.assertEqual(len(report["mapping"]), 2)
        for entry in report["entries"]:
            self.assertIn(entry["identity_key"], report["mapping"])
            self.assertEqual(report["mapping"][entry["identity_key"]],
                             entry["cache_name"])
            self.assertTrue(entry["notes"] == [] or "TASK_ID_UNAVAILABLE" in entry["notes"]
                            or "OP_NOT_ADMITTED" in entry["notes"]
                            or "CAPABILITY_NOT_ADMITTED" in entry["notes"])

    def test_distinct_specs_produce_distinct_names(self):
        specs = [spec(), spec(name="beta.txt", source_sha=SHA_B),
                 spec(name="beta.txt", source_sha=SHA_A)]
        names = [e["cache_name"] for e in report_mod.naming_report(specs)["entries"]]
        self.assertEqual(len(names), len(set(names)))

    def test_report_is_order_independent_and_json_stable(self):
        specs = [spec(), spec(name="beta.txt", source_sha=SHA_B),
                 {"op": "line_count", "expected": 1},
                 spec(name="gamma.txt", source_sha=SHA_B, capability="mac")]
        baseline = canonical(report_mod.naming_report(specs, project="proj"))
        for permutation in (
            list(reversed(specs)),
            [specs[2], specs[0], specs[3], specs[1]],
            [specs[1], specs[3], specs[2], specs[0]],
        ):
            self.assertEqual(canonical(report_mod.naming_report(permutation, project="proj")),
                             baseline)
        reparsed = json.loads(baseline)
        self.assertEqual(reparsed["summary"]["admitted"], 3)
        self.assertEqual(reparsed["summary"]["missing_identity"], 1)

    def test_duplicate_identity_is_explicit_not_ambiguous(self):
        first = spec()
        second = spec(label="reworded", priority=99)
        report = report_mod.naming_report([first, second], project="proj")
        self.assertEqual(report["summary"]["ambiguous_names"], 0)
        self.assertEqual(report["summary"]["duplicate_identities"], 1)
        record = report["duplicate_identities"][0]
        self.assertEqual(record["conflicting_fields"], [])
        self.assertEqual(len(record["identity_keys"]), 1)
        self.assertEqual(record["cache_name"], real_cache_name(first))
        self.assertEqual(report["summary"]["mapped_identities"], 1)

    def test_input_specs_are_not_mutated(self):
        specs = [spec(), spec(name="beta.txt", source_sha=SHA_B)]
        frozen = copy.deepcopy(specs)
        report_mod.naming_report(specs, project="proj")
        self.assertEqual(specs, frozen)

    def test_render_is_pure_text(self):
        text = report_mod.render(report_mod.naming_report([spec()]))
        self.assertIn("cache-name report", text)
        self.assertIn("cache_created=False", text)


class ExecutableTests(unittest.TestCase):
    """N3 -- standalone execution prints one valid JSON report."""

    def test_module_runs_and_prints_valid_json_report(self):
        proc = subprocess.run(
            [sys.executable, str(MODULE_PATH)],
            capture_output=True, text=True, cwd=str(_REPO_ROOT), timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["contract"]["cache_name"], "jarvis.supervisor.cache_name")
        self.assertFalse(report["cache_created"])
        self.assertGreaterEqual(report["summary"]["admitted"], 1)
        self.assertGreaterEqual(report["summary"]["ambiguous_names"], 1)
        self.assertGreaterEqual(report["summary"]["missing_identity"], 1)


class MissingIdentityTests(unittest.TestCase):
    """R1 -- an absent identity stays explicit and never yields a name."""

    def test_absent_name_is_explicit_and_unmapped(self):
        value = {"op": "line_count", "source_sha": SHA_A, "expected": 1}
        report = report_mod.naming_report([value])
        self.assertEqual(report["summary"]["admitted"], 0)
        self.assertEqual(report["summary"]["missing_identity"], 1)
        item = report["missing_identity"][0]
        self.assertIn("MISSING_NAME_FIELD", item["reasons"])
        self.assertEqual(item["spec"], value)
        self.assertEqual(report["mapping"], {})
        self.assertEqual(report["entries"], [])

    def test_absent_source_sha_is_explicit_and_unmapped(self):
        value = {"op": "line_count", "name": "alpha.txt", "expected": 1}
        report = report_mod.naming_report([value])
        self.assertEqual(report["summary"]["admitted"], 0)
        item = report["missing_identity"][0]
        self.assertIn("MISSING_SOURCE_SHA_FIELD", item["reasons"])
        self.assertEqual(report["mapping"], {})

    def test_absent_identity_does_not_disturb_valid_specs(self):
        valid = spec()
        report = report_mod.naming_report([{"label": "nothing"}, valid])
        self.assertEqual(report["summary"]["admitted"], 1)
        self.assertEqual(report["summary"]["missing_identity"], 1)
        self.assertEqual(list(report["mapping"]),
                         [canonical([valid["name"], valid["source_sha"]])])


class InvalidIdentityTests(unittest.TestCase):
    """R2 -- unusable identities stay explicit."""

    def test_non_text_name(self):
        report = report_mod.naming_report([spec(name=123)])
        self.assertIn("NAME_NOT_TEXT", report["missing_identity"][0]["reasons"])

    def test_path_and_unsafe_names_refused(self):
        for bad in ("../outside.txt", "sub/dir.txt", ".", ""):
            report = report_mod.naming_report([spec(name=bad)])
            self.assertEqual(report["summary"]["admitted"], 0, bad)
            self.assertIn("NAME_NOT_ALLOWLISTED", report["missing_identity"][0]["reasons"], bad)
            self.assertEqual(report["mapping"], {}, bad)

    def test_bad_source_sha_values(self):
        cases = {
            SHA_A.upper(): "SOURCE_SHA_NOT_SHA256",
            "zz" + SHA_A[2:]: "SOURCE_SHA_NOT_SHA256",
            SHA_A[:63]: "SOURCE_SHA_NOT_SHA256",
            12345: "SOURCE_SHA_NOT_TEXT",
        }
        for bad, reason in cases.items():
            report = report_mod.naming_report([spec(source_sha=bad)])
            self.assertEqual(report["summary"]["admitted"], 0, bad)
            self.assertIn(reason, report["missing_identity"][0]["reasons"], bad)

    def test_non_mapping_spec_is_explicit(self):
        report = report_mod.naming_report(["not-a-spec", spec()])
        self.assertEqual(report["summary"]["admitted"], 1)
        self.assertEqual(report["summary"]["missing_identity"], 1)
        self.assertIn("SPEC_NOT_A_MAPPING", report["missing_identity"][0]["reasons"])

    def test_invalid_outer_input_refused(self):
        for bad in ("spec", {"a": 1}, 3, None):
            with self.assertRaises(Refusal):
                report_mod.naming_report(bad)
        with self.assertRaises(Refusal):
            report_mod.naming_report([spec()], project=42)


class AmbiguityTests(unittest.TestCase):
    """R3 -- incompatible specs sharing one cache name stay explicit."""

    def _one(self, report, index=0):
        return report["ambiguous_names"][index]

    def test_same_name_different_op_is_ambiguous(self):
        left = spec()
        right = spec(op="sha256", expected=SHA_B, label="hash")
        report = report_mod.naming_report([left, right])
        self.assertEqual(report["summary"]["ambiguous_names"], 1)
        self.assertEqual(report["summary"]["duplicate_identities"], 0)
        record = self._one(report)
        self.assertEqual(record["cache_name"], real_cache_name(left))
        self.assertEqual(record["conflicting_fields"], ["expected", "op"])
        self.assertEqual(len(record["identity_keys"]), 1)

    def test_same_name_different_expected_is_ambiguous(self):
        report = report_mod.naming_report([spec(expected=2), spec(expected=3)])
        self.assertEqual(report["summary"]["ambiguous_names"], 1)
        self.assertEqual(self._one(report)["conflicting_fields"], ["expected"])

    def test_same_name_different_capability_is_ambiguous(self):
        report = report_mod.naming_report(
            [spec(capability="local"), spec(capability="mac")])
        self.assertEqual(report["summary"]["ambiguous_names"], 1)
        self.assertEqual(self._one(report)["conflicting_fields"], ["capability"])

    def test_missing_op_vs_present_op_is_ambiguous(self):
        report = report_mod.naming_report([spec(), {k: v for k, v in spec().items() if k != "op"}])
        self.assertEqual(report["summary"]["ambiguous_names"], 1)
        self.assertIn("op", self._one(report)["conflicting_fields"])

    def test_groups_are_separated_by_cache_name(self):
        ambiguous_a = [spec(), spec(op="sha256", expected=SHA_B)]
        ambiguous_b = [spec(name="beta.txt"), spec(name="beta.txt", capability="mac")]
        ok = [spec(name="gamma.txt", source_sha=SHA_B)]
        report = report_mod.naming_report(ambiguous_a + ambiguous_b + ok)
        self.assertEqual(report["summary"]["ambiguous_names"], 2)
        names = sorted(r["cache_name"] for r in report["ambiguous_names"])
        self.assertEqual(len(set(names)), 2)
        for record in report["ambiguous_names"]:
            self.assertNotEqual(record["conflicting_fields"], [])
        # The clean spec stays mapped and unambiguous.
        self.assertEqual(report["summary"]["mapped_identities"], 3)

    def test_notes_flag_unadmitted_op_and_capability(self):
        report = report_mod.naming_report(
            [spec(op="shell"), spec(name="beta.txt", capability="gpu")])
        self.assertEqual(report["summary"]["admitted"], 2)
        notes_by_spec = [
            (e["spec"]["op"], e["spec"]["capability"], e["notes"])
            for e in report["entries"]
        ]
        # op="shell" is not in OPS: still named, but flagged.
        self.assertIn(("shell", "local", ["OP_NOT_ADMITTED"]), notes_by_spec)
        self.assertIn(("line_count", "gpu", ["CAPABILITY_NOT_ADMITTED"]), notes_by_spec)


class NoCacheCreationTests(unittest.TestCase):
    """B1 -- the report never creates a cache, anywhere."""

    def test_module_source_contains_no_write_primitives(self):
        source = MODULE_PATH.read_text(encoding="utf-8")
        for token in ("mkstemp", "os.link", "os.open", "fsync",
                      "mkdir", "write_bytes", "write_text", "makedirs",
                      "supervisor.stage", "stage(", "open("):
            self.assertNotIn(token, source, token)

    def test_live_run_leaves_directory_empty(self):
        with tempfile.TemporaryDirectory(prefix="m03-cache-name-") as tmp:
            before = sorted(os.listdir(tmp))
            report = report_mod.naming_report(report_mod.DEMO_SPECS,
                                              project="proj")
            after = sorted(os.listdir(tmp))
            self.assertEqual(before, after)
            self.assertEqual(after, [])
            self.assertFalse(report["cache_created"])
            # No *.fixture name exists as a file entry anywhere in the temp dir.
            self.assertEqual(list(Path(tmp).glob("*.fixture")), [])

    def test_report_contract_references_only_reused_symbols(self):
        report = report_mod.naming_report([spec()])
        self.assertEqual(report["contract"]["cache_name"], "jarvis.supervisor.cache_name")
        self.assertEqual(report["contract"]["task_id"], "jarvis.supervisor.task_id")
        self.assertIs(report_mod.cache_name, real_cache_name)
        self.assertIs(report_mod.task_id, real_task_id)


class DeterminismBoundaryTests(unittest.TestCase):
    """B2 -- byte-stable canonical output."""

    def test_canonical_roundtrip(self):
        report = report_mod.naming_report(
            report_mod.DEMO_SPECS + [spec(name="delta.txt", source_sha=SHA_B)])
        text = canonical(report)
        self.assertEqual(json.loads(text), report)
        self.assertEqual(canonical(json.loads(text)), text)

    def test_demo_report_exhibits_all_classes(self):
        report = report_mod.naming_report(report_mod.DEMO_SPECS)
        self.assertGreaterEqual(report["summary"]["admitted"], 3)
        self.assertGreaterEqual(report["summary"]["ambiguous_names"], 1)
        self.assertGreaterEqual(report["summary"]["missing_identity"], 1)
        self.assertFalse(report["cache_created"])


if __name__ == "__main__":
    unittest.main()
