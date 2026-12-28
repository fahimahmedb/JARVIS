"""Tests for Wave 3 M01 batch concurrency rung advisor (V28-W3-M01-PERF-FRONTIER).

Covers nominal, boundary, empty-input and adversarial/negative behaviors with
zero skipped cases. Pure stdlib, in-memory only, zero network, zero side
effects.
"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v28_w3_perf_frontier as mod  # noqa: E402

PROJECT = "JARVIS"
BASE_SHA = "9fae8d2261bfb10d469ac0c897d2d8143c05caa0"


def rung_pin(rungs):
    return hashlib.sha256(
        json.dumps(
            sorted(rungs, key=lambda item: item["id"]),
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


def default_rungs():
    return [
        {"id": "rung_x1", "concurrency": 1},
        {"id": "rung_x2", "concurrency": 2},
        {"id": "rung_x4", "concurrency": 4},
    ]


def make_request(
    *,
    schema=mod.REQUEST_SCHEMA,
    project=PROJECT,
    base_sha=BASE_SHA,
    headroom=256.0,
    max_concurrency=8,
    cpu_count=2,
    available_ram_mib=1024.0,
    batch_id="batch_w3_01",
    task_count=7,
    per_task_ram=200.0,
    per_task_cpu=1,
    rungs=None,
    ladder_pin=None,
    ladder_project=PROJECT,
    ladder_base_sha=BASE_SHA,
):
    if rungs is None:
        rungs = default_rungs()
    if ladder_pin is None:
        ladder_pin = rung_pin(rungs)
    return {
        "schema": schema,
        "project": project,
        "base_sha": base_sha,
        "policy": {
            "project": project,
            "base_sha": base_sha,
            "min_memory_headroom_mib": headroom,
            "max_total_concurrency": max_concurrency,
        },
        "resources": {
            "cpu_count": cpu_count,
            "available_ram_mib": available_ram_mib,
        },
        "batch": {
            "project": project,
            "base_sha": base_sha,
            "batch_id": batch_id,
            "task_count": task_count,
            "per_task_peak_ram_mib": per_task_ram,
            "per_task_cpu_slots": per_task_cpu,
        },
        "ladder": {
            "project": ladder_project,
            "base_sha": ladder_base_sha,
            "sha256": ladder_pin,
            "rungs": rungs,
        },
    }


def evaluation_by_id(report, rung_id):
    for evaluation in report["evaluations"]:
        if evaluation["rung_id"] == rung_id:
            return evaluation
    raise AssertionError(f"no evaluation for {rung_id}")


class NominalTests(unittest.TestCase):
    def test_recommended_highest_admissible_rung(self):
        report = mod.advise(make_request())
        self.assertEqual(report["verdict"], mod.VERDICT_RECOMMENDED)
        self.assertEqual(report["reason"], mod.REASON_RECOMMENDATION_AVAILABLE)
        self.assertEqual(report["unknowns"], [])
        # capacity = 1024 - 256 = 768 MiB, cpu_count = 2.
        x1 = evaluation_by_id(report, "rung_x1")
        x2 = evaluation_by_id(report, "rung_x2")
        x4 = evaluation_by_id(report, "rung_x4")
        self.assertTrue(x1["admissible"])
        self.assertTrue(x2["admissible"])
        self.assertFalse(x4["admissible"])
        self.assertEqual(x4["reason"], mod.REASON_CPU_CAP_EXCEEDED)
        self.assertEqual(x2["waves"], 4)  # ceil(7 / 2)
        self.assertEqual(x1["waves"], 7)
        self.assertIsNone(x1["reason"])
        self.assertIsNone(x1["detail"])
        recommendation = report["recommendation"]
        self.assertEqual(recommendation["rung_id"], "rung_x2")
        self.assertEqual(recommendation["concurrency"], 2)
        self.assertEqual(recommendation["projected_peak_ram_mib"], 400.0)
        self.assertEqual(recommendation["memory_headroom_remaining_mib"], 624.0)
        self.assertEqual(
            report["counts"],
            {"rungs": 3, "admissible": 2, "disqualified": 1},
        )

    def test_report_schema_and_provenance_digests(self):
        request = make_request()
        report = mod.advise(request)
        self.assertEqual(report["schema"], mod.OUTPUT_SCHEMA)
        self.assertEqual(report["project"], PROJECT)
        self.assertEqual(report["base_sha"], BASE_SHA)
        self.assertEqual(
            report["request_sha256"], mod.provenance_digest(request)
        )
        self.assertEqual(
            report["rungs_sha256"], mod.ladder_digest(sorted(default_rungs(), key=lambda r: r["id"]))
        )
        self.assertEqual(mod.report_digest(report), report["report_sha256"])
        canonical = mod.render_json(report)
        self.assertEqual(json.loads(canonical), report)
        # Canonical form is stable and compact: no pretty-print separators.
        # Spaces may still occur inside string values (human-readable details).
        self.assertEqual(canonical, mod.canonical_json(report))
        self.assertNotIn(", ", canonical)
        self.assertNotIn(": ", canonical)

    def test_advisory_digest_binds_content(self):
        base_report = mod.advise(make_request())
        tight_report = mod.advise(make_request(cpu_count=1))
        self.assertNotEqual(
            base_report["advisory_sha256"], tight_report["advisory_sha256"]
        )

    def test_deterministic_across_calls(self):
        request = make_request()
        first = mod.advise(request)
        second = mod.advise(copy.deepcopy(request))
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))

    def test_order_independent_report(self):
        rungs = default_rungs()
        shuffled = [rungs[2], rungs[0], rungs[1]]
        first = mod.advise(make_request(rungs=shuffled))
        second = mod.advise(make_request(rungs=rungs))
        self.assertEqual(first["advisory_sha256"], second["advisory_sha256"])
        self.assertEqual(first["rungs_sha256"], second["rungs_sha256"])
        self.assertEqual(first["evaluations"], second["evaluations"])
        self.assertNotEqual(first["request_sha256"], second["request_sha256"])
        self.assertEqual(
            [item["rung_id"] for item in first["evaluations"]],
            ["rung_x1", "rung_x2", "rung_x4"],
        )

    def test_tie_broken_by_smallest_rung_id(self):
        rungs = [
            {"id": "b_same", "concurrency": 2},
            {"id": "a_same", "concurrency": 2},
        ]
        report = mod.advise(make_request(rungs=rungs))
        self.assertEqual(report["verdict"], mod.VERDICT_RECOMMENDED)
        self.assertEqual(report["recommendation"]["rung_id"], "a_same")

    def test_assess_alias_matches_advise(self):
        request = make_request()
        self.assertEqual(mod.assess(copy.deepcopy(request)), mod.advise(request))

    def test_request_not_mutated(self):
        request = make_request()
        before = copy.deepcopy(request)
        mod.advise(request)
        self.assertEqual(request, before)

    def test_integer_ram_evidence_accepted_and_normalized(self):
        report = mod.advise(make_request(available_ram_mib=1024, per_task_ram=200))
        self.assertEqual(report["verdict"], mod.VERDICT_RECOMMENDED)
        recommendation = report["recommendation"]
        self.assertIsInstance(recommendation["memory_headroom_remaining_mib"], float)
        self.assertEqual(recommendation["memory_headroom_remaining_mib"], 624.0)


class BoundaryTests(unittest.TestCase):
    def test_cpu_and_ram_exact_fit_are_admissible(self):
        # cpu slots 4 == cpu_count 4 and projected RAM 800 == capacity 800.
        request = make_request(
            headroom=200.0, cpu_count=4, available_ram_mib=1000.0
        )
        report = mod.advise(request)
        x4 = evaluation_by_id(report, "rung_x4")
        self.assertTrue(x4["admissible"])
        self.assertEqual(report["recommendation"]["rung_id"], "rung_x4")

    def test_concurrency_equal_to_policy_cap_is_admissible(self):
        request = make_request(max_concurrency=2, cpu_count=2)
        report = mod.advise(request)
        x2 = evaluation_by_id(report, "rung_x2")
        self.assertTrue(x2["admissible"])
        self.assertEqual(report["recommendation"]["rung_id"], "rung_x2")

    def test_concurrency_one_above_policy_cap_refused_rung(self):
        request = make_request(max_concurrency=1)
        report = mod.advise(request)
        x2 = evaluation_by_id(report, "rung_x2")
        self.assertFalse(x2["admissible"])
        self.assertEqual(x2["reason"], mod.REASON_POLICY_CONCURRENCY_CAP)
        self.assertEqual(report["recommendation"]["rung_id"], "rung_x1")

    def test_ram_headroom_boundary_disqualifies_above(self):
        # capacity 799.9 < projected 800 for rung_x4; rung_x2 still fits.
        request = make_request(
            headroom=200.0, cpu_count=4, available_ram_mib=999.9
        )
        report = mod.advise(request)
        x4 = evaluation_by_id(report, "rung_x4")
        self.assertEqual(x4["reason"], mod.REASON_RAM_HEADROOM_REQUIRED)
        self.assertEqual(report["recommendation"]["rung_id"], "rung_x2")

    def test_ram_evidence_below_headroom_is_insufficient(self):
        # capacity 100 - 256 < 0 => no rung can fit, but evidence is complete.
        request = make_request(available_ram_mib=100.0)
        report = mod.advise(request)
        x1 = evaluation_by_id(report, "rung_x1")
        self.assertEqual(x1["reason"], mod.REASON_RAM_EVIDENCE_INSUFFICIENT)
        self.assertEqual(report["verdict"], mod.VERDICT_NO_ADMISSIBLE_RUNG)
        self.assertIsNone(report["recommendation"])
        self.assertIsNone(report["reason"])
        self.assertEqual(report["unknowns"], [])

    def test_zero_headroom_policy_boundary_is_admissible(self):
        request = make_request(headroom=0.0, cpu_count=4, available_ram_mib=800.0)
        report = mod.advise(request)
        self.assertTrue(evaluation_by_id(report, "rung_x4")["admissible"])
        self.assertEqual(report["recommendation"]["rung_id"], "rung_x4")

    def test_all_rungs_over_cap_yields_no_admissible_rung(self):
        rungs = [
            {"id": "rung_hi2", "concurrency": 2},
            {"id": "rung_hi4", "concurrency": 4},
        ]
        request = make_request(max_concurrency=1, rungs=rungs)
        report = mod.advise(request)
        self.assertEqual(report["verdict"], mod.VERDICT_NO_ADMISSIBLE_RUNG)
        self.assertEqual(report["counts"]["admissible"], 0)
        for evaluation in report["evaluations"]:
            self.assertEqual(evaluation["reason"], mod.REASON_POLICY_CONCURRENCY_CAP)


class EmptyAndUnknownTests(unittest.TestCase):
    def test_empty_ladder_yields_explicit_unknown(self):
        report = mod.advise(make_request(rungs=[]))
        self.assertEqual(report["verdict"], mod.VERDICT_UNKNOWN)
        self.assertEqual(report["reason"], mod.REASON_NO_RUNG_EVIDENCE)
        self.assertEqual(report["unknowns"], [mod.REASON_NO_RUNG_EVIDENCE])
        self.assertIsNone(report["recommendation"])
        self.assertEqual(
            report["counts"], {"rungs": 0, "admissible": 0, "disqualified": 0}
        )
        self.assertEqual(report["rungs_sha256"], mod.ladder_digest([]))
        self.assertEqual(report["evaluations"], [])

    def test_missing_cpu_evidence_yields_unknown(self):
        report = mod.advise(make_request(cpu_count=None))
        self.assertEqual(report["verdict"], mod.VERDICT_UNKNOWN)
        self.assertEqual(report["reason"], mod.REASON_MISSING_CPU_EVIDENCE)
        self.assertIn(mod.REASON_MISSING_CPU_EVIDENCE, report["unknowns"])
        self.assertIsNone(report["recommendation"])
        self.assertEqual(
            evaluation_by_id(report, "rung_x1")["reason"],
            mod.REASON_MISSING_CPU_EVIDENCE,
        )

    def test_missing_ram_evidence_yields_unknown(self):
        report = mod.advise(make_request(available_ram_mib=None))
        self.assertEqual(report["verdict"], mod.VERDICT_UNKNOWN)
        self.assertEqual(report["reason"], mod.REASON_MISSING_RAM_EVIDENCE)
        self.assertEqual(
            evaluation_by_id(report, "rung_x1")["reason"],
            mod.REASON_MISSING_RAM_EVIDENCE,
        )
        # rung_x4 is decided statically by CPU before RAM evidence matters.
        self.assertEqual(
            evaluation_by_id(report, "rung_x4")["reason"],
            mod.REASON_CPU_CAP_EXCEEDED,
        )

    def test_both_evidence_null_lists_unknowns_in_precedence_order(self):
        report = mod.advise(
            make_request(cpu_count=None, available_ram_mib=None, rungs=[])
        )
        self.assertEqual(report["verdict"], mod.VERDICT_UNKNOWN)
        self.assertEqual(
            report["unknowns"],
            [
                mod.REASON_NO_RUNG_EVIDENCE,
                mod.REASON_MISSING_CPU_EVIDENCE,
                mod.REASON_MISSING_RAM_EVIDENCE,
            ],
        )
        self.assertEqual(report["reason"], mod.REASON_NO_RUNG_EVIDENCE)

    def test_static_refusal_wins_over_missing_evidence(self):
        # rung_x4 exceeds the policy cap: decided statically even with null CPU.
        report = mod.advise(make_request(cpu_count=None, max_concurrency=1))
        self.assertEqual(report["verdict"], mod.VERDICT_UNKNOWN)
        self.assertEqual(
            evaluation_by_id(report, "rung_x4")["reason"],
            mod.REASON_POLICY_CONCURRENCY_CAP,
        )
        self.assertEqual(
            evaluation_by_id(report, "rung_x1")["reason"],
            mod.REASON_MISSING_CPU_EVIDENCE,
        )


class RefusalTests(unittest.TestCase):
    def assert_refusal(self, code, request, path_prefix=None):
        with self.assertRaises(mod.Refusal) as caught:
            mod.advise(request)
        self.assertEqual(caught.exception.code, code)
        if path_prefix is not None:
            self.assertTrue(
                caught.exception.path.startswith(path_prefix),
                f"unexpected path {caught.exception.path!r}",
            )
        return caught.exception

    def test_non_mapping_request(self):
        for bad in (None, [], "request", 7):
            with self.subTest(bad=type(bad).__name__):
                self.assert_refusal("REQUEST_SHAPE_INVALID", bad)

    def test_missing_envelope_field(self):
        request = make_request()
        del request["policy"]
        self.assert_refusal("REQUEST_FIELDS_MISSING", request, "request")

    def test_unexpected_envelope_field(self):
        request = make_request()
        request["extra"] = True
        self.assert_refusal("REQUEST_FIELDS_UNEXPECTED", request, "request")

    def test_wrong_schema(self):
        self.assert_refusal(
            "REQUEST_SCHEMA_INVALID",
            make_request(schema="JARVIS-M01-V28-W3-PERF-FRONTIER-REQUEST/2"),
            "request.schema",
        )

    def test_invalid_project(self):
        for bad in ("", "bad project", "x" * 65, 5):
            with self.subTest(bad=bad):
                self.assert_refusal("PROJECT_INVALID", make_request(project=bad))

    def test_invalid_base_sha(self):
        for bad in ("0" * 39, "Z" * 40, "A" * 40, "g" * 40, None):
            with self.subTest(bad=str(bad)[:8]):
                self.assert_refusal("BASE_SHA_INVALID", make_request(base_sha=bad))

    def test_policy_project_scope_mismatch(self):
        request = make_request()
        request["policy"]["project"] = "OTHER-PROJECT"
        self.assert_refusal("PROJECT_SCOPE_MISMATCH", request, "policy.project")

    def test_batch_project_scope_mismatch(self):
        request = make_request()
        request["batch"]["project"] = "OTHER-PROJECT"
        self.assert_refusal("PROJECT_SCOPE_MISMATCH", request, "batch.project")

    def test_ladder_project_scope_mismatch(self):
        request = make_request(ladder_project="OTHER-PROJECT")
        self.assert_refusal("PROJECT_SCOPE_MISMATCH", request, "ladder.project")

    def test_stale_base_sha_pins(self):
        stale = "0000000000000000000000000000000000000000"
        for section in ("policy", "batch", "ladder"):
            with self.subTest(section=section):
                request = make_request()
                request[section]["base_sha"] = stale
                self.assert_refusal(
                    "STALE_BASE_SHA_PIN", request, f"{section}.base_sha"
                )

    def test_invalid_policy_numbers(self):
        for headroom in (-1.0, float("nan"), float("inf"), True, "256"):
            with self.subTest(headroom=headroom):
                self.assert_refusal(
                    "POLICY_HEADROOM_INVALID", make_request(headroom=headroom)
                )
        for cap in (0, -1, 1025, True, "8", 2.0):
            with self.subTest(cap=cap):
                self.assert_refusal(
                    "POLICY_MAX_CONCURRENCY_INVALID",
                    make_request(max_concurrency=cap),
                )

    def test_policy_shape_errors(self):
        request = make_request()
        request["policy"] = "nope"
        self.assert_refusal("POLICY_SHAPE_INVALID", request, "policy")
        request = make_request()
        del request["policy"]["project"]
        self.assert_refusal("POLICY_FIELDS_MISSING", request, "policy")
        request = make_request()
        request["policy"]["unknown"] = 1
        self.assert_refusal("POLICY_FIELDS_UNEXPECTED", request, "policy")

    def test_invalid_resources(self):
        for cpu in (0, -1, 1025, True, 1.5, "2"):
            with self.subTest(cpu=cpu):
                self.assert_refusal(
                    "RESOURCES_CPU_COUNT_INVALID", make_request(cpu_count=cpu)
                )
        for ram in (-0.1, float("nan"), float("inf"), True, "1024"):
            with self.subTest(ram=ram):
                self.assert_refusal(
                    "RESOURCES_RAM_INVALID",
                    make_request(available_ram_mib=ram),
                )
        request = make_request()
        del request["resources"]["cpu_count"]
        self.assert_refusal("RESOURCES_FIELDS_MISSING", request, "resources")

    def test_invalid_batch_fields(self):
        for task_count in (0, -5, 1000001, True, 3.5):
            with self.subTest(task_count=task_count):
                self.assert_refusal(
                    "BATCH_TASK_COUNT_INVALID",
                    make_request(task_count=task_count),
                )
        for ram in (-1.0, float("nan"), "200"):
            with self.subTest(ram=ram):
                self.assert_refusal(
                    "BATCH_PER_TASK_RAM_INVALID", make_request(per_task_ram=ram)
                )
        for cpu in (0, True, 2.0):
            with self.subTest(cpu=cpu):
                self.assert_refusal(
                    "BATCH_PER_TASK_CPU_INVALID", make_request(per_task_cpu=cpu)
                )
        for batch_id in ("", " padded ", "x" * 97, "bad\nid", None):
            with self.subTest(batch_id=batch_id):
                self.assert_refusal(
                    "BATCH_ID_INVALID", make_request(batch_id=batch_id)
                )

    def test_ladder_shape_errors(self):
        request = make_request()
        request["ladder"]["rungs"] = {"id": "rung_x1", "concurrency": 1}
        self.assert_refusal("RUNGS_SHAPE_INVALID", request, "ladder.rungs")

    def test_ladder_pin_format(self):
        self.assert_refusal(
            "LADDER_PIN_SHA256_INVALID",
            make_request(ladder_pin="0" * 63),
            "ladder.sha256",
        )

    def test_stale_ladder_pin_binds_exact_ladder(self):
        # Pin computed over a different ladder than the one submitted.
        other = [{"id": "rung_x1", "concurrency": 1}]
        self.assert_refusal(
            "STALE_LADDER_PIN",
            make_request(rungs=default_rungs(), ladder_pin=rung_pin(other)),
            "ladder.sha256",
        )

    def test_ladder_pin_binds_concurrency_values(self):
        rungs = default_rungs()
        pin = rung_pin(rungs)
        tampered = [dict(rungs[0]), dict(rungs[1]), dict(rungs[2])]
        tampered[2]["concurrency"] = 3  # same ids, different concurrency
        self.assert_refusal(
            "STALE_LADDER_PIN",
            make_request(rungs=tampered, ladder_pin=pin),
            "ladder.sha256",
        )

    def test_rung_shape_errors(self):
        for bad_rung in (
            {"id": "rung_x1"},
            ["rung_x1", 1],
            "rung_x1",
        ):
            with self.subTest(bad_rung=bad_rung):
                rungs = [bad_rung]
                self.assert_refusal(
                    "RUNG_FIELDS_MISSING"
                    if isinstance(bad_rung, dict)
                    else "RUNG_SHAPE_INVALID",
                    make_request(rungs=rungs, ladder_pin="0" * 64),
                    "ladder.rungs[0]",
                )
        rungs = [{"id": "rung_x1", "concurrency": 1, "extra": 0}]
        self.assert_refusal(
            "RUNG_FIELDS_UNEXPECTED",
            make_request(rungs=rungs, ladder_pin="0" * 64),
            "ladder.rungs[0]",
        )

    def test_invalid_rung_ids(self):
        for bad_id in ("", "-lead", "bad id", "x" * 97, None, 5):
            with self.subTest(bad_id=str(bad_id)[:8]):
                rungs = [{"id": bad_id, "concurrency": 1}]
                self.assert_refusal(
                    "RUNG_ID_INVALID",
                    make_request(rungs=rungs, ladder_pin="0" * 64),
                    "ladder.rungs[0].id",
                )

    def test_duplicate_rung_ids(self):
        rungs = [
            {"id": "rung_dup", "concurrency": 1},
            {"id": "rung_dup", "concurrency": 2},
        ]
        self.assert_refusal(
            "DUPLICATE_RUNG_ID",
            make_request(rungs=rungs, ladder_pin="0" * 64),
            "ladder.rungs[1].id",
        )

    def test_invalid_rung_concurrency(self):
        for bad in (0, -1, 1025, True, 2.0, "2"):
            with self.subTest(bad=bad):
                rungs = [{"id": "rung_x1", "concurrency": bad}]
                self.assert_refusal(
                    "RUNG_CONCURRENCY_INVALID",
                    make_request(rungs=rungs, ladder_pin="0" * 64),
                    "ladder.rungs[0].concurrency",
                )

    def test_too_many_rungs(self):
        rungs = [
            {"id": f"rung_{index:03d}", "concurrency": 1}
            for index in range(mod.MAX_RUNGS + 1)
        ]
        self.assert_refusal(
            "TOO_MANY_RUNGS",
            make_request(rungs=rungs, ladder_pin="0" * 64),
            "ladder.rungs",
        )

    def test_no_partial_advisory_on_refusal(self):
        request = make_request()
        request["batch"]["task_count"] = 0
        with self.assertRaises(mod.Refusal):
            mod.advise(request)
        # The same envelope with a repaired field is fully admissible.
        request["batch"]["task_count"] = 7
        report = mod.advise(request)
        self.assertEqual(report["verdict"], mod.VERDICT_RECOMMENDED)


class DigestHelperTests(unittest.TestCase):
    def test_report_digest_requires_dict(self):
        with self.assertRaises(mod.Refusal) as caught:
            mod.report_digest(["not", "a", "report"])
        self.assertEqual(caught.exception.code, "REPORT_SHAPE_INVALID")

    def test_report_digest_detects_tampering(self):
        report = mod.advise(make_request())
        tampered = copy.deepcopy(report)
        tampered["verdict"] = mod.VERDICT_UNKNOWN
        self.assertNotEqual(mod.report_digest(tampered), report["report_sha256"])

    def test_ladder_digest_requires_list(self):
        with self.assertRaises(mod.Refusal) as caught:
            mod.ladder_digest({"id": "rung_x1", "concurrency": 1})
        self.assertEqual(caught.exception.code, "RUNGS_SHAPE_INVALID")

    def test_ladder_digest_order_independent(self):
        rungs = default_rungs()
        shuffled = [rungs[2], rungs[0], rungs[1]]
        self.assertEqual(mod.ladder_digest(rungs), mod.ladder_digest(shuffled))

    def test_canonical_json_rejects_nan(self):
        with self.assertRaises(ValueError):
            mod.canonical_json({"bad": float("nan")})

    def test_report_is_canonical_json(self):
        report = mod.advise(make_request())
        text = mod.render_json(report)
        self.assertEqual(json.loads(text), report)

    def test_limits_documented(self):
        self.assertTrue(any("NO_NETWORK" in item for item in mod.LIMITS))
        self.assertTrue(any("ADVISORY_ONLY" in item for item in mod.LIMITS))
        self.assertTrue(any("UNKNOWN_WHEN_ABSENT" in item for item in mod.LIMITS))


if __name__ == "__main__":
    unittest.main()
