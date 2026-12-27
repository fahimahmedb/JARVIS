"""Tests for the V27 M04 grounded-brief + budget + telemetry integration.

Covers the SFD acceptance for V27-AI-M04-INTEGRATE-GROUNDED-BRIEF-B:

* nominal: brief respects the frontier budget and records host-health telemetry
  per tool call;
* end-to-end: budget exhaustion yields a bounded brief with telemetry evidence;
* negative: telemetry failure cannot be masked as successful brief completion;
* negative: budget overrun is refused before its output is telemetered or
  admitted into the brief.

Pure in-memory fixtures, injected clocks, zero skips, no I/O.
"""
from __future__ import annotations

import copy
import hashlib
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
_M01 = pathlib.Path(__file__).resolve().parent.parent / "m01"
if str(_M01) not in sys.path:
    sys.path.insert(0, str(_M01))

import unittest

import v27_integrate_grounded_brief_budget_telemetry as integ

gmb = integ.gmb
frontier = integ.context_frontier
host_health = integ.host_health

NOW = 1000.0

# All REQUIRED_PROBES present -> OK snapshot, NOMINAL tier (checked per-field).
GOOD_READINGS = {
    "mem_total_kib": 12211460,
    "mem_available_kib": 8000000,
    "load1": 0.5,
    "load5": 0.4,
    "load15": 0.3,
    "cpu_count": 2,
    "disk_free_bytes": 8000000000,
    "disk_total_bytes": 10000000000,
    "cgroup_mem_usage_bytes": 1000000000,
    "cgroup_mem_limit_bytes": 4000000000,
    "restarts": 0,
}

# Two non-dominated configs; rank 1 (max quality) is ctx-big at 1000 tokens.
SAMPLES = [
    {"config_id": "ctx-small", "context_tokens": 200, "quality_score": 0.8,
     "peak_ram_mib": 900.0, "latency_ms": 100.0},
    {"config_id": "ctx-big", "context_tokens": 1000, "quality_score": 0.9,
     "peak_ram_mib": 1000.0, "latency_ms": 120.0},
]


def receipt_of(tag: str) -> str:
    return hashlib.sha256(("receipt:" + tag).encode("utf-8")).hexdigest()


def make_source(name, topic="budget", value="shared_value", basis="EXPLICIT", receipt=None):
    """One grounded_multitool_brief evidence object produced by a tool call."""
    return {
        "source": name,
        "tool": "F03",
        "receipt_sha256": receipt if receipt is not None else receipt_of(name),
        "status": "ADMITTED",
        "claims": [{
            "topic": topic,
            "statement": "observed by " + name,
            "basis": basis,
            "value": value,
            "status": "ADMITTED",
            "citation": {"path": "docs/" + name + ".md", "line": 1, "quote": "quote from " + name},
        }],
    }


def make_request(topics=(("budget", True),), minimum=1, all_required=False):
    return {
        "schema": gmb.REQUEST,
        "mission": "m04-integration",
        "topics": [{"topic": name, "question": "what is the status of " + name + "?",
                    "decision_critical": critical} for name, critical in topics],
        "threshold": {"min_explicit_sources_per_topic": minimum,
                      "all_topics_required": all_required},
    }


class _Sentinel:
    def __init__(self, name):
        self.name = name


_DROP = _Sentinel("drop")
_DEFAULT = _Sentinel("default")


def make_readings(**overrides):
    readings = dict(GOOD_READINGS)
    for key, value in overrides.items():
        if value is _DROP:
            del readings[key]
        else:
            readings[key] = value
    return readings


def make_telemetry(readings=None, now=NOW):
    return {"now": now, "readings": dict(GOOD_READINGS if readings is None else readings),
            "source": "probe-fixture"}


def make_call(call_id, source_name, tokens, *, readings=None, now=NOW, topic="budget",
              value="shared_value", evidence=_DEFAULT, tool="F03"):
    ev = (make_source(source_name, topic=topic, value=value)
          if evidence is _DEFAULT else evidence)
    return {"call_id": call_id, "tool": tool, "output_tokens": tokens,
            "evidence": ev, "telemetry": make_telemetry(readings, now)}


def bounded_samples(tokens):
    """Single admissible config whose context_tokens are the whole budget."""
    return [{"config_id": "ctx-" + str(tokens), "context_tokens": tokens,
             "quality_score": 0.5, "peak_ram_mib": 1000.0, "latency_ms": 90.0}]


def run(request, evidence, calls, samples=None, ceilings=None):
    return integ.run_brief(request, evidence, calls,
                           frontier_samples=SAMPLES if samples is None else samples,
                           ceilings=ceilings)


class FrontierBudgetTests(unittest.TestCase):
    """The run budget is bound to the rank-1 context-budget frontier."""

    def test_select_budget_picks_rank_one_frontier_config(self):
        report = frontier.evaluate_frontier(SAMPLES)
        budget = integ.select_budget(SAMPLES)
        top = report["frontier"][0]
        self.assertEqual(budget["config_id"], "ctx-big")  # highest quality, rank 1
        self.assertEqual(budget["context_tokens"], top["context_tokens"])
        self.assertEqual(budget["quality_score"], 0.9)
        self.assertEqual(budget["frontier_sha256"], report["frontier_sha256"])
        self.assertAlmostEqual(budget["memory_headroom_mib"],
                               report["ceilings"]["ram_ceiling_mib"] - 1000.0)

    def test_select_budget_skips_disqualified_configs(self):
        heavy = {"config_id": "ctx-heavy", "context_tokens": 4000, "quality_score": 0.99,
                 "peak_ram_mib": 11800.0, "latency_ms": 50.0}  # headroom < 512 MiB margin
        light = {"config_id": "ctx-light", "context_tokens": 400, "quality_score": 0.6,
                 "peak_ram_mib": 1000.0, "latency_ms": 80.0}
        budget = integ.select_budget([heavy, light])
        self.assertEqual(budget["config_id"], "ctx-light")
        self.assertEqual(budget["context_tokens"], 400)

    def test_select_budget_fails_closed_on_empty_frontier(self):
        with self.assertRaises(integ.IntegrationError) as ctx:
            integ.select_budget([])
        self.assertEqual(ctx.exception.reason, "NO_ADMISSIBLE_BUDGET")
        unmeasured = [{"config_id": "ctx-x", "context_tokens": 100, "quality_score": 0.5,
                       "peak_ram_mib": 100.0}]  # no latency measurement -> disqualified
        with self.assertRaises(integ.IntegrationError) as ctx:
            integ.select_budget(unmeasured)
        self.assertEqual(ctx.exception.reason, "NO_ADMISSIBLE_BUDGET")

    def test_select_budget_maps_frontier_input_errors(self):
        dup = [SAMPLES[0], dict(SAMPLES[1], config_id=SAMPLES[0]["config_id"])]
        with self.assertRaises(integ.IntegrationError) as ctx:
            integ.select_budget(dup)
        self.assertEqual(ctx.exception.reason, "DUPLICATE_CONFIG_ID")
        with self.assertRaises(integ.IntegrationError) as ctx:
            integ.select_budget(SAMPLES, {"ram_ceiling_mib": 5000, "bogus": 1})
        self.assertEqual(ctx.exception.reason, "INVALID_CEILINGS")
        self.assertTrue(issubclass(integ.IntegrationError, ValueError))

    def test_run_refuses_when_no_admissible_budget_exists(self):
        with self.assertRaises(integ.IntegrationError) as ctx:
            run(make_request(), [make_source("base-src")], [], samples=[])
        self.assertEqual(ctx.exception.reason, "NO_ADMISSIBLE_BUDGET")


class NominalRunTests(unittest.TestCase):
    """Nominal acceptance: frontier budget respected + per-call telemetry."""

    def test_nominal_run_complete_brief_with_per_call_telemetry(self):
        request = make_request()
        calls = [make_call("call-01", "tool-src-1", 100),
                 make_call("call-02", "tool-src-2", 200)]
        result = run(request, [make_source("base-src")], calls)
        self.assertEqual(result["schema"], integ.SCHEMA)
        self.assertEqual(result["refs"], ["PRODUCT:F03", "PRODUCT:F04"])
        self.assertEqual(result["status"], integ.STATUS_COMPLETE)
        self.assertTrue(result["success"])
        self.assertFalse(result["bounded"])
        self.assertTrue(result["brief_usable"])
        self.assertEqual(result["telemetry_failures"], [])
        self.assertEqual(result["limits"], list(integ.LIMITS))
        # Budget bound to the frontier, usage tracked per accepted call.
        self.assertEqual(result["budget"]["config_id"], "ctx-big")
        self.assertEqual(result["budget"]["used_tokens"], 300)
        self.assertEqual(result["budget"]["remaining_tokens"], 700)
        # One telemetry record per executed tool call, no failure.
        for index, call in enumerate(calls):
            record = result["calls"][index]
            self.assertEqual(record["call_id"], call["call_id"])
            self.assertEqual(record["disposition"], integ.DISPOSITION_ACCEPTED)
            self.assertIsNone(record["reason"])
            telemetry = record["telemetry"]
            self.assertEqual(telemetry["status"], "OK")
            self.assertEqual(telemetry["tier"], "NOMINAL")
            self.assertRegex(telemetry["snapshot_sha256"], r"^[0-9a-f]{64}$")
        # Brief carries base and tool claims, all cited.
        brief = result["brief"]
        self.assertEqual([s["source"] for s in brief["sources"]],
                         ["base-src", "tool-src-1", "tool-src-2"])
        self.assertEqual(len(brief["claims"]), 3)
        for claim in brief["claims"]:
            self.assertRegex(claim["citation"]["quote_sha256"], r"^[0-9a-f]{64}$")
        self.assertTrue(brief["sufficiency"]["met"])

    def test_telemetry_record_matches_direct_snapshot_rebuild(self):
        call = make_call("call-01", "tool-src-1", 100)
        result = run(make_request(), [], [call])
        expected = host_health.build_snapshot(dict(GOOD_READINGS), now=NOW, source="probe-fixture")
        record = result["calls"][0]["telemetry"]
        self.assertEqual(record["snapshot_sha256"], expected["snapshot_sha256"])
        self.assertEqual(record["status"], expected["status"])
        self.assertEqual(record["tier"], expected["tier"])
        self.assertEqual(record["observed_at"], NOW)

    def test_elevated_host_pressure_is_recorded_and_accepted(self):
        readings = make_readings(mem_available_kib=2000000)  # used fraction 0.833 >= 0.75
        snapshot = host_health.build_snapshot(dict(readings), now=NOW, source="probe-fixture")
        self.assertEqual(snapshot["tier"], "ELEVATED")
        result = run(make_request(), [make_source("base-src")],
                     [make_call("call-01", "tool-src-1", 50, readings=readings)])
        self.assertEqual(result["status"], integ.STATUS_COMPLETE)
        self.assertEqual(result["calls"][0]["telemetry"]["tier"], "ELEVATED")

    def test_result_digest_binds_result_and_tracks_content(self):
        def fresh():
            return run(make_request(), [make_source("base-src")],
                       [make_call("call-01", "tool-src-1", 100)])
        first, second = fresh(), fresh()
        self.assertEqual(first["result_sha256"], second["result_sha256"])
        body = {key: value for key, value in first.items() if key != "result_sha256"}
        self.assertEqual(first["result_sha256"],
                         integ.digest(integ.canonical(body).encode("utf-8")))
        mutated = run(make_request(), [make_source("base-src")],
                      [make_call("call-01", "tool-src-1", 101)])
        self.assertNotEqual(first["result_sha256"], mutated["result_sha256"])

    def test_run_does_not_mutate_caller_inputs(self):
        evidence = [make_source("base-src")]
        calls = [make_call("call-01", "tool-src-1", 100)]
        before = (copy.deepcopy(evidence), copy.deepcopy(calls))
        run(make_request(), evidence, calls)
        self.assertEqual((evidence, calls), before)

    def test_no_calls_and_no_evidence_still_emits_gap_explicit_brief(self):
        result = run(make_request(), [], [])
        self.assertEqual(result["status"], integ.STATUS_COMPLETE)
        self.assertTrue(result["success"])
        self.assertFalse(result["brief_usable"])
        self.assertEqual(result["execution"]["calls_accepted"], 0)
        self.assertEqual(result["brief"]["coverage"][0]["state"], gmb.ABSENT)
        self.assertEqual(result["brief"]["sufficiency"]["decision"],
                         "QUESTIONS_REQUIRED_BEFORE_DECISION")


class BudgetGateTests(unittest.TestCase):
    """Budget exhaustion: bounded brief, refusals before output admission."""

    def test_exact_budget_fill_is_accepted_then_further_output_refused(self):
        calls = [make_call("call-01", "tool-src-1", 100),
                 make_call("call-02", "tool-src-2", 200),   # fills exactly 300
                 make_call("call-03", "tool-src-3", 1)]     # 1 token over
        result = run(make_request(), [], calls, samples=bounded_samples(300))
        dispositions = [record["disposition"] for record in result["calls"]]
        self.assertEqual(dispositions, [integ.DISPOSITION_ACCEPTED, integ.DISPOSITION_ACCEPTED,
                                        integ.DISPOSITION_BUDGET])
        self.assertEqual(result["calls"][2]["reason"], integ.REFUSAL_BUDGET_OVERRUN)
        self.assertEqual(result["budget"]["used_tokens"], 300)
        self.assertEqual(result["budget"]["remaining_tokens"], 0)
        self.assertTrue(result["bounded"])

    def test_budget_exhaustion_end_to_end_yields_bounded_brief_with_telemetry(self):
        request = make_request()
        calls = [make_call("call-01", "tool-src-1", 100),
                 make_call("call-02", "tool-src-2", 100),
                 make_call("call-03", "tool-src-3", 150)]  # 200+150 > 300
        result = run(request, [make_source("base-src")], calls, samples=bounded_samples(300))
        # Bounded brief, honest non-success despite a usable body.
        self.assertEqual(result["status"], integ.STATUS_BOUNDED)
        self.assertFalse(result["success"])
        self.assertTrue(result["bounded"])
        self.assertIsNotNone(result["brief"])
        self.assertTrue(result["brief_usable"])
        # Telemetry evidence retained for the two executed calls.
        self.assertEqual(result["calls"][0]["telemetry"]["status"], "OK")
        self.assertEqual(result["calls"][1]["telemetry"]["status"], "OK")
        self.assertIsNone(result["calls"][2]["telemetry"])
        # The refused output never entered the brief.
        self.assertEqual([s["source"] for s in result["brief"]["sources"]],
                         ["base-src", "tool-src-1", "tool-src-2"])
        self.assertNotIn("tool-src-3", {c["citation"]["source"] for c in result["brief"]["claims"]})
        # Accounting is explicit end to end.
        self.assertEqual(result["execution"], {"calls_total": 3, "calls_processed": 3,
                                               "calls_accepted": 2, "calls_refused": 1})
        self.assertEqual(result["budget"]["used_tokens"], 200)
        self.assertEqual(result["budget"]["remaining_tokens"], 100)
        self.assertEqual(result["telemetry_failures"], [])

    def test_overrun_refused_before_telemetry_and_before_admission(self):
        # The over-budget call also carries an IMPOSSIBLE reading: if the budget
        # gate did not run first, build_snapshot would raise and the run would
        # end in TELEMETRY_FAILURE instead of a bounded brief.
        bad = make_readings(mem_available_kib=20000000)  # > mem_total: impossible
        calls = [make_call("call-01", "tool-src-1", 100),
                 make_call("call-02", "overrun-src", 250, readings=bad)]
        result = run(make_request(), [make_source("base-src")], calls, samples=bounded_samples(300))
        self.assertNotEqual(result["status"], integ.STATUS_TELEMETRY_FAILURE)
        self.assertEqual(result["status"], integ.STATUS_BOUNDED)
        self.assertEqual(result["telemetry_failures"], [])
        record = result["calls"][1]
        self.assertEqual(record["disposition"], integ.DISPOSITION_BUDGET)
        self.assertEqual(record["reason"], integ.REFUSAL_BUDGET_OVERRUN)
        self.assertIsNone(record["telemetry"])  # never telemetered
        self.assertNotIn("overrun-src", {s["source"] for s in result["brief"]["sources"]})
        self.assertEqual(result["budget"]["used_tokens"], 100)

    def test_single_call_over_total_budget_leaves_base_only_brief(self):
        calls = [make_call("call-01", "tool-src-1", 5000)]
        result = run(make_request(), [make_source("base-src")], calls, samples=bounded_samples(300))
        self.assertEqual(result["status"], integ.STATUS_BOUNDED)
        self.assertEqual(result["budget"]["used_tokens"], 0)
        self.assertEqual([s["source"] for s in result["brief"]["sources"]], ["base-src"])

    def test_bounded_brief_keeps_uncovered_topic_gap_explicit(self):
        request = make_request(topics=(("budget", True), ("latency", True)), all_required=True)
        calls = [make_call("call-01", "tool-src-1", 100, topic="budget"),
                 make_call("call-02", "tool-src-2", 150, topic="latency")]  # over budget
        result = run(request, [make_source("base-src", topic="budget")], calls,
                     samples=bounded_samples(200))
        self.assertEqual(result["status"], integ.STATUS_BOUNDED)
        self.assertFalse(result["brief_usable"])
        coverage = {row["topic"]: row["state"] for row in result["brief"]["coverage"]}
        self.assertEqual(coverage["budget"], gmb.COVERED)
        self.assertEqual(coverage["latency"], gmb.ABSENT)
        gap = result["brief"]["gaps"][0]
        self.assertEqual(gap["topic"], "latency")
        self.assertEqual(gap["priority"], "HIGH")
        self.assertIn("NO_EVIDENCE", gap["reasons"])
        self.assertEqual(result["brief"]["sufficiency"]["decision"],
                         "QUESTIONS_REQUIRED_BEFORE_DECISION")


class TelemetryGateTests(unittest.TestCase):
    """Negative acceptance: telemetry failure can never masquerade as success."""

    def test_impossible_reading_aborts_run_without_brief(self):
        bad = make_readings(mem_available_kib=20000000)
        calls = [make_call("call-01", "tool-src-1", 100),
                 make_call("call-02", "tool-src-2", 100, readings=bad)]
        result = run(make_request(), [make_source("base-src")], calls)
        self.assertEqual(result["status"], integ.STATUS_TELEMETRY_FAILURE)
        self.assertFalse(result["success"])
        self.assertFalse(result["brief_usable"])
        self.assertIsNone(result["brief"])
        failure = result["telemetry_failures"][0]
        self.assertEqual(failure["kind"], integ.TELEMETRY_ERROR)
        self.assertEqual(failure["reason"], "INCONSISTENT_MEMORY")
        self.assertEqual(failure["call_id"], "call-02")
        # Earlier accepted call keeps its telemetry evidence; budget kept.
        self.assertEqual(result["calls"][0]["disposition"], integ.DISPOSITION_ACCEPTED)
        self.assertEqual(result["calls"][1]["disposition"], integ.DISPOSITION_TELEMETRY)
        self.assertEqual(result["execution"]["calls_processed"], 2)
        self.assertEqual(result["budget"]["used_tokens"], 100)

    def test_future_timestamp_is_hard_telemetry_error(self):
        future = make_readings(load1={"value": 0.5, "observed_at": NOW + 10.0})
        result = run(make_request(), [make_source("base-src")],
                     [make_call("call-01", "tool-src-1", 100, readings=future)])
        self.assertEqual(result["status"], integ.STATUS_TELEMETRY_FAILURE)
        failure = result["telemetry_failures"][0]
        self.assertEqual(failure["kind"], integ.TELEMETRY_ERROR)
        self.assertEqual(failure["reason"], "FUTURE_TIMESTAMP")
        self.assertIsNone(result["brief"])

    def test_missing_probe_unknown_snapshot_aborts_run(self):
        stale_free = make_readings(load15=_DROP)
        result = run(make_request(), [make_source("base-src")],
                     [make_call("call-01", "tool-src-1", 100, readings=stale_free)])
        self.assertEqual(result["status"], integ.STATUS_TELEMETRY_FAILURE)
        failure = result["telemetry_failures"][0]
        self.assertEqual(failure["kind"], integ.TELEMETRY_UNKNOWN)
        self.assertEqual(result["calls"][0]["reason"], "HEARTBEAT_NOT_OK")
        self.assertIn({"probe": "load15", "reason": "MISSING_PROBE"}, failure["unknown_reasons"])
        self.assertRegex(failure["snapshot_sha256"], r"^[0-9a-f]{64}$")
        self.assertIsNone(result["brief"])
        self.assertFalse(result["success"])

    def test_stale_negative_and_non_finite_probes_are_unknown_not_healthy(self):
        variants = {
            "STALE_PROBE": make_readings(load1={"value": 0.5, "observed_at": NOW - 120.0}),
            "NEGATIVE_PROBE": make_readings(load5=-1.0),
            "NON_FINITE_PROBE": make_readings(load15=float("nan")),
        }
        for reason, readings in variants.items():
            with self.subTest(reason=reason):
                result = run(make_request(), [make_source("base-src")],
                             [make_call("call-01", "tool-src-1", 100, readings=readings)])
                self.assertEqual(result["status"], integ.STATUS_TELEMETRY_FAILURE)
                failure = result["telemetry_failures"][0]
                self.assertEqual(failure["kind"], integ.TELEMETRY_UNKNOWN)
                self.assertIn(reason, {entry["reason"] for entry in failure["unknown_reasons"]})
                self.assertIsNone(result["brief"])
                self.assertFalse(result["success"])

    def test_failure_result_is_digest_bound_and_keeps_bounded_flag_honest(self):
        bad = make_readings(disk_free_bytes=99000000000)  # > disk_total: impossible
        calls = [make_call("call-01", "tool-src-1", 100),
                 make_call("call-02", "tool-src-2", 5000),                    # budget refusal first
                 make_call("call-03", "tool-src-3", 100, readings=bad)]       # abort here
        result = run(make_request(), [], calls, samples=bounded_samples(300))
        self.assertEqual(result["status"], integ.STATUS_TELEMETRY_FAILURE)
        self.assertTrue(result["bounded"])  # the earlier overrun stays visible
        body = {key: value for key, value in result.items() if key != "result_sha256"}
        self.assertEqual(result["result_sha256"],
                         integ.digest(integ.canonical(body).encode("utf-8")))
        self.assertEqual(result["execution"], {"calls_total": 3, "calls_processed": 3,
                                               "calls_accepted": 1, "calls_refused": 2})


class CallEnvelopeTests(unittest.TestCase):
    """Structural envelope handling: typed refusals, never silent accepts."""

    def test_envelope_problems_raise_typed_error(self):
        request = make_request()
        with self.assertRaises(integ.IntegrationError) as ctx:
            run(request, {"not": "a list"}, [])
        self.assertEqual(ctx.exception.reason, "INVALID_ENVELOPE")
        with self.assertRaises(integ.IntegrationError) as ctx:
            run(request, [], "not-a-list")
        self.assertEqual(ctx.exception.reason, "INVALID_ENVELOPE")
        many = [make_call("call-%02d" % i, "tool-src-%02d" % i, 10)
                for i in range(integ.MAX_CALLS + 1)]
        with self.assertRaises(integ.IntegrationError) as ctx:
            run(request, [], many)
        self.assertEqual(ctx.exception.reason, "INVALID_ENVELOPE")

    def test_max_calls_boundary_is_accepted_by_the_envelope(self):
        calls = [make_call("call-%02d" % i, "tool-src-%02d" % i, 10)
                 for i in range(integ.MAX_CALLS)]
        result = run(make_request(), [], calls)
        self.assertEqual(result["execution"]["calls_total"], integ.MAX_CALLS)
        # base+16 sources exceed grounded_multitool_brief's own MAX_SOURCES:
        # the run ends honestly as BRIEF_REFUSED, never as a fake success.
        self.assertEqual(result["status"], integ.STATUS_REFUSED)
        self.assertIsNone(result["brief"])
        self.assertFalse(result["success"])

    def test_malformed_calls_are_refused_without_killing_the_run(self):
        good = make_call("call-ok", "tool-src-ok", 50)
        extra_key = dict(make_call("call-extra", "tool-src-x", 50), extra=1)
        malformed = [
            "not-a-mapping",
            {"call_id": "call-partial"},
            make_call("bad id!", "tool-src-badid", 50),                    # call_id regex
            make_call("call-badtool", "tool-src-bt", 50, tool="F99"),      # tool not admitted
            make_call("call-booltok", "tool-src-bool", True),              # bool token count
            make_call("call-zerotok", "tool-src-zero", 0),
            make_call("call-negtok", "tool-src-neg", -5),
            make_call("call-strtok", "tool-src-str", "100"),
            {"call_id": "call-btel", "tool": "F03", "output_tokens": 50,
             "evidence": make_source("tool-src-tel"), "telemetry": "flat"},
            {"call_id": "call-xkey", "tool": "F03", "output_tokens": 50,
             "evidence": make_source("tool-src-xkey"),
             "telemetry": dict(make_telemetry(), tz="UTC")},
            {"call_id": "call-btread", "tool": "F03", "output_tokens": 50,
             "evidence": make_source("tool-src-read"),
             "telemetry": {"now": NOW, "readings": "flat", "source": "probe-fixture"}},
        ]
        result = run(make_request(), [make_source("base-src")], malformed + [good])
        for record in result["calls"][:-1]:
            self.assertEqual(record["disposition"], integ.DISPOSITION_MALFORMED)
            self.assertEqual(record["reason"], integ.REFUSAL_CALL_MALFORMED)
            self.assertIsNone(record["telemetry"])
        self.assertEqual(result["calls"][-1]["disposition"], integ.DISPOSITION_ACCEPTED)
        self.assertEqual(result["status"], integ.STATUS_COMPLETE)
        self.assertEqual(result["execution"]["calls_accepted"], 1)
        self.assertEqual(result["budget"]["used_tokens"], 50)

    def test_malformed_call_evidence_is_refused_and_run_continues(self):
        calls = [make_call("call-01", "tool-src-1", 50, evidence=None),
                 make_call("call-02", "tool-src-2", 50, evidence={"source": "broken"}),
                 make_call("call-03", "tool-src-3", 50)]
        result = run(make_request(), [], calls)
        dispositions = [record["disposition"] for record in result["calls"]]
        self.assertEqual(dispositions, [integ.DISPOSITION_MALFORMED, integ.DISPOSITION_MALFORMED,
                                        integ.DISPOSITION_ACCEPTED])
        self.assertEqual(result["calls"][0]["reason"], integ.REFUSAL_CALL_MALFORMED)
        self.assertEqual(result["budget"]["used_tokens"], 50)

    def test_duplicate_call_id_is_refused_and_not_double_counted(self):
        calls = [make_call("call-01", "tool-src-1", 100),
                 make_call("call-01", "tool-src-1b", 100)]
        result = run(make_request(), [], calls)
        self.assertEqual(result["calls"][1]["disposition"], integ.DISPOSITION_DUPLICATE)
        self.assertEqual(result["calls"][1]["reason"], integ.REFUSAL_DUPLICATE_CALL)
        self.assertEqual(result["budget"]["used_tokens"], 100)

    def test_duplicate_source_or_receipt_is_refused(self):
        reused_receipt = receipt_of("shared-receipt")
        calls = [make_call("call-01", "tool-src-1", 50),
                 make_call("call-02", "base-src", 50),                     # base name reused
                 make_call("call-03", "tool-src-3", 50, receipt=reused_receipt) if False else
                 {"call_id": "call-03", "tool": "F03", "output_tokens": 50,
                  "evidence": make_source("tool-src-3", receipt=reused_receipt),
                  "telemetry": make_telemetry()},
                 make_call("call-04", "tool-src-1", 50)]                   # accepted name reused
        # First call must share the receipt to trigger the receipt guard.
        calls[0]["evidence"]["receipt_sha256"] = reused_receipt
        result = run(make_request(), [make_source("base-src")], calls)
        self.assertEqual(result["calls"][0]["disposition"], integ.DISPOSITION_ACCEPTED)
        for index in (1, 2, 3):
            self.assertEqual(result["calls"][index]["disposition"], integ.DISPOSITION_DUPLICATE,
                             "call index %d" % index)
            self.assertEqual(result["calls"][index]["reason"], integ.REFUSAL_DUPLICATE_SOURCE)
        self.assertEqual(result["budget"]["used_tokens"], 50)


class BriefCompilationGateTests(unittest.TestCase):
    """Brief-stage failures are explicit, never reported as success."""

    def test_invalid_request_yields_brief_refused(self):
        broken = dict(make_request(), schema="WRONG/1")
        calls = [make_call("call-01", "tool-src-1", 100)]
        result = run(broken, [make_source("base-src")], calls)
        self.assertEqual(result["status"], integ.STATUS_REFUSED)
        self.assertIsNone(result["brief"])
        self.assertFalse(result["success"])
        self.assertFalse(result["brief_usable"])
        self.assertEqual(result["execution"]["calls_accepted"], 1)
        self.assertEqual(result["telemetry_failures"], [])

    def test_unusable_base_evidence_object_yields_brief_refused(self):
        result = run(make_request(), ["not-a-source-object"], [])
        self.assertEqual(result["status"], integ.STATUS_REFUSED)
        self.assertIsNone(result["brief"])
        self.assertFalse(result["success"])

    def test_revoked_tool_source_stays_an_explicit_gap_not_a_silent_claim(self):
        revoked = make_source("tool-src-1")
        revoked["status"] = "REVOKED"
        revoked["claims"][0]["status"] = "REVOKED"
        calls = [{"call_id": "call-01", "tool": "F03", "output_tokens": 100,
                  "evidence": revoked, "telemetry": make_telemetry()}]
        result = run(make_request(), [make_source("base-src")], calls)
        # The call itself is executed and telemetered; grounding happens in
        # the brief: the revoked claim is refused there, never asserted.
        self.assertEqual(result["calls"][0]["disposition"], integ.DISPOSITION_ACCEPTED)
        brief = result["brief"]
        self.assertNotIn("tool-src-1", {c["citation"]["source"] for c in brief["claims"]})
        self.assertIn({"source": "tool-src-1", "tool": "F03", "topic": "budget",
                       "reason": "REVOKED_SOURCE"}, brief["refusals"])


if __name__ == "__main__":
    unittest.main()
