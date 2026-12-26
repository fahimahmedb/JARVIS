"""Deterministic tests for the worker footprint measurement fixture.

Lot ``B190-R09-WORKER-FOOTPRINT-EVIDENCE`` - role R09 - scope ``DEV_CANDIDATE_ONLY``.

Pure in-memory unit tests: no network, no file writes, no processes, no external
effect of any kind. Run with::

    python3 -m unittest discover -s candidate_next/r09 \\
        -p "test_worker_footprint_evidence.py"

Every host figure used by the capacity tests is a **synthetic, explicitly
labelled** scenario value (``SYNTHETIC_HOST_TOTAL_MIB``); the aggregate figures
checked here are the actual observed ones carried by the fixture.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import worker_footprint_evidence as wfe

# Explicitly synthetic scenario value: NOT a measurement of any real host.
SYNTHETIC_HOST_TOTAL_MIB = 15360.0


def sample(profile="worker-1", cgroup="jarvis.slice", host="synthetic-host",
           t_s=100.0, mem=800.0, pss=250.0, cpu=1.5, elapsed=10.0, workers=1,
           evidence="independent-probe", scope=wfe.PER_PROFILE_SCOPE, flags=()):
    return wfe.synthetic_measurement(
        profile=profile, cgroup=cgroup, host=host, t_s=t_s,
        observed_memory_mib=mem, pss_mib=pss, cpu_delta_s=cpu,
        elapsed_s=elapsed, workers=workers,
        independent_evidence=evidence, scope=scope, flags=flags)


class FixtureTests(unittest.TestCase):
    def setUp(self):
        self.fixture = wfe.build_synthetic_fixture()

    def test_fixture_is_explicitly_labelled_synthetic(self):
        self.assertEqual(self.fixture.label, wfe.SYNTHETIC_FIXTURE_LABEL)
        self.assertEqual(wfe.SCOPE, "DEV_CANDIDATE_ONLY")
        for record in self.fixture.records():
            self.assertIn(wfe.FLAG_SYNTHETIC, tuple(record.flags))
        self.assertIn(("label", wfe.SYNTHETIC_FIXTURE_LABEL),
                      self.fixture.describe())

    def test_fixture_records_actual_aggregate_figures(self):
        fx = self.fixture
        self.assertEqual((fx.idle.name, fx.idle.workers,
                          fx.idle.observed_memory_mib), ("idle", 0, 9637.05))
        self.assertEqual((fx.active8.name, fx.active8.workers,
                          fx.active8.observed_memory_mib),
                         ("active8", 8, 7463.77))
        self.assertIn(wfe.FLAG_CONFOUNDED, fx.active8.flags)
        self.assertEqual((fx.active3.name, fx.active3.workers,
                          fx.active3.observed_memory_mib),
                         ("active3", 3, 8755.22))
        self.assertEqual(fx.physical_cores, 2)

    def test_fixture_launcher_rss_only_pss_unknown(self):
        launcher = self.fixture.launcher
        self.assertEqual(launcher.rss_mib, 195.6)
        self.assertIsNone(launcher.pss_mib)
        self.assertIn(wfe.FLAG_RSS_ONLY, launcher.flags)
        self.assertIn(wfe.FLAG_PSS_UNKNOWN, launcher.flags)
        verdict = wfe.evidence_verdict(launcher)
        self.assertEqual(verdict.status, wfe.STATUS_UNKNOWN)
        self.assertEqual(verdict.reason, wfe.REASON_MISSING_PSS)

    def test_host_floor_is_the_measured_zero_worker_aggregate(self):
        self.assertTrue(self.fixture.host_floor.measured)
        self.assertEqual(self.fixture.host_floor.mib, 9637.05)
        self.assertEqual(self.fixture.host_floor.source,
                         wfe.observation_source(self.fixture.idle))
        with self.assertRaisesRegex(wfe.Refusal, "ZERO_WORKER"):
            wfe.host_floor_from(self.fixture.active8)

    def test_naive_per_worker_is_recorded_but_not_actual_pss(self):
        naive = self.fixture.naive
        self.assertEqual(naive.per_worker_mib, 271.66)
        self.assertEqual(naive.kind, wfe.FLAG_NOT_ACTUAL_PSS)
        self.assertFalse(naive.usable_as_pss)
        self.assertFalse(naive.usable_for_capacity)
        with self.assertRaisesRegex(wfe.Refusal, "NOT_ACTUAL_PSS"):
            naive.as_pss()
        verdict = wfe.evidence_verdict(naive)
        self.assertEqual(verdict.status, wfe.STATUS_UNKNOWN)
        self.assertEqual(verdict.reason, wfe.REASON_NOT_ACTUAL_PSS)

    def test_naive_derivation_matches_recorded_arithmetic(self):
        naive = self.fixture.naive
        self.assertEqual(naive.numerator_mib, 2173.28)  # idle - active8
        self.assertEqual(naive.baseline_mib, 9637.05)
        self.assertEqual(naive.active_mib, 7463.77)
        self.assertEqual(naive.workers, 8)
        self.assertEqual(naive.per_worker_mib, round(2173.28 / 8, 2))

    def test_aggregates_never_yield_per_worker_pss(self):
        for record in (self.fixture.idle, self.fixture.active8,
                       self.fixture.active3):
            verdict = wfe.evidence_verdict(record)
            self.assertEqual(verdict.status, wfe.STATUS_UNKNOWN)
            self.assertEqual(verdict.reason, wfe.REASON_AGGREGATE_SCOPE)
            self.assertIsNone(verdict.pss_mib)

    def test_fixture_build_is_deterministic(self):
        self.assertEqual(self.fixture.describe(),
                         wfe.build_synthetic_fixture().describe())


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.ledger = wfe.MeasurementLedger()

    def test_exact_sample_accepted_and_source_bound(self):
        decision = self.ledger.add(sample())
        self.assertEqual(decision.status, wfe.STATUS_ACCEPTED)
        self.assertEqual(decision.source_digest,
                         wfe.source_digest(self.ledger.samples()[0]))
        self.assertIsNone(decision.reason)

    def test_duplicate_sample_rejected(self):
        self.assertEqual(self.ledger.add(sample()).status, wfe.STATUS_ACCEPTED)
        decision = self.ledger.add(sample())
        self.assertEqual(decision.status, wfe.STATUS_REJECTED)
        self.assertEqual(decision.reason, wfe.REASON_DUPLICATE)
        self.assertEqual(len(self.ledger.samples()), 1)

    def test_overlapping_window_rejected(self):
        self.assertEqual(self.ledger.add(sample()).status, wfe.STATUS_ACCEPTED)
        # [85, 105] intersects the accepted [90, 100] on the same channel.
        decision = self.ledger.add(sample(t_s=105.0, elapsed=20.0, mem=810.0))
        self.assertEqual(decision.status, wfe.STATUS_REJECTED)
        self.assertEqual(decision.reason, wfe.REASON_OVERLAP)

    def test_stale_reading_rejected_when_channel_does_not_advance(self):
        self.assertEqual(self.ledger.add(sample()).status, wfe.STATUS_ACCEPTED)
        decision = self.ledger.add(sample(t_s=95.0, elapsed=5.0, mem=790.0))
        self.assertEqual(decision.status, wfe.STATUS_REJECTED)
        self.assertEqual(decision.reason, wfe.REASON_STALE)

    def test_stale_reading_rejected_outside_freshness_window(self):
        ledger = wfe.MeasurementLedger(max_age_s=60.0, clock_s=1000.0)
        decision = ledger.add(sample(t_s=500.0, elapsed=10.0))
        self.assertEqual(decision.status, wfe.STATUS_REJECTED)
        self.assertEqual(decision.reason, wfe.REASON_STALE)
        self.assertEqual(ledger.samples(), ())
        with self.assertRaisesRegex(wfe.Refusal, "STALENESS_WINDOW"):
            wfe.MeasurementLedger(max_age_s=60.0)

    def test_adjacent_windows_and_independent_channels_accepted(self):
        self.assertEqual(self.ledger.add(sample()).status, wfe.STATUS_ACCEPTED)
        # Adjacent [100, 110] on the same channel: no overlap.
        self.assertEqual(self.ledger.add(sample(t_s=110.0, elapsed=10.0,
                                                mem=810.0)).status,
                         wfe.STATUS_ACCEPTED)
        # Identical window on another channel: independent measurement.
        self.assertEqual(self.ledger.add(sample(profile="worker-2",
                                                cgroup="other.slice")).status,
                         wfe.STATUS_ACCEPTED)
        self.assertEqual(len(self.ledger.samples()), 3)

    def test_malformed_exact_fields_rejected(self):
        cases = (
            (dict(host=""), "HOST_EMPTY"),
            (dict(cgroup=" "), "CGROUP_EMPTY"),
            (dict(elapsed=0.0), "ELAPSED_S_INVALID"),
            (dict(cpu=-1.0), "CPU_DELTA_S_INVALID"),
            (dict(pss=-1.0), "PSS_MIB_INVALID"),
            (dict(mem=float("nan")), "OBSERVED_MEMORY_MIB_INVALID"),
            (dict(t_s=-1.0), "T_S_INVALID"),
            (dict(workers=-1), "WORKERS_INVALID"),
        )
        for overrides, expected in cases:
            decision = self.ledger.add(sample(**overrides))
            self.assertEqual(decision.status, wfe.STATUS_REJECTED, overrides)
            self.assertTrue(decision.reason.startswith(wfe.REASON_INVALID_FIELD),
                            decision.reason)
            self.assertIn(expected, decision.reason)
        self.assertEqual(self.ledger.samples(), ())

    def test_missing_pss_or_independent_evidence_is_unknown(self):
        missing_pss = sample(pss=None, cgroup="a.slice")
        missing_evidence = sample(evidence=None, cgroup="b.slice")
        self.assertEqual(self.ledger.add(missing_pss).status, wfe.STATUS_ACCEPTED)
        self.assertEqual(self.ledger.add(missing_evidence).status,
                         wfe.STATUS_ACCEPTED)
        self.assertEqual(self.ledger.valid_per_profile_samples(), ())
        self.assertEqual(wfe.evidence_verdict(missing_pss).reason,
                         wfe.REASON_MISSING_PSS)
        self.assertEqual(wfe.evidence_verdict(missing_evidence).reason,
                         wfe.REASON_MISSING_INDEPENDENT_EVIDENCE)

    def test_valid_per_profile_samples_only_from_accepted_valid_rows(self):
        self.ledger.add(sample(t_s=100.0, pss=250.0, evidence="probe-a"))
        self.ledger.add(sample(t_s=200.0, mem=820.0, pss=None))
        self.ledger.add(sample(t_s=300.0, mem=830.0, pss=300.0,
                               evidence="probe-b"))
        self.ledger.add(sample(t_s=400.0, mem=840.0, pss=None,
                               evidence="probe-c"))
        self.assertEqual(len(self.ledger.samples()), 4)
        valid = self.ledger.valid_per_profile_samples()
        self.assertEqual(sorted(wfe.evidence_verdict(s).pss_mib for s in valid),
                         [250.0, 300.0])
        # A rejected (stale) reading never reaches the valid set.
        self.ledger.add(sample(t_s=150.0, mem=999.0, pss=999.0))
        self.assertEqual(len(self.ledger.valid_per_profile_samples()), 2)


class CapacityBoundTests(unittest.TestCase):
    def setUp(self):
        self.fixture = wfe.build_synthetic_fixture()
        self.host_floor = self.fixture.host_floor  # measured 9637.05 MiB

    def bound(self, records, **kwargs):
        options = dict(host_floor=self.host_floor,
                       host_total_mib=SYNTHETIC_HOST_TOTAL_MIB,
                       physical_cores=2, cpu_heavy=True)
        options.update(kwargs)
        return wfe.conservative_capacity_bound(records, **options)

    def test_unknown_without_valid_per_profile_sample(self):
        bound = self.bound([self.fixture.idle, self.fixture.active8,
                            self.fixture.active3, self.fixture.naive])
        self.assertEqual(bound.status, wfe.STATUS_UNKNOWN)
        self.assertEqual(bound.reason, "NO_VALID_PER_PROFILE_PSS_SAMPLE")
        self.assertIsNone(bound.max_workers)
        self.assertIsNone(bound.memory_max_workers)
        self.assertEqual(bound.cpu_heavy_max_workers, 2)
        self.assertTrue(bound.excluded)  # aggregates/naive are excluded, listed
        self.assertEqual(bound.runtime_action, wfe.RUNTIME_ACTION)

    def test_unknown_footprint_sample_makes_bound_unknown(self):
        bound = self.bound([sample(), self.fixture.launcher])
        self.assertEqual(bound.status, wfe.STATUS_UNKNOWN)
        self.assertEqual(bound.reason, "UNKNOWN_FOOTPRINT_SAMPLE_PRESENT")
        self.assertIsNone(bound.max_workers)

    def test_bound_uses_valid_per_profile_sample_and_host_floor(self):
        bound = self.bound([sample(pss=250.0)], cpu_heavy=False)
        self.assertEqual(bound.status, wfe.STATUS_BOUND)
        self.assertIsNone(bound.reason)
        # floor((15360.0 - 9637.05) / 250.0) = floor(5722.95 / 250.0) = 22
        self.assertEqual(bound.pss_basis_mib, 250.0)
        self.assertEqual(bound.host_floor_mib, 9637.05)
        self.assertEqual(bound.memory_max_workers, 22)
        self.assertEqual(bound.max_workers, 22)
        self.assertEqual(bound.basis, (wfe.source_digest(sample()),))
        self.assertIsNone(bound.cpu_heavy_max_workers)

    def test_bound_is_conservative_on_worst_observed_pss(self):
        rows = [sample(profile="worker-1", pss=250.0),
                sample(profile="worker-2", pss=400.0, cgroup="other.slice")]
        bound = self.bound(rows, cpu_heavy=False)
        self.assertEqual(bound.pss_basis_mib, 400.0)  # worst case, not average
        self.assertEqual(bound.memory_max_workers, 14)  # floor(5722.95/400)
        self.assertEqual(len(bound.basis), 2)

    def test_host_floor_reduces_the_bound(self):
        high_floor = wfe.HostFloor(mib=14000.0, measured=True, source="synthetic")
        bound = self.bound([sample(pss=250.0)], host_floor=high_floor,
                           cpu_heavy=False)
        self.assertEqual(bound.memory_max_workers, 5)  # floor(1360/250)

    def test_cpu_heavy_at_most_two_workers_for_two_physical_cores(self):
        self.assertEqual(wfe.cpu_heavy_worker_limit(2), 2)
        bound = self.bound([sample(pss=1.0)], physical_cores=2, cpu_heavy=True)
        self.assertEqual(bound.cpu_heavy_max_workers, 2)
        self.assertEqual(bound.memory_max_workers, 5722)
        self.assertLessEqual(bound.max_workers, 2)
        self.assertEqual(bound.max_workers, 2)
        with self.assertRaisesRegex(wfe.Refusal, "PHYSICAL_CORES"):
            wfe.cpu_heavy_worker_limit(-1)

    def test_host_floor_must_be_measured(self):
        unmeasured = wfe.HostFloor(mib=9637.05, measured=False, source="guess")
        bound = self.bound([sample(pss=250.0)], host_floor=unmeasured)
        self.assertEqual(bound.status, wfe.STATUS_UNKNOWN)
        self.assertEqual(bound.reason, "MISSING_MEASURED_HOST_FLOOR")
        missing_total = self.bound([sample(pss=250.0)], host_total_mib=None)
        self.assertEqual(missing_total.status, wfe.STATUS_UNKNOWN)
        self.assertEqual(missing_total.reason, "MISSING_MEASURED_HOST_TOTAL")

    def test_no_runtime_admission_or_downscale_action(self):
        forbidden = ("admit", "downscale", "resize", "terminate", "kill",
                     "scale", "deploy", "restart")
        for name in dir(wfe):
            lowered = name.lower()
            for token in forbidden:
                self.assertNotIn(token, lowered, name)
        self.assertEqual(wfe.ADMISSIBLE_RUNTIME_ACTIONS, ("NONE",))
        ledger = wfe.MeasurementLedger()
        ledger.add(sample())
        before = ledger.samples()
        first = self.bound([sample(pss=250.0)])
        second = self.bound([sample(pss=250.0)])
        self.assertEqual(first.runtime_action, "NONE")
        self.assertTrue(first.advisory_only)
        self.assertEqual(first, second)  # pure: computation changes nothing
        self.assertEqual(ledger.samples(), before)


class EstimationGuardTests(unittest.TestCase):
    def setUp(self):
        self.fixture = wfe.build_synthetic_fixture()

    def test_p95_from_aggregate_always_refused(self):
        with self.assertRaisesRegex(wfe.Refusal, "P95_FROM_AGGREGATE_FORBIDDEN"):
            wfe.p95_from_aggregate([self.fixture.idle, self.fixture.active8])
        with self.assertRaisesRegex(wfe.Refusal, "P95_FROM_AGGREGATE_FORBIDDEN"):
            wfe.p95_from_aggregate([])

    def test_percentile_refuses_aggregate_and_naive_inputs(self):
        for record in (self.fixture.idle, self.fixture.active3,
                       self.fixture.naive):
            with self.assertRaisesRegex(wfe.Refusal,
                                        "PERCENTILE_REQUIRES_VALID"):
                wfe.percentile_per_worker_mib([record], 0.95)
        with self.assertRaisesRegex(wfe.Refusal, "INVALID_QUANTILE"):
            wfe.percentile_per_worker_mib([sample()], 0.0)

    def test_percentile_refuses_missing_pss_or_evidence(self):
        with self.assertRaisesRegex(wfe.Refusal, "MISSING_PSS"):
            wfe.percentile_per_worker_mib([sample(pss=None)], 0.95)
        with self.assertRaisesRegex(wfe.Refusal, "MISSING_INDEPENDENT_EVIDENCE"):
            wfe.percentile_per_worker_mib([sample(evidence=None)], 0.95)
        with self.assertRaisesRegex(wfe.Refusal, "MISSING_PSS"):
            wfe.percentile_per_worker_mib(
                [sample(cgroup="a.slice"), self.fixture.launcher], 0.95)

    def test_percentile_nearest_rank_on_valid_per_profile_samples(self):
        rows = [sample(profile="worker-%d" % i, cgroup="s%d.slice" % i,
                       pss=value, evidence="probe-%d" % i)
                for i, value in enumerate((400.0, 100.0, 300.0, 200.0))]
        self.assertEqual(wfe.percentile_per_worker_mib(rows, 0.95), 400.0)
        self.assertEqual(wfe.percentile_per_worker_mib(rows, 0.5), 200.0)
        self.assertEqual(wfe.percentile_per_worker_mib(rows, 0.25), 100.0)


class DeterminismAndIsolationTests(unittest.TestCase):
    def test_source_digest_binds_exact_fields_not_labels(self):
        first = sample()
        self.assertEqual(wfe.source_digest(first), wfe.source_digest(sample()))
        self.assertNotEqual(wfe.source_digest(first),
                            wfe.source_digest(sample(cgroup="other.slice")))
        self.assertNotEqual(wfe.source_digest(first),
                            wfe.source_digest(sample(pss=None)))
        # Label/flags are excluded from the identity, like a libelle.
        self.assertEqual(wfe.source_digest(first),
                         wfe.source_digest(sample(flags=("ANY_LABEL",))))

    def test_full_pipeline_is_deterministic(self):
        def run():
            fixture = wfe.build_synthetic_fixture()
            ledger = wfe.MeasurementLedger()
            decisions = [ledger.add(sample(t_s=100.0 + 20.0 * i,
                                           pss=250.0 + i,
                                           cgroup="s%d.slice" % i,
                                           profile="worker-%d" % i,
                                           evidence="probe-%d" % i)).reason
                         for i in range(3)]
            bound = wfe.conservative_capacity_bound(
                list(ledger.valid_per_profile_samples()),
                host_floor=fixture.host_floor,
                host_total_mib=SYNTHETIC_HOST_TOTAL_MIB,
                physical_cores=fixture.physical_cores, cpu_heavy=True)
            return fixture.describe(), decisions, bound

        self.assertEqual(run(), run())

    def test_no_external_effects(self):
        with patch("socket.socket.connect",
                   side_effect=AssertionError("network forbidden")):
            fixture = wfe.build_synthetic_fixture()
            ledger = wfe.MeasurementLedger()
            ledger.add(sample())
            ledger.add(sample())  # duplicate, rejected in memory only
            wfe.conservative_capacity_bound(
                [sample(pss=250.0)], host_floor=fixture.host_floor,
                host_total_mib=SYNTHETIC_HOST_TOTAL_MIB, physical_cores=2)
            with self.assertRaises(wfe.Refusal):
                wfe.p95_from_aggregate([fixture.idle])
        for module_name in ("socket", "subprocess", "os", "pathlib", "urllib",
                            "http", "requests", "shutil", "tempfile"):
            self.assertNotIn(module_name, vars(wfe))


if __name__ == "__main__":
    unittest.main()
