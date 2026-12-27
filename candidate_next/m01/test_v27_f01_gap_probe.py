"""Tests for the V27-M01 bounded PRODUCT:F01 roadmap-gap probe."""
from __future__ import annotations

import io
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_f01_gap_probe as probe  # noqa: E402

SHA_A = "a" * 64
SHA_B = "b" * 64


def evidence(**overrides):
    base = {
        "id": "f01-profils-natif",
        "ref": "PRODUCT:F01",
        "source": "docs/oracle/reuse/CAPABILITES.md",
        "sha256": SHA_A,
        "finding": "Aucune preuve locale de generation des profils depuis SHA canon.",
        "gap": True,
    }
    base.update(overrides)
    return base


def payload(items=None, **overrides):
    base = {
        "criterion_id": "PRODUCT:F01",
        "evidence": [evidence()] if items is None else items,
        "external_effects": [],
    }
    base.update(overrides)
    return base


def run_main(raw_input, argv=None):
    stdout = io.StringIO()
    rc = probe.main(argv or [], stdin=io.StringIO(raw_input), stdout=stdout)
    return rc, json.loads(stdout.getvalue())


class NominalTests(unittest.TestCase):
    def test_records_f01_gap_evidence_in_dossier_output(self):
        report = probe.probe_f01_gap(payload())
        self.assertEqual(report["status"], "ACCEPTED")
        self.assertEqual(report["criterion_id"], "PRODUCT:F01")
        self.assertEqual(report["verdict"], "GAP_RECORDED")
        self.assertEqual(report["gap_count"], 1)
        self.assertEqual(len(report["gap_evidence"]), 1)
        rec = report["gap_evidence"][0]
        self.assertEqual(rec["id"], "f01-profils-natif")
        self.assertEqual(rec["sha256"], SHA_A)
        self.assertTrue(rec["anchored_f01"])
        self.assertTrue(rec["gap"])
        self.assertTrue(report["dossier"]["gap_evidence_recorded"])
        self.assertEqual(report["dossier"]["verdict"], "GAP_RECORDED")
        self.assertEqual(len(report["dossier"]["gaps"]), 1)
        self.assertEqual(report["external_effects"], [])
        self.assertRegex(report["probe_sha256"], r"^[0-9a-f]{64}$")

    def test_probe_hash_binds_canonical_dossier(self):
        report = probe.probe_f01_gap(payload())
        claimed = report["probe_sha256"]
        body = {k: v for k, v in report.items() if k != "probe_sha256"}
        self.assertEqual(claimed, probe.digest(probe.canonical(body).encode("utf-8")))
        self.assertEqual(probe.export_json(report), probe.canonical(report))

    def test_deterministic_and_order_independent(self):
        first = evidence(id="b-item", ref="PRODUCT:F01", gap=False, finding="Profil verifie.")
        second = evidence(id="a-item", ref="PRODUCT:F01:role", sha256=SHA_B)
        report_1 = probe.probe_f01_gap(payload([first, second]))
        report_2 = probe.probe_f01_gap(payload([second, first]))
        self.assertEqual(probe.export_json(report_1), probe.export_json(report_2))
        ids = [r["id"] for r in report_1["gap_evidence"]]
        self.assertEqual(ids, ["b-item", "a-item"])
        self.assertEqual(report_1["verdict"], "GAP_RECORDED")

    def test_no_gap_observed_is_accepted_but_not_claimed_as_qualification(self):
        report = probe.probe_f01_gap(
            payload([evidence(gap=False, finding="Profil present, aucune derive observee.")])
        )
        self.assertEqual(report["status"], "ACCEPTED")
        self.assertEqual(report["verdict"], "NO_GAP_OBSERVED")
        self.assertEqual(report["gap_count"], 0)
        self.assertEqual(report["dossier"]["gaps"], [])
        self.assertIn("not product qualification", report["scope"])

    def test_non_f01_records_are_ignored_when_f01_record_present(self):
        items = [
            evidence(),
            evidence(id="other", ref="PRODUCT:F25", sha256=SHA_B, gap=False),
        ]
        report = probe.probe_f01_gap(payload(items))
        self.assertEqual(report["status"], "ACCEPTED")
        self.assertEqual(report["evidence_count"], 1)
        self.assertEqual([r["id"] for r in report["gap_evidence"]], ["f01-profils-natif"])

    def test_cli_rc_zero_on_accepted_probe(self):
        rc, report = run_main(json.dumps(payload()))
        self.assertEqual(rc, 0)
        self.assertEqual(report["status"], "ACCEPTED")
        self.assertEqual(report["verdict"], "GAP_RECORDED")

    def test_cli_reads_input_file_without_writing_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            in_path = pathlib.Path(tmp) / "probe_input.json"
            in_path.write_text(json.dumps(payload()), encoding="utf-8")
            stdout = io.StringIO()
            rc = probe.main(["--input", str(in_path)], stdout=stdout)
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(stdout.getvalue())["status"], "ACCEPTED")
            self.assertEqual(sorted(p.name for p in pathlib.Path(tmp).iterdir()), ["probe_input.json"])


class NegativeTests(unittest.TestCase):
    def test_reject_when_f01_evidence_missing_empty_list(self):
        report = probe.probe_f01_gap(payload([]))
        self.assertEqual(report["status"], "REJECTED")
        self.assertEqual(report["reason"], "MISSING_F01_EVIDENCE")
        self.assertEqual(report["gap_evidence"], [])
        self.assertFalse(report["dossier"]["gap_evidence_recorded"])

    def test_reject_when_only_non_f01_evidence_present(self):
        report = probe.probe_f01_gap(
            payload([evidence(ref="PRODUCT:F25", id="f25-only")])
        )
        self.assertEqual(report["status"], "REJECTED")
        self.assertEqual(report["reason"], "MISSING_F01_EVIDENCE")

    def test_reject_f01_lookalike_ref_is_not_anchored(self):
        report = probe.probe_f01_gap(payload([evidence(ref="PRODUCT:F010")]))
        self.assertEqual(report["status"], "REJECTED")
        self.assertEqual(report["reason"], "MISSING_F01_EVIDENCE")

    def test_cli_rc_nonzero_when_f01_evidence_missing(self):
        rc, report = run_main(json.dumps(payload([])))
        self.assertNotEqual(rc, 0)
        self.assertEqual(report["status"], "REJECTED")
        self.assertEqual(report["reason"], "MISSING_F01_EVIDENCE")

    def test_reject_declared_external_effects(self):
        report = probe.probe_f01_gap(payload(external_effects=["network:github"]))
        self.assertEqual(report["status"], "REJECTED")
        self.assertEqual(report["reason"], "EXTERNAL_EFFECTS")

    def test_reject_embedded_external_effect_key_in_evidence(self):
        bad = evidence(subprocess=["git push"])
        report = probe.probe_f01_gap(payload([bad]))
        self.assertEqual(report["status"], "REJECTED")
        self.assertEqual(report["reason"], "EXTERNAL_EFFECTS")
        self.assertTrue(report["detected_external_effects"])

    def test_reject_external_effect_key_at_top_level(self):
        report = probe.probe_f01_gap(payload(network=True))
        self.assertEqual(report["status"], "REJECTED")
        self.assertEqual(report["reason"], "EXTERNAL_EFFECTS")

    def test_reject_falsey_effect_declarations_are_not_flagged(self):
        clean = probe.probe_f01_gap(payload(network=False, subprocess=[]))
        # Falsey declarations are ignored as effect markers but still unknown keys.
        self.assertEqual(clean["status"], "REJECTED")
        self.assertEqual(clean["reason"], "INVALID_INPUT")

    def test_validate_dossier_rejects_output_with_external_effects(self):
        dossier = probe.probe_f01_gap(payload())
        dossier["external_effects"] = ["deploy"]
        with self.assertRaises(probe.ProbeInputError) as ctx:
            probe.validate_dossier(dossier)
        self.assertEqual(ctx.exception.reason, "EXTERNAL_EFFECTS")

    def test_validate_dossier_rejects_nested_effect_in_output(self):
        dossier = probe.probe_f01_gap(payload())
        dossier["dossier"]["side_effects"] = True
        with self.assertRaises(probe.ProbeInputError) as ctx:
            probe.validate_dossier(dossier)
        self.assertEqual(ctx.exception.reason, "EXTERNAL_EFFECTS")

    def test_cli_rc_nonzero_when_output_contains_external_effects(self):
        rc, report = run_main(json.dumps(payload(external_effects=["write"])))
        self.assertNotEqual(rc, 0)
        self.assertEqual(report["reason"], "EXTERNAL_EFFECTS")

    def test_invalid_json_rejected(self):
        rc, report = run_main("{not-json")
        self.assertNotEqual(rc, 0)
        self.assertEqual(report["reason"], "INVALID_JSON")

    def test_non_object_input_rejected(self):
        report = probe.probe_f01_gap(["PRODUCT:F01"])
        self.assertEqual(report["status"], "REJECTED")
        self.assertEqual(report["reason"], "INVALID_INPUT")

    def test_wrong_criterion_rejected(self):
        report = probe.probe_f01_gap(payload(criterion_id="PRODUCT:F02"))
        self.assertEqual(report["reason"], "INVALID_CRITERION")

    def test_unknown_top_level_key_rejected(self):
        report = probe.probe_f01_gap(payload(note="extra"))
        self.assertEqual(report["reason"], "INVALID_INPUT")

    def test_malformed_evidence_records_rejected(self):
        cases = [
            "not-an-object",
            {k: v for k, v in evidence().items() if k != "sha256"},
            evidence(sha256="A" * 64),
            evidence(sha256="a" * 63),
            evidence(id="bad id!"),
            evidence(finding="   "),
            evidence(gap="yes"),
            evidence(ref=""),
            evidence(unknown_key="x"),
        ]
        for bad in cases:
            with self.subTest(bad=bad):
                report = probe.probe_f01_gap(payload([bad]))
                self.assertEqual(report["status"], "REJECTED")
                self.assertEqual(report["reason"], "INVALID_EVIDENCE")

    def test_duplicate_evidence_id_rejected(self):
        report = probe.probe_f01_gap(payload([evidence(), evidence(finding="autre")]))
        self.assertEqual(report["reason"], "DUPLICATE_EVIDENCE_ID")

    def test_unreadable_input_file_rejected(self):
        stdout = io.StringIO()
        rc = probe.main(["--input", "/nonexistent/f01_probe_input.json"], stdout=stdout)
        self.assertNotEqual(rc, 0)
        self.assertEqual(json.loads(stdout.getvalue())["reason"], "INPUT_UNREADABLE")


class BoundaryTests(unittest.TestCase):
    def test_max_evidence_records_accepted(self):
        items = [evidence(id=f"item-{i:02d}", sha256=SHA_A) for i in range(probe.MAX_EVIDENCE)]
        report = probe.probe_f01_gap(payload(items))
        self.assertEqual(report["status"], "ACCEPTED")
        self.assertEqual(report["evidence_count"], probe.MAX_EVIDENCE)

    def test_one_over_max_evidence_rejected(self):
        items = [
            evidence(id=f"item-{i:02d}", sha256=SHA_A)
            for i in range(probe.MAX_EVIDENCE + 1)
        ]
        report = probe.probe_f01_gap(payload(items))
        self.assertEqual(report["reason"], "LIMIT_EXCEEDED")

    def test_max_finding_length_accepted_and_exceeded_rejected(self):
        ok = probe.probe_f01_gap(
            payload([evidence(finding="x" * probe.MAX_FINDING_CHARS)])
        )
        self.assertEqual(ok["status"], "ACCEPTED")
        too_long = probe.probe_f01_gap(
            payload([evidence(finding="x" * (probe.MAX_FINDING_CHARS + 1))])
        )
        self.assertEqual(too_long["reason"], "INVALID_EVIDENCE")

    def test_oversized_total_input_rejected(self):
        big = evidence(finding="x" * probe.MAX_FINDING_CHARS)
        items = [
            dict(big, id=f"item-{i:02d}", sha256=SHA_A)
            for i in range(probe.MAX_EVIDENCE)
        ]
        # 32 * ~2 KiB exceeds the 64 KiB canonical input budget.
        raw = payload(items)
        self.assertGreater(len(probe.canonical(raw).encode("utf-8")), probe.MAX_TOTAL_BYTES)
        report = probe.probe_f01_gap(raw)
        self.assertEqual(report["status"], "REJECTED")
        self.assertEqual(report["reason"], "LIMIT_EXCEEDED")

    def test_ref_prefixes_anchored_to_f01(self):
        for ref in ("PRODUCT:F01", "PRODUCT:F01:profils", "PRODUCT:F01/drift"):
            with self.subTest(ref=ref):
                report = probe.probe_f01_gap(payload([evidence(ref=ref)]))
                self.assertEqual(report["status"], "ACCEPTED")

    def test_finding_free_text_never_triggers_external_effect_detection(self):
        report = probe.probe_f01_gap(
            payload([evidence(finding="Aucun appel network ni subprocess observe (rapport).")])
        )
        self.assertEqual(report["status"], "ACCEPTED")
        self.assertEqual(report["external_effects"], [])

    def test_effect_detection_handles_cyclic_like_depth_and_nested_lists(self):
        nested = {"__root__": [{"outer": [{"network_calls": 3}]}]}
        found = probe.detect_external_effects(nested)
        self.assertTrue(any("network_calls" in p for p in found))

    def test_rejected_output_is_deterministic(self):
        a = probe.probe_f01_gap(payload([]))
        b = probe.probe_f01_gap(payload([]))
        self.assertEqual(probe.export_json(a), probe.export_json(b))
        self.assertEqual(a["probe_sha256"], b["probe_sha256"])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
