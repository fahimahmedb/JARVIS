"""Tests for candidate_next/m03/project_work_readiness.py (M03, B84).

Nominal and negative tests with exact counts and reasons. Covered cases required by the
mission: dependency cycle, two projects, revoke, unknown prior outcome and idempotent
read, plus malformed graph refusals and the absence of any Director scheduler/start,
decision priority (R08 B51) or notification (R08 B54) surface.

Run (verification command):
    python3 -m unittest discover -s candidate_next/m03 -p "test_project_work_readiness.py"
"""

from __future__ import annotations

import copy
import inspect
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import project_work_readiness as pwr

BASE_SHA = "61ce3728c34bafa7499c798ceb2b5c31b3e5e39d"
SOURCE_REFS = ["PRODUCT:F02", "PRODUCT:F03", "PRODUCT:F25", "PRODUCT:F28", "INT:INT04"]


def task(task_id, project="p", depends_on=(), requires_rights=(), preference=None):
    return {
        "task_id": task_id,
        "project": project,
        "depends_on": list(depends_on),
        "requires_rights": list(requires_rights),
        "preference": preference,
    }


def effect(effect_id, task_id, outcome):
    return {"effect_id": effect_id, "task_id": task_id, "outcome": outcome}


def right(right_name, project, state):
    return {"right": right_name, "project": project, "state": state}


def by_id(report):
    return {entry["task_id"]: entry for entry in report["work"]}


class ReadinessReportTests(unittest.TestCase):
    def test_T01_nominal_two_projects_exact_report(self):
        payload = {
            "tasks": [
                task("a1", "alpha", requires_rights=["read:alpha"], preference=5),
                task("a2", "alpha", depends_on=["a1"], requires_rights=["read:alpha", "write:alpha"], preference=1),
                task("z3", "alpha", depends_on=["a1"], preference=99),
                task("b1", "beta", requires_rights=["read:beta"], preference=2),
            ],
            "effects": [effect("e1", "a1", "INTEGRATED")],
            "rights": [
                right("read:alpha", "alpha", "GRANTED"),
                right("write:alpha", "alpha", "GRANTED"),
                right("read:beta", "beta", "GRANTED"),
            ],
        }
        report = pwr.report(payload)

        self.assertEqual(report["scope"], "LOCAL_CANDIDATE_READINESS_REPORT_ONLY")
        self.assertEqual(report["mode"], "REPORT_ONLY_NO_SCHEDULE_NO_START")
        self.assertEqual(report["base_sha"], BASE_SHA)
        self.assertEqual(report["source_refs"], SOURCE_REFS)
        self.assertEqual(report["integration"], "UNKNOWN")
        self.assertEqual(
            report["counts"],
            {
                "projects": 2,
                "tasks": 4,
                "independent_actionable": 3,
                "blocked": 0,
                "already_integrated": 1,
                "unresolved_prior_effects": 0,
                "cross_project_dependencies": 0,
            },
        )
        self.assertEqual(
            report["projects"],
            {
                "alpha": {
                    "independent_actionable": ["a2", "z3"],
                    "blocked": [],
                    "already_integrated": ["a1"],
                    "counts": {
                        "tasks": 3,
                        "independent_actionable": 2,
                        "blocked": 0,
                        "already_integrated": 1,
                    },
                },
                "beta": {
                    "independent_actionable": ["b1"],
                    "blocked": [],
                    "already_integrated": [],
                    "counts": {
                        "tasks": 1,
                        "independent_actionable": 1,
                        "blocked": 0,
                        "already_integrated": 0,
                    },
                },
            },
        )
        work = by_id(report)
        self.assertEqual(
            work["a2"],
            {
                "task_id": "a2",
                "project": "alpha",
                "status": "ACTIONABLE",
                "reason": None,
                "reasons": [],
                "depends_on": ["a1"],
                "dependency_states": {"a1": "RESOLVED"},
                "requires_rights": ["read:alpha", "write:alpha"],
                "rights": {"granted": ["read:alpha", "write:alpha"], "revoked": [], "missing": []},
                "prior_effects": [],
                "preference": 1,
            },
        )
        self.assertEqual(work["a1"]["status"], "ALREADY_INTEGRATED")
        self.assertEqual(work["a1"]["reasons"], ["ALREADY_INTEGRATED"])
        self.assertEqual(work["a1"]["prior_effects"], ["e1"])
        self.assertEqual(work["z3"]["status"], "ACTIONABLE")
        self.assertEqual(
            report["dependencies"],
            [
                {"task_id": "a2", "project": "alpha", "depends_on": ["a1"], "depends_on_projects": ["alpha"]},
                {"task_id": "z3", "project": "alpha", "depends_on": ["a1"], "depends_on_projects": ["alpha"]},
            ],
        )
        self.assertEqual(report["cross_project_dependencies"], [])
        self.assertEqual(
            report["rights"],
            {
                "alpha": {"read:alpha": "GRANTED", "write:alpha": "GRANTED"},
                "beta": {"read:beta": "GRANTED"},
            },
        )
        self.assertEqual(
            report["stop"],
            {"global": False, "projects": {"alpha": False, "beta": False}},
        )
        self.assertEqual(report["unresolved_prior_effects"], [])
        self.assertEqual(report["preference"], {"a1": 5, "a2": 1, "b1": 2, "z3": 99})

    def test_T02_dependency_cycle_blocks_cycle_only(self):
        payload = {
            "tasks": [
                task("c1", "alpha", depends_on=["c2"]),
                task("c2", "alpha", depends_on=["c3"]),
                task("c3", "alpha", depends_on=["c1"]),
                task("c4", "alpha", depends_on=["c1"]),
                task("f1", "alpha"),
            ]
        }
        report = pwr.report(payload)
        work = by_id(report)

        for cycle_task in ("c1", "c2", "c3"):
            self.assertEqual(work[cycle_task]["status"], "BLOCKED", cycle_task)
            self.assertEqual(
                work[cycle_task]["reasons"],
                ["DEPENDENCY_CYCLE", "DEPENDENCY_UNRESOLVED"],
                cycle_task,
            )
            self.assertEqual(work[cycle_task]["reason"], "DEPENDENCY_CYCLE")
        self.assertEqual(work["c4"]["status"], "BLOCKED")
        self.assertEqual(work["c4"]["reasons"], ["DEPENDENCY_UNRESOLVED"])
        self.assertEqual(work["c4"]["dependency_states"], {"c1": "CYCLE"})
        self.assertEqual(work["f1"]["status"], "ACTIONABLE")
        self.assertEqual(
            report["counts"],
            {
                "projects": 1,
                "tasks": 5,
                "independent_actionable": 1,
                "blocked": 4,
                "already_integrated": 0,
                "unresolved_prior_effects": 0,
                "cross_project_dependencies": 0,
            },
        )
        self.assertEqual(report["projects"]["alpha"]["independent_actionable"], ["f1"])
        self.assertEqual(
            report["projects"]["alpha"]["blocked"],
            [
                {"task_id": "c1", "reason": "DEPENDENCY_CYCLE"},
                {"task_id": "c2", "reason": "DEPENDENCY_CYCLE"},
                {"task_id": "c3", "reason": "DEPENDENCY_CYCLE"},
                {"task_id": "c4", "reason": "DEPENDENCY_UNRESOLVED"},
            ],
        )

    def test_T03_two_projects_rights_and_stop_isolated(self):
        payload = {
            "tasks": [
                task("p1t", "p1", requires_rights=["read"]),
                task("p2t", "p2", requires_rights=["read"]),
            ],
            "rights": [right("read", "p2", "GRANTED")],
            "stop": {"global": False, "projects": {"p1": True}},
        }
        report = pwr.report(payload)
        work = by_id(report)

        self.assertEqual(
            work["p1t"]["reasons"], ["STOP_PROJECT", "RIGHT_MISSING"]
        )
        self.assertEqual(work["p1t"]["reason"], "STOP_PROJECT")
        self.assertEqual(work["p1t"]["rights"], {"granted": [], "revoked": [], "missing": ["read"]})
        self.assertEqual(work["p2t"]["status"], "ACTIONABLE")
        # A right granted for p2 never satisfies p1: effective state stays ABSENT.
        self.assertEqual(
            report["rights"], {"p1": {"read": "ABSENT"}, "p2": {"read": "GRANTED"}}
        )
        self.assertEqual(
            report["stop"], {"global": False, "projects": {"p1": True, "p2": False}}
        )
        self.assertEqual(
            report["counts"],
            {
                "projects": 2,
                "tasks": 2,
                "independent_actionable": 1,
                "blocked": 1,
                "already_integrated": 0,
                "unresolved_prior_effects": 0,
                "cross_project_dependencies": 0,
            },
        )

        payload["stop"] = {"global": False, "projects": {"p1": False}}
        second = pwr.report(payload)
        work2 = by_id(second)
        self.assertEqual(work2["p1t"]["reasons"], ["RIGHT_MISSING"])
        self.assertEqual(work2["p1t"]["status"], "BLOCKED")
        self.assertEqual(work2["p2t"]["status"], "ACTIONABLE")
        self.assertEqual(second["counts"], report["counts"])

    def test_T04_revoke_supersedes_earlier_grant(self):
        payload = {
            "tasks": [task("r1", "p1", requires_rights=["write"])],
            "rights": [right("write", "p1", "GRANTED"), right("write", "p1", "REVOKED")],
        }
        report = pwr.report(payload)
        entry = by_id(report)["r1"]
        self.assertEqual(entry["status"], "BLOCKED")
        self.assertEqual(entry["reasons"], ["RIGHT_REVOKED"])
        self.assertEqual(entry["reason"], "RIGHT_REVOKED")
        self.assertEqual(entry["rights"], {"granted": [], "revoked": ["write"], "missing": []})
        self.assertEqual(
            report["counts"],
            {
                "projects": 1,
                "tasks": 1,
                "independent_actionable": 0,
                "blocked": 1,
                "already_integrated": 0,
                "unresolved_prior_effects": 0,
                "cross_project_dependencies": 0,
            },
        )
        self.assertEqual(report["rights"], {"p1": {"write": "REVOKED"}})

        payload["rights"] = [
            right("write", "p1", "GRANTED"),
            right("write", "p1", "REVOKED"),
            right("write", "p1", "GRANTED"),
        ]
        restored = pwr.report(payload)
        entry = by_id(restored)["r1"]
        self.assertEqual(entry["status"], "ACTIONABLE")
        self.assertEqual(entry["reasons"], [])
        self.assertEqual(restored["rights"], {"p1": {"write": "GRANTED"}})
        self.assertEqual(restored["counts"]["independent_actionable"], 1)
        self.assertEqual(restored["counts"]["blocked"], 0)

    def test_T05_unknown_prior_outcome_unresolved_no_resubmit(self):
        payload = {
            "tasks": [task("u1"), task("n1"), task("d1"), task("m1")],
            "effects": [
                effect("e9", "u1", "OUTCOME_UNKNOWN"),
                effect("e8", "n1", "NO_EFFECT"),
                effect("e7", "d1", "INTEGRATED"),
                effect("e5", "m1", "INTEGRATED"),
                effect("e6", "m1", "OUTCOME_UNKNOWN"),
            ],
        }
        report = pwr.report(payload)
        work = by_id(report)

        self.assertEqual(work["u1"]["status"], "BLOCKED")
        self.assertEqual(work["u1"]["reasons"], ["PRIOR_EFFECT_OUTCOME_UNKNOWN"])
        self.assertEqual(work["n1"]["status"], "ACTIONABLE")
        self.assertEqual(work["n1"]["prior_effects"], ["e8"])
        self.assertEqual(work["d1"]["status"], "ALREADY_INTEGRATED")
        self.assertEqual(work["m1"]["status"], "BLOCKED")
        self.assertEqual(
            work["m1"]["reasons"], ["PRIOR_EFFECT_OUTCOME_UNKNOWN", "ALREADY_INTEGRATED"]
        )
        self.assertEqual(work["m1"]["reason"], "PRIOR_EFFECT_OUTCOME_UNKNOWN")
        self.assertEqual(work["m1"]["prior_effects"], ["e5", "e6"])

        # Idempotence of history: nothing with an unknown or integrated outcome is offered again.
        self.assertEqual(report["projects"]["p"]["independent_actionable"], ["n1"])
        self.assertEqual(
            report["projects"]["p"]["blocked"],
            [
                {"task_id": "m1", "reason": "PRIOR_EFFECT_OUTCOME_UNKNOWN"},
                {"task_id": "u1", "reason": "PRIOR_EFFECT_OUTCOME_UNKNOWN"},
            ],
        )
        self.assertEqual(report["projects"]["p"]["already_integrated"], ["d1"])
        self.assertEqual(
            report["unresolved_prior_effects"],
            [
                {"effect_id": "e6", "task_id": "m1", "project": "p", "outcome": "OUTCOME_UNKNOWN"},
                {"effect_id": "e9", "task_id": "u1", "project": "p", "outcome": "OUTCOME_UNKNOWN"},
            ],
        )
        self.assertEqual(
            report["counts"],
            {
                "projects": 1,
                "tasks": 4,
                "independent_actionable": 1,
                "blocked": 2,
                "already_integrated": 1,
                "unresolved_prior_effects": 2,
                "cross_project_dependencies": 0,
            },
        )

    def test_T06_idempotent_read_no_mutation(self):
        payload = {
            "tasks": [
                task("t1", "p1", requires_rights=["read"], preference=3),
                task("t2", "p1", depends_on=["t1"]),
            ],
            "effects": [effect("e1", "t1", "OUTCOME_UNKNOWN")],
            "rights": [right("read", "p1", "GRANTED")],
            "stop": {"global": False, "projects": {}},
        }
        snapshot = copy.deepcopy(payload)
        first = pwr.report(payload)
        second = pwr.report(payload)
        self.assertEqual(first, second)
        self.assertEqual(payload, snapshot)
        self.assertEqual(
            json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True)
        )
        graph_a = pwr.load_product_task_graph(payload)
        graph_b = pwr.load_product_task_graph(payload)
        self.assertEqual(pwr.readiness_report(graph_a), pwr.readiness_report(graph_b))
        self.assertEqual(payload, snapshot)
        self.assertEqual(set(first), set(second))

        # No external effect of any kind while reporting (no network, no provider).
        with patch("socket.socket.connect", side_effect=AssertionError("network forbidden")):
            self.assertEqual(pwr.report(payload), first)

    def test_T07_no_scheduler_no_start_no_decision_priority_no_notification(self):
        forbidden = (
            "start",
            "start_work",
            "start_task",
            "run",
            "schedule",
            "dispatch",
            "execute",
            "submit",
            "claim",
            "finish",
            "cancel",
            "apply",
            "commit",
            "notify",
            "notify_all",
            "send",
            "emit",
            "decide",
            "decide_priority",
            "prioritize",
            "rank",
            "select_next",
            "next_task",
        )
        for name in forbidden:
            self.assertFalse(hasattr(pwr, name), f"unexpected surface: {name}")

        public_functions = {
            name
            for name, value in vars(pwr).items()
            if inspect.isfunction(value)
            and not name.startswith("_")
            and getattr(value, "__module__", None) == pwr.__name__
        }
        self.assertEqual(
            public_functions,
            {"load_product_task_graph", "readiness_report", "report"},
        )

        payload = {
            "tasks": [task("z_high", "p", preference=100), task("a_low", "p", preference=1)]
        }
        report = pwr.report(payload)
        self.assertEqual(
            set(report),
            {
                "scope",
                "mode",
                "base_sha",
                "source_refs",
                "integration",
                "counts",
                "projects",
                "work",
                "dependencies",
                "cross_project_dependencies",
                "rights",
                "stop",
                "unresolved_prior_effects",
                "preference",
            },
        )
        self.assertEqual(set(report), set(pwr.REPORT_KEYS))
        # Distinct from R08 B51 decision priority: no ranking, preference is declared data
        # and ordering stays lexical by task id even when preference order is reversed.
        self.assertEqual(report["projects"]["p"]["independent_actionable"], ["a_low", "z_high"])
        self.assertEqual(report["preference"], {"a_low": 1, "z_high": 100})
        # Distinct from R08 B54 notifications: the report carries no notification surface.
        self.assertEqual(
            [key for key in report if "notif" in key.lower() or "decision" in key.lower()], []
        )

    def test_T08_negative_malformed_graph_refused(self):
        cases = {
            "UNKNOWN_DEPENDENCY": {"tasks": [task("a", "p", depends_on=["ghost"])]},
            "DUPLICATE_TASK_ID": {"tasks": [task("a"), task("a")]},
            "DUPLICATE_DEPENDENCY": {"tasks": [task("a", depends_on=["b", "b"]), task("b")]},
            "UNKNOWN_EFFECT_TASK": {"tasks": [task("a")], "effects": [effect("e", "ghost", "NO_EFFECT")]},
            "BAD_OUTCOME": {"tasks": [task("a")], "effects": [effect("e", "a", "MAYBE")]},
            "BAD_RIGHT_STATE": {"tasks": [task("a")], "rights": [right("r", "p", "MAYBE")]},
            "DUPLICATE_EFFECT_ID": {
                "tasks": [task("a")],
                "effects": [effect("e", "a", "NO_EFFECT"), effect("e", "a", "INTEGRATED")],
            },
            "BAD_TASK": {"tasks": [{"project": "p"}]},
            "BAD_DEPENDENCY": {"tasks": [{"task_id": "a", "project": "p", "depends_on": "b"}, task("b")]},
            "BAD_STOP": {"tasks": [task("a")], "stop": {"global": "yes"}},
        }
        for code, payload in cases.items():
            with self.subTest(code=code):
                with self.assertRaises(pwr.GraphRefusal) as caught:
                    pwr.load_product_task_graph(payload)
                self.assertIn(code, str(caught.exception))
                with self.assertRaises(pwr.GraphRefusal) as caught:
                    pwr.report(payload)
                self.assertIn(code, str(caught.exception))

    def test_T09_global_stop_precedence_and_cross_project_dependency(self):
        payload = {
            "tasks": [
                task("x1", "p1", requires_rights=["read"]),
                task("x2", "p2", depends_on=["x1"]),
            ],
            "effects": [effect("e1", "x1", "OUTCOME_UNKNOWN")],
            "stop": {"global": True, "projects": {"p1": False}},
        }
        report = pwr.report(payload)
        work = by_id(report)

        self.assertEqual(
            work["x1"]["reasons"],
            ["STOP_GLOBAL", "PRIOR_EFFECT_OUTCOME_UNKNOWN", "RIGHT_MISSING"],
        )
        self.assertEqual(work["x1"]["reason"], "STOP_GLOBAL")
        self.assertEqual(work["x2"]["reasons"], ["STOP_GLOBAL", "DEPENDENCY_UNRESOLVED"])
        self.assertEqual(work["x2"]["dependency_states"], {"x1": "UNRESOLVED"})
        self.assertEqual(
            report["stop"], {"global": True, "projects": {"p1": False, "p2": False}}
        )
        self.assertEqual(
            report["cross_project_dependencies"],
            [
                {"task_id": "x2", "project": "p2", "depends_on": "x1", "depends_on_project": "p1"}
            ],
        )
        self.assertEqual(
            report["counts"],
            {
                "projects": 2,
                "tasks": 2,
                "independent_actionable": 0,
                "blocked": 2,
                "already_integrated": 0,
                "unresolved_prior_effects": 1,
                "cross_project_dependencies": 1,
            },
        )


if __name__ == "__main__":
    unittest.main()
