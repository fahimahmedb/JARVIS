"""Deterministic local candidate tests for B119-M03-COMMITMENT-RECONCILIATION.

Scope: component tests of ``commitment_reconciliation`` only (DEV candidate,
local input readiness, not product qualification). No production, no external
effect, no network, no clock dependency, no skip: every case uses supplied
records and an explicit ``as_of`` instant.

Covered acceptance axes
- positive: explicit acceptance, completion with evidence, future due with
  exact timezone, overdue with explicit date, cancellation;
- negative: implied intent, stale completion, unknown/unattributed completion,
  foreign project, revoked acceptance, ambiguous due date, conflicting
  completion, duplicate event -- none of them manufactures an obligation;
- contract: same stable commitment id updates the view, and no task, schedule,
  reminder, send, storage or calendar is emitted (B25/B54/B84/B103 distinct).
"""

from __future__ import annotations

import ast
import copy
import json
import sys
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import commitment_reconciliation as cr  # noqa: E402  (path bootstrap is required)

AS_OF = "2026-12-25T12:00:00+00:00"


def commitment(**overrides):
    item = {
        "commitment_id": "C-1",
        "project": "alpha",
        "owner": "owner-1",
        "source_revision": "rev-7",
        "timezone": "UTC",
        "stance": "accepted",
        "acceptance": "explicit",
        "stated_at": "2026-12-01T09:00:00+00:00",
        "label": "wording excluded from identity",
    }
    item.update(overrides)
    return item


def event(**overrides):
    item = {
        "event_id": "E-1",
        "type": "completed",
        "commitment_id": "C-1",
        "project": "alpha",
        "owner": "owner-1",
        "source_revision": "rev-7",
        "timezone": "UTC",
        "occurred_at": "2026-12-10T09:00:00+00:00",
        "evidence": "receipt-42",
    }
    item.update(overrides)
    return item


def run(commitments=(), events=(), as_of=AS_OF, projects=("alpha",)):
    return cr.reconcile(list(commitments), list(events), as_of=as_of, projects=projects)


def entry(view, commitment_id="C-1"):
    return next(row for row in view["entries"] if row["commitment_id"] == commitment_id)


def keys_below(node):
    found = set()
    if isinstance(node, dict):
        for key, value in node.items():
            found.add(str(key))
            found |= keys_below(value)
    elif isinstance(node, list):
        for value in node:
            found |= keys_below(value)
    return found


class PositiveCases(unittest.TestCase):
    """Explicit acceptance, completion with evidence, due dates and cancellation."""

    def test_states_vocabulary_is_the_seven_documented_states(self):
        self.assertEqual(
            cr.STATES,
            (
                "DISCUSSION",
                "PROPOSAL",
                "APPROVED",
                "COMPLETED_WITH_EVIDENCE",
                "OVERDUE",
                "CANCELLED",
                "UNKNOWN",
            ),
        )
        self.assertEqual(cr.OBLIGATION_STATES, ("APPROVED", "OVERDUE"))

    def test_accepted_and_completed_with_supplied_evidence(self):
        view = run([commitment()], [event()])
        row = entry(view)
        self.assertEqual(row["state"], "COMPLETED_WITH_EVIDENCE")
        self.assertIs(row["obligation"], False)
        self.assertEqual(row["evidence"], ["receipt-42"])
        self.assertIn("COMPLETED_WITH_SUPPLIED_EVIDENCE", row["reasons"])
        self.assertEqual(row["accepted_at"], "2026-12-01T09:00:00+00:00")
        self.assertEqual(view["counts"]["COMPLETED_WITH_EVIDENCE"], 1)
        self.assertEqual(sum(view["counts"].values()), 1)
        self.assertEqual(view["ignored"], [])

    def test_future_due_with_exact_timezone_is_approved_not_overdue(self):
        view = run([commitment(due="2026-12-31T17:00:00-05:00")])
        row = entry(view)
        self.assertEqual(row["state"], "APPROVED")
        self.assertIs(row["obligation"], True)
        self.assertEqual(row["due_kind"], "EXPLICIT_INSTANT")
        self.assertEqual(row["due_at"], "2026-12-31T17:00:00-05:00")
        self.assertIn("EXPLICIT_DUE_IN_FUTURE", row["reasons"])
        self.assertNotIn("EXPLICIT_DUE_PASSED", row["reasons"])

    def test_same_due_date_timezone_decides_overdue_verdict(self):
        as_of = "2026-12-26T20:00:00+00:00"
        utc = entry(run([commitment(due="2026-12-26", timezone="UTC")], as_of=as_of))
        east = entry(run([commitment(due="2026-12-26", timezone="+05:00")], as_of=as_of))
        self.assertEqual(utc["state"], "APPROVED")
        self.assertEqual(east["state"], "OVERDUE")
        self.assertIs(utc["obligation"], True)
        self.assertIs(east["obligation"], True)
        self.assertEqual(east["due_at"], "2026-12-26T23:59:59.999999+05:00")

    def test_overdue_with_explicit_date(self):
        view = run([commitment(due="2026-12-20T00:00:00+00:00")])
        row = entry(view)
        self.assertEqual(row["state"], "OVERDUE")
        self.assertIs(row["obligation"], True)
        self.assertEqual(row["due_kind"], "EXPLICIT_INSTANT")
        self.assertIn("EXPLICIT_DUE_PASSED", row["reasons"])

    def test_calendar_due_is_end_of_day_in_the_record_timezone(self):
        before = entry(run([commitment(due="2026-12-25")], as_of="2026-12-25T23:59:59+00:00"))
        after = entry(run([commitment(due="2026-12-25")], as_of="2026-12-26T00:00:00+00:00"))
        self.assertEqual(before["due_kind"], "EXPLICIT_DATE")
        self.assertEqual(before["state"], "APPROVED")
        self.assertEqual(after["state"], "OVERDUE")
        self.assertEqual(before["due_at"], "2026-12-25T23:59:59.999999+00:00")

    def test_absent_due_date_is_approved_without_being_overdue(self):
        view = run([commitment()])
        row = entry(view)
        self.assertEqual(row["state"], "APPROVED")
        self.assertEqual(row["due_kind"], "ABSENT")
        self.assertIsNone(row["due_at"])
        self.assertIn("NO_EXPLICIT_DUE_DATE", row["reasons"])
        self.assertNotEqual(row["state"], "OVERDUE")

    def test_cancellation_is_terminal_without_obligation(self):
        view = run([commitment()], [event(type="cancelled", evidence=None)])
        row = entry(view)
        self.assertEqual(row["state"], "CANCELLED")
        self.assertIs(row["obligation"], False)
        self.assertIn("CANCELLED_BY_EVENT", row["reasons"])

    def test_discussion_and_proposal_are_distinguished_and_not_obligations(self):
        view = run(
            [
                commitment(commitment_id="C-disc", stance="discussion"),
                commitment(commitment_id="C-prop", stance="proposal"),
            ]
        )
        self.assertEqual(entry(view, "C-disc")["state"], "DISCUSSION")
        self.assertEqual(entry(view, "C-prop")["state"], "PROPOSAL")
        self.assertEqual(view["counts"]["DISCUSSION"], 1)
        self.assertEqual(view["counts"]["PROPOSAL"], 1)
        self.assertEqual(cr.open_obligations(view), [])


class NegativeCases(unittest.TestCase):
    """Nothing below may create an obligation or claim completion."""

    def test_implied_intent_is_not_an_acceptance(self):
        view = run([commitment(acceptance="implied")], [event(type="accepted", acceptance="implied", evidence=None)])
        row = entry(view)
        self.assertEqual(row["state"], "DISCUSSION")
        self.assertIs(row["obligation"], False)
        self.assertIn("IMPLIED_INTENT_NOT_AN_ACCEPTANCE", row["reasons"])
        self.assertIsNone(row["accepted_at"])
        self.assertEqual(cr.open_obligations(view), [])

    def test_stale_completion_is_not_a_completion(self):
        view = run([commitment()], [event(occurred_at="2026-11-15T09:00:00+00:00")])
        row = entry(view)
        self.assertNotEqual(row["state"], "COMPLETED_WITH_EVIDENCE")
        self.assertEqual(row["state"], "APPROVED")
        self.assertEqual(row["evidence"], [])
        self.assertEqual([item["reason"] for item in view["ignored"]], ["STALE_COMPLETION_IGNORED"])

    def test_completion_before_the_acceptance_that_created_it_is_stale(self):
        view = run(
            [commitment(stance="proposal", acceptance=None)],
            [
                event(event_id="E-done", type="completed", occurred_at="2026-12-05T09:00:00+00:00"),
                event(event_id="E-acc", type="accepted", acceptance="explicit", occurred_at="2026-12-10T09:00:00+00:00", evidence=None),
            ],
        )
        row = entry(view)
        self.assertEqual(row["state"], "APPROVED")
        self.assertEqual(row["accepted_at"], "2026-12-10T09:00:00+00:00")
        self.assertEqual([item["reason"] for item in view["ignored"]], ["STALE_COMPLETION_IGNORED"])

    def test_completion_without_evidence_is_not_a_completion(self):
        view = run([commitment()], [event(evidence="")])
        row = entry(view)
        self.assertEqual(row["state"], "APPROVED")
        self.assertEqual(row["evidence"], [])
        self.assertEqual([item["reason"] for item in view["ignored"]], ["COMPLETION_WITHOUT_EVIDENCE"])

    def test_unknown_completion_provenance_is_ignored(self):
        view = run([commitment()], [event(owner="owner-unknown")])
        row = entry(view)
        self.assertNotEqual(row["state"], "COMPLETED_WITH_EVIDENCE")
        self.assertEqual(row["state"], "APPROVED")
        self.assertEqual([item["reason"] for item in view["ignored"]], ["INEXACT_EVENT_PROVENANCE"])

    def test_unattributed_completion_creates_no_entry(self):
        alone = run([], [event(commitment_id="C-unknown")])
        self.assertEqual(alone["entries"], [])
        self.assertEqual(alone["counts"], dict((state, 0) for state in cr.STATES))
        self.assertEqual([item["reason"] for item in alone["unattributed"]], ["UNKNOWN_COMMITMENT"])
        self.assertEqual(cr.open_obligations(alone), [])
        alongside = run([commitment(commitment_id="C-1")], [event(commitment_id="C-unknown")])
        self.assertEqual([row["commitment_id"] for row in alongside["entries"]], ["C-1"])
        self.assertEqual(entry(alongside)["state"], "APPROVED")
        self.assertEqual([item["reason"] for item in alongside["unattributed"]], ["UNKNOWN_COMMITMENT"])

    def test_ambiguous_due_date_manufactures_no_obligation(self):
        for ambiguous in ("03/04/2026", "sometime next week", "2026-13-45", {"date": "2026-12-31"}):
            view = run([commitment(due=ambiguous)])
            row = entry(view)
            self.assertEqual(row["state"], "UNKNOWN", ambiguous)
            self.assertEqual(row["due_kind"], "AMBIGUOUS", ambiguous)
            self.assertIs(row["obligation"], False, ambiguous)
            self.assertIn("AMBIGUOUS_DUE_DATE", row["reasons"], ambiguous)
            self.assertEqual(cr.open_obligations(view), [], ambiguous)

    def test_conflicting_completions_yield_unknown_without_obligation(self):
        view = run(
            [commitment()],
            [
                event(event_id="E-1", evidence="receipt-1"),
                event(event_id="E-2", evidence="receipt-2", occurred_at="2026-12-11T09:00:00+00:00"),
            ],
        )
        row = entry(view)
        self.assertEqual(row["state"], "UNKNOWN")
        self.assertIs(row["obligation"], False)
        self.assertIn("CONFLICTING_COMPLETION", row["reasons"])
        self.assertEqual(row["evidence"], [])

    def test_completion_conflicting_with_cancellation_yields_unknown(self):
        view = run([commitment()], [event(event_id="E-1"), event(event_id="E-2", type="cancelled", evidence=None)])
        row = entry(view)
        self.assertEqual(row["state"], "UNKNOWN")
        self.assertIs(row["obligation"], False)
        self.assertIn("CONFLICTING_COMPLETION", row["reasons"])

    def test_foreign_project_manufactures_nothing(self):
        view = run(
            [commitment(project="beta")],
            [event(type="cancelled", project="beta", evidence=None)],
            projects=("alpha",),
        )
        self.assertEqual(view["entries"], [])
        self.assertEqual([item["reason"] for item in view["excluded"]], ["FOREIGN_PROJECT", "FOREIGN_PROJECT"])
        self.assertEqual(cr.open_obligations(view), [])

    def test_foreign_event_cannot_cancel_an_in_scope_commitment(self):
        view = run([commitment()], [event(type="cancelled", project="beta", evidence=None)])
        row = entry(view)
        self.assertEqual(row["state"], "APPROVED")
        self.assertIs(row["obligation"], True)
        self.assertEqual([item["reason"] for item in view["excluded"]], ["FOREIGN_PROJECT"])

    def test_revoked_acceptance_manufactures_no_obligation(self):
        view = run([commitment()], [event(type="revoked", evidence=None)])
        row = entry(view)
        self.assertEqual(row["state"], "CANCELLED")
        self.assertIs(row["obligation"], False)
        self.assertIn("ACCEPTANCE_REVOKED", row["reasons"])
        self.assertEqual(cr.open_obligations(view), [])

    def test_inexact_provenance_is_unknown_not_an_obligation(self):
        for overrides in ({"owner": ""}, {"source_revision": None}, {"timezone": "local"}, {"timezone": "Europe/Paris"}):
            view = run([commitment(**overrides)])
            row = entry(view)
            self.assertEqual(row["state"], "UNKNOWN", overrides)
            self.assertIs(row["obligation"], False, overrides)
            self.assertEqual(cr.open_obligations(view), [], overrides)


class ViewContract(unittest.TestCase):
    """Stable id updates, duplicates, no emission, no registry, determinism."""

    def test_same_stable_commitment_id_updates_the_view_without_new_work(self):
        view = run(
            [
                commitment(),
                commitment(stated_at="2026-12-02T09:00:00+00:00", due="2026-12-31T00:00:00+00:00"),
            ]
        )
        self.assertEqual(len(view["entries"]), 1)
        row = entry(view)
        self.assertEqual(row["updates"], 1)
        self.assertEqual(row["due"], "2026-12-31T00:00:00+00:00")
        self.assertEqual(row["state"], "APPROVED")
        self.assertIs(row["obligation"], True)
        self.assertEqual(view["duplicates"], [])
        self.assertEqual(sum(view["counts"].values()), 1)

    def test_identical_repeated_commitment_is_a_duplicate_not_a_second_row(self):
        view = run([commitment(), commitment()])
        self.assertEqual(len(view["entries"]), 1)
        self.assertEqual(entry(view)["updates"], 0)
        self.assertEqual([item["reason"] for item in view["duplicates"]], ["DUPLICATE_COMMITMENT"])

    def test_identity_conflict_on_one_stable_id_is_unknown(self):
        view = run([commitment(), commitment(owner="owner-2")])
        row = entry(view)
        self.assertEqual(row["state"], "UNKNOWN")
        self.assertIs(row["obligation"], False)
        self.assertIn("CONFLICTING_IDENTITY", row["reasons"])

    def test_due_update_event_updates_the_same_view_row(self):
        view = run([commitment()], [event(type="due_set", due="2026-12-31T00:00:00+00:00", evidence=None)])
        self.assertEqual(len(view["entries"]), 1)
        row = entry(view)
        self.assertEqual(row["due"], "2026-12-31T00:00:00+00:00")
        self.assertEqual(row["due_kind"], "EXPLICIT_INSTANT")
        self.assertEqual(row["state"], "APPROVED")
        self.assertIs(row["obligation"], True)

    def test_unknown_event_type_is_ignored_not_an_obligation(self):
        view = run([commitment()], [event(type="invented", evidence=None)])
        row = entry(view)
        self.assertEqual(row["state"], "APPROVED")
        self.assertEqual([item["reason"] for item in view["ignored"]], ["UNKNOWN_EVENT_TYPE"])

    def test_source_refs_and_consumers_match_the_mandate(self):
        self.assertEqual(
            cr.SOURCE_REFS,
            (
                "PRODUCT:F02",
                "PRODUCT:F03",
                "PRODUCT:F16",
                "PRODUCT:F18",
                "PRODUCT:F23",
                "INT:INT01",
                "INT:INT02",
                "INT:INT04",
            ),
        )
        self.assertEqual(cr.EXECUTIVE_CONSUMERS, ("M02", "M05"))

    def test_duplicate_event_is_applied_once(self):
        single = run([commitment()], [event()])
        twice_same_id = run([commitment()], [event(), event()])
        twice_new_id = run([commitment()], [event(), event(event_id="E-2")])
        self.assertEqual(single["entries"], twice_same_id["entries"])
        self.assertEqual(single["counts"], twice_same_id["counts"])
        self.assertEqual(single["entries"], twice_new_id["entries"])
        self.assertEqual([item["reason"] for item in twice_same_id["duplicates"]], ["DUPLICATE_EVENT"])
        self.assertEqual([item["reason"] for item in twice_new_id["duplicates"]], ["DUPLICATE_EVENT"])
        self.assertEqual(single["duplicates"], [])

    def test_duplicate_event_manufactures_no_second_obligation(self):
        view = run([commitment()], [event(type="cancelled", evidence=None), event(type="cancelled", evidence=None)])
        self.assertEqual(len(view["entries"]), 1)
        self.assertEqual(entry(view)["state"], "CANCELLED")
        self.assertEqual(sum(view["counts"].values()), 1)

    def test_view_emits_no_task_schedule_reminder_send_storage_or_calendar(self):
        view = run([commitment()], [event()])
        self.assertEqual(cr.FORBIDDEN_EMISSIONS, ("task", "schedule", "reminder", "send", "storage", "calendar"))
        self.assertEqual(tuple(view.keys()), cr.VIEW_KEYS)
        self.assertEqual(tuple(entry(view).keys()), cr.ENTRY_KEYS)
        emitted = keys_below(view) & set(cr.FORBIDDEN_EMISSIONS)
        self.assertEqual(emitted, set())
        for token in cr.FORBIDDEN_EMISSIONS:
            self.assertNotIn(token, json.dumps(view, sort_keys=True).lower(), token)

    def test_view_is_distinct_from_b25_b54_b84_b103(self):
        self.assertEqual(
            cr.DISTINCT_FROM,
            (
                "B25 event projection",
                "B54 notifications",
                "B84 work readiness",
                "B103 multiproject plan",
            ),
        )
        view = run([commitment()], [event()])
        text = json.dumps(view, sort_keys=True).lower()
        for token in ("notification", "readiness", "plan", "projection"):
            self.assertNotIn(token, text, token)

    def test_reconcile_is_pure_deterministic_and_serialisable(self):
        commitments = [commitment(), commitment(commitment_id="C-2", due="2026-12-20T00:00:00+00:00")]
        events = [event()]
        snapshot = (copy.deepcopy(commitments), copy.deepcopy(events))
        first = run(commitments, events)
        second = run(commitments, events)
        self.assertEqual(first, second)
        self.assertEqual((commitments, events), snapshot)
        self.assertEqual(json.loads(json.dumps(first, sort_keys=True)), json.loads(json.dumps(first, sort_keys=True)))
        self.assertEqual(first, json.loads(json.dumps(first)))

    def test_module_keeps_no_registry_or_mutable_global_state(self):
        mutable = [name for name, value in vars(cr).items() if not name.startswith("__") and isinstance(value, (list, dict, set))]
        self.assertEqual(mutable, [])
        self.assertTrue(callable(cr.reconcile))
        self.assertTrue(callable(cr.open_obligations))

    def test_module_imports_only_calendar_and_regex_and_calls_no_io(self):
        tree = ast.parse(Path(cr.__file__).read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported.add(node.module.split(".")[0])
        forbidden_modules = {
            "os", "sys", "subprocess", "socket", "smtplib", "email", "urllib", "http", "requests",
            "sqlite3", "pathlib", "shutil", "tempfile", "time", "sched", "threading", "multiprocessing",
            "random", "json", "pickle", "marshal", "glob", "io", "ctypes", "importlib", "webbrowser",
            "ftplib", "telnetlib", "logging", "asyncio", "queue", "mmap", "secrets", "uuid", "hashlib",
            "platform", "signal", "argparse", "shlex", "csv", "atexit", "gc", "weakref",
        }
        self.assertEqual(imported & forbidden_modules, set())
        self.assertEqual(imported, {"__future__", "re", "datetime"})

        forbidden_calls = {"open", "exec", "eval", "input", "print", "compile", "__import__", "breakpoint"}
        forbidden_attributes = {
            "now", "today", "utcnow", "write", "write_text", "write_bytes", "connect", "urlopen",
            "send", "sendmail", "system", "popen", "mkdir", "makedirs", "remove", "unlink", "rename",
            "create", "insert", "execute", "commit", "schedule", "notify", "emit",
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    self.assertNotIn(node.func.id, forbidden_calls, node.func.id)
                elif isinstance(node.func, ast.Attribute):
                    self.assertNotIn(node.func.attr, forbidden_attributes, node.func.attr)
            if isinstance(node, (ast.Global, ast.Nonlocal)):
                self.fail("no rebinding of globals: %s" % (node.names,))
        for node in tree.body:
            if isinstance(node, ast.Assign):
                literal = node.value
                self.assertTrue(
                    isinstance(literal, (ast.Constant, ast.Tuple, ast.Call)),
                    "no mutable module-level state: %s" % (ast.dump(literal),),
                )


class ExecutiveMemoryConsumers(unittest.TestCase):
    """The M02/M05 executive memory reads obligations without a second registry."""

    def test_open_obligations_lists_only_verified_obligations_sorted_by_due(self):
        view = run(
            [
                commitment(commitment_id="C-late", due="2026-12-30T00:00:00+00:00"),
                commitment(commitment_id="C-early", due="2026-12-20T00:00:00+00:00"),
                commitment(commitment_id="C-undated"),
                commitment(commitment_id="C-done", due="2026-12-22T00:00:00+00:00"),
                commitment(commitment_id="C-vague", due="03/04/2026"),
            ],
            [event(commitment_id="C-done")],
        )
        rows = cr.open_obligations(view)
        self.assertEqual([row["commitment_id"] for row in rows], ["C-early", "C-late", "C-undated"])
        self.assertEqual(
            tuple(rows[0].keys()),
            ("commitment_id", "project", "owner", "source_revision", "timezone", "state", "due", "due_at"),
        )
        self.assertEqual(rows[0]["state"], "OVERDUE")
        self.assertEqual(rows[1]["state"], "APPROVED")
        self.assertEqual(cr.open_obligations(view), rows)

    def test_every_documented_state_is_reachable_from_supplied_records(self):
        view = run(
            [
                commitment(commitment_id="C-disc", stance="discussion"),
                commitment(commitment_id="C-prop", stance="proposal"),
                commitment(commitment_id="C-appr", due="2026-12-31T00:00:00+00:00"),
                commitment(commitment_id="C-done"),
                commitment(commitment_id="C-over", due="2026-12-20T00:00:00+00:00"),
                commitment(commitment_id="C-canc"),
                commitment(commitment_id="C-unkn", due="03/04/2026"),
            ],
            [
                event(event_id="E-done", commitment_id="C-done"),
                event(event_id="E-canc", commitment_id="C-canc", type="cancelled", evidence=None),
            ],
        )
        self.assertEqual(
            {row["commitment_id"]: row["state"] for row in view["entries"]},
            {
                "C-appr": "APPROVED",
                "C-canc": "CANCELLED",
                "C-disc": "DISCUSSION",
                "C-done": "COMPLETED_WITH_EVIDENCE",
                "C-over": "OVERDUE",
                "C-prop": "PROPOSAL",
                "C-unkn": "UNKNOWN",
            },
        )
        self.assertEqual(set(row["state"] for row in view["entries"]), set(cr.STATES))


if __name__ == "__main__":
    unittest.main()
