"""Tests for the V27 honest host-health telemetry collector (M01).

Five nominal/negative dimensions matching the SFD acceptance exactly:

* D1 nominal   -- normalization covers MemAvailable, MemTotal, load averages,
                  disk headroom, cgroup memory usage and restart counts, with
                  explicit timestamps and source tags.
* D2 nominal   -- deterministic pressure tiers NOMINAL / ELEVATED / CRITICAL
                  (frozen thresholds, boundary-exact, worst dimension wins).
* D3 negative  -- explicit UNKNOWN status instead of a fabricated heartbeat when
                  probes are missing, negative, non-finite or stale.
* D4 negative  -- hard rejection of future-dated timestamps and inconsistent
                  readings (MemAvailable > MemTotal, disk_free > disk_total).
* D5 bound     -- determinism: pinned snapshot hash, rebuild/order independence,
                  no false heartbeat flag.

DEV_CANDIDATE_ONLY: these are local fixture tests, not product/native/iPhone
qualification (PRODUCT:F25, PRODUCT:F30). Zero skips by design.
"""
from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import v27_host_health_telemetry as h  # noqa: E402

NOW = 1700000000.0
SOURCE = "probe:fixture"

# Frozen nominal fixture (Oracle ARM shaped: 2 OCPU, 12 GiB RAM).
_MISSING = object()


def _fixture():
    return {
        h.MEM_TOTAL_KIB: 12211460,
        h.MEM_AVAILABLE_KIB: 8000000,
        h.LOAD1: 0.5,
        h.LOAD5: 0.4,
        h.LOAD15: 0.3,
        h.CPU_COUNT: 2,
        h.DISK_FREE_BYTES: 50_000_000_000,
        h.DISK_TOTAL_BYTES: 100_000_000_000,
        h.CGROUP_MEM_USAGE_BYTES: 1_000_000_000,
        h.CGROUP_MEM_LIMIT_BYTES: 8_000_000_000,
        h.RESTARTS: 0,
    }


def _build(readings=_MISSING, **kw):
    args = {"now": NOW, "source": SOURCE}
    args.update(kw)
    return h.build_snapshot(_fixture() if readings is _MISSING else readings, **args)


class D1NominalNormalizationTests(unittest.TestCase):
    def test_D1_snapshot_covers_every_required_probe_group(self):
        snap = _build()
        self.assertEqual(snap["schema"], h.SCHEMA)
        self.assertEqual(snap["status"], h.STATUS_OK)
        self.assertEqual(set(snap["metrics"]), set(h.REQUIRED_PROBES))
        # MemAvailable + MemTotal + load averages + disk + cgroup + restarts
        for probe in (h.MEM_TOTAL_KIB, h.MEM_AVAILABLE_KIB, h.LOAD1, h.LOAD5, h.LOAD15,
                      h.DISK_FREE_BYTES, h.DISK_TOTAL_BYTES,
                      h.CGROUP_MEM_USAGE_BYTES, h.CGROUP_MEM_LIMIT_BYTES, h.RESTARTS):
            self.assertIsNotNone(snap["metrics"][probe]["value"], probe)
        self.assertEqual(snap["metrics"][h.MEM_TOTAL_KIB]["value"], 12211460)
        self.assertEqual(snap["metrics"][h.MEM_AVAILABLE_KIB]["value"], 8000000)
        self.assertEqual(snap["metrics"][h.RESTARTS]["value"], 0)

    def test_D1_explicit_timestamps_and_source_tags(self):
        readings = _fixture()
        readings[h.LOAD1] = {"value": 0.5, "observed_at": NOW - 5.0, "source": "proc/loadavg"}
        snap = _build(readings)
        self.assertEqual(snap["now"], NOW)
        self.assertEqual(snap["observed_at"], NOW)  # collection instant defaults to now
        self.assertEqual(snap["source"], SOURCE)
        entry = snap["metrics"][h.LOAD1]
        self.assertEqual(entry["observed_at"], NOW - 5.0)
        self.assertEqual(entry["source"], "proc/loadavg")
        self.assertEqual(entry["age_s"], 5.0)
        # probes without their own stamp inherit the collection instant
        bare = snap["metrics"][h.MEM_TOTAL_KIB]
        self.assertEqual((bare["observed_at"], bare["age_s"], bare["source"]), (NOW, 0.0, None))

    def test_D1_derived_figures_normalized(self):
        snap = _build()
        derived = snap["derived"]
        self.assertAlmostEqual(derived["memory_used_fraction"], (12211460 - 8000000) / 12211460)
        self.assertEqual(derived["load1_per_cpu"], 0.25)
        self.assertEqual(derived["disk_used_fraction"], 0.5)
        self.assertEqual(derived["cgroup_used_fraction"], 0.125)
        self.assertEqual(derived["restarts"], 0)

    def test_D1_parse_meminfo_normalizes_memtotal_memavailable(self):
        text = ("MemTotal:       12211460 kB\n"
                "MemFree:         1000000 kB\n"
                "MemAvailable:    8000000 kB\n"
                "Buffers:          123456 kB\n")
        self.assertEqual(h.parse_meminfo(text),
                         {h.MEM_TOTAL_KIB: 12211460, h.MEM_AVAILABLE_KIB: 8000000})

    def test_D1_parse_meminfo_omits_missing_or_garbled_keys(self):
        self.assertEqual(h.parse_meminfo("MemTotal: 1000 kB\nMemAvailable: nonsense\n"), {h.MEM_TOTAL_KIB: 1000})
        self.assertEqual(h.parse_meminfo(""), {})
        self.assertEqual(h.parse_meminfo("garbage\nno colon here\n"), {})

    def test_D1_parse_loadavg_normalizes_three_averages(self):
        self.assertEqual(h.parse_loadavg("0.50 0.40 0.30 2/500 12345\n"),
                         {h.LOAD1: 0.5, h.LOAD5: 0.4, h.LOAD15: 0.3})
        self.assertEqual(h.parse_loadavg(""), {})
        self.assertEqual(h.parse_loadavg("0.50 0.40"), {})
        self.assertEqual(h.parse_loadavg("0.50 x 0.30"), {})

    def test_D1_parse_cgroup_memory_variants(self):
        self.assertEqual(h.parse_cgroup_memory("123456\n"), {h.CGROUP_MEM_USAGE_BYTES: 123456})
        self.assertEqual(h.parse_cgroup_memory("123456\nmax\n"),
                         {h.CGROUP_MEM_USAGE_BYTES: 123456, h.CGROUP_MEM_LIMIT_BYTES: None})
        self.assertEqual(h.parse_cgroup_memory("memory.current=777\nmemory.max=999\n"),
                         {h.CGROUP_MEM_USAGE_BYTES: 777, h.CGROUP_MEM_LIMIT_BYTES: 999})
        self.assertEqual(h.parse_cgroup_memory("memory.current=777\nmemory.max=max\n"),
                         {h.CGROUP_MEM_USAGE_BYTES: 777, h.CGROUP_MEM_LIMIT_BYTES: None})

    def test_D1_parse_rejects_non_string_probe_text(self):
        for func in (h.parse_meminfo, h.parse_loadavg, h.parse_cgroup_memory):
            with self.assertRaises(h.TelemetryError) as ctx:
                func(None)
            self.assertEqual(ctx.exception.reason, h.REASON_INVALID_READING)


class D2DeterministicTierTests(unittest.TestCase):
    def _tier(self, **overrides):
        return _build(_fixture() | overrides)["tier"]

    def test_D2_nominal_tier_and_factors_are_explicit(self):
        snap = _build()
        self.assertEqual(snap["tier"], h.TIER_NOMINAL)
        self.assertEqual([f["dimension"] for f in snap["factors"]],
                         ["memory", "load", "disk", "cgroup", "restarts"])
        for factor in snap["factors"]:
            self.assertEqual(factor["tier"], h.TIER_NOMINAL)
            self.assertEqual((factor["elevated_at"], factor["critical_at"]),
                             h.THRESHOLDS[factor["dimension"]])

    def test_D2_memory_boundaries_elevated_and_critical(self):
        # used fraction 0.75 -> ELEVATED (>= elevated_at), 0.749 -> NOMINAL
        self.assertEqual(self._tier(**{h.MEM_TOTAL_KIB: 1_000_000, h.MEM_AVAILABLE_KIB: 250_000}),
                         h.TIER_ELEVATED)
        self.assertEqual(self._tier(**{h.MEM_TOTAL_KIB: 1_000_000, h.MEM_AVAILABLE_KIB: 251_000}),
                         h.TIER_NOMINAL)
        # used fraction 0.90 -> CRITICAL (>= critical_at)
        self.assertEqual(self._tier(**{h.MEM_TOTAL_KIB: 1_000_000, h.MEM_AVAILABLE_KIB: 100_000}),
                         h.TIER_CRITICAL)

    def test_D2_load_boundaries_relative_to_cpu_count(self):
        self.assertEqual(self._tier(**{h.LOAD1: 2.0}), h.TIER_ELEVATED)   # 1.0 / cpu
        self.assertEqual(self._tier(**{h.LOAD1: 1.9}), h.TIER_NOMINAL)
        self.assertEqual(self._tier(**{h.LOAD1: 4.0}), h.TIER_CRITICAL)   # 2.0 / cpu

    def test_D2_disk_and_cgroup_headroom_boundaries(self):
        # disk used 0.85 -> ELEVATED, used 0.95 -> CRITICAL
        self.assertEqual(self._tier(**{h.DISK_TOTAL_BYTES: 1_000_000_000, h.DISK_FREE_BYTES: 150_000_000}),
                         h.TIER_ELEVATED)
        self.assertEqual(self._tier(**{h.DISK_TOTAL_BYTES: 1_000_000_000, h.DISK_FREE_BYTES: 50_000_000}),
                         h.TIER_CRITICAL)
        # cgroup usage/limit 0.85 -> ELEVATED, 0.95 -> CRITICAL
        self.assertEqual(self._tier(**{h.CGROUP_MEM_LIMIT_BYTES: 1_000_000_000,
                                       h.CGROUP_MEM_USAGE_BYTES: 850_000_000}), h.TIER_ELEVATED)
        self.assertEqual(self._tier(**{h.CGROUP_MEM_LIMIT_BYTES: 1_000_000_000,
                                       h.CGROUP_MEM_USAGE_BYTES: 950_000_000}), h.TIER_CRITICAL)

    def test_D2_restart_count_boundaries(self):
        self.assertEqual(self._tier(**{h.RESTARTS: 0}), h.TIER_NOMINAL)
        self.assertEqual(self._tier(**{h.RESTARTS: 1}), h.TIER_ELEVATED)
        self.assertEqual(self._tier(**{h.RESTARTS: 3}), h.TIER_ELEVATED)
        self.assertEqual(self._tier(**{h.RESTARTS: 4}), h.TIER_CRITICAL)

    def test_D2_worst_dimension_wins(self):
        # memory ELEVATED (used 0.75) + load CRITICAL (2.0 per cpu) -> CRITICAL
        snap = _build(_fixture() | {h.MEM_TOTAL_KIB: 1_000_000, h.MEM_AVAILABLE_KIB: 250_000, h.LOAD1: 4.0})
        self.assertEqual(snap["tier"], h.TIER_CRITICAL)
        driven = {f["dimension"]: f["tier"] for f in snap["factors"]}
        self.assertEqual(driven["memory"], h.TIER_ELEVATED)
        self.assertEqual(driven["load"], h.TIER_CRITICAL)
        self.assertEqual(driven["disk"], h.TIER_NOMINAL)

    def test_D2_cgroup_over_limit_clamps_to_full_pressure(self):
        snap = _build(_fixture() | {h.CGROUP_MEM_USAGE_BYTES: 9_000_000_000})
        self.assertEqual(snap["derived"]["cgroup_used_fraction"], 1.0)
        self.assertEqual(snap["tier"], h.TIER_CRITICAL)

    def test_D2_tier_order_is_total(self):
        self.assertLess(h.TIERS.index(h.TIER_NOMINAL), h.TIERS.index(h.TIER_ELEVATED))
        self.assertLess(h.TIERS.index(h.TIER_ELEVATED), h.TIERS.index(h.TIER_CRITICAL))
        self.assertEqual(h.TIERS, (h.TIER_NOMINAL, h.TIER_ELEVATED, h.TIER_CRITICAL))


class D3UnknownWhenProbesFailTests(unittest.TestCase):
    def _assert_unknown(self, snap, expected_reasons):
        self.assertEqual(snap["status"], h.STATUS_UNKNOWN)
        self.assertIsNone(snap["tier"])          # never a fabricated tier
        self.assertEqual(snap["factors"], [])
        self.assertIsNone(snap["derived"])
        self.assertFalse(h.is_heartbeat_ok(snap))  # never a fake heartbeat
        self.assertEqual(sorted((r["probe"], r["reason"]) for r in snap["unknown_reasons"]),
                         sorted(expected_reasons))

    def test_D3_missing_probe_yields_unknown(self):
        readings = _fixture()
        del readings[h.MEM_AVAILABLE_KIB]
        self._assert_unknown(_build(readings), [(h.MEM_AVAILABLE_KIB, h.REASON_MISSING_PROBE)])

    def test_D3_explicit_null_value_yields_unknown(self):
        readings = _fixture()
        readings[h.CGROUP_MEM_USAGE_BYTES] = None
        self._assert_unknown(_build(readings), [(h.CGROUP_MEM_USAGE_BYTES, h.REASON_MISSING_PROBE)])

    def test_D3_reading_object_null_value_is_invalid_probe(self):
        readings = _fixture()
        readings[h.LOAD1] = {"value": None, "observed_at": NOW, "source": "x"}
        self._assert_unknown(_build(readings), [(h.LOAD1, h.REASON_INVALID_PROBE)])

    def test_D3_negative_probe_yields_unknown(self):
        for probe in (h.DISK_FREE_BYTES, h.RESTARTS, h.LOAD5):
            with self.subTest(probe=probe):
                readings = _fixture()
                readings[probe] = -1
                self._assert_unknown(_build(readings), [(probe, h.REASON_NEGATIVE_PROBE)])

    def test_D3_non_finite_probe_yields_unknown(self):
        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(bad=bad):
                readings = _fixture()
                readings[h.LOAD1] = bad
                self._assert_unknown(_build(readings), [(h.LOAD1, h.REASON_NON_FINITE_PROBE)])

    def test_D3_non_numeric_probe_yields_unknown(self):
        for bad in ("0.5", b"0.5", True, [1], object()):
            with self.subTest(bad=bad):
                readings = _fixture()
                readings[h.LOAD1] = bad
                self._assert_unknown(_build(readings), [(h.LOAD1, h.REASON_INVALID_PROBE)])

    def test_D3_stale_probe_yields_unknown(self):
        readings = _fixture()
        readings[h.MEM_TOTAL_KIB] = {"value": 12211460, "observed_at": NOW - 60.5, "source": "proc/meminfo"}
        self._assert_unknown(_build(readings, stale_after_s=60.0),
                             [(h.MEM_TOTAL_KIB, h.REASON_STALE_PROBE)])

    def test_D3_staleness_boundary_is_exclusive(self):
        readings = _fixture()
        readings[h.LOAD1] = {"value": 0.5, "observed_at": NOW - 60.0, "source": "proc/loadavg"}
        snap = _build(readings, stale_after_s=60.0)
        self.assertEqual(snap["status"], h.STATUS_OK)  # age == stale_after_s is still fresh
        self.assertEqual(snap["metrics"][h.LOAD1]["age_s"], 60.0)
        readings[h.LOAD1] = {"value": 0.5, "observed_at": NOW - 60.1, "source": "proc/loadavg"}
        self.assertEqual(_build(readings, stale_after_s=60.0)["status"], h.STATUS_UNKNOWN)

    def test_D3_structurally_invalid_values_are_unknown_not_healthy(self):
        cases = ((h.MEM_TOTAL_KIB, 0), (h.DISK_TOTAL_BYTES, 0),
                 (h.CGROUP_MEM_LIMIT_BYTES, 0), (h.CPU_COUNT, 0),
                 (h.CPU_COUNT, 1.5), (h.RESTARTS, 2.5))
        for probe, bad in cases:
            with self.subTest(probe=probe, bad=bad):
                readings = _fixture()
                readings[probe] = bad
                self._assert_unknown(_build(readings), [(probe, h.REASON_INVALID_PROBE)])

    def test_D3_several_failures_are_all_reported_and_sorted(self):
        readings = _fixture()
        del readings[h.RESTARTS]
        readings[h.LOAD5] = -0.1
        snap = _build(readings)
        self._assert_unknown(snap, [(h.LOAD5, h.REASON_NEGATIVE_PROBE),
                                    (h.RESTARTS, h.REASON_MISSING_PROBE)])
        self.assertEqual([(r["probe"], r["reason"]) for r in snap["unknown_reasons"]],
                         [(h.LOAD5, h.REASON_NEGATIVE_PROBE), (h.RESTARTS, h.REASON_MISSING_PROBE)])

    def test_D3_missing_probes_stay_unknown_even_when_the_rest_is_critical(self):
        readings = _fixture()
        del readings[h.RESTARTS]
        readings[h.LOAD1] = 99.0
        readings[h.MEM_AVAILABLE_KIB] = 1
        snap = _build(readings)
        self.assertEqual(snap["status"], h.STATUS_UNKNOWN)
        self.assertIsNone(snap["tier"])  # no critical claim either -- simply unknown
        self.assertFalse(h.is_heartbeat_ok(snap))


class D4HardRejectionTests(unittest.TestCase):
    _SENTINEL = object()

    def _rejects(self, reason, readings=_SENTINEL, **kw):
        with self.assertRaises(h.TelemetryError) as ctx:
            _build(_fixture() if readings is self._SENTINEL else readings, **kw)
        self.assertEqual(ctx.exception.reason, reason)
        self.assertIsInstance(ctx.exception, ValueError)  # release_checks `require` style
        self.assertIn(reason, str(ctx.exception))

    def test_D4_future_dated_probe_timestamp_rejected(self):
        readings = _fixture()
        readings[h.LOAD1] = {"value": 0.5, "observed_at": NOW + 1.0, "source": "proc/loadavg"}
        self._rejects(h.REASON_FUTURE_TIMESTAMP, readings)

    def test_D4_future_dated_collection_timestamp_rejected(self):
        self._rejects(h.REASON_FUTURE_TIMESTAMP, observed_at=NOW + 0.001)

    def test_D4_future_tolerance_boundary_is_inclusive(self):
        readings = _fixture()
        readings[h.LOAD1] = {"value": 0.5, "observed_at": NOW + 5.001, "source": "proc/loadavg"}
        self._rejects(h.REASON_FUTURE_TIMESTAMP, readings, future_tolerance_s=5.0)  # > now + tol
        readings[h.LOAD1] = {"value": 0.5, "observed_at": NOW + 5.0, "source": "proc/loadavg"}
        snap = _build(readings, future_tolerance_s=5.0)  # exactly now + tol is accepted
        self.assertEqual(snap["status"], h.STATUS_OK)

    def test_D4_memavailable_exceeding_memtotal_rejected(self):
        readings = _fixture()
        readings[h.MEM_AVAILABLE_KIB] = readings[h.MEM_TOTAL_KIB] + 1
        self._rejects(h.REASON_INCONSISTENT_MEMORY, readings)

    def test_D4_memavailable_equal_memtotal_accepted(self):
        readings = _fixture()
        readings[h.MEM_AVAILABLE_KIB] = readings[h.MEM_TOTAL_KIB]
        snap = _build(readings)
        self.assertEqual(snap["status"], h.STATUS_OK)
        self.assertEqual(snap["derived"]["memory_used_fraction"], 0.0)

    def test_D4_disk_free_exceeding_disk_total_rejected(self):
        readings = _fixture()
        readings[h.DISK_FREE_BYTES] = readings[h.DISK_TOTAL_BYTES] + 1
        self._rejects(h.REASON_INCONSISTENT_DISK, readings)

    def test_D4_reading_object_without_value_rejected(self):
        readings = _fixture()
        readings[h.RESTARTS] = {"observed_at": NOW, "source": "systemd"}
        self._rejects(h.REASON_INVALID_READING, readings)

    def test_D4_non_string_source_tag_rejected(self):
        readings = _fixture()
        readings[h.RESTARTS] = {"value": 0, "source": 7}
        self._rejects(h.REASON_INVALID_READING, readings)

    def test_D4_bad_clock_and_window_arguments_rejected(self):
        for kw in ({"now": float("nan")}, {"now": float("inf")}, {"now": True},
                   {"now": "1700000000"}, {"stale_after_s": -1.0},
                   {"stale_after_s": float("nan")}, {"future_tolerance_s": -0.5},
                   {"source": ""}, {"source": None}, {"source": 3}):
            with self.subTest(kw=kw):
                self._rejects(h.REASON_INVALID_READING, **kw)

    def test_D4_non_numeric_or_non_finite_timestamp_rejected(self):
        for stamp in ("1700000000", True, float("nan"), float("inf")):
            with self.subTest(stamp=stamp):
                readings = _fixture()
                readings[h.LOAD1] = {"value": 0.5, "observed_at": stamp}
                self._rejects(h.REASON_INVALID_READING, readings)

    def test_D4_non_mapping_readings_rejected(self):
        for bad in (None, [], "x", 5):
            with self.subTest(bad=bad):
                self._rejects(h.REASON_INVALID_READING, readings=bad)

    def test_D4_rejection_precedes_any_snapshot_output(self):
        # An inconsistent reading is refused even alongside soft failures.
        readings = _fixture()
        del readings[h.RESTARTS]
        readings[h.MEM_AVAILABLE_KIB] = readings[h.MEM_TOTAL_KIB] * 2
        self._rejects(h.REASON_INCONSISTENT_MEMORY, readings)


class D5DeterminismAndBindingTests(unittest.TestCase):
    OK_PIN = "3142f9cd0f56c5d8244637de9734cc9c77af34f58353df6b005f213f2dc69a2f"
    UNKNOWN_PIN = "401d60084d6a6aa04f728b7f78d52dddffd59c66d9cdcf16b858cb6d80e3dfc8"

    def test_D5_pinned_snapshot_hash(self):
        self.assertEqual(_build()["snapshot_sha256"], self.OK_PIN)
        readings = _fixture()
        del readings[h.RESTARTS]
        self.assertEqual(_build(readings)["snapshot_sha256"], self.UNKNOWN_PIN)

    def test_D5_rebuild_and_input_order_independence(self):
        snap = _build()
        self.assertEqual(_build(), snap)
        shuffled = dict(reversed(list(_fixture().items())))
        self.assertEqual(_build(shuffled)["snapshot_sha256"], snap["snapshot_sha256"])
        self.assertEqual(h.snapshot_hash(snap), snap["snapshot_sha256"])

    def test_D5_hash_binds_value_timestamp_and_source(self):
        base = _build()["snapshot_sha256"]
        self.assertNotEqual(_build(_fixture() | {h.LOAD1: 0.6})["snapshot_sha256"], base)
        stamped = _fixture()
        stamped[h.LOAD1] = {"value": 0.5, "observed_at": NOW - 1.0, "source": "proc/loadavg"}
        self.assertNotEqual(_build(stamped)["snapshot_sha256"], base)
        self.assertNotEqual(_build(source="probe:other")["snapshot_sha256"], base)
        self.assertNotEqual(_build(now=NOW + 30.0)["snapshot_sha256"], base)

    def test_D5_canonical_projection_excludes_and_recomputes_the_hash(self):
        snap = _build()
        payload = h.snapshot_payload(snap)
        self.assertNotIn("snapshot_sha256", payload)
        self.assertEqual(h.digest(h.canonical(payload).encode()), snap["snapshot_sha256"])
        self.assertEqual(h.canonical({"b": 1, "a": 2}), '{"a":2,"b":1}')  # sorted, compact
        with self.assertRaises(ValueError):
            h.canonical({"x": float("nan")})  # never silently serialize a fake number

    def test_D5_no_false_heartbeat_flag(self):
        self.assertTrue(h.is_heartbeat_ok(_build()))
        readings = _fixture()
        readings[h.LOAD1] = float("nan")
        self.assertFalse(h.is_heartbeat_ok(_build(readings)))
        self.assertFalse(h.is_heartbeat_ok({"status": h.STATUS_OK}))   # tier missing
        self.assertFalse(h.is_heartbeat_ok({"status": h.STATUS_UNKNOWN, "tier": h.TIER_NOMINAL}))

    def test_D5_source_refs_declared(self):
        self.assertEqual(h.SOURCE_REFS, ("PRODUCT:F25", "PRODUCT:F30", "INT:INT03"))
        self.assertEqual(sorted(h.UNKNOWN_REASONS),
                         sorted([h.REASON_MISSING_PROBE, h.REASON_INVALID_PROBE,
                                 h.REASON_NON_FINITE_PROBE, h.REASON_NEGATIVE_PROBE,
                                 h.REASON_STALE_PROBE]))
        self.assertTrue(math.isfinite(h.DEFAULT_STALE_AFTER_S))
