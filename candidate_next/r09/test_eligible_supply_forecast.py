"""Deterministic tests for the R09 eligible supply forecast DEV diagnostic.

Covers, per the mandate:
  * the supplied exact historical fixture (canonical SHA
    4173e6152b253eb18f5762d8c888f4fe3d13736fcc6febed5547cdaa25ac083b) with its
    historical SOURCE_EXHAUSTED / NO_READY_BUFFER vectors and horizon UNKNOWN
    absent arrival rates;
  * the SYNTHETIC staleness threshold (explicit, never telemetry-derived);
  * negative classes: stale, duplicate, terminal, incompatible, invalid;
  * non-conflation of temporary quota or fake tasks with measured supply;
  * no runtime alteration or admission, no continuous telemetry claim.

Run: python3 -m unittest discover -s candidate_next/r09 -p test_eligible_supply_forecast.py
"""

import ast
import copy
import dataclasses
import hashlib
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import eligible_supply_forecast as esf

# The supplied exact historical fixture text (R09_CONTEXT_1), byte-for-byte.
HISTORICAL_FIXTURE_JSON = (
    '{"actual":[{"active":0,"admission_rate":null,"analytical_slots_free":30,'
    '"analytical_slots_total":30,"eligible_ready":0,"headroom_usd":"43.9906178",'
    '"lead_time_s":null,"manifest":136,"observed_at":"2026-12-26T00:14:04Z",'
    '"parked_last_three":[0,0,0],"planned_last_three":[0,0,0],"terminal":136,'
    '"waiting":0},{"active":3,"admission_rate":null,"eligible_ready":0,'
    '"headroom_usd":"40.416311","lead_time_s":null,"manifest":139,'
    '"observed_at":"2026-12-26T00:23:23Z","terminal":136,"waiting":0}],"expected":'
    '["SOURCE_EXHAUSTED","NO_READY_BUFFER"],"fixture_scope":'
    '"HISTORICAL_OBSERVATION_NOT_LIVE","schema":"R09-ELIGIBLE-SUPPLY-FIXTURE/1",'
    '"time_horizon":null}'
)
HISTORICAL_FIXTURE_SHA = "4173e6152b253eb18f5762d8c888f4fe3d13736fcc6febed5547cdaa25ac083b"


def make_entry(**overrides):
    """A structurally valid measured snapshot with measured-zero preparation."""
    base = {
        "active": 0,
        "admission_rate": None,
        "eligible_ready": 0,
        "headroom_usd": "0.0",
        "lead_time_s": None,
        "manifest": 0,
        "observed_at": "2026-12-26T00:00:00Z",
        "parked_last_three": [0, 0, 0],
        "planned_last_three": [0, 0, 0],
        "terminal": 0,
        "waiting": 0,
    }
    base.update(overrides)
    return base


def make_fixture(entries, expected, **overrides):
    base = {
        "actual": entries,
        "expected": expected,
        "fixture_scope": "HISTORICAL_OBSERVATION_NOT_LIVE",
        "schema": "R09-ELIGIBLE-SUPPLY-FIXTURE/1",
        "time_horizon": None,
    }
    base.update(overrides)
    return base


class TestHistoricalFixtureVectors(unittest.TestCase):
    """Exact vectors of the supplied historical fixture."""

    def setUp(self):
        self.raw = json.loads(HISTORICAL_FIXTURE_JSON)
        self.report = esf.analyze_fixture(self.raw)

    def test_fixture_text_sha256_matches_canonical_evidence(self):
        self.assertEqual(
            hashlib.sha256(HISTORICAL_FIXTURE_JSON.encode("utf-8")).hexdigest(),
            HISTORICAL_FIXTURE_SHA,
        )

    def test_canonical_digest_of_parsed_fixture_matches_evidence(self):
        self.assertEqual(esf.canonical_sha256(self.raw), HISTORICAL_FIXTURE_SHA)
        self.assertEqual(self.report.fixture_sha256, HISTORICAL_FIXTURE_SHA)

    def test_per_route_statuses_match_expected_exactly(self):
        self.assertEqual(
            tuple(route.status for route in self.report.routes),
            ("SOURCE_EXHAUSTED", "NO_READY_BUFFER"),
        )
        self.assertEqual(
            tuple(route.status for route in self.report.routes),
            self.report.expected,
        )
        self.assertTrue(self.report.matches_expected)

    def test_first_route_source_exhausted_on_measured_zero(self):
        first = self.report.routes[0]
        self.assertEqual(first.status, esf.STATUS_SOURCE_EXHAUSTED)
        self.assertEqual(first.eligible_supply_ready, 0)
        self.assertEqual(first.arrival_backlog, 0)  # manifest 136 == terminal 136
        self.assertEqual(first.preparation_signal, 0)  # measured zeros

    def test_second_route_no_ready_buffer_with_measured_backlog(self):
        second = self.report.routes[1]
        self.assertEqual(second.status, esf.STATUS_NO_READY_BUFFER)
        self.assertEqual(second.eligible_supply_ready, 0)
        self.assertEqual(second.arrival_backlog, 3)  # manifest 139 - terminal 136
        self.assertIsNone(second.preparation_signal)  # unmeasured: UNKNOWN

    def test_horizon_unknown_absent_arrival_rates(self):
        for route in self.report.routes:
            self.assertIsNone(route.arrival_rate_s)  # admission_rate null
            self.assertIsNone(route.horizon_s)  # horizon UNKNOWN
        self.assertIsNone(self.report.overall_horizon_s)
        self.assertIsNone(self.report.declared_time_horizon_s)
        as_dict = self.report.to_dict()
        self.assertEqual(as_dict["overall_horizon_s"], esf.UNKNOWN)
        self.assertEqual(as_dict["declared_time_horizon_s"], esf.UNKNOWN)
        self.assertEqual(as_dict["routes"][0]["horizon_s"], esf.UNKNOWN)
        self.assertEqual(as_dict["routes"][1]["horizon_s"], esf.UNKNOWN)

    def test_runway_only_where_source_pace_is_measured(self):
        # Dry measured source: runway is a measured zero.  Live backlog with no
        # measured arrival rate: runway stays UNKNOWN.
        self.assertEqual(self.report.routes[0].runway_s, 0.0)
        self.assertIsNone(self.report.routes[1].runway_s)
        self.assertIsNone(self.report.overall_runway_s)
        self.assertEqual(self.report.routes[0].lead_time_s, None)
        self.assertEqual(self.report.to_dict()["routes"][1]["runway_s"], esf.UNKNOWN)

    def test_scope_is_historical_not_live(self):
        self.assertEqual(self.report.fixture_scope, "HISTORICAL_OBSERVATION_NOT_LIVE")
        self.assertFalse(esf.CONTINUOUS_TELEMETRY_CLAIM)
        with self.assertRaises(esf.RejectedInput) as caught:
            esf.analyze_fixture(make_fixture(self.raw["actual"], ["SOURCE_EXHAUSTED", "NO_READY_BUFFER"], fixture_scope="LIVE_CONTINUOUS_TELEMETRY"))
        self.assertEqual(caught.exception.code, esf.REJECT_INCOMPATIBLE)


class TestSyntheticThreshold(unittest.TestCase):
    """The staleness threshold is synthetic, explicit and never telemetry-derived."""

    def test_threshold_default_is_explicit_synthetic_constant(self):
        self.assertEqual(esf.SYNTHETIC_MAX_AGE_S, 3600.0)

    def test_threshold_boundary_age_equal_is_fresh(self):
        raw = make_fixture([make_entry()], ["SOURCE_EXHAUSTED"])
        report = esf.analyze_fixture(
            raw,
            reference_at="2026-12-26T00:10:00Z",
            max_age_s=600.0,  # age is exactly 600s
        )
        self.assertEqual(len(report.routes), 1)

    def test_threshold_boundary_over_is_stale(self):
        raw = make_fixture([make_entry()], ["SOURCE_EXHAUSTED"])
        with self.assertRaises(esf.RejectedInput) as caught:
            esf.analyze_fixture(
                raw,
                reference_at="2026-12-26T00:10:00Z",
                max_age_s=599.0,  # age 600s exceeds the synthetic threshold
            )
        self.assertEqual(caught.exception.code, esf.REJECT_STALE)

    def test_threshold_none_preserves_unknown_freshness(self):
        raw = make_fixture([make_entry()], ["SOURCE_EXHAUSTED"])
        report = esf.analyze_fixture(
            raw,
            reference_at="2027-01-01T00:00:00Z",
            max_age_s=None,  # no synthetic threshold: freshness UNKNOWN
        )
        self.assertEqual(len(report.routes), 1)

    def test_analysis_is_deterministic_under_repeat_calls(self):
        raw = json.loads(HISTORICAL_FIXTURE_JSON)
        first = esf.analyze_fixture(raw).to_dict()
        second = esf.analyze_fixture(copy.deepcopy(raw)).to_dict()
        self.assertEqual(first, second)


class TestNegativeStale(unittest.TestCase):
    def test_stale_vs_explicit_reference_rejected(self):
        raw = make_fixture([make_entry(observed_at="2026-12-26T00:14:04Z")], ["SOURCE_EXHAUSTED"])
        with self.assertRaises(esf.RejectedInput) as caught:
            esf.analyze_fixture(raw, reference_at="2026-12-26T01:00:00Z", max_age_s=60.0)
        self.assertEqual(caught.exception.code, esf.REJECT_STALE)

    def test_stale_vs_fixture_timeline_rejected(self):
        raw = make_fixture(
            [
                make_entry(observed_at="2026-12-26T00:00:00Z", manifest=1),
                make_entry(observed_at="2026-12-26T00:02:00Z", manifest=2),
            ],
            ["SOURCE_EXHAUSTED", "SOURCE_EXHAUSTED"],
        )
        with self.assertRaises(esf.RejectedInput) as caught:
            esf.analyze_fixture(raw, max_age_s=50.0)  # newest row is the reference
        self.assertEqual(caught.exception.code, esf.REJECT_STALE)

    def test_future_observation_vs_reference_rejected(self):
        raw = make_fixture([make_entry(observed_at="2026-12-26T00:05:00Z")], ["SOURCE_EXHAUSTED"])
        with self.assertRaises(esf.RejectedInput) as caught:
            esf.analyze_fixture(raw, reference_at="2026-12-26T00:00:00Z")
        self.assertEqual(caught.exception.code, esf.REJECT_INVALID)


class TestNegativeDuplicate(unittest.TestCase):
    def test_duplicate_route_identity_rejected(self):
        raw = make_fixture(
            [
                make_entry(route="alpha", manifest=1),
                make_entry(route="alpha", manifest=2, observed_at="2026-12-26T00:01:00Z"),
            ],
            ["SOURCE_EXHAUSTED", "SOURCE_EXHAUSTED"],
        )
        with self.assertRaises(esf.RejectedInput) as caught:
            esf.analyze_fixture(raw)
        self.assertEqual(caught.exception.code, esf.REJECT_DUPLICATE)

    def test_duplicate_identical_anonymous_row_rejected(self):
        raw = make_fixture(
            [make_entry(manifest=7, terminal=7), make_entry(manifest=7, terminal=7)],
            ["SOURCE_EXHAUSTED", "SOURCE_EXHAUSTED"],
        )
        with self.assertRaises(esf.RejectedInput) as caught:
            esf.analyze_fixture(raw)
        self.assertEqual(caught.exception.code, esf.REJECT_DUPLICATE)

    def test_same_timestamp_on_distinct_routes_allowed(self):
        raw = make_fixture(
            [make_entry(manifest=1, terminal=1), make_entry(manifest=2, terminal=2)],
            ["SOURCE_EXHAUSTED", "SOURCE_EXHAUSTED"],
        )
        report = esf.analyze_fixture(raw)
        self.assertEqual(len(report.routes), 2)


class TestNegativeTerminal(unittest.TestCase):
    def test_terminal_over_manifest_rejected(self):
        raw = make_fixture([make_entry(manifest=10, terminal=12)], ["SOURCE_EXHAUSTED"])
        with self.assertRaises(esf.RejectedInput) as caught:
            esf.analyze_fixture(raw)
        self.assertEqual(caught.exception.code, esf.REJECT_TERMINAL)

    def test_ready_supply_over_non_terminal_rejected(self):
        raw = make_fixture(
            [make_entry(manifest=10, terminal=10, eligible_ready=5)],
            ["READY_SUPPLY"],
        )
        with self.assertRaises(esf.RejectedInput) as caught:
            esf.analyze_fixture(raw)
        self.assertEqual(caught.exception.code, esf.REJECT_TERMINAL)

    def test_active_waiting_over_non_terminal_rejected(self):
        raw = make_fixture(
            [make_entry(manifest=10, terminal=8, active=3, waiting=1)],
            ["NO_READY_BUFFER"],
        )
        with self.assertRaises(esf.RejectedInput) as caught:
            esf.analyze_fixture(raw)
        self.assertEqual(caught.exception.code, esf.REJECT_TERMINAL)


class TestNegativeIncompatible(unittest.TestCase):
    def test_unknown_schema_rejected(self):
        raw = make_fixture([make_entry()], ["SOURCE_EXHAUSTED"], schema="R09-ELIGIBLE-SUPPLY-FIXTURE/2")
        with self.assertRaises(esf.RejectedInput) as caught:
            esf.analyze_fixture(raw)
        self.assertEqual(caught.exception.code, esf.REJECT_INCOMPATIBLE)

    def test_live_telemetry_scope_rejected(self):
        raw = make_fixture([make_entry()], ["SOURCE_EXHAUSTED"], fixture_scope="LIVE_TELEMETRY_STREAM")
        with self.assertRaises(esf.RejectedInput) as caught:
            esf.analyze_fixture(raw)
        self.assertEqual(caught.exception.code, esf.REJECT_INCOMPATIBLE)

    def test_missing_fixture_key_rejected(self):
        raw = make_fixture([make_entry()], ["SOURCE_EXHAUSTED"])
        del raw["expected"]
        with self.assertRaises(esf.RejectedInput) as caught:
            esf.analyze_fixture(raw)
        self.assertEqual(caught.exception.code, esf.REJECT_INCOMPATIBLE)

    def test_non_list_actual_rejected(self):
        raw = make_fixture("not-a-list", [])
        with self.assertRaises(esf.RejectedInput) as caught:
            esf.analyze_fixture(raw)
        self.assertEqual(caught.exception.code, esf.REJECT_INCOMPATIBLE)

    def test_non_mapping_entry_rejected(self):
        raw = make_fixture([42], ["SOURCE_EXHAUSTED"])
        with self.assertRaises(esf.RejectedInput) as caught:
            esf.analyze_fixture(raw)
        self.assertEqual(caught.exception.code, esf.REJECT_INCOMPATIBLE)


class TestNegativeInvalid(unittest.TestCase):
    def _reject_code(self, raw):
        with self.assertRaises(esf.RejectedInput) as caught:
            esf.analyze_fixture(raw)
        return caught.exception.code

    def test_negative_count_rejected(self):
        raw = make_fixture([make_entry(active=-1)], ["SOURCE_EXHAUSTED"])
        self.assertEqual(self._reject_code(raw), esf.REJECT_INVALID)

    def test_bool_count_rejected(self):
        raw = make_fixture([make_entry(eligible_ready=True)], ["READY_SUPPLY"])
        self.assertEqual(self._reject_code(raw), esf.REJECT_INVALID)

    def test_malformed_timestamp_rejected(self):
        raw = make_fixture([make_entry(observed_at="2026-12-26T00:14:04")], ["SOURCE_EXHAUSTED"])
        self.assertEqual(self._reject_code(raw), esf.REJECT_INVALID)

    def test_negative_arrival_rate_rejected(self):
        raw = make_fixture([make_entry(admission_rate=-0.5)], ["SOURCE_EXHAUSTED"])
        self.assertEqual(self._reject_code(raw), esf.REJECT_INVALID)

    def test_bad_headroom_rejected(self):
        raw = make_fixture([make_entry(headroom_usd="free")], ["SOURCE_EXHAUSTED"])
        self.assertEqual(self._reject_code(raw), esf.REJECT_INVALID)

    def test_bad_preparation_samples_rejected(self):
        raw = make_fixture([make_entry(parked_last_three=[0, 0])], ["SOURCE_EXHAUSTED"])
        self.assertEqual(self._reject_code(raw), esf.REJECT_INVALID)

    def test_asymmetric_preparation_measurement_rejected(self):
        entry = make_entry()
        del entry["planned_last_three"]
        raw = make_fixture([entry], ["SUPPLY_UNKNOWN"])
        self.assertEqual(self._reject_code(raw), esf.REJECT_INVALID)

    def test_expected_length_mismatch_rejected(self):
        raw = make_fixture([make_entry()], ["SOURCE_EXHAUSTED", "NO_READY_BUFFER"])
        self.assertEqual(self._reject_code(raw), esf.REJECT_INVALID)

    def test_unknown_expected_status_rejected(self):
        raw = make_fixture([make_entry()], ["SOURCE_MAYBE"])
        self.assertEqual(self._reject_code(raw), esf.REJECT_INVALID)

    def test_missing_required_field_rejected(self):
        entry = make_entry()
        del entry["manifest"]
        raw = make_fixture([entry], ["SOURCE_EXHAUSTED"])
        self.assertEqual(self._reject_code(raw), esf.REJECT_INVALID)


class TestNonConflation(unittest.TestCase):
    def test_temporary_quota_is_never_supply(self):
        rich = make_entry(manifest=5, terminal=5, analytical_slots_free=30, analytical_slots_total=30, headroom_usd="43.9906178")
        poor = make_entry(manifest=5, terminal=5, analytical_slots_free=0, analytical_slots_total=0, headroom_usd="0.0")
        rich_report = esf.analyze_fixture(make_fixture([rich], ["SOURCE_EXHAUSTED"]))
        poor_report = esf.analyze_fixture(make_fixture([poor], ["SOURCE_EXHAUSTED"]))
        for report in (rich_report, poor_report):
            route = report.routes[0]
            self.assertEqual(route.status, esf.STATUS_SOURCE_EXHAUSTED)  # quota cannot fake supply
            self.assertEqual(route.eligible_supply_ready, 0)
            self.assertEqual(route.arrival_backlog, 0)
        self.assertEqual(rich_report.routes[0].status, poor_report.routes[0].status)
        self.assertEqual(rich_report.routes[0].runway_s, poor_report.routes[0].runway_s)
        self.assertEqual(rich_report.routes[0].horizon_s, poor_report.routes[0].horizon_s)

    def test_fake_tasks_are_never_supply(self):
        entry = make_entry(synthetic_tasks=99, fake_tasks=7, manifest=3, terminal=3)
        report = esf.analyze_fixture(make_fixture([entry], ["SOURCE_EXHAUSTED"]))
        route = report.routes[0]
        self.assertEqual(route.status, esf.STATUS_SOURCE_EXHAUSTED)
        self.assertEqual(route.eligible_supply_ready, 0)
        self.assertEqual(route.arrival_backlog, 0)  # fake tasks do not extend the source
        self.assertEqual(set(route.ignored_fields), {"synthetic_tasks", "fake_tasks"})

    def test_quota_echo_is_reported_separately(self):
        report = esf.analyze_fixture(json.loads(HISTORICAL_FIXTURE_JSON))
        self.assertEqual(
            report.routes[0].to_dict()["quota_ignored"],
            {
                "analytical_slots_free": 30,
                "analytical_slots_total": 30,
                "headroom_usd": "43.9906178",
            },
        )

    def test_declared_time_horizon_not_conflated_with_computed_horizon(self):
        raw = make_fixture([make_entry()], ["SOURCE_EXHAUSTED"], time_horizon=3600)
        report = esf.analyze_fixture(raw)
        self.assertEqual(report.declared_time_horizon_s, 3600.0)  # declared metadata only
        self.assertIsNone(report.routes[0].horizon_s)  # computed horizon UNKNOWN: no arrival rate
        self.assertIsNone(report.overall_horizon_s)


class TestForecastMeasured(unittest.TestCase):
    """Synthetic positive vectors on measured stock, arrival and preparation."""

    def test_ready_supply_with_measured_rate_and_lead_time(self):
        entry = make_entry(
            active=5,
            waiting=5,
            manifest=100,
            terminal=20,
            eligible_ready=10,
            admission_rate=0.5,
            lead_time_s=120,
        )
        report = esf.analyze_fixture(make_fixture([entry], ["READY_SUPPLY"]))
        route = report.routes[0]
        self.assertEqual(route.status, esf.STATUS_READY_SUPPLY)
        self.assertEqual(route.eligible_supply_ready, 10)
        self.assertEqual(route.arrival_backlog, 70)  # (100-20) - 10
        self.assertAlmostEqual(route.runway_s, 140.0)  # 70 backlog / 0.5 per s
        self.assertAlmostEqual(route.horizon_s, 260.0)  # lead 120 + runway 140
        self.assertAlmostEqual(report.overall_horizon_s, 260.0)

    def test_no_ready_buffer_runway_from_measured_backlog(self):
        entry = make_entry(
            active=4,
            manifest=10,
            terminal=6,
            admission_rate=2.0,
            lead_time_s=30,
        )
        report = esf.analyze_fixture(make_fixture([entry], ["NO_READY_BUFFER"]))
        route = report.routes[0]
        self.assertEqual(route.status, esf.STATUS_NO_READY_BUFFER)
        self.assertEqual(route.arrival_backlog, 4)
        self.assertAlmostEqual(route.runway_s, 2.0)  # 4 backlog / 2.0 per s
        self.assertAlmostEqual(route.horizon_s, 32.0)  # lead 30 + runway 2

    def test_zero_arrival_rate_preserves_unknown_runway(self):
        entry = make_entry(active=4, manifest=10, terminal=6, admission_rate=0.0, lead_time_s=30)
        report = esf.analyze_fixture(make_fixture([entry], ["NO_READY_BUFFER"]))
        route = report.routes[0]
        self.assertIsNone(route.runway_s)  # cannot pace the backlog: UNKNOWN
        self.assertIsNone(route.horizon_s)
        self.assertEqual(route.to_dict()["runway_s"], esf.UNKNOWN)

    def test_preparation_signal_keeps_source_alive(self):
        entry = make_entry(parked_last_three=[1, 0, 0], planned_last_three=[0, 0, 0])
        report = esf.analyze_fixture(make_fixture([entry], ["NO_READY_BUFFER"]))
        route = report.routes[0]
        self.assertEqual(route.preparation_signal, 1)
        self.assertEqual(route.status, esf.STATUS_NO_READY_BUFFER)

    def test_unmeasured_preparation_preserves_unknown_status(self):
        entry = make_entry()
        del entry["parked_last_three"]
        del entry["planned_last_three"]
        report = esf.analyze_fixture(make_fixture([entry], ["SUPPLY_UNKNOWN"]))
        route = report.routes[0]
        self.assertIsNone(route.preparation_signal)  # UNKNOWN, not invented zero
        self.assertEqual(route.status, esf.STATUS_SUPPLY_UNKNOWN)
        self.assertTrue(report.matches_expected)

    def test_preparation_signal_sums_parked_and_planned(self):
        entry = make_entry(parked_last_three=[1, 2, 3], planned_last_three=[0, 1, 0])
        report = esf.analyze_fixture(make_fixture([entry], ["NO_READY_BUFFER"]))
        self.assertEqual(report.routes[0].preparation_signal, 7)


class TestPurity(unittest.TestCase):
    """No runtime alteration or admission, no continuous telemetry claim."""

    def test_inputs_are_not_mutated(self):
        raw = json.loads(HISTORICAL_FIXTURE_JSON)
        snapshot = copy.deepcopy(raw)
        esf.analyze_fixture(raw)
        self.assertEqual(raw, snapshot)

    def test_results_are_frozen(self):
        report = esf.analyze_fixture(json.loads(HISTORICAL_FIXTURE_JSON))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            report.matches_expected = False

    def test_module_imports_are_allowlisted_and_clock_free(self):
        source = Path(esf.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        self.assertTrue(
            imported.issubset(
                {"__future__", "dataclasses", "datetime", "decimal", "hashlib", "json", "re", "typing"}
            ),
            f"unexpected imports: {sorted(imported)}",
        )
        for banned in ("datetime.now", "utcnow", "time.time", "time.monotonic", "socket.", "urlopen"):
            self.assertNotIn(banned, source)

    def test_scope_claim_flags(self):
        self.assertIs(esf.NO_RUNTIME_ALTERATION_OR_ADMISSION, True)
        self.assertIs(esf.CONTINUOUS_TELEMETRY_CLAIM, False)


if __name__ == "__main__":
    unittest.main()
