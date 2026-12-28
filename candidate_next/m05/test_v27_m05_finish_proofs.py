"""Tests for the M05 finish proofs candidate (V27-AI-M05-M05-FINISH-PROOFS).

Covers the nominal path (targeted proofs for PRODUCT:F01 and PRODUCT:F02 with
receipt hashes, deterministic local acceptance commands, local readiness
receipt) and the negative acceptance cases: missing/untargeted/duplicate
proofs, malformed receipt digests, qualification claims refused, failed
acceptance records refused, and grants/mission scope mutation detected.
"""
from __future__ import annotations

import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m05_finish_proofs as fp

SHA_F01 = "a" * 64
SHA_F02 = "b" * 64
SHA_OTHER = "c" * 64


def grants():
    return {"grants": ["read:mission"], "owner": "OWNER", "cap_eur": 0}


def mission_scopes():
    return {"covered": ["M05"], "excluded": ["production"]}


def proof(ref="PRODUCT:F01", summary="local proof recorded for finish ref",
          receipt_sha256=SHA_F01, evidence_path=""):
    return fp.make_proof(ref, summary, receipt_sha256, evidence_path)


def both_proofs():
    return [
        proof("PRODUCT:F01", "local proof for F01 finish ref", SHA_F01,
              "evidence/f01.json"),
        proof("PRODUCT:F02", "local proof for F02 finish ref", SHA_F02,
              "evidence/f02.json"),
    ]


def acceptance_record(argv=("python3", "-c", "print('ok')"), passed=True,
                     returncode=0, label="local acceptance", stdout="ok\n",
                     stderr=""):
    return {
        "schema": fp.ACCEPTANCE_SCHEMA,
        "label": label,
        "argv": list(argv),
        "returncode": returncode,
        "passed": passed,
        "error": "",
        "stdout": stdout,
        "stderr": stderr,
        "stdout_sha256": fp.sha256_hex(stdout.encode("utf-8")),
        "stderr_sha256": fp.sha256_hex(stderr.encode("utf-8")),
    }


def nominal_dossier(**overrides):
    kwargs = {
        "grants": grants(),
        "mission_scopes": mission_scopes(),
        "acceptance_records": [acceptance_record()],
    }
    kwargs.update(overrides)
    proofs = kwargs.pop("proofs", None)
    if proofs is None:
        proofs = both_proofs()
    return fp.build_finish_dossier(proofs, **kwargs)


class TestTargetedProof(unittest.TestCase):
    def test_nominal_proof_as_dict(self):
        item = proof(evidence_path="evidence/local/f01.json")
        data = item.as_dict()
        self.assertEqual(data["schema"], fp.PROOF_SCHEMA)
        self.assertEqual(data["ref"], "PRODUCT:F01")
        self.assertEqual(data["status"], fp.PROOF_STATUS)
        self.assertEqual(data["receipt_sha256"], SHA_F01)
        self.assertEqual(data["evidence_path"], "evidence/local/f01.json")

    def test_second_target_ref_accepted(self):
        item = proof("PRODUCT:F02", receipt_sha256=SHA_F02)
        self.assertEqual(item.ref, "PRODUCT:F02")

    def test_unknown_ref_refused(self):
        with self.assertRaises(fp.Refusal) as ctx:
            proof("PRODUCT:F03")
        self.assertEqual(ctx.exception.reason, fp.UNTARGETED_PROOF)

    def test_empty_ref_refused_as_invalid_input(self):
        with self.assertRaises(fp.Refusal) as ctx:
            proof("")
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_non_string_ref_refused(self):
        with self.assertRaises(fp.Refusal) as ctx:
            proof(123)
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_invalid_summary_values_refused(self):
        for bad in ("", "   ", None, 12, "line\nbreak", "x" * 501):
            with self.subTest(bad=bad):
                with self.assertRaises(fp.Refusal) as ctx:
                    proof(summary=bad)
                self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_summary_at_max_length_accepted(self):
        item = proof(summary="a" * fp.PROOF_SUMMARY_MAX)
        self.assertEqual(len(item.summary), fp.PROOF_SUMMARY_MAX)

    def test_qualification_claim_in_summary_refused(self):
        with self.assertRaises(fp.Refusal) as ctx:
            proof(summary="this proves product qualified result")
        self.assertEqual(ctx.exception.reason, fp.QUALIFICATION_CLAIM)

    def test_negated_qualification_phrase_allowed(self):
        item = proof(summary="not product qualification, local readiness only")
        self.assertIn("not product qualification", item.summary)

    def test_malformed_receipt_hashes_refused(self):
        for bad in (SHA_F01.upper(), SHA_F01[:-1], "z" * 64, "", None, 5,
                    " " + SHA_F01):
            with self.subTest(bad=bad):
                with self.assertRaises(fp.Refusal) as ctx:
                    proof(receipt_sha256=bad)
                self.assertEqual(ctx.exception.reason, fp.RECEIPT_INVALID)

    def test_evidence_path_must_be_relative_and_clean(self):
        for bad in ("/etc/passwd", "a/../b", "..", "a\\..\\b",
                    "C:evidence.json", "a\nb", "x" * 501):
            with self.subTest(bad=bad):
                with self.assertRaises(fp.Refusal) as ctx:
                    proof(evidence_path=bad)
                self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_relative_evidence_paths_accepted(self):
        for good in ("evidence/f01.json", "controller/receipt.json",
                     "dir/sub/file.txt"):
            with self.subTest(good=good):
                self.assertEqual(proof(evidence_path=good).evidence_path,
                                 good)

    def test_ref_untargeted_wins_over_bad_receipt(self):
        with self.assertRaises(fp.Refusal) as ctx:
            proof(ref="PRODUCT:F09", receipt_sha256="bad")
        self.assertEqual(ctx.exception.reason, fp.UNTARGETED_PROOF)

    def test_summary_claim_wins_over_bad_receipt(self):
        with self.assertRaises(fp.Refusal) as ctx:
            proof(summary="qualified outcome", receipt_sha256="bad")
        self.assertEqual(ctx.exception.reason, fp.QUALIFICATION_CLAIM)

    def test_proof_is_frozen(self):
        item = proof()
        with self.assertRaises(Exception):
            item.ref = "PRODUCT:F02"


class TestQualificationTextDetection(unittest.TestCase):
    def test_positive_claims_detected(self):
        for text in ("product qualification reached",
                     "product qualified", "this is qualified",
                     "certified result", "niveau N4 atteint",
                     "homologué par owner", "qualifié pour production"):
            with self.subTest(text=text):
                self.assertTrue(fp.claims_qualification(text))

    def test_negated_phrases_not_flagged(self):
        for text in (fp.LOCAL_READINESS_SCOPE,
                     "not product qualification",
                     "no qualified claim here",
                     "non qualifié",
                     "sans qualification produit",
                     "without certified claim",
                     "jamais homologué"):
            with self.subTest(text=text):
                self.assertFalse(fp.claims_qualification(text))

    def test_non_string_text_refused(self):
        for bad in (None, 1, ["qualified"]):
            with self.subTest(bad=bad):
                with self.assertRaises(fp.Refusal) as ctx:
                    fp.claims_qualification(bad)
                self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_local_readiness_scope_is_not_a_claim(self):
        self.assertEqual(fp.LOCAL_READINESS_SCOPE,
                         "local input readiness, not product qualification")
        self.assertFalse(fp.claims_qualification(fp.LOCAL_READINESS_SCOPE))


class TestScopeGuard(unittest.TestCase):
    def test_guard_stores_only_hashes(self):
        guard = fp.scope_guard(grants(), mission_scopes())
        self.assertEqual(guard["schema"], "V27-M05-SCOPE-GUARD/1")
        self.assertEqual(set(guard["grants"]), set(grants()))
        for digest in guard["grants"].values():
            self.assertTrue(fp._is_sha256(digest))
        self.assertTrue(fp._is_sha256(guard["grants_sha256"]))
        self.assertTrue(fp._is_sha256(guard["mission_scopes_sha256"]))

    def test_guard_does_not_mutate_inputs(self):
        g = grants()
        s = mission_scopes()
        before_g = copy.deepcopy(g)
        before_s = copy.deepcopy(s)
        fp.scope_guard(g, s)
        self.assertEqual(g, before_g)
        self.assertEqual(s, before_s)

    def test_guard_deterministic_and_order_independent(self):
        g1 = {"a": 1, "b": 2}
        g2 = {"b": 2, "a": 1}
        self.assertEqual(fp.snapshot_digest(fp._snapshot(g1)),
                         fp.snapshot_digest(fp._snapshot(g2)))

    def test_verify_unchanged_scope(self):
        guard = fp.scope_guard(grants(), mission_scopes())
        self.assertTrue(fp.verify_scope_guard(guard, grants(), mission_scopes()))

    def test_mutated_value_detected(self):
        guard = fp.scope_guard(grants(), mission_scopes())
        changed = grants()
        changed["cap_eur"] = 10
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_scope_guard(guard, changed, mission_scopes())
        self.assertEqual(ctx.exception.reason, fp.SCOPE_MUTATED)

    def test_mutated_scope_keys_detected(self):
        guard = fp.scope_guard(grants(), mission_scopes())
        changed = mission_scopes()
        changed["covered"] = ["M05", "M06"]
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_scope_guard(guard, grants(), changed)
        self.assertEqual(ctx.exception.reason, fp.SCOPE_MUTATED)

    def test_invalid_snapshot_inputs_refused(self):
        for bad in (None, [], "text", 5):
            with self.subTest(bad=bad):
                with self.assertRaises(fp.Refusal) as ctx:
                    fp.scope_guard(bad, mission_scopes())
                self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_non_text_key_refused(self):
        with self.assertRaises(fp.Refusal) as ctx:
            fp.scope_guard({1: "x"}, mission_scopes())
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_invalid_guard_refused(self):
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_scope_guard([], grants(), mission_scopes())
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_snapshot_digest_rejects_non_digests(self):
        with self.assertRaises(fp.Refusal) as ctx:
            fp.snapshot_digest({"k": "not-a-digest"})
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)


class TestAcceptanceCommand(unittest.TestCase):
    def test_python_commands_admitted(self):
        for exe in ("python3", "python", "python3.11", "python3.12"):
            with self.subTest(exe=exe):
                cmd = fp.make_command([exe, "-c", "print(1)"], "local")
                self.assertEqual(cmd.argv[0], exe)
                self.assertIsInstance(cmd.argv, tuple)

    def test_shell_and_path_executables_refused(self):
        for argv in (["bash", "-c", "true"], ["sh", "-c", "true"],
                     ["/usr/bin/python3", "-c", "print(1)"],
                     ["python3;rm", "-rf"], ["python3 -c", "print(1)"],
                     ["python3\n", "-c", "print(1)"], [""],
                     ["python4", "-c", "print(1)"]):
            with self.subTest(argv=argv):
                with self.assertRaises(fp.Refusal) as ctx:
                    fp.make_command(argv)
                self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_argv_shape_limits(self):
        with self.assertRaises(fp.Refusal) as ctx:
            fp.make_command([])
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)
        too_many = ["python3"] + ["a"] * fp.MAX_ARGV
        with self.assertRaises(fp.Refusal) as ctx:
            fp.make_command(too_many)
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)
        max_args = ["python3"] + ["a"] * (fp.MAX_ARGV - 1)
        self.assertEqual(len(fp.make_command(max_args).argv), fp.MAX_ARGV)
        with self.assertRaises(fp.Refusal) as ctx:
            fp.make_command(["python3", "x" * (fp.MAX_ARG_CHARS + 1)])
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_newline_or_non_string_args_refused(self):
        for argv in (["python3", "a\nb"], ["python3", None], ["python3", 3]):
            with self.subTest(argv=argv):
                with self.assertRaises(fp.Refusal) as ctx:
                    fp.make_command(argv)
                self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_label_validation(self):
        cmd = fp.make_command(["python3", "-c", "print(1)"], "x" * 120)
        self.assertEqual(len(cmd.label), 120)
        with self.assertRaises(fp.Refusal) as ctx:
            fp.make_command(["python3", "-c", "print(1)"], "y" * 121)
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)
        with self.assertRaises(fp.Refusal) as ctx:
            fp.make_command(["python3", "-c", "print(1)"],
                            "product qualification passed")
        self.assertEqual(ctx.exception.reason, fp.QUALIFICATION_CLAIM)

    def test_command_as_dict(self):
        data = fp.make_command(["python3", "-c", "print(1)"], "ok").as_dict()
        self.assertEqual(data, {"argv": ["python3", "-c", "print(1)"],
                                "label": "ok"})


class TestRunAcceptance(unittest.TestCase):
    def test_passing_command_deterministic(self):
        cmd = fp.make_command(["python3", "-c", "print('stable-output')"],
                              "local pass")
        first = fp.run_acceptance(cmd, timeout=30)
        second = fp.run_acceptance(cmd, timeout=30)
        self.assertTrue(first["passed"])
        self.assertEqual(first["returncode"], 0)
        self.assertEqual(first["error"], "")
        self.assertEqual(first["stdout"], "stable-output\n")
        self.assertEqual(first["stdout_sha256"],
                         fp.sha256_hex(b"stable-output\n"))
        self.assertEqual(fp.canonical(first), fp.canonical(second))
        self.assertEqual(first["schema"], fp.ACCEPTANCE_SCHEMA)

    def test_failing_command_is_deterministic_fail(self):
        cmd = fp.make_command(["python3", "-c",
                               "import sys; sys.stderr.write('boom'); sys.exit(3)"])
        rec = fp.run_acceptance(cmd, timeout=30)
        self.assertFalse(rec["passed"])
        self.assertEqual(rec["returncode"], 3)
        self.assertEqual(rec["stderr"], "boom")
        self.assertEqual(rec["error"], "")

    def test_timeout_recorded(self):
        cmd = fp.make_command(["python3", "-c",
                               "import time; time.sleep(5)"])
        rec = fp.run_acceptance(cmd, timeout=1)
        self.assertFalse(rec["passed"])
        self.assertIsNone(rec["returncode"])
        self.assertEqual(rec["error"], "TIMEOUT")

    def test_invalid_timeout_or_cwd_refused(self):
        cmd = fp.make_command(["python3", "-c", "print(1)"])
        for bad in (0, 601, "5", True):
            with self.subTest(bad=bad):
                with self.assertRaises(fp.Refusal) as ctx:
                    fp.run_acceptance(cmd, timeout=bad)
                self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)
        with self.assertRaises(fp.Refusal) as ctx:
            fp.run_acceptance(cmd, cwd="/nonexistent-dir-v27")
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_batch_aggregates(self):
        ok = fp.make_command(["python3", "-c", "print('a')"], "ok")
        ko = fp.make_command(["python3", "-c", "import sys; sys.exit(1)"],
                             "ko")
        batch = fp.run_acceptance_batch([ok, ok], timeout=30)
        self.assertTrue(batch["overall_passed"])
        self.assertEqual(batch["verdict"], "PASS")
        self.assertEqual(batch["count"], 2)
        self.assertEqual(batch["passed_count"], 2)
        self.assertEqual(batch["failed_count"], 0)
        mixed = fp.run_acceptance_batch([ok, ko], timeout=30)
        self.assertFalse(mixed["overall_passed"])
        self.assertEqual(mixed["verdict"], "FAIL")
        self.assertEqual(mixed["failed_count"], 1)
        empty = fp.run_acceptance_batch([], timeout=30)
        self.assertFalse(empty["overall_passed"])
        self.assertEqual(empty["verdict"], "FAIL")
        with self.assertRaises(fp.Refusal) as ctx:
            fp.run_acceptance_batch("python3")
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_reproducible_requires_identical_output(self):
        cmd = fp.make_command(["python3", "-c", "print('repeat')"])
        rec = fp.verify_reproducible(cmd, timeout=30, runs=2)
        self.assertTrue(rec["passed"])
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_reproducible(cmd, runs=1)
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_reproducible_detects_unstable_output(self):
        cmd = fp.make_command(
            ["python3", "-c",
             "import time; print(time.time_ns())"])
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_reproducible(cmd, timeout=30, runs=2)
        self.assertEqual(ctx.exception.reason, fp.MISMATCH)


class TestBuildFinishDossier(unittest.TestCase):
    def test_nominal_dossier_contains_both_targets_and_hashes(self):
        dossier = nominal_dossier()
        self.assertEqual(dossier["schema"], fp.DOSSIER_SCHEMA)
        self.assertEqual(dossier["criterion_id"], fp.CRITERION_ID)
        self.assertEqual(set(dossier["proofs"]),
                         {"PRODUCT:F01", "PRODUCT:F02"})
        self.assertEqual(dossier["receipt_hashes"],
                         {"PRODUCT:F01": SHA_F01, "PRODUCT:F02": SHA_F02})
        self.assertEqual(dossier["proofs"]["PRODUCT:F01"]["receipt_sha256"],
                         SHA_F01)
        self.assertEqual(dossier["scope"], fp.LOCAL_READINESS_SCOPE)
        self.assertIs(dossier["product_qualified"], False)
        self.assertTrue(dossier["acceptance"]["overall_passed"])
        self.assertEqual(dossier["acceptance"]["verdict"], "PASS")
        self.assertEqual(dossier["acceptance"]["count"], 1)
        self.assertTrue(fp.verify_dossier(dossier))

    def test_dossier_is_deterministic(self):
        first = nominal_dossier()
        second = nominal_dossier()
        self.assertEqual(fp.canonical(first), fp.canonical(second))
        self.assertEqual(first["dossier_sha256"], second["dossier_sha256"])
        self.assertEqual(fp.dossier_bytes(first), fp.dossier_bytes(second))

    def test_proofs_may_be_passed_as_dict(self):
        dossier = fp.build_finish_dossier(
            {"PRODUCT:F01": both_proofs()[0], "PRODUCT:F02": both_proofs()[1]},
            grants=grants(), mission_scopes=mission_scopes(),
            acceptance_records=[acceptance_record()])
        self.assertEqual(dossier["receipt_hashes"],
                         {"PRODUCT:F01": SHA_F01, "PRODUCT:F02": SHA_F02})

    def test_proofs_may_be_passed_as_plain_dicts(self):
        raw = [p.as_dict() for p in both_proofs()]
        dossier = nominal_dossier(proofs=raw)
        self.assertEqual(set(dossier["proofs"]), {"PRODUCT:F01", "PRODUCT:F02"})

    def test_missing_proof_refused(self):
        with self.assertRaises(fp.Refusal) as ctx:
            nominal_dossier(proofs=[proof("PRODUCT:F01")])
        self.assertEqual(ctx.exception.reason, fp.MISSING_PROOF)

    def test_empty_proofs_refused(self):
        with self.assertRaises(fp.Refusal) as ctx:
            nominal_dossier(proofs=[])
        self.assertEqual(ctx.exception.reason, fp.MISSING_PROOF)

    def test_duplicate_proof_refused(self):
        dup = both_proofs() + [proof("PRODUCT:F01", receipt_sha256=SHA_OTHER)]
        with self.assertRaises(fp.Refusal) as ctx:
            nominal_dossier(proofs=dup)
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_untargeted_proof_refused(self):
        raw = {"ref": "PRODUCT:F99", "summary": "local proof",
               "receipt_sha256": SHA_OTHER}
        with self.assertRaises(fp.Refusal) as ctx:
            nominal_dossier(proofs=both_proofs() + [raw])
        self.assertEqual(ctx.exception.reason, fp.UNTARGETED_PROOF)

    def test_proof_type_and_dict_shape_refused(self):
        for item in ("plain", 5, None):
            with self.subTest(item=item):
                with self.assertRaises(fp.Refusal) as ctx:
                    nominal_dossier(proofs=[item, both_proofs()[1]])
                self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)
        bad_dict = both_proofs()[0].as_dict()
        bad_dict["extra"] = "x"
        with self.assertRaises(fp.Refusal) as ctx:
            nominal_dossier(proofs=[bad_dict, both_proofs()[1]])
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_dict_proof_status_must_stay_targeted(self):
        bad_dict = both_proofs()[0].as_dict()
        bad_dict["status"] = "QUALIFIED"
        with self.assertRaises(fp.Refusal) as ctx:
            nominal_dossier(proofs=[bad_dict, both_proofs()[1]])
        self.assertEqual(ctx.exception.reason, fp.QUALIFICATION_CLAIM)

    def test_dict_proof_missing_receipt_refused(self):
        raw = both_proofs()[0].as_dict()
        raw["receipt_sha256"] = "short"
        with self.assertRaises(fp.Refusal) as ctx:
            nominal_dossier(proofs=[raw, both_proofs()[1]])
        self.assertEqual(ctx.exception.reason, fp.RECEIPT_INVALID)

    def test_proofs_must_be_list_or_tuple(self):
        with self.assertRaises(fp.Refusal) as ctx:
            nominal_dossier(proofs=123)
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_acceptance_record_validation(self):
        base = acceptance_record()
        mutations = []
        bad_schema = dict(base, schema="OTHER")
        mutations.append((bad_schema, fp.INPUT_INVALID))
        bad_passed = dict(base, passed="yes")
        mutations.append((bad_passed, fp.INPUT_INVALID))
        bad_argv = dict(base, argv=[])
        mutations.append((bad_argv, fp.INPUT_INVALID))
        bad_rc = dict(base, returncode="0")
        mutations.append((bad_rc, fp.INPUT_INVALID))
        mismatch = dict(base, passed=False, returncode=0)
        mutations.append((mismatch, fp.MISMATCH))
        claim = dict(base, stdout="product qualified")
        mutations.append((claim, fp.QUALIFICATION_CLAIM))
        claim_stderr = dict(base, stderr="certified")
        mutations.append((claim_stderr, fp.QUALIFICATION_CLAIM))
        claim_label = dict(base, label="qualified result")
        mutations.append((claim_label, fp.QUALIFICATION_CLAIM))
        for record, reason in mutations:
            with self.subTest(reason=reason):
                with self.assertRaises(fp.Refusal) as ctx:
                    nominal_dossier(acceptance_records=[record])
                self.assertEqual(ctx.exception.reason, reason)
        with self.assertRaises(fp.Refusal) as ctx:
            nominal_dossier(acceptance_records=[{"bad": "record"}])
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_failed_acceptance_record_refused(self):
        failed = acceptance_record(passed=False, returncode=2, stderr="boom")
        with self.assertRaises(fp.Refusal) as ctx:
            nominal_dossier(acceptance_records=[acceptance_record(), failed])
        self.assertEqual(ctx.exception.reason, fp.ACCEPTANCE_FAILED)

    def test_empty_acceptance_builds_non_passing_dossier(self):
        dossier = nominal_dossier(acceptance_records=[])
        self.assertFalse(dossier["acceptance"]["overall_passed"])
        self.assertEqual(dossier["acceptance"]["verdict"], "FAIL")
        self.assertTrue(fp.verify_dossier(dossier))
        with self.assertRaises(fp.Refusal) as ctx:
            fp.issue_readiness_receipt(dossier)
        self.assertEqual(ctx.exception.reason, fp.ACCEPTANCE_FAILED)

    def test_build_precedence_missing_proof_before_acceptance(self):
        failed = acceptance_record(passed=False, returncode=1)
        with self.assertRaises(fp.Refusal) as ctx:
            nominal_dossier(proofs=[proof("PRODUCT:F01")],
                            acceptance_records=[failed])
        self.assertEqual(ctx.exception.reason, fp.MISSING_PROOF)

    def test_inputs_not_mutated_by_build(self):
        g = grants()
        s = mission_scopes()
        proofs = both_proofs()
        before = (copy.deepcopy(g), copy.deepcopy(s),
                  [p.as_dict() for p in proofs])
        nominal_dossier(proofs=proofs, grants=g, mission_scopes=s)
        self.assertEqual((g, s, [p.as_dict() for p in proofs]), before)


class TestVerifyDossier(unittest.TestCase):
    def test_non_dict_refused(self):
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier([])
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_extra_key_mismatch(self):
        dossier = nominal_dossier()
        dossier["extra"] = "x"
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.MISMATCH)

    def test_product_qualified_true_refused_before_digest(self):
        dossier = nominal_dossier()
        dossier["product_qualified"] = True
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.QUALIFICATION_CLAIM)

    def test_scope_change_refused(self):
        dossier = nominal_dossier()
        dossier["scope"] = "product qualification"
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.QUALIFICATION_CLAIM)

    def test_schema_or_criterion_mismatch(self):
        dossier = nominal_dossier()
        dossier["schema"] = "OTHER"
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.MISMATCH)
        dossier = nominal_dossier()
        dossier["criterion_id"] = "OTHER"
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.MISMATCH)

    def test_missing_proofs_detected(self):
        dossier = nominal_dossier()
        del dossier["proofs"]["PRODUCT:F02"]
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.MISSING_PROOF)
        dossier = nominal_dossier()
        del dossier["proofs"]["PRODUCT:F01"]
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.MISSING_PROOF)

    def test_receipt_hashes_shape_and_value_detected(self):
        dossier = nominal_dossier()
        del dossier["receipt_hashes"]["PRODUCT:F01"]
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.RECEIPT_INVALID)
        dossier = nominal_dossier()
        dossier["receipt_hashes"]["PRODUCT:F01"] = "bad"
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.MISMATCH)

    def test_proof_receipt_hash_tamper_detected(self):
        dossier = nominal_dossier()
        dossier["proofs"]["PRODUCT:F02"]["receipt_sha256"] = "bad"
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.RECEIPT_INVALID)
        dossier = nominal_dossier()
        dossier["proofs"]["PRODUCT:F02"]["receipt_sha256"] = SHA_OTHER
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.MISMATCH)

    def test_proof_summary_claim_and_status_detected(self):
        dossier = nominal_dossier()
        dossier["proofs"]["PRODUCT:F01"]["status"] = "QUALIFIED"
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.QUALIFICATION_CLAIM)
        dossier = nominal_dossier()
        dossier["proofs"]["PRODUCT:F01"]["summary"] = "product qualified"
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.QUALIFICATION_CLAIM)

    def test_proof_ref_or_schema_mismatch(self):
        dossier = nominal_dossier()
        dossier["proofs"]["PRODUCT:F01"]["ref"] = "PRODUCT:F02"
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.MISMATCH)
        dossier = nominal_dossier()
        dossier["proofs"]["PRODUCT:F01"]["schema"] = "OTHER"
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.MISMATCH)

    def test_proof_evidence_path_tamper_detected(self):
        dossier = nominal_dossier()
        dossier["proofs"]["PRODUCT:F01"]["evidence_path"] = "/abs/path"
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_acceptance_failure_and_mismatch_detected(self):
        dossier = nominal_dossier()
        dossier["acceptance"]["records"][0]["passed"] = False
        dossier["acceptance"]["records"][0]["returncode"] = 1
        dossier["acceptance"]["overall_passed"] = False
        dossier["acceptance"]["verdict"] = "FAIL"
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.ACCEPTANCE_FAILED)
        dossier = nominal_dossier()
        dossier["acceptance"]["count"] = 5
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.MISMATCH)

    def test_scope_guard_digest_tamper_detected(self):
        dossier = nominal_dossier()
        dossier["scope_guard"]["grants_sha256"] = SHA_OTHER
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.MISMATCH)
        dossier = nominal_dossier()
        dossier["scope_guard"]["mission_scopes_sha256"] = SHA_OTHER
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.MISMATCH)
        dossier = nominal_dossier()
        dossier["scope_guard"]["schema"] = "OTHER"
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_dossier_digest_tamper_detected(self):
        dossier = nominal_dossier()
        dossier["acceptance"]["records"][0]["stdout"] = "tampered\n"
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.MISMATCH)
        dossier = nominal_dossier()
        dossier["dossier_sha256"] = SHA_OTHER
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier)
        self.assertEqual(ctx.exception.reason, fp.MISMATCH)

    def test_dossier_bound_scope_snapshot_check(self):
        dossier = nominal_dossier()
        self.assertTrue(fp.verify_dossier(dossier, grants=grants(),
                                          mission_scopes=mission_scopes()))
        changed = grants()
        changed["grants"] = ["write:missions"]
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier, grants=changed,
                              mission_scopes=mission_scopes())
        self.assertEqual(ctx.exception.reason, fp.SCOPE_MUTATED)
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_dossier(dossier, grants=grants())
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_dossier_bytes_and_sha(self):
        dossier = nominal_dossier()
        raw = fp.dossier_bytes(dossier)
        self.assertEqual(raw, (fp.canonical(dossier) + "\n").encode("utf-8"))
        self.assertEqual(fp.dossier_sha256(dossier), dossier["dossier_sha256"])
        body = {k: v for k, v in dossier.items() if k != "dossier_sha256"}
        self.assertEqual(fp.sha256_hex(fp.canonical(body).encode("utf-8")),
                         fp.dossier_sha256(dossier))

    def test_dossier_bytes_refuses_invalid(self):
        dossier = nominal_dossier()
        dossier["product_qualified"] = True
        with self.assertRaises(fp.Refusal) as ctx:
            fp.dossier_bytes(dossier)
        self.assertEqual(ctx.exception.reason, fp.QUALIFICATION_CLAIM)


class TestReadinessReceipt(unittest.TestCase):
    def test_nominal_receipt_is_local_only(self):
        dossier = nominal_dossier()
        receipt = fp.issue_readiness_receipt(
            dossier, grants=grants(), mission_scopes=mission_scopes())
        self.assertEqual(receipt["schema"], fp.READINESS_RECEIPT_SCHEMA)
        self.assertEqual(receipt["scope"], fp.LOCAL_READINESS_SCOPE)
        self.assertIs(receipt["product_qualified"], False)
        self.assertEqual(receipt["qualification_claim"], "NONE")
        self.assertEqual(receipt["verdict"], "LOCAL_READINESS_PASS")
        self.assertEqual(receipt["dossier_sha256"], dossier["dossier_sha256"])
        self.assertEqual(receipt["receipt_hashes"],
                         {"PRODUCT:F01": SHA_F01, "PRODUCT:F02": SHA_F02})
        self.assertTrue(receipt["acceptance_overall_passed"])
        self.assertTrue(fp.verify_readiness_receipt(receipt, dossier))
        self.assertFalse(fp.claims_qualification(
            f"{receipt['scope']} {receipt['verdict']}"))

    def test_issue_refused_when_scope_mutated(self):
        dossier = nominal_dossier()
        changed = mission_scopes()
        changed["covered"] = ["M06"]
        with self.assertRaises(fp.Refusal) as ctx:
            fp.issue_readiness_receipt(dossier, grants=grants(),
                                       mission_scopes=changed)
        self.assertEqual(ctx.exception.reason, fp.SCOPE_MUTATED)

    def test_issue_requires_both_snapshots(self):
        dossier = nominal_dossier()
        with self.assertRaises(fp.Refusal) as ctx:
            fp.issue_readiness_receipt(dossier, grants=grants())
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)

    def test_receipt_refuses_qualification_fields(self):
        dossier = nominal_dossier()
        receipt = fp.issue_readiness_receipt(dossier)
        qualified = dict(receipt, product_qualified=True)
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_readiness_receipt(qualified, dossier)
        self.assertEqual(ctx.exception.reason, fp.QUALIFICATION_CLAIM)
        wrong_scope = dict(receipt, scope="product qualified")
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_readiness_receipt(wrong_scope, dossier)
        self.assertEqual(ctx.exception.reason, fp.QUALIFICATION_CLAIM)
        claim_flag = dict(receipt, qualification_claim="PRODUCT_QUALIFIED")
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_readiness_receipt(claim_flag, dossier)
        self.assertEqual(ctx.exception.reason, fp.QUALIFICATION_CLAIM)

    def test_receipt_binding_tamper_detected(self):
        dossier = nominal_dossier()
        receipt = fp.issue_readiness_receipt(dossier)
        for key, value in (
            ("schema", "OTHER"),
            ("criterion_id", "OTHER"),
            ("verdict", "QUALIFIED"),
            ("dossier_sha256", SHA_OTHER),
            ("receipt_hashes", {"PRODUCT:F01": SHA_F01,
                                "PRODUCT:F02": SHA_OTHER}),
            ("acceptance_overall_passed", False),
            ("grants_sha256", SHA_OTHER),
            ("mission_scopes_sha256", SHA_OTHER),
        ):
            with self.subTest(key=key):
                tampered = dict(receipt, **{key: value})
                with self.assertRaises(fp.Refusal) as ctx:
                    fp.verify_readiness_receipt(tampered, dossier)
                self.assertIn(ctx.exception.reason,
                              (fp.MISMATCH, fp.QUALIFICATION_CLAIM))

    def test_verify_receipt_rejects_non_dict_and_bad_dossier(self):
        dossier = nominal_dossier()
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_readiness_receipt([], dossier)
        self.assertEqual(ctx.exception.reason, fp.INPUT_INVALID)
        receipt = fp.issue_readiness_receipt(dossier)
        broken = dict(dossier, product_qualified=True)
        with self.assertRaises(fp.Refusal) as ctx:
            fp.verify_readiness_receipt(receipt, broken)
        self.assertEqual(ctx.exception.reason, fp.QUALIFICATION_CLAIM)

    def test_receipt_json_roundtrip(self):
        import json

        dossier = nominal_dossier()
        receipt = fp.issue_readiness_receipt(dossier)
        reloaded = json.loads(fp.canonical(receipt))
        self.assertTrue(fp.verify_readiness_receipt(reloaded, dossier))


class TestEndToEndLocalAcceptance(unittest.TestCase):
    def test_local_acceptance_batch_feeds_dossier_and_receipt(self):
        commands = [
            fp.make_command(["python3", "-c", "print('F01 local proof ok')"],
                            "F01 local acceptance"),
            fp.make_command(["python3", "-c", "print('F02 local proof ok')"],
                            "F02 local acceptance"),
        ]
        batch = fp.run_acceptance_batch(commands, timeout=30)
        self.assertEqual(batch["verdict"], "PASS")
        dossier = fp.build_finish_dossier(
            both_proofs(), grants=grants(), mission_scopes=mission_scopes(),
            acceptance_records=batch["results"])
        self.assertTrue(fp.verify_dossier(dossier, grants=grants(),
                                          mission_scopes=mission_scopes()))
        receipt = fp.issue_readiness_receipt(
            dossier, grants=grants(), mission_scopes=mission_scopes())
        self.assertTrue(fp.verify_readiness_receipt(receipt, dossier))
        self.assertIs(receipt["product_qualified"], False)
        self.assertEqual(set(receipt["receipt_hashes"]),
                         {"PRODUCT:F01", "PRODUCT:F02"})

    def test_failed_local_acceptance_blocks_dossier(self):
        commands = [
            fp.make_command(["python3", "-c", "print('ok')"], "ok"),
            fp.make_command(["python3", "-c", "import sys; sys.exit(4)"],
                            "failing"),
        ]
        batch = fp.run_acceptance_batch(commands, timeout=30)
        self.assertEqual(batch["verdict"], "FAIL")
        with self.assertRaises(fp.Refusal) as ctx:
            fp.build_finish_dossier(
                both_proofs(), grants=grants(),
                mission_scopes=mission_scopes(),
                acceptance_records=batch["results"])
        self.assertEqual(ctx.exception.reason, fp.ACCEPTANCE_FAILED)


if __name__ == "__main__":
    unittest.main()
