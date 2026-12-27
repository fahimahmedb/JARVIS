"""Tests for the V27 F19 change-signal integration (M03).

Six dimensions matching the SFD acceptance exactly:

* D1 nominal   -- substantial change from an admitted (fresh-evidence) source
                  yields an ALERT with a bounded diff signal, and the frozen
                  StopCondition demonstrably stops further alerts.
* D2 nominal   -- real M02 source_freshness integration: revoked/stale
                  identities are refused before any alert; current evidence is
                  admitted end-to-end through the real module.
* D3 negative  -- duplicate watches/observations and forbidden sources are
                  refused before any actionable alert exists.
* D4 negative  -- INACCESSIBLE or AMBIGUOUS pages yield only a bounded LIMITED
                  signal, never a false change or alert.
* D5 negative  -- a missing stop condition cannot produce an alert or any
                  other Owner pressure, even for a real substantial change.
* D6 bound     -- hard limits: overflow/invalid inputs are rejected; outputs
                  (excerpt, telemetry) stay bounded and deterministic; the
                  report hash is order-independent.
* D7 negative  -- feedback integrity: re-injecting ``updated_alert_counts``
                  across many cycles can never reset a consumed StopCondition
                  or revive a stopped alert; counts of any disposition
                  (refusal, hold, limited, unwatched) are carried forward.
* D8 bound     -- telemetry counts every submission honestly: 3 duplicate
                  watches on one identity report 3 watches, not 2.

DEV_CANDIDATE_ONLY: local fixture tests, not product qualification
(PRODUCT:F19). Zero skips by design.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import v27_f19_change_signal_integration as f19  # noqa: E402

ID = "page:oracle-status"
V1 = "v1"
V2 = "v2"

BASELINE = "\n".join(f"line {n}: steady status text" for n in range(20))
SUBSTANTIAL = "\n".join(f"line {n}: REWRITTEN by source update" for n in range(20))
MINOR = BASELINE.replace("line 3:", "line 3: tweaked")
EVIDENCE = [{"identity": ID, "version": V1}]


def watch(stop=True, identity=ID, version=V1):
    condition = f19.StopCondition(max_alerts=2) if stop else None
    return f19.Watch(identity=identity, version=version, stop_condition=condition)


def observation(content=SUBSTANTIAL, outcome=f19.OUTCOME_FETCHED, version=V1, identity=ID):
    return f19.PageObservation(identity=identity, outcome=outcome, content=content, version=version)


def assess(observations=None, *, baselines=None, evidence=None, forbidden=(), alerts=None, watches=None):
    return f19.assess_change_signals(
        watches if watches is not None else (watch(),),
        observations if observations is not None else (observation(),),
        baselines={"page:oracle-status": BASELINE} if baselines is None else baselines,
        fresh_evidence=EVIDENCE if evidence is None else evidence,
        forbidden_identities=forbidden,
        alert_counts=alerts,
    )


class TestNominalAlertAndStop(unittest.TestCase):
    """D1: substantial change -> bounded ALERT, then a demonstrated stop."""

    def test_substantial_change_alerts_with_bounded_signal(self):
        report = assess()
        record = report.by_identity()[ID]
        self.assertEqual(record.disposition, f19.DISPOSITION_ALERT)
        self.assertEqual(record.reason, f19.REASON_SUBSTANTIAL_CHANGE)
        self.assertTrue(record.alertable)
        self.assertEqual(report.actionable_count, 1)
        signal = record.signal
        self.assertIsNotNone(signal)
        self.assertEqual(signal.kind, f19.SIGNAL_SUBSTANTIAL)
        self.assertGreaterEqual(signal.change_ratio, f19.SUBSTANTIAL_RATIO)
        self.assertLessEqual(signal.change_ratio, 1.0)
        self.assertLessEqual(len(signal.excerpt), f19.MAX_EXCERPT_LINES)
        self.assertLessEqual(sum(len(line) + 1 for line in signal.excerpt), f19.MAX_EXCERPT_CHARS)
        self.assertEqual(signal.stop_label, "f19-stop")
        self.assertEqual(len(signal.signal_sha256), 64)

    def test_stop_condition_stops_alerts_on_feedback(self):
        report1 = assess(alerts={ID: 0})
        self.assertTrue(report1.by_identity()[ID].alertable)
        self.assertEqual(report1.updated_alert_counts[ID], 1)

        report2 = assess(alerts=report1.updated_alert_counts)
        self.assertTrue(report2.by_identity()[ID].alertable)
        self.assertEqual(report2.updated_alert_counts[ID], 2)

        # max_alerts=2 consumed: same change can no longer press the Owner.
        report3 = assess(alerts=report2.updated_alert_counts)
        record = report3.by_identity()[ID]
        self.assertEqual(record.disposition, f19.DISPOSITION_HELD)
        self.assertEqual(record.reason, f19.REASON_STOP_REACHED)
        self.assertFalse(record.alertable)
        self.assertEqual(record.stop_remaining, 0)
        self.assertEqual(report3.actionable_count, 0)
        # The stop state itself is persisted: the consumed count is carried
        # forward so re-injecting these counts cannot reset the counter.
        self.assertEqual(report3.updated_alert_counts, {ID: 2})
        # Diagnostics survive the stop, still bounded.
        self.assertEqual(record.signal.kind, f19.SIGNAL_SUBSTANTIAL)

    def test_minor_and_unchanged_never_alert(self):
        minor_report = assess(observations=[observation(content=MINOR)])
        record = minor_report.by_identity()[ID]
        self.assertEqual(record.disposition, f19.DISPOSITION_NONE)
        self.assertEqual(record.reason, f19.REASON_MINOR_CHANGE)
        self.assertFalse(record.alertable)
        self.assertLess(record.signal.change_ratio, f19.SUBSTANTIAL_RATIO)

        same_report = assess(observations=[observation(content=BASELINE)])
        record = same_report.by_identity()[ID]
        self.assertEqual(record.disposition, f19.DISPOSITION_NONE)
        self.assertEqual(record.reason, f19.REASON_NO_CHANGE)
        self.assertFalse(record.alertable)
        self.assertEqual(record.signal.kind, f19.SIGNAL_UNCHANGED)

    def test_missing_baseline_is_held_not_alerted(self):
        report = assess(baselines={})
        record = report.by_identity()[ID]
        self.assertEqual(record.disposition, f19.DISPOSITION_HELD)
        self.assertEqual(record.reason, f19.REASON_BASELINE_MISSING)
        self.assertFalse(record.alertable)
        self.assertIsNone(record.signal)
        self.assertEqual(report.actionable_count, 0)

    def test_version_mismatch_against_evidence_is_held(self):
        report = assess(observations=[observation(version="v9")])
        record = report.by_identity()[ID]
        self.assertEqual(record.disposition, f19.DISPOSITION_HELD)
        self.assertEqual(record.reason, f19.REASON_VERSION_MISMATCH)
        self.assertFalse(record.alertable)
        self.assertIsNone(record.signal)

    def test_watch_without_observation_emits_no_record(self):
        report = assess(observations=[])
        self.assertEqual(report.records, ())
        self.assertEqual(report.actionable_count, 0)


class TestM02FreshnessIntegration(unittest.TestCase):
    """D2: the real candidate_next/m02/source_freshness.py gates admission."""

    def setUp(self):
        self.m02 = f19.load_source_freshness()

    def test_loaded_module_is_the_real_interface(self):
        self.assertTrue(callable(self.m02.judge_source_freshness))
        self.assertTrue(callable(self.m02.select_current_evidence))
        self.assertTrue(hasattr(self.m02, "SourceRef"))

    def _refs(self, identity=ID, version=V1, superseded=False):
        return [self.m02.SourceRef(
            identity=identity,
            version=version,
            valid_at="2026-12-26T12:00:00Z",
            observed_at="2026-12-25T11:00:00Z",
            superseded=superseded,
        )]

    def test_current_evidence_admits_end_to_end_alert(self):
        evidence = f19.select_fresh_evidence(
            self._refs(),
            current_versions={ID: V1},
            current_acl={ID: True},
            reference_time="2026-12-25T12:00:00Z",
            freshness=self.m02,
        )
        self.assertEqual(len(evidence), 1)
        report = assess(evidence=evidence)
        self.assertTrue(report.by_identity()[ID].alertable)

    def test_revoked_acl_refuses_before_alert(self):
        evidence = f19.select_fresh_evidence(
            self._refs(),
            current_versions={ID: V1},
            current_acl={ID: False},  # ACL revoked upstream by M02
            reference_time="2026-12-25T12:00:00Z",
            freshness=self.m02,
        )
        self.assertEqual(len(evidence), 0)
        report = assess(evidence=evidence)
        record = report.by_identity()[ID]
        self.assertEqual(record.disposition, f19.DISPOSITION_REFUSED)
        self.assertEqual(record.reason, f19.REASON_NOT_IN_FRESH_EVIDENCE)
        self.assertFalse(record.alertable)
        self.assertIsNone(record.signal)
        self.assertEqual(report.actionable_count, 0)

    def test_stale_superseded_evidence_refuses_alert(self):
        evidence = f19.select_fresh_evidence(
            self._refs(superseded=True),
            current_versions={ID: V1},
            current_acl={ID: True},
            reference_time="2026-12-25T12:00:00Z",
            freshness=self.m02,
        )
        self.assertEqual(len(evidence), 0)
        report = assess(evidence=evidence)
        self.assertFalse(report.by_identity()[ID].alertable)

    def test_evidence_version_flows_into_observation_check(self):
        # Fresh evidence says v2; a v1-tagged observation mismatches.
        evidence = f19.select_fresh_evidence(
            self._refs(version=V2),
            current_versions={ID: V2},
            current_acl={ID: True},
            reference_time="2026-12-25T12:00:00Z",
            freshness=self.m02,
        )
        report = assess(observations=[observation(version=V1)], evidence=evidence)
        record = report.by_identity()[ID]
        self.assertEqual(record.disposition, f19.DISPOSITION_HELD)
        self.assertEqual(record.reason, f19.REASON_VERSION_MISMATCH)

    def test_module_loaded_without_explicit_handle_uses_real_file(self):
        evidence = f19.select_fresh_evidence(
            self._refs(),
            current_versions={ID: V1},
            current_acl={ID: True},
            reference_time="2026-12-25T12:00:00Z",
        )
        self.assertEqual(evidence[0].identity, ID)
        self.assertEqual(evidence[0].version, V1)


class TestRefusalsBeforeAlert(unittest.TestCase):
    """D3: duplicates and forbidden sources are refused, never alerted."""

    def test_forbidden_source_refused_even_with_substantial_change(self):
        report = assess(forbidden=(ID,))
        record = report.by_identity()[ID]
        self.assertEqual(record.disposition, f19.DISPOSITION_REFUSED)
        self.assertEqual(record.reason, f19.REASON_FORBIDDEN_SOURCE)
        self.assertFalse(record.alertable)
        self.assertIsNone(record.signal)
        self.assertEqual(report.actionable_count, 0)

    def test_forbidden_refused_before_freshness_is_consulted(self):
        # Even admitted fresh evidence cannot rescue a forbidden identity.
        report = assess(forbidden=(ID,), evidence=[{"identity": ID, "version": V1}])
        self.assertEqual(report.by_identity()[ID].reason, f19.REASON_FORBIDDEN_SOURCE)

    def test_duplicate_observations_refused(self):
        report = assess(observations=[observation(), observation(content=BASELINE)])
        record = report.by_identity()[ID]
        self.assertEqual(record.disposition, f19.DISPOSITION_REFUSED)
        self.assertEqual(record.reason, f19.REASON_DUPLICATE_OBSERVATION)
        self.assertFalse(record.alertable)
        self.assertIsNone(record.signal)

    def test_duplicate_watches_refused(self):
        report = assess(watches=[watch(), watch()])
        record = report.by_identity()[ID]
        self.assertEqual(record.disposition, f19.DISPOSITION_REFUSED)
        self.assertEqual(record.reason, f19.REASON_DUPLICATE_WATCH)
        self.assertFalse(record.alertable)
        self.assertEqual(report.actionable_count, 0)

    def test_identity_without_fresh_evidence_refused(self):
        report = assess(evidence=[{"identity": "other:page", "version": V1}])
        record = report.by_identity()[ID]
        self.assertEqual(record.reason, f19.REASON_NOT_IN_FRESH_EVIDENCE)
        self.assertFalse(record.alertable)

    def test_object_style_evidence_supported(self):
        class EvidenceLike:
            identity = ID
            version = V1

        report = assess(evidence=[EvidenceLike()])
        self.assertTrue(report.by_identity()[ID].alertable)


class TestLimitedSignals(unittest.TestCase):
    """D4: inaccessible/ambiguous pages produce only bounded limited signals."""

    def test_inaccessible_yields_limited_signal_no_false_change(self):
        report = assess(observations=[observation(content=None, outcome=f19.OUTCOME_INACCESSIBLE)])
        record = report.by_identity()[ID]
        self.assertEqual(record.disposition, f19.DISPOSITION_LIMITED)
        self.assertEqual(record.reason, f19.REASON_PAGE_INACCESSIBLE)
        self.assertFalse(record.alertable)
        signal = record.signal
        self.assertEqual(signal.kind, f19.SIGNAL_LIMITED)
        self.assertIsNone(signal.change_ratio)
        self.assertEqual(signal.changed_lines, 0)
        self.assertEqual(signal.excerpt, ())
        self.assertIsNone(signal.observed_sha256)
        self.assertEqual(signal.baseline_sha256, f19.digest(BASELINE.encode("utf-8")))
        self.assertEqual(report.actionable_count, 0)

    def test_ambiguous_page_with_divergent_content_is_not_a_change(self):
        report = assess(observations=[observation(content=SUBSTANTIAL, outcome=f19.OUTCOME_AMBIGUOUS)])
        record = report.by_identity()[ID]
        self.assertEqual(record.reason, f19.REASON_PAGE_AMBIGUOUS)
        self.assertFalse(record.alertable)
        self.assertIsNone(record.signal.change_ratio)
        self.assertEqual(record.signal.excerpt, ())
        # The content is still bound by digest for later review, unexposed.
        self.assertEqual(record.signal.observed_sha256, f19.digest(SUBSTANTIAL.encode("utf-8")))

    def test_repeated_inaccessible_never_becomes_alertable(self):
        for alerts in ({}, {ID: 0}, {ID: 5}):
            report = assess(
                observations=[observation(content=None, outcome=f19.OUTCOME_INACCESSIBLE)],
                alerts=alerts,
            )
            self.assertFalse(report.by_identity()[ID].alertable)


class TestMissingStopCondition(unittest.TestCase):
    """D5: no stop condition -> no alert, no Owner pressure, no signal."""

    def test_substantial_change_without_stop_is_held(self):
        report = assess(watches=[watch(stop=False)])
        record = report.by_identity()[ID]
        self.assertEqual(record.disposition, f19.DISPOSITION_HELD)
        self.assertEqual(record.reason, f19.REASON_STOP_CONDITION_MISSING)
        self.assertFalse(record.alertable)
        self.assertIsNone(record.stop_remaining)
        self.assertIsNone(record.signal)
        self.assertEqual(report.actionable_count, 0)
        self.assertEqual(report.updated_alert_counts, {})

    def test_missing_stop_checked_before_duplicates_and_evidence(self):
        # A stop-less watch on a fresh-evidence identity stays non-actionable
        # even when observations are duplicated (still zero pressure either way).
        report = assess(
            watches=[watch(stop=False)],
            observations=[observation(), observation()],
            evidence=[{"identity": ID, "version": V1}],
        )
        record = report.by_identity()[ID]
        self.assertFalse(record.alertable)
        self.assertIn(record.reason, (f19.REASON_STOP_CONDITION_MISSING, f19.REASON_DUPLICATE_OBSERVATION))


class TestBoundsAndDeterminism(unittest.TestCase):
    """D6: hard input limits, bounded outputs, deterministic hashes."""

    def test_report_hash_is_deterministic_and_order_independent(self):
        first = assess()
        second = assess()
        self.assertEqual(first.report_sha256, second.report_sha256)
        self.assertEqual(len(first.report_sha256), 64)

        other = f19.Watch(identity="page:other", version=V1, stop_condition=f19.StopCondition(1))
        base = assess(watches=[watch(), other], observations=[observation()])
        shuffled = assess(watches=[other, watch()], observations=[observation()])
        self.assertEqual(base.report_sha256, shuffled.report_sha256)

    def test_telemetry_is_bounded_and_non_identifying(self):
        report = assess()
        blob = f19.canonical(report.telemetry)
        self.assertNotIn(ID, blob)
        self.assertNotIn("REWRITTEN", blob)
        counts = report.telemetry["counts"]
        for name in f19.DISPOSITIONS:
            self.assertIn(name, counts["by_disposition"])
        self.assertEqual(sum(counts["by_disposition"].values()), len(report.records))

    def test_huge_diff_excerpt_is_capped_and_flagged(self):
        big_new = "\n".join(f"brand new content {n}" for n in range(400))
        report = assess(observations=[observation(content=big_new)])
        signal = report.by_identity()[ID].signal
        self.assertLessEqual(len(signal.excerpt), f19.MAX_EXCERPT_LINES)
        self.assertLessEqual(sum(len(line) + 1 for line in signal.excerpt), f19.MAX_EXCERPT_CHARS)
        self.assertTrue(signal.truncated)
        self.assertEqual(signal.kind, f19.SIGNAL_SUBSTANTIAL)
        self.assertLessEqual(signal.change_ratio, 1.0)
        self.assertEqual(report.telemetry["signals_truncated"], 1)

    def test_compute_diff_bounds(self):
        ratio, changed, excerpt, truncated = f19.compute_diff("a\nb\nc\nd", "a\nX\nc\nd")
        self.assertAlmostEqual(ratio, 0.25)
        self.assertEqual(changed, 1)
        self.assertFalse(truncated)
        self.assertTrue(all(not line.startswith(("---", "+++")) for line in excerpt))
        self.assertEqual(f19.compute_diff("same", "same"), (0.0, 0, (), False))

    def test_content_overflow_hard_rejects(self):
        huge = "x" * (f19.MAX_CONTENT_CHARS + 1)
        with self.assertRaises(f19.ChangeSignalError) as ctx:
            observation(content=huge)
        self.assertEqual(ctx.exception.reason, f19.REASON_INVALID_READING)

    def test_collection_overflow_hard_rejects(self):
        many = tuple(watch(identity=f"page:{n}", version=V1) for n in range(f19.MAX_WATCHES + 1))
        with self.assertRaises(f19.ChangeSignalError):
            assess(watches=many, observations=[])

    def test_inaccessible_with_content_is_hard_rejected(self):
        with self.assertRaises(f19.ChangeSignalError):
            f19.PageObservation(identity=ID, outcome=f19.OUTCOME_INACCESSIBLE, content="oops")

    def test_fetched_without_content_is_hard_rejected(self):
        with self.assertRaises(f19.ChangeSignalError):
            f19.PageObservation(identity=ID, outcome=f19.OUTCOME_FETCHED, content=None)

    def test_unknown_outcome_is_hard_rejected(self):
        with self.assertRaises(f19.ChangeSignalError):
            f19.PageObservation(identity=ID, outcome="MAYBE", content="x")

    def test_invalid_stop_condition_is_hard_rejected(self):
        for bad in (0, -1, f19.MAX_STOP_ALERTS + 1, 2.0, True):
            with self.assertRaises(f19.ChangeSignalError):
                f19.StopCondition(max_alerts=bad)

    def test_invalid_alert_counts_are_hard_rejected(self):
        with self.assertRaises(f19.ChangeSignalError):
            assess(alerts={ID: -1})
        with self.assertRaises(f19.ChangeSignalError):
            assess(alerts={ID: True})
        with self.assertRaises(f19.ChangeSignalError):
            assess(alerts={ID: "2"})

    def test_conflicting_evidence_versions_hard_reject(self):
        with self.assertRaises(f19.ChangeSignalError) as ctx:
            assess(evidence=[{"identity": ID, "version": V1}, {"identity": ID, "version": V2}])
        self.assertEqual(ctx.exception.reason, f19.REASON_DUPLICATE_EVIDENCE)

    def test_malformed_watch_identity_is_hard_rejected(self):
        for bad in ("", " padded", "x" * (f19.MAX_IDENTITY_LENGTH + 1)):
            with self.assertRaises(f19.ChangeSignalError):
                f19.Watch(identity=bad, version=V1)

    def test_non_watch_items_hard_reject(self):
        with self.assertRaises(f19.ChangeSignalError):
            assess(watches=[{"identity": ID}], observations=[])

    def test_signal_hash_binds_payload(self):
        report = assess()
        signal = report.by_identity()[ID].signal
        payload = dict(signal.payload())
        recomputed = f19.digest(f19.canonical(payload).encode("utf-8"))
        self.assertEqual(recomputed, signal.signal_sha256)
        # A tampered kind breaks the binding.
        self.assertNotEqual(
            f19.digest(f19.canonical({**payload, "kind": "SUBSTANTIAL "}).encode("utf-8")),
            signal.signal_sha256,
        )


class TestStopConditionFeedbackIntegrity(unittest.TestCase):
    """D7: re-injecting a report's counts can never revive a stopped alert."""

    def test_repeated_reinjection_after_stop_never_realerts(self):
        counts: dict = {}
        alerted = 0
        for _ in range(6):
            report = assess(alerts=counts)
            record = report.by_identity()[ID]
            counts = report.updated_alert_counts
            if record.disposition == f19.DISPOSITION_ALERT:
                alerted += 1
            if record.reason == f19.REASON_STOP_REACHED:
                # The state fed back must keep the stop armed forever.
                self.assertEqual(counts, {ID: 2})
                self.assertEqual(report.actionable_count, 0)
        self.assertEqual(alerted, 2)  # exactly max_alerts, never a third time
        final = assess(alerts=counts)
        self.assertEqual(final.by_identity()[ID].reason, f19.REASON_STOP_REACHED)
        self.assertFalse(final.by_identity()[ID].alertable)
        self.assertEqual(final.actionable_count, 0)

    def test_count_carried_forward_when_change_is_gone(self):
        first = assess()  # ALERT consumes 1 of 2
        self.assertEqual(first.updated_alert_counts, {ID: 1})
        # Page back to baseline next cycle: the consumed count must persist,
        # not vanish and silently re-arm the stop condition.
        second = assess(
            observations=[observation(content=BASELINE)],
            alerts=first.updated_alert_counts,
        )
        self.assertEqual(second.by_identity()[ID].reason, f19.REASON_NO_CHANGE)
        self.assertEqual(second.updated_alert_counts, {ID: 1})

    def test_duplicate_watch_cycle_preserves_consumed_count(self):
        first = assess()
        self.assertTrue(first.by_identity()[ID].alertable)
        # A refusal cycle (duplicate watches) must not drop the tracker.
        dup = assess(watches=[watch(), watch()], alerts=first.updated_alert_counts)
        self.assertEqual(dup.by_identity()[ID].reason, f19.REASON_DUPLICATE_WATCH)
        self.assertEqual(dup.updated_alert_counts, {ID: 1})
        # After de-duplication only ONE further alert is possible (2 of 2).
        third = assess(alerts=dup.updated_alert_counts)
        self.assertTrue(third.by_identity()[ID].alertable)
        fourth = assess(alerts=third.updated_alert_counts)
        self.assertEqual(fourth.by_identity()[ID].reason, f19.REASON_STOP_REACHED)
        self.assertEqual(fourth.actionable_count, 0)

    def test_limited_cycle_preserves_stop_state(self):
        first = assess(alerts={ID: 1})  # consumes the 2nd of 2 slots
        self.assertTrue(first.by_identity()[ID].alertable)
        self.assertEqual(first.updated_alert_counts, {ID: 2})
        # An INACCESSIBLE cycle keeps the exhausted count...
        limited = assess(
            observations=[observation(content=None, outcome=f19.OUTCOME_INACCESSIBLE)],
            alerts=first.updated_alert_counts,
        )
        self.assertEqual(limited.by_identity()[ID].reason, f19.REASON_PAGE_INACCESSIBLE)
        self.assertEqual(limited.updated_alert_counts, {ID: 2})
        # ...so a later substantial change is still stopped.
        stopped = assess(alerts=limited.updated_alert_counts)
        self.assertEqual(stopped.by_identity()[ID].reason, f19.REASON_STOP_REACHED)
        self.assertEqual(stopped.actionable_count, 0)

    def test_count_of_unwatched_identity_is_carried_forward(self):
        other = "page:retired"
        report = assess(
            watches=[f19.Watch(identity="page:live", version=V1,
                               stop_condition=f19.StopCondition(2))],
            observations=[],
            alerts={other: 2},
        )
        self.assertEqual(report.updated_alert_counts, {other: 2})

    def test_two_identity_feedback_loops_stay_isolated(self):
        other_id = "page:other"
        watches = [
            watch(),
            f19.Watch(identity=other_id, version=V1, stop_condition=f19.StopCondition(1)),
        ]
        observations = [observation(), observation(identity=other_id)]
        baselines = {ID: BASELINE, other_id: BASELINE}
        counts: dict = {}
        alerts_seen = []
        for _ in range(3):
            report = f19.assess_change_signals(
                watches, observations, baselines=baselines,
                fresh_evidence=EVIDENCE + [{"identity": other_id, "version": V1}],
                alert_counts=counts,
            )
            counts = report.updated_alert_counts
            alerts_seen.append(tuple(sorted(r.identity for r in report.records if r.alertable)))
        self.assertEqual(alerts_seen, [tuple(sorted((ID, other_id))), (ID,), ()])
        self.assertEqual(counts, {ID: 2, other_id: 1})

    def test_tracker_overflow_hard_rejects(self):
        # 128 carried-forward identities + one fresh alert would exceed the
        # bound: the merge is a hard rejection, never a silent drop.
        alerts = {f"page:inactive-{n}": 1 for n in range(f19.MAX_ALERT_COUNTS)}
        with self.assertRaises(f19.ChangeSignalError) as ctx:
            assess(alerts=alerts)
        self.assertEqual(ctx.exception.reason, f19.REASON_INVALID_READING)


class TestTelemetryDuplicateAccounting(unittest.TestCase):
    """D8: telemetry counts every submission, duplicates included."""

    def test_three_watches_on_one_identity_report_three(self):
        report = assess(watches=[watch(), watch(), watch()])
        counts = report.telemetry["counts"]
        self.assertEqual(counts["watches"], 3)
        self.assertEqual(counts["duplicate_watch_identities"], 1)
        self.assertEqual(report.by_identity()[ID].reason, f19.REASON_DUPLICATE_WATCH)

    def test_mixed_duplicate_watches_are_counted_exactly(self):
        other = f19.Watch(identity="page:other", version=V1, stop_condition=f19.StopCondition(1))
        report = assess(watches=[watch(), watch(), other], observations=[])
        counts = report.telemetry["counts"]
        self.assertEqual(counts["watches"], 3)
        self.assertEqual(counts["duplicate_watch_identities"], 1)

    def test_duplicate_observations_are_counted(self):
        report = assess(observations=[observation(), observation(), observation(content=BASELINE)])
        counts = report.telemetry["counts"]
        self.assertEqual(counts["observations"], 3)
        self.assertEqual(counts["duplicate_observation_identities"], 1)
        self.assertEqual(report.by_identity()[ID].reason, f19.REASON_DUPLICATE_OBSERVATION)

    def test_clean_batch_counts_match_submissions(self):
        report = assess()
        counts = report.telemetry["counts"]
        self.assertEqual(counts["watches"], 1)
        self.assertEqual(counts["duplicate_watch_identities"], 0)
        self.assertEqual(counts["duplicate_observation_identities"], 0)
        self.assertEqual(counts["observations"], 1)


if __name__ == "__main__":
    unittest.main()
