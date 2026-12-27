"""Tests for V27-M01 adversarial provenance and abstention matrix (PRODUCT:F01).

Dimensions (nominal, boundary, negative, adversarial; ZERO skipped tests):

* Nominal    -- a known SHA/profile/identity/right/provenance resolves to the
                same role contract and source deterministically; the local
                matrix binds ``matrix_sha256`` over canonical rows.
* Boundary   -- duplicate identical canon copies collapse, ordering of copies
                and cases is irrelevant, identities/rights normalize.
* Negative   -- unknown revision/profile/identity/right/provenance abstain with
                BLOCK/PARK and cause; cross-profile and concurrent canon copies
                are never accepted; unknown provenance is never silent absence.
* Adversarial-- malformed canon/cases fail closed with typed reasons, tampered
                hashes are rejected, non-string inputs abstain without crash.
"""
from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import release_inventory as ri  # noqa: E402
import v27_f01_adversarial_provenance_matrix as pm  # noqa: E402

SHA_A = "a" * 40
SHA_B = "b" * 40
PROFILE_ARM = "oracle-arm"
PROFILE_WORKER = "worker-01"
SOURCE_A = "canon://oracle-arm/roles/M01.md"
PROV_A = "receipt:1111111111111111"
RIGHT_READ = "read-owned"
RIGHT_WRITE = "write-owned"


def _copy(**overrides):
    base = {
        "sha": SHA_A,
        "profile": PROFILE_ARM,
        "source": SOURCE_A,
        "provenance": PROV_A,
        "role_contract": {
            "role": "M01",
            "identities": ["M01"],
            "rights": [RIGHT_WRITE, RIGHT_READ],
            "contract_version": "1",
        },
    }
    base.update(overrides)
    return base


def _case(case_id="c1", **overrides):
    base = {
        "case_id": case_id,
        "sha": SHA_A,
        "profile": PROFILE_ARM,
        "identity": "M01",
        "right": RIGHT_READ,
        "provenance": PROV_A,
    }
    base.update(overrides)
    return base


def _canon():
    return [
        _copy(),
        _copy(
            sha=SHA_B,
            profile=PROFILE_WORKER,
            source="canon://worker-01/roles/M02.md",
            provenance="receipt:2222222222222222",
            role_contract={
                "role": "M02",
                "identities": ["M02"],
                "rights": ["read-owned"],
                "contract_version": "1",
            },
        ),
    ]


class NominalResolutionTests(unittest.TestCase):
    def test_known_sha_resolves_same_role_contract_and_source(self):
        first = pm.resolve_provenance(
            SHA_A, PROFILE_ARM, "M01", RIGHT_READ, PROV_A, _canon()
        )
        second = pm.resolve_provenance(
            SHA_A, PROFILE_ARM, "M01", RIGHT_READ, PROV_A, list(reversed(_canon()))
        )
        self.assertEqual(first["verdict"], pm.VERDICT_PASS)
        self.assertIsNone(first["cause"])
        self.assertEqual(first["role_contract"], second["role_contract"])
        self.assertEqual(first["role_contract_sha256"], second["role_contract_sha256"])
        self.assertEqual(first["source"], SOURCE_A)
        self.assertEqual(first["source_sha256"], second["source_sha256"])
        self.assertEqual(first["provenance"], PROV_A)
        self.assertEqual(first["canon_copy_sha256"], second["canon_copy_sha256"])
        self.assertEqual(first["role_contract"]["role"], "M01")

    def test_role_contract_hash_is_canonical_sha256(self):
        result = pm.resolve_provenance(
            SHA_A, PROFILE_ARM, "M01", RIGHT_WRITE, PROV_A, _canon()
        )
        expected_contract = {
            "role": "M01",
            "identities": ["M01"],
            "rights": sorted([RIGHT_READ, RIGHT_WRITE]),
            "contract_version": "1",
        }
        expected = ri.digest(ri.canonical(expected_contract).encode("utf-8"))
        self.assertEqual(result["role_contract_sha256"], expected)

    def test_same_sha_yields_same_source_across_identical_copies(self):
        canon = [_copy(), _copy()]
        result = pm.resolve_provenance(
            SHA_A, PROFILE_ARM, "M01", RIGHT_READ, PROV_A, canon
        )
        self.assertEqual(result["verdict"], pm.VERDICT_PASS)
        self.assertEqual(result["source"], SOURCE_A)

    def test_matrix_binds_deterministic_rows_and_sha(self):
        report = pm.build_matrix(_canon(), [_case("c2", sha=SHA_B, profile=PROFILE_WORKER,
                                                  identity="M02", right=RIGHT_READ,
                                                  provenance="receipt:2222222222222222"),
                                            _case("c1")])
        self.assertEqual(report["schema"], pm.SCHEMA)
        self.assertEqual(report["source_refs"], ["PRODUCT:F01"])
        self.assertEqual(report["case_count"], 2)
        self.assertEqual(report["verdict_counts"], {"PASS": 2, "BLOCK": 0, "PARK": 0})
        self.assertEqual([r["case_id"] for r in report["rows"]], ["c1", "c2"])
        self.assertTrue(pm.is_matrix_valid(report))
        self.assertEqual(report["matrix_sha256"], pm.matrix_hash(report))
        # Same SHA in two rows -> identical contract/source bindings.
        self.assertEqual(report["rows"][0]["role_contract_sha256"],
                         pm.resolve_provenance(SHA_A, PROFILE_ARM, "M01", RIGHT_READ,
                                               PROV_A, _canon())["role_contract_sha256"])

    def test_matrix_is_order_independent_for_canon_and_cases(self):
        cases = [_case("c1"), _case("c2", sha=SHA_B, profile=PROFILE_WORKER,
                                    identity="M02", right=RIGHT_READ,
                                    provenance="receipt:2222222222222222"),
                 _case("c3", sha="c" * 40)]
        r1 = pm.build_matrix(_canon(), cases)
        r2 = pm.build_matrix(list(reversed(_canon())), list(reversed(cases)))
        self.assertEqual(r1, r2)
        self.assertEqual(r1["matrix_sha256"], r2["matrix_sha256"])

    def test_export_json_is_strict_json(self):
        report = pm.build_matrix(_canon(), [_case()])
        raw = pm.export_json(report)
        parsed = json.loads(raw)
        self.assertEqual(parsed, report)
        self.assertNotIn("NaN", raw)
        self.assertEqual(pm.is_matrix_valid(parsed), True)


class BoundaryTests(unittest.TestCase):
    def test_identities_and_rights_order_normalized(self):
        canon = [_copy(role_contract={
            "role": "M01",
            "identities": ["M01", "M01-alt", "M01"],
            "rights": ["b", "a", "b"],
            "contract_version": "1",
        })]
        result = pm.resolve_provenance(
            SHA_A, PROFILE_ARM, "M01-alt", "a", PROV_A, canon
        )
        self.assertEqual(result["verdict"], pm.VERDICT_PASS)
        self.assertEqual(result["role_contract"]["identities"], ["M01", "M01-alt"])
        self.assertEqual(result["role_contract"]["rights"], ["a", "b"])

    def test_contract_version_optional(self):
        canon = [_copy(role_contract={
            "role": "M01", "identities": ["M01"], "rights": [RIGHT_READ]
        })]
        result = pm.resolve_provenance(
            SHA_A, PROFILE_ARM, "M01", RIGHT_READ, PROV_A, canon
        )
        self.assertEqual(result["verdict"], pm.VERDICT_PASS)
        self.assertIsNone(result["role_contract"]["contract_version"])

    def test_empty_cases_yield_empty_valid_matrix(self):
        report = pm.build_matrix(_canon(), [])
        self.assertEqual(report["case_count"], 0)
        self.assertEqual(report["verdict_counts"], {"PASS": 0, "BLOCK": 0, "PARK": 0})
        self.assertTrue(pm.is_matrix_valid(report))

    def test_query_fields_are_trimmed_probe_not_rewritten(self):
        # Whitespace-only provenance is missing -> explicit unknown provenance.
        result = pm.resolve_provenance(
            SHA_A, PROFILE_ARM, "M01", RIGHT_READ, "   ", _canon()
        )
        self.assertEqual(result["verdict"], pm.VERDICT_BLOCK)
        self.assertEqual(result["cause"], pm.CAUSE_UNKNOWN_PROVENANCE)


class NegativeAbstentionTests(unittest.TestCase):
    def assertAbstain(self, result, verdict, cause):
        self.assertEqual(result["verdict"], verdict)
        self.assertEqual(result["cause"], cause)
        self.assertIsNone(result["role_contract"])
        self.assertIsNone(result["role_contract_sha256"])
        self.assertIsNone(result["source"])
        self.assertIsNone(result["source_sha256"])
        self.assertIsInstance(result["cause_detail"], str)
        self.assertTrue(result["cause_detail"])

    def test_unknown_revision_blocks(self):
        result = pm.resolve_provenance(
            "f" * 40, PROFILE_ARM, "M01", RIGHT_READ, PROV_A, _canon()
        )
        self.assertAbstain(result, pm.VERDICT_BLOCK, pm.CAUSE_UNKNOWN_REVISION)

    def test_unknown_profile_blocks(self):
        # SHA exists, but no copy under the requested profile.
        result = pm.resolve_provenance(
            SHA_A, PROFILE_WORKER, "M01", RIGHT_READ, PROV_A, _canon()
        )
        self.assertAbstain(result, pm.VERDICT_PARK, pm.CAUSE_CROSS_PROFILE_CANON)

    def test_missing_profile_blocks(self):
        result = pm.resolve_provenance(
            SHA_A, None, "M01", RIGHT_READ, PROV_A, _canon()
        )
        self.assertAbstain(result, pm.VERDICT_BLOCK, pm.CAUSE_UNKNOWN_PROFILE)

    def test_unknown_identity_blocks(self):
        result = pm.resolve_provenance(
            SHA_A, PROFILE_ARM, "M99", RIGHT_READ, PROV_A, _canon()
        )
        self.assertAbstain(result, pm.VERDICT_BLOCK, pm.CAUSE_UNKNOWN_IDENTITY)

    def test_missing_identity_blocks(self):
        result = pm.resolve_provenance(
            SHA_A, PROFILE_ARM, "", RIGHT_READ, PROV_A, _canon()
        )
        self.assertAbstain(result, pm.VERDICT_BLOCK, pm.CAUSE_UNKNOWN_IDENTITY)

    def test_unknown_right_blocks(self):
        result = pm.resolve_provenance(
            SHA_A, PROFILE_ARM, "M01", "delete-owned", PROV_A, _canon()
        )
        self.assertAbstain(result, pm.VERDICT_BLOCK, pm.CAUSE_UNKNOWN_RIGHT)

    def test_missing_right_blocks(self):
        result = pm.resolve_provenance(
            SHA_A, PROFILE_ARM, "M01", None, PROV_A, _canon()
        )
        self.assertAbstain(result, pm.VERDICT_BLOCK, pm.CAUSE_UNKNOWN_RIGHT)

    def test_unknown_provenance_blocks_not_absence(self):
        for missing in (None, "", "   "):
            with self.subTest(provenance=missing):
                result = pm.resolve_provenance(
                    SHA_A, PROFILE_ARM, "M01", RIGHT_READ, missing, _canon()
                )
                self.assertAbstain(result, pm.VERDICT_BLOCK, pm.CAUSE_UNKNOWN_PROVENANCE)
                self.assertIsNone(result["provenance"])
                self.assertIn("not absence", result["cause_detail"])

    def test_mismatched_provenance_blocks(self):
        result = pm.resolve_provenance(
            SHA_A, PROFILE_ARM, "M01", RIGHT_READ, "receipt:deadbeef", _canon()
        )
        self.assertAbstain(result, pm.VERDICT_BLOCK, pm.CAUSE_PROVENANCE_MISMATCH)

    def test_cross_profile_canon_copy_never_accepted(self):
        # Same SHA present under two profiles: even a query naming either
        # profile must abstain (cross-profile copy is never accepted).
        canon = [
            _copy(),
            _copy(profile=PROFILE_WORKER, source="canon://worker-01/roles/M01.md"),
        ]
        for profile in (PROFILE_ARM, PROFILE_WORKER):
            with self.subTest(profile=profile):
                result = pm.resolve_provenance(
                    SHA_A, profile, "M01", RIGHT_READ, PROV_A, canon
                )
                self.assertAbstain(result, pm.VERDICT_PARK, pm.CAUSE_CROSS_PROFILE_CANON)

    def test_concurrent_divergent_canon_copy_blocks(self):
        variants = [
            _copy(source="canon://other/M01.md"),
            _copy(provenance="receipt:9999999999999999"),
            _copy(role_contract={
                "role": "M01", "identities": ["M01"],
                "rights": [RIGHT_READ, RIGHT_WRITE, "admin"],
                "contract_version": "1",
            }),
        ]
        for variant in variants:
            with self.subTest(variant=variant):
                result = pm.resolve_provenance(
                    SHA_A, PROFILE_ARM, "M01", RIGHT_READ, PROV_A,
                    [_copy(), variant],
                )
                self.assertAbstain(result, pm.VERDICT_BLOCK, pm.CAUSE_CONCURRENT_CANON_COPY)

    def test_matrix_reports_mixed_verdicts_and_causes(self):
        cases = [
            _case("pass"),
            _case("unknown_rev", sha="e" * 40),
            _case("unknown_identity", identity="M99"),
            _case("unknown_right", right="not-granted"),
            _case("unknown_prov", provenance=None),
        ]
        report = pm.build_matrix(_canon(), cases)
        by_id = {row["case_id"]: row for row in report["rows"]}
        self.assertEqual(by_id["pass"]["verdict"], pm.VERDICT_PASS)
        self.assertEqual(by_id["unknown_rev"]["cause"], pm.CAUSE_UNKNOWN_REVISION)
        self.assertEqual(by_id["unknown_identity"]["cause"], pm.CAUSE_UNKNOWN_IDENTITY)
        self.assertEqual(by_id["unknown_right"]["cause"], pm.CAUSE_UNKNOWN_RIGHT)
        self.assertEqual(by_id["unknown_prov"]["cause"], pm.CAUSE_UNKNOWN_PROVENANCE)
        self.assertEqual(report["verdict_counts"], {"PASS": 1, "BLOCK": 4, "PARK": 0})


class AdversarialStructuralTests(unittest.TestCase):
    def test_invalid_canon_registry_raises_typed(self):
        bad_registries = [None, "nope", 42, {}, [_copy(sha="")], [_copy(profile=3)],
                          [_copy(source="")], [_copy(provenance=None)],
                          [_copy(role_contract=[])], [_copy(role_contract={"role": "M01",
                                                                          "identities": [],
                                                                          "rights": []})],
                          [_copy(role_contract={"role": "M01",
                                                "identities": [1],
                                                "rights": []})],
                          [_copy(role_contract={"role": "M01",
                                                "identities": ["M01"],
                                                "rights": "read"})],
                          [_copy(role_contract={"role": "M01", "identities": ["M01"],
                                                "rights": [], "contract_version": ""})]]
        for registry in bad_registries:
            with self.subTest(registry=registry):
                with self.assertRaises(pm.MatrixInputError) as ctx:
                    pm.normalize_canon(registry)
                self.assertEqual(ctx.exception.reason, pm.ERROR_INVALID_CANON_COPY)

    def test_malformed_canon_fails_closed_even_with_no_cases(self):
        with self.assertRaises(pm.MatrixInputError) as ctx:
            pm.build_matrix([_copy(provenance=None)], [])
        self.assertEqual(ctx.exception.reason, pm.ERROR_INVALID_CANON_COPY)

    def test_invalid_case_raises_typed(self):
        with self.assertRaises(pm.MatrixInputError) as ctx:
            pm.evaluate_case("not-a-mapping", _canon())
        self.assertEqual(ctx.exception.reason, pm.ERROR_INVALID_CASE)
        with self.assertRaises(pm.MatrixInputError) as ctx:
            pm.evaluate_case(_case(case_id=""), _canon())
        self.assertEqual(ctx.exception.reason, pm.ERROR_INVALID_CASE)
        with self.assertRaises(pm.MatrixInputError) as ctx:
            pm.build_matrix(_canon(), None)
        self.assertEqual(ctx.exception.reason, pm.ERROR_INVALID_CASE)

    def test_duplicate_case_id_rejected(self):
        with self.assertRaises(pm.MatrixInputError) as ctx:
            pm.build_matrix(_canon(), [_case("dup"), _case("dup")])
        self.assertEqual(ctx.exception.reason, pm.ERROR_DUPLICATE_CASE_ID)

    def test_non_string_query_values_abstain_without_crash(self):
        expected = [
            (123, PROFILE_ARM, "M01", RIGHT_READ, PROV_A, pm.CAUSE_UNKNOWN_REVISION),
            (SHA_A, 7, "M01", RIGHT_READ, PROV_A, pm.CAUSE_UNKNOWN_PROFILE),
            (SHA_A, PROFILE_ARM, {"x": 1}, RIGHT_READ, PROV_A, pm.CAUSE_UNKNOWN_IDENTITY),
            (SHA_A, PROFILE_ARM, "M01", ["x"], PROV_A, pm.CAUSE_UNKNOWN_RIGHT),
            (SHA_A, PROFILE_ARM, "M01", RIGHT_READ, {"p": 1}, pm.CAUSE_UNKNOWN_PROVENANCE),
        ]
        for sha, profile, identity, right, prov, cause in expected:
            with self.subTest(cause=cause):
                result = pm.resolve_provenance(
                    sha, profile, identity, right, prov, _canon()
                )
                self.assertEqual(result["verdict"], pm.VERDICT_BLOCK)
                self.assertEqual(result["cause"], cause)

    def test_tampered_matrix_report_fails_validation(self):
        report = pm.build_matrix(_canon(), [_case()])
        self.assertTrue(pm.is_matrix_valid(report))
        tampered = copy.deepcopy(report)
        tampered["rows"][0]["verdict"] = pm.VERDICT_BLOCK
        self.assertFalse(pm.is_matrix_valid(tampered))
        tampered_hash = copy.deepcopy(report)
        tampered_hash["matrix_sha256"] = "0" * 64
        self.assertFalse(pm.is_matrix_valid(tampered_hash))
        self.assertFalse(pm.is_matrix_valid({}))
        self.assertFalse(pm.is_matrix_valid({"matrix_sha256": "x"}))

    def test_non_serializable_report_hash_returns_false(self):
        self.assertFalse(pm.is_matrix_valid({"matrix_sha256": "x", "bad": object()}))


if __name__ == "__main__":
    unittest.main()
