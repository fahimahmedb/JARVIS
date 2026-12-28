"""Tests for the M01-CU01-07 context/RAM/latency frontier evaluator (synthetic).

Nominal, boundary, negative and adversarial dimensions:

* nominal  -- Pareto frontier over quality/RAM/latency, deterministic ranking,
              headroom per evaluated point, export digest reproducibility.
* boundary -- equality on RAM/latency ceilings, exact headroom margin,
              zero-valued metrics, zero-sample and all-disqualified inputs.
* negative -- RAM ceiling exceeded, insufficient headroom, missing/None
              latency, NaN/infinite/negative/bool/string metrics, latency
              ceiling exceeded, malformed samples, duplicate config ids.
* adversarial -- shuffled inputs, duplicate metric tuples, invalid config ids,
              invalid ceilings and JSON export containing no NaN.

DEV_CANDIDATE_ONLY: local synthetic fixtures only, not product/ARM qualification.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_REPO_ROOT = _HERE.parents[1]
for _p in (str(_HERE), str(_REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import v27_context_budget_frontier as fb  # noqa: E402


def _sample(
    config_id="cfg-8k",
    context_tokens=8192,
    quality_score=0.61,
    peak_ram_mib=3200.0,
    latency_ms=840.0,
):
    return {
        "config_id": config_id,
        "context_tokens": context_tokens,
        "quality_score": quality_score,
        "peak_ram_mib": peak_ram_mib,
        "latency_ms": latency_ms,
    }


def _by_id(report):
    return {row["config_id"]: row for row in report["evaluated"]}


def _nominal_samples():
    return [
        _sample("cfg-64k", 65536, 0.86, 9900.0, 5100.0),
        _sample("cfg-8k", 8192, 0.61, 3200.0, 840.0),
        _sample("cfg-32k-slow", 32768, 0.84, 6200.0, 3400.0),
        _sample("cfg-16k", 16384, 0.72, 4100.0, 1520.0),
        _sample("cfg-32k", 32768, 0.84, 6200.0, 2950.0),
    ]


class ContextBudgetFrontierTests(unittest.TestCase):
    # ---- nominal: frontier, ranking, headroom, reproducible export ----
    def test_nominal_pareto_frontier_ranking_and_headroom(self):
        report = fb.evaluate_frontier(_nominal_samples())
        self.assertEqual(report["schema"], fb.SCHEMA)
        self.assertEqual(report["status"], fb.STATUS_ADMISSIBLE)
        self.assertEqual(
            report["counts"],
            {"evaluated": 5, "admissible": 5, "disqualified": 0, "frontier": 4},
        )
        # 32k-slow is dominated by 32k; every other increasing-quality point is
        # a quality/RAM/latency trade-off and stays on the frontier.
        self.assertEqual(
            [row["config_id"] for row in report["frontier"]],
            ["cfg-64k", "cfg-32k", "cfg-16k", "cfg-8k"],
        )
        self.assertEqual([row["rank"] for row in report["frontier"]], [1, 2, 3, 4])

        rows = _by_id(report)
        self.assertFalse(rows["cfg-32k-slow"]["frontier"])
        self.assertIsNone(rows["cfg-32k-slow"]["frontier_rank"])
        self.assertEqual(rows["cfg-32k-slow"]["dominated_by"], ["cfg-32k"])
        self.assertFalse(rows["cfg-32k"]["dominated_by"])
        self.assertTrue(rows["cfg-32k"]["frontier"])
        self.assertEqual(rows["cfg-32k"]["frontier_rank"], 2)

        # Headroom margin exported for every evaluated point.
        ceiling = fb.ORACLE_ARM_MEM_TOTAL_MIB
        for row in report["evaluated"]:
            self.assertAlmostEqual(
                row["memory_headroom_mib"], ceiling - row["peak_ram_mib"], places=9
            )
        for row in report["frontier"]:
            self.assertAlmostEqual(
                row["memory_headroom_mib"], ceiling - row["peak_ram_mib"], places=9
            )

    def test_nominal_evaluated_order_is_sorted_and_export_is_deterministic(self):
        report = fb.evaluate_frontier(_nominal_samples())
        ids = [row["config_id"] for row in report["evaluated"]]
        self.assertEqual(ids, sorted(ids))

        text = fb.export_json(report)
        self.assertEqual(text, fb.export_json(report))
        self.assertNotIn("NaN", text)
        self.assertNotIn("Infinity", text)
        parsed = json.loads(text)
        self.assertEqual(parsed, report)
        # Digest is stable over canonical payload and bound to the report.
        self.assertRegex(report["frontier_sha256"], r"^[0-9a-f]{64}$")
        payload = {
            "schema": fb.SCHEMA,
            "ceilings": report["ceilings"],
            "frontier": report["frontier"],
        }
        expected = hashlib.sha256(fb.canonical(payload).encode("utf-8")).hexdigest()
        self.assertEqual(report["frontier_sha256"], expected)

    def test_nominal_pinned_digest_vector(self):
        report = fb.evaluate_frontier(_nominal_samples())
        self.assertEqual(
            report["frontier_sha256"],
            "62a49a99234d4640134225740fc2fa2ef05c8c58eaddb92ce22f2d07bdd4b9c3",
        )

    def test_nominal_shuffled_input_yields_identical_report_and_digest(self):
        baseline = fb.evaluate_frontier(_nominal_samples())
        shuffled = list(reversed(_nominal_samples()))
        self.assertEqual(fb.evaluate_frontier(shuffled), baseline)
        self.assertEqual(fb.export_json(fb.evaluate_frontier(shuffled)), fb.export_json(baseline))

    def test_nominal_custom_ceilings_and_quality_vs_resources_tradeoff(self):
        # Point A: best quality but worst RAM/latency; point B: cheaper/slower.
        samples = [
            _sample("A", 32768, 0.95, 7000.0, 4000.0),
            _sample("B", 8192, 0.70, 2000.0, 500.0),
            _sample("C", 16384, 0.80, 2000.0, 900.0),  # trade-off: better quality than B, worse latency
            _sample("D", 4096, 0.60, 3000.0, 600.0),   # dominated by B (worse quality, RAM and latency)
        ]
        ceilings = fb.Ceilings(ram_ceiling_mib=8000.0, min_memory_headroom_mib=1000.0)
        report = fb.evaluate_frontier(samples, ceilings)
        self.assertEqual(report["status"], fb.STATUS_ADMISSIBLE)
        self.assertEqual(report["ceilings"], ceilings.as_dict())
        # A, B, C are non-dominated; D is dominated by B.
        self.assertEqual(
            [row["config_id"] for row in report["frontier"]], ["A", "C", "B"]
        )
        rows = _by_id(report)
        self.assertEqual(rows["D"]["dominated_by"], ["B"])
        self.assertAlmostEqual(rows["A"]["memory_headroom_mib"], 1000.0)

    def test_nominal_equal_metric_ties_both_on_frontier_and_stably_ranked(self):
        samples = [
            _sample("tie-b", 8192, 0.80, 4000.0, 1000.0),
            _sample("tie-a", 8192, 0.80, 4000.0, 1000.0),
            _sample("better", 8192, 0.90, 4000.0, 1000.0),
        ]
        report = fb.evaluate_frontier(samples, fb.Ceilings(ram_ceiling_mib=8000.0))
        rows = _by_id(report)
        self.assertFalse(rows["tie-a"]["frontier"])
        self.assertFalse(rows["tie-b"]["frontier"])
        self.assertEqual(rows["tie-a"]["dominated_by"], ["better"])
        # Without the strictly better point both ties remain on the frontier.
        ties_only = fb.evaluate_frontier(samples[:2], fb.Ceilings(ram_ceiling_mib=8000.0))
        self.assertEqual([r["config_id"] for r in ties_only["frontier"]], ["tie-a", "tie-b"])
        self.assertTrue(all(r["dominated_by"] == [] for r in ties_only["evaluated"]))

    # ---- boundary cases ----
    def test_boundary_equality_on_ram_and_latency_ceilings(self):
        ceilings = fb.Ceilings(
            ram_ceiling_mib=4096.0,
            min_memory_headroom_mib=512.0,
            max_latency_ms=1500.0,
        )
        # peak == 3584 leaves headroom exactly 512 (mandatory margin met);
        # latency == 1500 equals the ceiling and is allowed.
        ok = fb.evaluate_frontier(
            [_sample("edge", 8192, 0.5, 3584.0, 1500.0)], ceilings
        )
        self.assertEqual(ok["status"], fb.STATUS_ADMISSIBLE)
        row = ok["evaluated"][0]
        self.assertTrue(row["admissible"])
        self.assertEqual(row["memory_headroom_mib"], 512.0)

    def test_boundary_peak_equal_ram_ceiling_with_zero_headroom_policy(self):
        ceilings = fb.Ceilings(ram_ceiling_mib=4096.0, min_memory_headroom_mib=0.0)
        report = fb.evaluate_frontier([_sample("exact", 8192, 0.5, 4096.0, 10.0)], ceilings)
        self.assertEqual(report["status"], fb.STATUS_ADMISSIBLE)
        self.assertEqual(report["evaluated"][0]["memory_headroom_mib"], 0.0)

    def test_boundary_zero_valued_metrics_allowed(self):
        report = fb.evaluate_frontier(
            [_sample("zero", 1, 0.0, 0.0, 0.0)],
            fb.Ceilings(ram_ceiling_mib=4096.0, min_memory_headroom_mib=0.0, max_latency_ms=0.0),
        )
        self.assertEqual(report["status"], fb.STATUS_ADMISSIBLE)
        row = report["evaluated"][0]
        self.assertEqual(row["quality_score"], 0.0)
        self.assertEqual(row["peak_ram_mib"], 0.0)
        self.assertEqual(row["latency_ms"], 0.0)

    def test_boundary_quality_score_scale_above_one_is_accepted_if_non_negative(self):
        report = fb.evaluate_frontier(
            [_sample("pct", 8192, 87.5, 1000.0, 100.0)],
            fb.Ceilings(ram_ceiling_mib=4096.0),
        )
        self.assertEqual(report["status"], fb.STATUS_ADMISSIBLE)
        self.assertEqual(report["evaluated"][0]["quality_score"], 87.5)

    def test_boundary_empty_input_returns_no_admissible_point(self):
        report = fb.evaluate_frontier([])
        self.assertEqual(report["status"], fb.STATUS_NO_ADMISSIBLE_POINT)
        self.assertEqual(report["frontier"], [])
        self.assertEqual(report["evaluated"], [])
        self.assertEqual(
            report["counts"],
            {"evaluated": 0, "admissible": 0, "disqualified": 0, "frontier": 0},
        )
        self.assertRegex(report["frontier_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(json.loads(fb.export_json(report)), report)

    # ---- negative: disqualification reasons ----
    def test_negative_ram_ceiling_exceeded_disqualified_with_negative_headroom(self):
        ceilings = fb.Ceilings(ram_ceiling_mib=4096.0, min_memory_headroom_mib=512.0)
        report = fb.evaluate_frontier(
            [_sample("over", 8192, 0.9, 5000.0, 100.0)], ceilings
        )
        self.assertEqual(report["status"], fb.STATUS_NO_ADMISSIBLE_POINT)
        row = report["evaluated"][0]
        self.assertFalse(row["admissible"])
        self.assertEqual(row["reason"], fb.REASON_RAM_CEILING_EXCEEDED)
        self.assertEqual(row["memory_headroom_mib"], -904.0)
        self.assertEqual(report["frontier"], [])

    def test_negative_insufficient_headroom_disqualified(self):
        ceilings = fb.Ceilings(ram_ceiling_mib=4096.0, min_memory_headroom_mib=512.0)
        # peak below ceiling (headroom 511.999) but below mandatory margin
        report = fb.evaluate_frontier(
            [_sample("tight", 8192, 0.9, 3584.001, 100.0)], ceilings
        )
        row = report["evaluated"][0]
        self.assertEqual(row["reason"], fb.REASON_INSUFFICIENT_HEADROOM)
        self.assertAlmostEqual(row["memory_headroom_mib"], 511.999, places=6)
        self.assertEqual(report["status"], fb.STATUS_NO_ADMISSIBLE_POINT)

    def test_negative_missing_and_none_latency_disqualified(self):
        ceilings = fb.Ceilings(ram_ceiling_mib=4096.0)
        absent = _sample("absent", 8192, 0.7, 2000.0, 100.0)
        del absent["latency_ms"]
        none_row = _sample("none", 8192, 0.7, 2000.0, None)
        report = fb.evaluate_frontier([absent, none_row], ceilings)
        self.assertEqual(report["status"], fb.STATUS_NO_ADMISSIBLE_POINT)
        rows = _by_id(report)
        for key in ("absent", "none"):
            self.assertFalse(rows[key]["admissible"])
            self.assertEqual(rows[key]["reason"], fb.REASON_MISSING_LATENCY)
            # Headroom still exported because peak RAM is readable.
            self.assertEqual(rows[key]["memory_headroom_mib"], 4096.0 - 2000.0)

    def test_negative_nan_infinite_and_negative_metrics_disqualified(self):
        ceilings = fb.Ceilings(ram_ceiling_mib=100000.0)
        bad_values = [
            float("nan"),
            float("inf"),
            float("-inf"),
            -1.0,
            -0.0001,
        ]
        for field in ("quality_score", "peak_ram_mib", "latency_ms"):
            for index, value in enumerate(bad_values):
                with self.subTest(field=field, value=value):
                    sample = _sample(f"bad-{field}-{index}", 8192, 0.5, 1000.0, 100.0)
                    sample[field] = value
                    report = fb.evaluate_frontier([sample], ceilings)
                    self.assertEqual(report["status"], fb.STATUS_NO_ADMISSIBLE_POINT)
                    row = report["evaluated"][0]
                    self.assertFalse(row["admissible"])
                    self.assertEqual(row["reason"], fb.REASON_INVALID_METRIC)
                    self.assertEqual(report["frontier"], [])
                    # Export must remain NaN-free and valid JSON.
                    text = fb.export_json(report)
                    json.loads(text)
                    self.assertNotIn("NaN", text)

    def test_negative_bool_string_and_missing_metrics_disqualified(self):
        ceilings = fb.Ceilings(ram_ceiling_mib=8192.0)
        cases = [
            ("bool-q", {"quality_score": True}),
            ("bool-ram", {"peak_ram_mib": False}),
            ("bool-lat", {"latency_ms": True}),
            ("str-q", {"quality_score": "0.5"}),
            ("str-ram", {"peak_ram_mib": "1000"}),
            ("str-lat", {"latency_ms": "100"}),
            ("missing-q", {"_drop": "quality_score"}),
            ("missing-ram", {"_drop": "peak_ram_mib"}),
        ]
        samples = []
        for cid, patch in cases:
            sample = _sample(cid)
            sample.update({k: v for k, v in patch.items() if not k.startswith("_")})
            if "_drop" in patch:
                del sample[patch["_drop"]]
            samples.append(sample)
        report = fb.evaluate_frontier(samples, ceilings)
        rows = _by_id(report)
        for cid, _ in cases:
            with self.subTest(cid=cid):
                self.assertFalse(rows[cid]["admissible"])
                self.assertEqual(rows[cid]["reason"], fb.REASON_INVALID_METRIC)
        self.assertEqual(report["status"], fb.STATUS_NO_ADMISSIBLE_POINT)

    def test_negative_latency_ceiling_exceeded_disqualified(self):
        ceilings = fb.Ceilings(
            ram_ceiling_mib=4096.0,
            min_memory_headroom_mib=512.0,
            max_latency_ms=1000.0,
        )
        report = fb.evaluate_frontier(
            [_sample("slow", 8192, 0.9, 2000.0, 1000.001)], ceilings
        )
        row = report["evaluated"][0]
        self.assertEqual(row["reason"], fb.REASON_LATENCY_CEILING_EXCEEDED)
        self.assertEqual(report["status"], fb.STATUS_NO_ADMISSIBLE_POINT)

    def test_negative_mixed_admissible_and_disqualified_excludes_bad_points(self):
        ceilings = fb.Ceilings(ram_ceiling_mib=4096.0, min_memory_headroom_mib=256.0)
        samples = [
            _sample("good", 8192, 0.7, 2000.0, 500.0),
            _sample("over", 65536, 0.99, 5000.0, 100.0),
            _sample("nol", 16384, 0.9, 2000.0, 300.0),
        ]
        del samples[2]["latency_ms"]
        report = fb.evaluate_frontier(samples, ceilings)
        self.assertEqual(report["status"], fb.STATUS_ADMISSIBLE)
        self.assertEqual(report["counts"], {"evaluated": 3, "admissible": 1, "disqualified": 2, "frontier": 1})
        self.assertEqual([r["config_id"] for r in report["frontier"]], ["good"])
        rows = _by_id(report)
        self.assertEqual(rows["over"]["reason"], fb.REASON_RAM_CEILING_EXCEEDED)
        self.assertEqual(rows["nol"]["reason"], fb.REASON_MISSING_LATENCY)

    def test_negative_malformed_samples_and_invalid_ids_disqualified(self):
        ceilings = fb.Ceilings(ram_ceiling_mib=8192.0)
        samples = [
            "not-a-mapping",
            None,
            42,
            {"context_tokens": 8192, "quality_score": 0.5, "peak_ram_mib": 1000.0, "latency_ms": 10.0},
            _sample("", 8192),
            _sample("has space", 8192),
            _sample("bad/id", 8192),
            _sample("x" * 129, 8192),
            _sample("nonascii-\u00e9", 8192),
            _sample("bad-ctx-zero", 0),
            _sample("bad-ctx-neg", -5),
            _sample("bad-ctx-float", 12.5),
            _sample("bad-ctx-bool", True),
            _sample("bad-ctx-str", "8192"),
        ]
        report = fb.evaluate_frontier(samples, ceilings)
        self.assertEqual(report["status"], fb.STATUS_NO_ADMISSIBLE_POINT)
        self.assertEqual(report["counts"]["admissible"], 0)
        reasons = [row["reason"] for row in report["evaluated"]]
        self.assertEqual(reasons.count(fb.REASON_MALFORMED_SAMPLE), 3)
        self.assertEqual(reasons.count(fb.REASON_INVALID_CONFIG_ID), 6)
        self.assertEqual(reasons.count(fb.REASON_INVALID_CONTEXT_TOKENS), 5)
        # Export stays deterministic across rebuilds and contains no NaN.
        self.assertEqual(
            fb.export_json(report),
            fb.export_json(fb.evaluate_frontier(list(reversed(samples)), ceilings)),
        )

    def test_negative_duplicate_config_id_raises_typed_error(self):
        samples = [
            _sample("dup", 8192, 0.5, 1000.0, 10.0),
            _sample("dup", 16384, 0.6, 1500.0, 20.0),
        ]
        with self.assertRaises(fb.FrontierInputError) as ctx:
            fb.evaluate_frontier(samples)
        self.assertEqual(ctx.exception.reason, fb.ERROR_DUPLICATE_CONFIG_ID)

    def test_negative_invalid_samples_container_raises_typed_error(self):
        for bad in ("abc", b"bytes", 123, {"config_id": "x"}):
            with self.subTest(kind=type(bad).__name__):
                with self.assertRaises(fb.FrontierInputError) as ctx:
                    fb.evaluate_frontier(bad)
                self.assertEqual(ctx.exception.reason, fb.ERROR_INVALID_SAMPLES)
        with self.assertRaises(fb.FrontierInputError):
            fb.evaluate_frontier(None)

    def test_negative_invalid_ceilings_refused(self):
        bad_ceilings = [
            {"ram_ceiling_mib": 0},
            {"ram_ceiling_mib": -1},
            {"ram_ceiling_mib": float("nan")},
            {"min_memory_headroom_mib": -1},
            {"min_memory_headroom_mib": float("inf")},
            {"max_latency_ms": -5},
            {"max_latency_ms": float("nan")},
            {"ram_ceiling_mib": True},
            {"unknown_key": 1},
            "not-ceilings",
            42,
        ]
        for bad in bad_ceilings:
            with self.subTest(bad=bad):
                with self.assertRaises(fb.FrontierInputError) as ctx:
                    fb.evaluate_frontier([], bad)
                self.assertEqual(ctx.exception.reason, fb.ERROR_INVALID_CEILINGS)

    def test_adversarial_ceilings_mapping_matches_dataclass(self):
        mapping = {
            "ram_ceiling_mib": 6000,
            "min_memory_headroom_mib": 100,
            "max_latency_ms": 2000,
        }
        by_map = fb.evaluate_frontier(_nominal_samples(), mapping)
        by_obj = fb.evaluate_frontier(_nominal_samples(), fb.Ceilings(**mapping))
        self.assertEqual(by_map, by_obj)
        self.assertEqual(by_map["ceilings"]["ram_ceiling_mib"], 6000.0)

    def test_adversarial_default_ceiling_uses_measured_oracle_arm_total(self):
        self.assertEqual(fb.ORACLE_ARM_MEM_TOTAL_KIB, 12211460)
        self.assertAlmostEqual(fb.ORACLE_ARM_MEM_TOTAL_MIB, 12211460 / 1024.0, places=9)
        self.assertAlmostEqual(fb.DEFAULT_CEILINGS.ram_ceiling_mib, fb.ORACLE_ARM_MEM_TOTAL_MIB, places=9)
        self.assertGreater(fb.DEFAULT_CEILINGS.min_memory_headroom_mib, 0.0)
        self.assertIsNone(fb.DEFAULT_CEILINGS.max_latency_ms)

    def test_adversarial_report_is_json_serializable_without_nan(self):
        report = fb.evaluate_frontier(_nominal_samples())
        text = fb.export_json(report)
        self.assertNotIn("NaN", text)
        self.assertNotIn("Infinity", text)
        roundtrip = json.loads(text)
        self.assertEqual(roundtrip["frontier_sha256"], report["frontier_sha256"])
        for row in report["evaluated"]:
            for key, value in row.items():
                if isinstance(value, float):
                    self.assertTrue(math.isfinite(value), f"{row['config_id']}.{key}")


if __name__ == "__main__":
    unittest.main()
