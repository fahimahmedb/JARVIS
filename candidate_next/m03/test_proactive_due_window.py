"""Tests for B146-M03-PROACTIVE-DUE-WINDOW (local synthetic fixtures only).

Deterministic, stdlib only, no clock read, no external effect. Run with:

    python3 -m unittest discover -s candidate_next/m03 -p "test_proactive_due_window.py"
"""
from __future__ import annotations

import ast
import inspect
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import proactive_due_window as pdu  # noqa: E402

MODULE_PATH = Path(__file__).resolve().parent / "proactive_due_window.py"

DEFAULT_WINDOW = {"lead_seconds": 300, "grace_seconds": 900}
DUE_LOCAL = "2026-12-25T09:00:00"          # Europe/Paris winter => 08:00:00Z
DUE_INSTANT_UTC = datetime(2026, 12, 25, 8, 0, tzinfo=timezone.utc)


def row(project="p-local", commitment_id="c-1", due_local=DUE_LOCAL,
        timezone="Europe/Paris", window=None, **extra):
    data = {
        "project": project,
        "commitment_id": commitment_id,
        "due_local": due_local,
        "timezone": timezone,
        "window": dict(DEFAULT_WINDOW) if window is None else window,
    }
    data.update(extra)
    return data


def grant(project="p-local", commitment_id="c-1", granted=True, granted_at=None):
    entry = {"project": project, "commitment_id": commitment_id, "granted": granted}
    if granted_at is not None:
        entry["granted_at"] = granted_at
    return entry


def observation(rows, observed_at="2026-12-25T08:00:00+00:00", **extra):
    data = {
        "scope": pdu.FIXTURE_SCOPE,
        "observed_at": observed_at,
        "commitments": rows,
        "authorizations": [grant()],
    }
    data.update(extra)
    return data


class DueWindowPositiveTests(unittest.TestCase):
    """Positive: exact due, overdue and repeated windows."""

    def test_exact_due_window_emits_single_outcome_proposal(self):
        result = pdu.decide_due_windows(observation([row()]))
        self.assertEqual(result["summary"]["proposals"], 1)
        decision = result["decisions"][0]
        self.assertEqual(decision["outcome"], pdu.OUTCOME_PROPOSAL)
        self.assertIsNone(decision["reason"])
        self.assertEqual(decision["match"], pdu.DUE_EXACT)
        self.assertEqual(decision["elapsed_seconds"], 0.0)
        self.assertFalse(decision["missed"])
        proposal = decision["proposal"]
        self.assertTrue(proposal["proposal_only"])
        self.assertFalse(proposal["dispatched"])
        self.assertEqual(proposal["target_path"], pdu.NATIVE_EVENT_PROPOSAL_PATH)
        self.assertEqual(proposal["event_type"], pdu.EVENT_TYPE)
        self.assertEqual(proposal["event_identity"], decision["event_identity"])
        self.assertEqual(proposal["due_utc"], "2026-12-25T08:00:00.000000+00:00")
        self.assertEqual(proposal["observed_at"], "2026-12-25T08:00:00.000000+00:00")

    def test_lead_window_boundary_is_exact(self):
        at_boundary = pdu.decide_due_windows(
            observation([row()], observed_at="2026-12-25T07:55:00+00:00"))
        self.assertEqual(at_boundary["decisions"][0]["outcome"], pdu.OUTCOME_PROPOSAL)
        self.assertEqual(at_boundary["decisions"][0]["match"], pdu.DUE_WINDOW)
        self.assertEqual(at_boundary["decisions"][0]["elapsed_seconds"], -300.0)
        before_boundary = pdu.decide_due_windows(
            observation([row()], observed_at="2026-12-25T07:54:59+00:00"))
        self.assertEqual(before_boundary["summary"]["proposals"], 0)
        self.assertEqual(before_boundary["decisions"][0]["reason"], pdu.R_NOT_DUE_YET)

    def test_overdue_window_boundary_is_exact(self):
        at_boundary = pdu.decide_due_windows(
            observation([row()], observed_at="2026-12-25T08:15:00+00:00"))
        self.assertEqual(at_boundary["decisions"][0]["match"], pdu.OVERDUE_IN_WINDOW)
        self.assertEqual(at_boundary["decisions"][0]["elapsed_seconds"], 900.0)
        self.assertFalse(at_boundary["decisions"][0]["missed"])
        past_boundary = pdu.decide_due_windows(
            observation([row()], observed_at="2026-12-25T08:15:01+00:00"))
        self.assertEqual(past_boundary["decisions"][0]["match"], pdu.OVERDUE_MISSED)
        self.assertEqual(past_boundary["decisions"][0]["elapsed_seconds"], 901.0)
        self.assertTrue(past_boundary["decisions"][0]["missed"])
        self.assertEqual(past_boundary["summary"]["proposals"], 1)

    def test_elapsed_window_is_exact_across_spring_forward_gap(self):
        # Wall clock reads 62 minutes apart across the Paris DST gap;
        # the exact elapsed time is 120 seconds.
        result = pdu.decide_due_windows(observation(
            [row(due_local="2026-03-29T01:59:00",
                 window={"lead_seconds": 60, "grace_seconds": 600})],
            observed_at="2026-03-29T03:01:00+02:00"))
        naive_wall = (datetime(2026, 3, 29, 3, 1) - datetime(2026, 3, 29, 1, 59)).total_seconds()
        self.assertEqual(naive_wall, 3720.0)
        decision = result["decisions"][0]
        self.assertEqual(decision["elapsed_seconds"], 120.0)
        self.assertEqual(decision["match"], pdu.OVERDUE_IN_WINDOW)
        self.assertEqual(decision["outcome"], pdu.OUTCOME_PROPOSAL)

    def test_repeated_observation_deduped_by_stable_event_identity(self):
        result = pdu.decide_due_windows(observation([row(label="first wording"),
                                                     row(label="second wording")]))
        first, second = result["decisions"]
        self.assertEqual(first["outcome"], pdu.OUTCOME_PROPOSAL)
        self.assertEqual(second["outcome"], pdu.NO_PROPOSAL)
        self.assertEqual(second["reason"], pdu.R_DUPLICATE)
        self.assertEqual(second["duplicate_of"], 0)
        self.assertEqual(second["kept_outcome"], pdu.OUTCOME_PROPOSAL)
        self.assertEqual(second["event_identity"], first["event_identity"])
        self.assertEqual(result["summary"]["proposals"], 1)

    def test_missed_observation_proposed_once_then_never_repeated(self):
        late = observation([row()], observed_at="2026-12-25T12:00:00+00:00")
        first = pdu.decide_due_windows(late)
        self.assertEqual(first["decisions"][0]["match"], pdu.OVERDUE_MISSED)
        self.assertEqual(first["summary"]["proposals"], 1)
        identity = first["decisions"][0]["event_identity"]
        self.assertEqual(identity, pdu.event_identity("p-local", "c-1", DUE_INSTANT_UTC))
        repeat = pdu.decide_due_windows(dict(
            late, prior_deliveries=[{"event_identity": identity, "state": pdu.DELIVERED}]))
        self.assertEqual(repeat["summary"]["proposals"], 0)
        self.assertEqual(repeat["decisions"][0]["reason"], pdu.R_ALREADY_DELIVERED)

    def test_recurring_schedule_occurrences_keep_distinct_identities(self):
        result = pdu.decide_due_windows(observation(
            [row(commitment_id="c-rent", due_local="2026-12-25T09:00:00"),
             row(commitment_id="c-rent", due_local="2026-12-26T09:00:00")],
            observed_at="2026-12-26T09:00:00+01:00",
            authorizations=[grant(commitment_id="c-rent")]))
        self.assertEqual(result["summary"]["proposals"], 2)
        first, second = result["decisions"]
        self.assertEqual(first["match"], pdu.OVERDUE_MISSED)
        self.assertEqual(second["match"], pdu.DUE_EXACT)
        self.assertNotEqual(first["event_identity"], second["event_identity"])

    def test_event_identity_stable_across_label_and_timezone_representation(self):
        variants = [
            row(label="alpha", due_local="2026-12-25T09:00:00", timezone="Europe/Paris"),
            row(label="beta", due_local="2026-12-25T09:00:00+01:00", timezone="Europe/Paris"),
            row(label="gamma", due_local="2026-12-25T08:00:00Z", timezone="UTC"),
        ]
        identities = set()
        for variant in variants:
            result = pdu.decide_due_windows(
                observation([variant], observed_at="2026-12-25T08:00:00Z"))
            self.assertEqual(result["decisions"][0]["outcome"], pdu.OUTCOME_PROPOSAL)
            identities.add(result["decisions"][0]["event_identity"])
        self.assertEqual(len(identities), 1)

    def test_aware_instants_on_fold_date_are_exact_and_distinct(self):
        first_occurrence = "2026-10-25T02:30:00+02:00"   # 00:30Z
        second_occurrence = "2026-10-25T02:30:00+01:00"  # 01:30Z
        window = {"lead_seconds": 60, "grace_seconds": 60}
        rows = [row(due_local=first_occurrence, window=window),
                row(due_local=second_occurrence, window=window)]
        early = pdu.decide_due_windows(
            observation(rows, observed_at="2026-10-25T00:30:00+00:00"))
        self.assertEqual(early["decisions"][0]["match"], pdu.DUE_EXACT)
        self.assertEqual(early["decisions"][1]["reason"], pdu.R_NOT_DUE_YET)
        late = pdu.decide_due_windows(
            observation(rows, observed_at="2026-10-25T01:30:00+00:00"))
        self.assertEqual(late["decisions"][0]["match"], pdu.OVERDUE_MISSED)
        self.assertEqual(late["decisions"][1]["match"], pdu.DUE_EXACT)
        self.assertEqual(late["summary"]["proposals"], 2)
        self.assertNotEqual(early["decisions"][0]["event_identity"],
                            early["decisions"][1]["event_identity"])

    def test_only_ledger_state_not_delivered_allows_a_proposal(self):
        identity = pdu.event_identity("p-local", "c-1", DUE_INSTANT_UTC)
        result = pdu.decide_due_windows(observation(
            [row()], prior_deliveries=[{"event_identity": identity,
                                        "state": pdu.NOT_DELIVERED}]))
        self.assertEqual(result["summary"]["proposals"], 1)
        self.assertEqual(result["decisions"][0]["outcome"], pdu.OUTCOME_PROPOSAL)


class DueWindowNegativeTests(unittest.TestCase):
    """Negative: DST ambiguity, revoked, invalid, unknown prior delivery."""

    def test_dst_fold_ambiguous_local_time_is_refused(self):
        result = pdu.decide_due_windows(observation(
            [row(due_local="2026-10-25T02:30:00")],   # repeated wall clock in Paris
            observed_at="2026-10-25T00:30:00+00:00"))
        decision = result["decisions"][0]
        self.assertEqual(decision["outcome"], pdu.NO_PROPOSAL)
        self.assertEqual(decision["reason"], pdu.R_AMBIGUOUS_TIME)
        self.assertEqual(decision["detail"], "DST_FOLD_TWO_INSTANTS")
        self.assertEqual(result["summary"]["proposals"], 0)

    def test_dst_gap_nonexistent_local_time_is_refused(self):
        result = pdu.decide_due_windows(observation(
            [row(due_local="2026-03-29T02:30:00")],   # skipped wall clock in Paris
            observed_at="2026-03-29T03:30:00+02:00"))
        decision = result["decisions"][0]
        self.assertEqual(decision["outcome"], pdu.NO_PROPOSAL)
        self.assertEqual(decision["reason"], pdu.R_AMBIGUOUS_TIME)
        self.assertEqual(decision["detail"], "DST_GAP_NO_INSTANT")
        self.assertEqual(result["summary"]["proposals"], 0)

    def test_current_revocation_suppresses_proposal(self):
        for revocation, expected in (
            ({"project": "p-local", "commitment_id": "c-1",
              "revoked_at": "2026-12-01T00:00:00+00:00"}, pdu.R_REVOKED),
            ({"project": "p-local",
              "revoked_at": "2026-12-01T00:00:00+00:00"}, pdu.R_REVOKED),
            ({"project": "p-local", "commitment_id": "c-1",
              "revoked_at": "2026-12-26T00:00:00+00:00"}, None),
            ({"project": "p-local", "commitment_id": "c-1",
              "revoked_at": "2026-12-01T00:00:00+00:00",
              "reinstated_at": "2026-12-20T00:00:00+00:00"}, None),
        ):
            with self.subTest(revocation=revocation):
                result = pdu.decide_due_windows(
                    observation([row()], revocations=[revocation]))
                if expected is None:
                    self.assertEqual(result["summary"]["proposals"], 1)
                else:
                    self.assertEqual(result["decisions"][0]["reason"], expected)
                    self.assertEqual(result["summary"]["proposals"], 0)

    def test_current_stop_suppresses_proposal(self):
        stopped = pdu.decide_due_windows(observation([row()], global_stop=True))
        self.assertEqual(stopped["decisions"][0]["reason"], pdu.R_GLOBAL_STOP)
        self.assertEqual(stopped["summary"]["proposals"], 0)
        project_stopped = pdu.decide_due_windows(
            observation([row()], project_stops={"p-local": True}))
        self.assertEqual(project_stopped["decisions"][0]["reason"], pdu.R_PROJECT_STOP)
        self.assertEqual(project_stopped["summary"]["proposals"], 0)
        other_project = pdu.decide_due_windows(
            observation([row()], project_stops={"other": True}))
        self.assertEqual(other_project["summary"]["proposals"], 1)

    def test_unknown_prior_delivery_is_never_repeated(self):
        identity = pdu.event_identity("p-local", "c-1", DUE_INSTANT_UTC)
        result = pdu.decide_due_windows(observation(
            [row()], prior_deliveries=[{"event_identity": identity,
                                        "state": pdu.UNKNOWN}]))
        decision = result["decisions"][0]
        self.assertEqual(decision["outcome"], pdu.NO_PROPOSAL)
        self.assertEqual(decision["reason"], pdu.R_PRIOR_DELIVERY_UNKNOWN)
        self.assertEqual(result["summary"]["proposals"], 0)

    def test_missing_and_invalid_times_are_refused(self):
        missing_due = row()
        del missing_due["due_local"]
        missing_zone = row()
        del missing_zone["timezone"]
        missing_project = row()
        del missing_project["project"]
        missing_commitment = row()
        del missing_commitment["commitment_id"]
        cases = [
            (missing_due, pdu.R_MISSING_TIME, "MISSING_DUE_LOCAL"),
            (missing_zone, pdu.R_MISSING_TIME, "MISSING_TIMEZONE"),
            (row(due_local="not-a-time"), pdu.R_INVALID, "TIME:TIME_MALFORMED"),
            (row(due_local="2026-12-25T09:00:00+05:00"), pdu.R_INVALID,
             "OFFSET_TIMEZONE_MISMATCH"),
            (row(timezone="Nowhere/Nothing"), pdu.R_INVALID, "TIMEZONE:TIMEZONE_UNKNOWN"),
            (row(window={"lead_seconds": -1, "grace_seconds": 1}), pdu.R_INVALID,
             "WINDOW_FIELD:FIELD_NEGATIVE"),
            (row(window={}), pdu.R_INVALID, "MISSING_FIELD:window"),
            (row(window="soon"), pdu.R_INVALID, "WINDOW_NOT_MAPPING"),
            ("not-a-descriptor", pdu.R_INVALID, "ROW_NOT_MAPPING"),
            (missing_project, pdu.R_INVALID, "MISSING_FIELD:project"),
            (missing_commitment, pdu.R_INVALID, "MISSING_FIELD:commitment_id"),
        ]
        result = pdu.decide_due_windows(observation([c[0] for c in cases]))
        self.assertEqual(result["summary"]["proposals"], 0)
        self.assertEqual(len(result["decisions"]), len(cases))
        for decision, (descriptor, reason, detail) in zip(result["decisions"], cases):
            with self.subTest(descriptor=descriptor):
                self.assertEqual(decision["outcome"], pdu.NO_PROPOSAL)
                self.assertEqual(decision["reason"], reason)
                self.assertEqual(decision["detail"], detail)

    def test_explicit_authorization_is_required(self):
        ungranted = pdu.decide_due_windows(observation([row()], authorizations=[]))
        self.assertEqual(ungranted["decisions"][0]["reason"], pdu.R_NOT_AUTHORIZED)
        denied = pdu.decide_due_windows(
            observation([row()], authorizations=[grant(granted=False)]))
        self.assertEqual(denied["decisions"][0]["reason"], pdu.R_NOT_AUTHORIZED)
        other = pdu.decide_due_windows(
            observation([row()], authorizations=[grant(commitment_id="c-other")]))
        self.assertEqual(other["decisions"][0]["reason"], pdu.R_NOT_AUTHORIZED)
        not_current = pdu.decide_due_windows(
            observation([row()], authorizations=[grant(granted_at="2026-12-26T00:00:00+00:00")]))
        self.assertEqual(not_current["decisions"][0]["reason"], pdu.R_NOT_AUTHORIZED)
        self.assertEqual(not_current["summary"]["proposals"], 0)
        project_wide = pdu.decide_due_windows(
            observation([row()], authorizations=[grant(commitment_id=None)]))
        self.assertEqual(project_wide["summary"]["proposals"], 1)
        current = pdu.decide_due_windows(
            observation([row()], authorizations=[grant(granted_at="2026-01-01T00:00:00+00:00")]))
        self.assertEqual(current["summary"]["proposals"], 1)

    def test_beyond_missed_cutoff_suppressed(self):
        window = {"lead_seconds": 60, "grace_seconds": 60, "missed_cutoff_seconds": 3600}
        result = pdu.decide_due_windows(
            observation([row(window=window)], observed_at="2026-12-25T10:00:00+00:00"))
        self.assertEqual(result["decisions"][0]["reason"], pdu.R_BEYOND_MISSED_CUTOFF)
        self.assertTrue(result["decisions"][0]["missed"])
        self.assertEqual(result["summary"]["proposals"], 0)
        inside = pdu.decide_due_windows(
            observation([row(window=window)], observed_at="2026-12-25T08:30:00+00:00"))
        self.assertEqual(inside["decisions"][0]["match"], pdu.OVERDUE_MISSED)
        self.assertEqual(inside["summary"]["proposals"], 1)


class ObservationValidationTests(unittest.TestCase):
    """Malformed supplied observations are refused, never guessed."""

    def test_scope_is_enforced(self):
        with self.assertRaisesRegex(pdu.Refusal, "OUT_OF_SCOPE"):
            pdu.decide_due_windows(observation([row()], scope="PRODUCTION"))

    def test_observed_at_must_be_an_exact_instant(self):
        with self.assertRaisesRegex(pdu.Refusal, "OBSERVED_AT_MISSING"):
            pdu.decide_due_windows(observation([row()], observed_at=None))
        del_observed = observation([row()])
        del del_observed["observed_at"]
        with self.assertRaisesRegex(pdu.Refusal, "OBSERVED_AT_MISSING"):
            pdu.decide_due_windows(del_observed)
        with self.assertRaisesRegex(pdu.Refusal, "TIME_MISSING_OR_AMBIGUOUS_OFFSET"):
            pdu.decide_due_windows(observation([row()], observed_at="2026-12-25T08:00:00"))
        with self.assertRaisesRegex(pdu.Refusal, "TIME_MALFORMED"):
            pdu.decide_due_windows(observation([row()], observed_at="yesterday"))

    def test_structural_refusals(self):
        with self.assertRaisesRegex(pdu.Refusal, "OBSERVATION_NOT_MAPPING"):
            pdu.decide_due_windows([row()])
        with self.assertRaisesRegex(pdu.Refusal, "COMMITMENTS_NOT_SEQUENCE"):
            pdu.decide_due_windows(observation([row()], commitments="rows"))
        with self.assertRaisesRegex(pdu.Refusal, "PRIOR_DELIVERY_IDENTITY_MISSING"):
            pdu.decide_due_windows(observation([row()], prior_deliveries=[{"state": "DELIVERED"}]))
        with self.assertRaisesRegex(pdu.Refusal, "PRIOR_DELIVERY_STATE_UNKNOWN"):
            pdu.decide_due_windows(observation(
                [row()], prior_deliveries=[{"event_identity": "x", "state": "SENT"}]))
        with self.assertRaisesRegex(pdu.Refusal, "CONFLICTING_DELIVERY_LEDGER"):
            pdu.decide_due_windows(observation(
                [row()], prior_deliveries=[
                    {"event_identity": "x", "state": pdu.DELIVERED},
                    {"event_identity": "x", "state": pdu.UNKNOWN}]))
        with self.assertRaisesRegex(pdu.Refusal, "REVOCATION_TIME_MISSING"):
            pdu.decide_due_windows(observation(
                [row()], revocations=[{"project": "p-local"}]))
        with self.assertRaisesRegex(pdu.Refusal, "AUTHORIZATION_PROJECT_MISSING"):
            pdu.decide_due_windows(observation([row()], authorizations=[{"granted": True}]))
        with self.assertRaisesRegex(pdu.Refusal, "GLOBAL_STOP_BAD_TYPE"):
            pdu.decide_due_windows(observation([row()], global_stop="yes"))

    def test_summary_counts_match_decisions(self):
        result = pdu.decide_due_windows(observation([row(), row(due_local="2026-12-26T09:00:00"),
                                                     row(due_local="2026-12-27T09:00:00")]))
        self.assertEqual(result["summary"]["rows"], 3)
        self.assertEqual(result["summary"]["proposals"] + result["summary"]["no_proposal"], 3)
        self.assertEqual(sum(result["summary"]["by_reason"].values()) +
                         sum(result["summary"]["by_match"].values()), 3)


class IsolationAndDistinctnessTests(unittest.TestCase):
    """No scheduler/notification/send/calendar, no clock read, distinct lots."""

    def test_declared_effects_are_all_false(self):
        result = pdu.decide_due_windows(observation([row()]))
        self.assertTrue(result["proposal_only"])
        self.assertEqual(set(result["effects"]), set(pdu.EFFECTS))
        self.assertTrue(all(value is False for value in result["effects"].values()))
        self.assertFalse(result["decisions"][0]["proposal"]["dispatched"])

    def test_decision_is_pure_and_reads_no_clock(self):
        source = MODULE_PATH.read_text(encoding="utf-8")
        for forbidden in ("now()", "utcnow", "today(", "time.time", "sleep(", "open("):
            self.assertNotIn(forbidden, source)
        first = pdu.decide_due_windows(observation([row(), row()]))
        second = pdu.decide_due_windows(observation([row(), row()]))
        self.assertEqual(first, second)

    def test_import_surface_is_stdlib_read_only(self):
        source = MODULE_PATH.read_text(encoding="utf-8")
        roots = set()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                roots.add(node.module.split(".")[0])
        self.assertTrue(roots <= {"__future__", "hashlib", "json", "datetime", "zoneinfo"}, roots)
        self.assertNotIn("calendar", roots)
        for forbidden in ("socket", "subprocess", "smtplib", "sched", "threading", "os",
                         "pathlib", "urllib", "http", "asyncio", "signal", "time"):
            self.assertNotIn(forbidden, roots)

    def test_module_exposes_no_effect_prone_entry_point(self):
        prefixes = ("send", "notify", "schedule", "emit", "dispatch", "run", "start",
                    "spawn", "exec", "connect", "open", "write", "read", "sleep",
                    "wait", "poll", "main", "loop", "serve", "post")
        owned = [name for name, obj in inspect.getmembers(pdu, inspect.isfunction)
                 if getattr(obj, "__module__", None) == pdu.__name__]
        self.assertIn("decide_due_windows", owned)
        for name in owned:
            self.assertFalse(name.startswith(prefixes), name)

    def test_distinct_from_prior_lots_and_targeted_at_native_event_path(self):
        self.assertEqual(pdu.SCOPE, "B146-M03-PROACTIVE-DUE-WINDOW")
        self.assertEqual(pdu.DISTINCT_FROM, ("B119", "B25", "B54", "B43", "B122"))
        result = pdu.decide_due_windows(observation([row()]))
        self.assertEqual(result["target_path"], pdu.NATIVE_EVENT_PROPOSAL_PATH)
        self.assertEqual(result["target_path"], "native-event-path/proactive-j2")
        self.assertEqual(result["distinct_from"], list(pdu.DISTINCT_FROM))
        proposal = result["decisions"][0]["proposal"]
        self.assertEqual(proposal["target_path"], pdu.NATIVE_EVENT_PROPOSAL_PATH)
        self.assertEqual(proposal["event_type"], "PROACTIVE_DUE_WINDOW")
        self.assertEqual(proposal["distinct_from"], list(pdu.DISTINCT_FROM))
        source = MODULE_PATH.read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module)
        for name in imported:
            for lot in pdu.DISTINCT_FROM:
                self.assertNotIn(lot.lower(), name.lower())
            self.assertNotIn("event_projection", name.lower())
            self.assertNotIn("decision_handoff", name.lower())


if __name__ == "__main__":
    unittest.main()
