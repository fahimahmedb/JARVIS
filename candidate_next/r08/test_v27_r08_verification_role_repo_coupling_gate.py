import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import v27_r08_verification_role_repo_coupling_gate as gate

M06_RECETTE = {"role": "M06", "repo": "JARVIS-recette", "slug": "prep_arch_exp_9c41e0a77b12"}
M05_MAIN = {"role": "M05", "repo": "JARVIS", "slug": "m05_native_consult_increment"}
COVERED = ["prep_arch_exp_5768f14f2327", "older_covered_slug"]


class RoleRepoCouplingNominalTests(unittest.TestCase):
    def test_m06_with_recette_allows(self):
        r = gate.verify_dossier(M06_RECETTE, COVERED)
        self.assertEqual(r["verdict"], gate.VERDICT_ALLOW)
        self.assertEqual(r["reasons"], [])
        self.assertEqual(r["failure"], "")

    def test_non_m06_with_main_allows(self):
        for role in ("M01", "M02", "M03", "M04", "M05", "R07", "R08", "R09", "transverse"):
            with self.subTest(role=role):
                r = gate.verify_dossier({"role": role, "repo": "JARVIS", "slug": f"slug_{role.lower()}"}, [])
                self.assertEqual(r["verdict"], gate.VERDICT_ALLOW)

    def test_required_repo_pairing(self):
        self.assertEqual(gate.required_repo("M06"), gate.REPO_RECETTE)
        self.assertEqual(gate.required_repo("m06"), gate.REPO_RECETTE)
        for role in ("M01", "M05", "R08", "unknown-role", None, 7, True):
            with self.subTest(role=role):
                self.assertEqual(gate.required_repo(role), gate.REPO_MAIN)

    def test_gate_hook_allows_nominal(self):
        self.assertTrue(gate.gate_hook(M05_MAIN, []))

    def test_store_invoked_only_on_allow(self):
        calls = []
        r = gate.verify_dossier(M05_MAIN, [], store=lambda d: calls.append(d["slug"]))
        self.assertTrue(r["stored"])
        self.assertEqual(calls, ["m05_native_consult_increment"])

    def test_store_absent_records_not_stored(self):
        r = gate.verify_dossier(M05_MAIN, [])
        self.assertFalse(r["stored"])

    def test_empty_covered_registry_allows_reuse(self):
        for covered in (None, [], (), set(), {}, {"covered_slugs": []}):
            with self.subTest(covered=covered):
                self.assertEqual(gate.verify_dossier(M06_RECETTE, covered)["verdict"], gate.VERDICT_ALLOW)


class RoleRepoCouplingNegativeTests(unittest.TestCase):
    def test_m06_with_main_passes_schema_but_fails_coupling(self):
        dossier = {"role": "M06", "repo": "JARVIS", "slug": "m06_main_mismatch_case"}
        self.assertEqual(gate.schema_check(dossier), [], "schema-only check must pass first")
        r = gate.verify_dossier(dossier, [])
        self.assertEqual(r["verdict"], gate.VERDICT_DENY)
        self.assertIn(gate.REASON_ROLE_REPO_MISMATCH, r["reasons"])
        self.assertEqual(r["failure"], gate.FAILURE_ROLE_REPO)
        self.assertFalse(r["stored"])

    def test_non_m06_with_recette_fails_coupling(self):
        for role in ("M01", "M05", "R07", "R08", "R09"):
            with self.subTest(role=role):
                dossier = {"role": role, "repo": "JARVIS-recette", "slug": f"slug_{role}"}
                r = gate.verify_dossier(dossier, [])
                self.assertEqual(r["verdict"], gate.VERDICT_DENY)
                self.assertIn(gate.REASON_ROLE_REPO_MISMATCH, r["reasons"])

    def test_lowercase_m06_cannot_bypass_coupling(self):
        r = gate.verify_dossier({"role": " m06 ", "repo": "JARVIS", "slug": "lower_role_slug"}, [])
        self.assertEqual(r["verdict"], gate.VERDICT_DENY)
        self.assertIn(gate.REASON_ROLE_REPO_MISMATCH, r["reasons"])

    def test_lowercase_m06_with_recette_is_exact_enough_after_normalization(self):
        r = gate.verify_dossier({"role": "m06", "repo": "JARVIS-recette", "slug": "lower_role_ok"}, [])
        self.assertEqual(r["verdict"], gate.VERDICT_ALLOW)

    def test_repo_case_variant_is_mismatch(self):
        r = gate.verify_dossier({"role": "M06", "repo": "jarvis-recette", "slug": "case_repo_slug"}, [])
        self.assertEqual(r["verdict"], gate.VERDICT_DENY)
        self.assertIn(gate.REASON_ROLE_REPO_MISMATCH, r["reasons"])

    def test_unknown_repo_is_mismatch(self):
        r = gate.verify_dossier({"role": "M01", "repo": "OTHER-REPO", "slug": "unknown_repo_slug"}, [])
        self.assertEqual(r["verdict"], gate.VERDICT_DENY)
        self.assertIn(gate.REASON_ROLE_REPO_MISMATCH, r["reasons"])

    def test_gate_hook_false_on_mismatch(self):
        self.assertFalse(gate.gate_hook({"role": "M06", "repo": "JARVIS", "slug": "x"}, []))

    def test_mismatch_does_not_reach_storage(self):
        calls = []
        r = gate.verify_dossier({"role": "M06", "repo": "JARVIS", "slug": "x"}, [], store=lambda d: calls.append(d))
        self.assertEqual(r["verdict"], gate.VERDICT_DENY)
        self.assertEqual(calls, [])
        self.assertFalse(r["stored"])


class CoveredSlugTests(unittest.TestCase):
    def test_duplicate_slug_rejected_with_deterministic_failure(self):
        dossier = {"role": "M05", "repo": "JARVIS", "slug": "prep_arch_exp_5768f14f2327"}
        r = gate.verify_dossier(dossier, COVERED)
        self.assertEqual(r["verdict"], gate.VERDICT_DENY)
        self.assertIn(gate.REASON_DUPLICATE_SLUG, r["reasons"])
        self.assertEqual(r["failure"], "DUPLICATE_SLUG:prep_arch_exp_5768f14f2327")

    def test_duplicate_failure_is_byte_stable_across_calls(self):
        dossier = {"role": "M06", "repo": "JARVIS-recette", "slug": "prep_arch_exp_5768f14f2327"}
        first = gate.verify_dossier(dossier, COVERED)
        second = gate.verify_dossier(dict(dossier), list(COVERED))
        self.assertEqual(first, second)
        self.assertEqual(gate.duplicate_slug_failure(" prep_arch_exp_5768f14f2327 "),
                         "DUPLICATE_SLUG:prep_arch_exp_5768f14f2327")

    def test_duplicate_fails_before_storage(self):
        calls = []
        dossier = {"role": "M06", "repo": "JARVIS-recette", "slug": "older_covered_slug"}
        r = gate.verify_dossier(dossier, COVERED, store=lambda d: calls.append(d))
        self.assertEqual(calls, [])
        self.assertFalse(r["stored"])
        self.assertEqual(r["failure"], "DUPLICATE_SLUG:older_covered_slug")

    def test_duplicate_case_insensitive_key(self):
        r = gate.verify_dossier({"role": "M06", "repo": "JARVIS-recette",
                                 "slug": "PREP_ARCH_EXP_5768F14F2327"}, COVERED)
        self.assertEqual(r["verdict"], gate.VERDICT_DENY)
        self.assertIn(gate.REASON_DUPLICATE_SLUG, r["reasons"])

    def test_covered_registry_accepts_mapping_forms(self):
        dossier = {"role": "M05", "repo": "JARVIS", "slug": "covered-as-key"}
        for covered in ({"covered-as-key": {"role": "M01"}}, {"covered_slugs": ["covered-as-key"]}):
            with self.subTest(covered=covered):
                self.assertEqual(gate.verify_dossier(dossier, covered)["verdict"], gate.VERDICT_DENY)

    def test_uncovered_slug_allows(self):
        r = gate.verify_dossier({"role": "M05", "repo": "JARVIS", "slug": "brand_new_slug"}, COVERED)
        self.assertEqual(r["verdict"], gate.VERDICT_ALLOW)

    def test_covered_string_registry_raises(self):
        with self.assertRaises(TypeError):
            gate.covered_slug_keys("just-a-string")

    def test_covered_non_collection_raises(self):
        with self.assertRaises(TypeError):
            gate.covered_slug_keys(42)

    def test_mixed_failure_reports_role_repo_first(self):
        dossier = {"role": "M06", "repo": "JARVIS", "slug": "prep_arch_exp_5768f14f2327"}
        r = gate.verify_dossier(dossier, COVERED)
        self.assertEqual(r["reasons"], [gate.REASON_ROLE_REPO_MISMATCH, gate.REASON_DUPLICATE_SLUG])
        self.assertEqual(r["failure"], gate.FAILURE_ROLE_REPO)


class ReceiptWaiverTests(unittest.TestCase):
    def test_negative_receipt_cannot_waive_role_repo_mismatch(self):
        receipt = {"negative": True, "waive": True, "ok": True, "override": "ALLOW"}
        r = gate.verify_dossier({"role": "M06", "repo": "JARVIS", "slug": "waived_probe"}, [], receipt=receipt)
        self.assertEqual(r["verdict"], gate.VERDICT_DENY)
        self.assertIn(gate.REASON_ROLE_REPO_MISMATCH, r["reasons"])
        self.assertTrue(r["receipt_present"])
        self.assertFalse(r["receipt_waived"])

    def test_negative_receipt_cannot_waive_duplicate_slug(self):
        receipt = {"negative": True, "waive": True}
        r = gate.verify_dossier({"role": "M05", "repo": "JARVIS", "slug": "older_covered_slug"},
                                COVERED, receipt=receipt)
        self.assertEqual(r["verdict"], gate.VERDICT_DENY)
        self.assertIn(gate.REASON_DUPLICATE_SLUG, r["reasons"])
        self.assertFalse(r["receipt_waived"])

    def test_receipt_is_not_a_storage_bypass(self):
        calls = []
        r = gate.verify_dossier({"role": "M06", "repo": "JARVIS", "slug": "prep_arch_exp_5768f14f2327"},
                                COVERED, receipt={"waive": True},
                                store=lambda d: calls.append(d))
        self.assertEqual(calls, [])
        self.assertFalse(r["stored"])


class SchemaBoundaryTests(unittest.TestCase):
    def test_missing_fields_reported_in_stable_order(self):
        self.assertEqual(gate.schema_check({}),
                         [gate.REASON_MISSING_ROLE, gate.REASON_MISSING_REPO, gate.REASON_MISSING_SLUG])

    def test_empty_and_non_string_fields(self):
        for role, repo, slug in ((None, None, None), ("", "", ""), (True, 7, ["x"]), ("M06", " ", " ")):
            with self.subTest(role=role, repo=repo, slug=slug):
                reasons = gate.schema_check({"role": role, "repo": repo, "slug": slug})
                self.assertTrue(reasons, "invalid dossier must fail schema-only check")
                r = gate.verify_dossier({"role": role, "repo": repo, "slug": slug}, COVERED)
                self.assertEqual(r["verdict"], gate.VERDICT_DENY)

    def test_non_mapping_dossier(self):
        for dossier in (None, [], "dossier", 5, True):
            with self.subTest(dossier=dossier):
                self.assertEqual(gate.schema_check(dossier), [gate.REASON_NOT_A_MAPPING])
                self.assertEqual(gate.verify_dossier(dossier, COVERED)["verdict"], gate.VERDICT_DENY)

    def test_whitespace_slug_is_invalid_not_duplicate(self):
        r = gate.verify_dossier({"role": "M05", "repo": "JARVIS", "slug": "   "}, COVERED)
        self.assertEqual(r["reasons"], [gate.REASON_INVALID_SLUG])

    def test_trimmed_slug_matches_covered_after_normalization(self):
        r = gate.verify_dossier({"role": "M05", "repo": "JARVIS", "slug": "  older_covered_slug  "}, COVERED)
        self.assertIn(gate.REASON_DUPLICATE_SLUG, r["reasons"])

    def test_schema_invalid_repo_skips_coupling_reason(self):
        r = gate.verify_dossier({"role": "M06", "repo": "", "slug": "no_repo_slug"}, [])
        self.assertEqual(r["reasons"], [gate.REASON_INVALID_REPO])


class VerificationArgvTests(unittest.TestCase):
    EXPECTED = ["python3", "-m", "unittest", "discover", "-s", "candidate_next/r08",
                 "-p", "test_v27_r08_verification_role_repo_coupling_gate.py"]

    def test_builtin_argv_matches_mandated_command(self):
        self.assertEqual(gate.VERIFY_ARGV, [self.EXPECTED])

    def test_default_verification_argv_is_a_defensive_copy(self):
        first = gate.default_verification_argv()
        first[0].append("mutated")
        self.assertEqual(gate.default_verification_argv(), [self.EXPECTED])
        self.assertEqual(gate.VERIFY_ARGV, [self.EXPECTED])

    def test_parse_document_from_json_string(self):
        doc = '{"argv": [["python3", "-m", "unittest"]], "extra": 1}'
        self.assertEqual(gate.parse_verification_document(doc), [["python3", "-m", "unittest"]])

    def test_parse_document_from_mapping(self):
        self.assertEqual(gate.parse_verification_document({"argv": [list(self.EXPECTED)]}),
                         [list(self.EXPECTED)])

    def test_parse_document_from_bytes(self):
        self.assertEqual(gate.parse_verification_document(b'{"argv": [["a", "b"]]}'), [["a", "b"]])

    def test_parse_document_rejects_malformed_json(self):
        for bad in ('{"argv": [', "", "{}", '{"argv": []}', '{"argv": [[]]}',
                    '{"argv": [[1, 2]]}', '{"argv": "not-a-list"}', '[]', 'null', '["argv"]'):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    gate.parse_verification_document(bad)

    def test_parse_document_rejects_non_string_rows(self):
        with self.assertRaises(ValueError):
            gate.parse_verification_document({"argv": [["python3", 3]]})


class DeterminismTests(unittest.TestCase):
    def test_reason_order_is_fixed_regardless_of_check_entry_order(self):
        dossier = {"role": "M06", "repo": "JARVIS", "slug": "prep_arch_exp_5768f14f2327"}
        runs = [gate.verify_dossier(dict(dossier), list(COVERED)) for _ in range(3)]
        self.assertEqual(runs[0], runs[1])
        self.assertEqual(runs[1], runs[2])
        self.assertEqual(runs[0]["reasons"],
                         [gate.REASON_ROLE_REPO_MISMATCH, gate.REASON_DUPLICATE_SLUG])

    def test_duplicate_failure_is_deterministic_for_same_slug(self):
        slugs = ["prep_arch_exp_5768f14f2327", "prep_arch_exp_5768f14f2327", " other-slug "]
        failures = [gate.duplicate_slug_failure(s) for s in slugs]
        self.assertEqual(failures, ["DUPLICATE_SLUG:prep_arch_exp_5768f14f2327",
                                    "DUPLICATE_SLUG:prep_arch_exp_5768f14f2327",
                                    "DUPLICATE_SLUG:other-slug"])

    def test_verdict_dict_keys_stable(self):
        r = gate.verify_dossier(M06_RECETTE, COVERED)
        self.assertEqual(sorted(r.keys()),
                         ["failure", "reasons", "receipt_present", "receipt_waived",
                          "schema", "stored", "verdict"])
        self.assertEqual(r["schema"], gate.SCHEMA)


if __name__ == "__main__":
    unittest.main()
