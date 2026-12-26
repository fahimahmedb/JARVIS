"""B94-M03-MULTITOOL-PLAN-BOUNDARY: nominal and negative tests.

Fixture-only, bounded and deterministic. The module under test is a pure
decision function: no store, no effect, no API call, no task launch.
"""
from __future__ import annotations

import ast
import copy
import json
import os
import socket
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import multitool_plan_boundary as mb

SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64


def terminal(step_id, terminal_id="t1", sha=SHA_A, deps=()):
    return {"id": step_id, "type": "terminal", "terminal_id": terminal_id,
            "evidence_sha256": sha,
            "deps": [{"id": d, "type": "evidence"} for d in deps]}


def tool(step_id, deps=(), dep_type="requires", tool_name="hash_fixture", capability="cap.local",
         permission="read_fixture", scope="DEV_CANDIDATE_ONLY", evidence_sha256=None):
    step = {"id": step_id, "type": "tool", "tool": tool_name, "capability": capability,
            "permission": permission, "scope": scope,
            "deps": [{"id": d, "type": dep_type} for d in deps]}
    if evidence_sha256 is not None:
        step["evidence_sha256"] = evidence_sha256
    return step


def plan(*steps, plan_id="P1", **extra):
    body = {"plan_id": plan_id, "steps": list(steps)}
    body.update(extra)
    return body


def context(**overrides):
    base = {
        "scopes": ["DEV_CANDIDATE_ONLY"],
        "permissions": ["read_fixture"],
        "capacities": {"cap.local": "active"},
        "terminals": {"t1": {"evidence_sha256": SHA_A, "verified": True}},
        "completed": {},
        "stop": False,
    }
    base.update(overrides)
    return base


def by_ref(references, ref):
    return next(r for r in references if r.ref == ref)


class NominalTests(unittest.TestCase):
    def test_ready_frontier_and_downstream_reference(self):
        verdict = mb.validate_plan(
            plan(terminal("g"), tool("s1", deps=("g",), dep_type="evidence"),
                 tool("s2", deps=("s1",))),
            context())
        self.assertEqual(verdict.status, mb.STATUS_READY)
        self.assertEqual(verdict.ready_refs, ("step:s1",))
        self.assertEqual([p.ref for p in verdict.proposed_steps], ["step:s1"])
        self.assertEqual([(r.ref, r.reason) for r in verdict.blocked],
                         [("step:s2", mb.REASON_PREREQUISITE_NOT_READY)])
        self.assertEqual(verdict.blocked[0].refs, ("step:s1",))
        self.assertEqual(verdict.unknown, ())
        self.assertEqual(verdict.parked, ())
        self.assertEqual(verdict.violations, ())
        self.assertFalse(verdict.stop_active)
        self.assertEqual(verdict.schema, mb.SCHEMA)
        self.assertEqual(verdict.plan_ref, "plan:P1")

    def test_typed_edges_are_carried_in_the_proposal(self):
        verdict = mb.validate_plan(
            plan(terminal("g"), tool("s1", deps=("g",), dep_type="evidence")), context())
        proposal = verdict.proposed_steps[0]
        self.assertEqual(proposal.evidence, ("terminal:t1",))
        self.assertEqual(proposal.requires, ())
        self.assertEqual((proposal.tool, proposal.scope, proposal.permission,
                          proposal.capability),
                         ("hash_fixture", "DEV_CANDIDATE_ONLY", "read_fixture", "cap.local"))

        verdict = mb.validate_plan(plan(terminal("g"), tool("s1", deps=("g",))), context())
        self.assertEqual(verdict.proposed_steps[0].requires, ("step:g",))
        self.assertEqual(verdict.proposed_steps[0].evidence, ())

    def test_empty_plan_is_no_change_required(self):
        verdict = mb.validate_plan(plan(), context())
        self.assertEqual(verdict.status, mb.STATUS_NO_CHANGE_REQUIRED)
        self.assertEqual(verdict.proposed_steps, ())
        self.assertEqual(verdict.blocked, ())
        self.assertEqual(verdict.unknown, ())

    def test_proposal_order_is_topological_and_stable(self):
        steps = [
            tool("z_ready"),
            tool("mid", deps=("done_root",)),
            tool("a_ready"),
            tool("done_root", evidence_sha256=SHA_C),
        ]
        ctx = context(completed={"done_root": {"evidence_sha256": SHA_C, "verified": True}})
        verdict = mb.validate_plan(plan(*steps), ctx)
        self.assertEqual(verdict.status, mb.STATUS_READY)
        self.assertEqual(verdict.ready_refs, ("step:a_ready", "step:mid", "step:z_ready"))

    def test_mixed_plan_still_proposes_the_admissible_frontier(self):
        verdict = mb.validate_plan(
            plan(tool("root"), tool("sibling", permission="write_fixture")), context())
        self.assertEqual(verdict.status, mb.STATUS_READY)
        self.assertEqual(verdict.ready_refs, ("step:root",))
        self.assertEqual([(r.ref, r.reason) for r in verdict.blocked],
                         [("step:sibling", mb.REASON_PERMISSION_DENIED)])


class TerminalEvidenceTests(unittest.TestCase):
    def test_exact_verified_terminal_evidence_discharges_grounding(self):
        verdict = mb.validate_plan(
            plan(terminal("g"), tool("s1", deps=("g",), dep_type="evidence")), context())
        self.assertEqual(verdict.status, mb.STATUS_READY)
        self.assertEqual([r.ref for r in verdict.blocked + verdict.unknown], [])

    def test_terminal_evidence_mismatch_is_blocked_reference(self):
        ctx = context(terminals={"t1": {"evidence_sha256": SHA_B, "verified": True}})
        verdict = mb.validate_plan(
            plan(terminal("g"), tool("s1", deps=("g",), dep_type="evidence")), ctx)
        self.assertEqual(verdict.status, mb.STATUS_BLOCK)
        self.assertEqual(verdict.proposed_steps, ())
        grounding = by_ref(verdict.blocked, "step:g")
        self.assertEqual(grounding.reason, mb.REASON_TERMINAL_EVIDENCE_MISMATCH)
        self.assertEqual(grounding.refs, ("terminal:t1",))
        dependent = by_ref(verdict.blocked, "step:s1")
        self.assertEqual(dependent.reason, mb.REASON_PRECONDITION_BLOCKED)
        self.assertEqual(set(dependent.refs), {"step:g", "terminal:t1"})

    def test_unverified_terminal_evidence_is_unknown_reference(self):
        ctx = context(terminals={"t1": {"evidence_sha256": SHA_A, "verified": False}})
        verdict = mb.validate_plan(
            plan(terminal("g"), tool("s1", deps=("g",), dep_type="evidence")), ctx)
        self.assertEqual(verdict.status, mb.STATUS_UNKNOWN)
        self.assertEqual(verdict.proposed_steps, ())
        self.assertEqual(by_ref(verdict.unknown, "step:g").reason,
                         mb.REASON_TERMINAL_EVIDENCE_UNVERIFIED)
        self.assertEqual(by_ref(verdict.unknown, "step:s1").reason,
                         mb.REASON_PRECONDITION_UNKNOWN)
        self.assertEqual(verdict.blocked, ())

    def test_terminal_without_recorded_evidence_is_unknown(self):
        ctx = context(terminals={"t1": {"verified": True}})
        verdict = mb.validate_plan(plan(terminal("g")), ctx)
        self.assertEqual(verdict.status, mb.STATUS_UNKNOWN)
        self.assertEqual(by_ref(verdict.unknown, "step:g").reason,
                         mb.REASON_TERMINAL_EVIDENCE_UNKNOWN)


class RejectionTests(unittest.TestCase):
    def assert_category(self, verdict, category):
        self.assertEqual(verdict.status, mb.STATUS_REJECTED)
        self.assertEqual(verdict.proposed_steps, ())
        self.assertTrue(any(v.category == category for v in verdict.violations),
                        [v.category for v in verdict.violations])

    def test_unknown_terminal_rejected(self):
        verdict = mb.validate_plan(
            plan(terminal("g", terminal_id="tx"), tool("s1", deps=("g",))), context())
        self.assert_category(verdict, mb.CATEGORY_UNKNOWN_TERMINAL)
        codes = {(v.category, v.code, v.ref) for v in verdict.violations}
        self.assertIn((mb.CATEGORY_UNKNOWN_TERMINAL, "UNKNOWN_TERMINAL", "terminal:tx"), codes)
        self.assertEqual([r.ref for r in verdict.blocked], ["step:g", "step:s1"])
        self.assertTrue(all(r.reason == mb.REASON_PLAN_REJECTED for r in verdict.blocked))

    def test_duplicate_ids_rejected(self):
        verdict = mb.validate_plan(
            plan(tool("s1"), tool("s1", tool_name="line_count")), context())
        self.assert_category(verdict, mb.CATEGORY_DUPLICATE_ID)
        self.assertIn((mb.CATEGORY_DUPLICATE_ID, "DUPLICATE_ID", "step:s1"),
                      {(v.category, v.code, v.ref) for v in verdict.violations})

    def test_cycle_rejected(self):
        verdict = mb.validate_plan(
            plan(tool("a", deps=("b",)), tool("b", deps=("a",))), context())
        self.assert_category(verdict, mb.CATEGORY_CYCLE)
        cycle = next(v for v in verdict.violations if v.category == mb.CATEGORY_CYCLE)
        self.assertEqual(cycle.detail, "step:a,step:b")

    def test_self_cycle_rejected(self):
        verdict = mb.validate_plan(plan(tool("a", deps=("a",))), context())
        self.assert_category(verdict, mb.CATEGORY_CYCLE)

    def test_missing_prerequisite_rejected(self):
        verdict = mb.validate_plan(plan(tool("s1", deps=("ghost",))), context())
        self.assert_category(verdict, mb.CATEGORY_MISSING_PREREQUISITE)
        self.assertIn((mb.CATEGORY_MISSING_PREREQUISITE, "MISSING_PREREQUISITE", "step:s1"),
                      {(v.category, v.code, v.ref) for v in verdict.violations})

    def test_missing_required_field_rejected(self):
        step = tool("s1")
        del step["permission"]
        verdict = mb.validate_plan(plan(step), context())
        self.assert_category(verdict, mb.CATEGORY_MISSING_PREREQUISITE)
        missing = next(v for v in verdict.violations if v.code == "MISSING_REQUIRED_FIELD")
        self.assertEqual((missing.ref, missing.detail), ("step:s1", "permission"))

    def test_missing_plan_id_rejected(self):
        verdict = mb.validate_plan({"steps": [tool("s1")]}, context())
        self.assert_category(verdict, mb.CATEGORY_MISSING_PREREQUISITE)

    def test_revoked_capacity_rejected(self):
        ctx = context(capacities={"cap.local": "revoked"})
        verdict = mb.validate_plan(plan(tool("s1")), ctx)
        self.assert_category(verdict, mb.CATEGORY_REVOKED_CAPACITY)
        self.assertIn((mb.CATEGORY_REVOKED_CAPACITY, "REVOKED_CAPACITY", "step:s1"),
                      {(v.category, v.code, v.ref) for v in verdict.violations})

    def test_evidence_edge_must_target_a_terminal(self):
        verdict = mb.validate_plan(
            plan(tool("g"), tool("s1", deps=("g",), dep_type="evidence")), context())
        self.assert_category(verdict, mb.CATEGORY_MISSING_PREREQUISITE)
        self.assertIn((mb.CATEGORY_MISSING_PREREQUISITE, "EVIDENCE_EDGE_TARGET", "step:s1"),
                      {(v.category, v.code, v.ref) for v in verdict.violations})

    def test_unknown_node_and_edge_types_rejected(self):
        step = tool("s1")
        step["type"] = "script"
        verdict = mb.validate_plan(plan(step), context())
        self.assert_category(verdict, mb.CATEGORY_SCHEMA)
        step = tool("s1", deps=("g",))
        step["deps"] = [{"id": "g", "type": "spawn"}]
        verdict = mb.validate_plan(plan(terminal("g"), step), context())
        self.assert_category(verdict, mb.CATEGORY_SCHEMA)

    def test_malformed_plan_rejected(self):
        self.assert_category(mb.validate_plan(["not", "a", "plan"], context()),
                             mb.CATEGORY_SCHEMA)
        self.assert_category(mb.validate_plan({"plan_id": "P1", "steps": 7}, context()),
                             mb.CATEGORY_SCHEMA)


class BoundaryDistinctionTests(unittest.TestCase):
    def test_per_attempt_state_belongs_to_b77(self):
        step = tool("s1")
        step["attempts"] = 1
        verdict = mb.validate_plan(plan(step), context())
        self.assertEqual(verdict.status, mb.STATUS_REJECTED)
        self.assertIn((mb.CATEGORY_BOUNDARY, "PER_ATTEMPT_BOUNDARY", "step:s1"),
                      {(v.category, v.code, v.ref) for v in verdict.violations})

    def test_project_work_graph_belongs_to_b84(self):
        verdict = mb.validate_plan(
            plan(tool("s1"), projects={"p": ["s1"]}), context())
        self.assertEqual(verdict.status, mb.STATUS_REJECTED)
        self.assertIn((mb.CATEGORY_BOUNDARY, "WORK_GRAPH_BOUNDARY", "plan:P1"),
                      {(v.category, v.code, v.ref) for v in verdict.violations})
        verdict = mb.validate_plan(plan(tool("s1"), work_graph=["s1"]), context())
        self.assertEqual(verdict.status, mb.STATUS_REJECTED)


class ScopePermissionCapacityTests(unittest.TestCase):
    def test_unknown_capacity_is_unknown_reference(self):
        ctx = context(capacities={})
        verdict = mb.validate_plan(plan(tool("s1")), ctx)
        self.assertEqual(verdict.status, mb.STATUS_UNKNOWN)
        reference = by_ref(verdict.unknown, "step:s1")
        self.assertEqual(reference.reason, mb.REASON_CAPACITY_UNKNOWN)
        self.assertEqual(reference.refs, ("capacity:cap.local",))

    def test_unavailable_capacity_parks_the_step(self):
        ctx = context(capacities={"cap.local": "unavailable"})
        verdict = mb.validate_plan(plan(tool("s1")), ctx)
        self.assertEqual(verdict.status, mb.STATUS_PARK)
        self.assertEqual(verdict.proposed_steps, ())
        self.assertEqual(verdict.unknown, ())
        self.assertEqual([(r.ref, r.reason) for r in verdict.parked],
                         [("step:s1", mb.REASON_CAPACITY_UNAVAILABLE)])

    def test_permission_denied_blocks(self):
        ctx = context(permissions=["other_permission"])
        verdict = mb.validate_plan(plan(tool("s1")), ctx)
        self.assertEqual(verdict.status, mb.STATUS_BLOCK)
        self.assertEqual(by_ref(verdict.blocked, "step:s1").reason,
                         mb.REASON_PERMISSION_DENIED)

    def test_out_of_scope_blocks(self):
        verdict = mb.validate_plan(plan(tool("s1", scope="PROD")), context())
        self.assertEqual(verdict.status, mb.STATUS_BLOCK)
        self.assertEqual(by_ref(verdict.blocked, "step:s1").reason, mb.REASON_OUT_OF_SCOPE)

    def test_plan_scope_outside_current_scope_blocks(self):
        verdict = mb.validate_plan(plan(tool("s1"), scope="PROD"), context())
        self.assertEqual(verdict.status, mb.STATUS_BLOCK)
        self.assertEqual(by_ref(verdict.blocked, "step:s1").reason, mb.REASON_OUT_OF_SCOPE)


class StopTests(unittest.TestCase):
    def test_global_stop_yields_no_proposal(self):
        verdict = mb.validate_plan(
            plan(terminal("g"), tool("s1", deps=("g",), dep_type="evidence")), context())
        self.assertEqual(verdict.status, mb.STATUS_READY)
        verdict = mb.validate_plan(
            plan(terminal("g"), tool("s1", deps=("g",), dep_type="evidence")),
            context(stop={"global": True}))
        self.assertEqual(verdict.status, mb.STATUS_STOP)
        self.assertTrue(verdict.stop_active)
        self.assertEqual(verdict.proposed_steps, ())
        self.assertEqual(by_ref(verdict.blocked, "step:s1").reason, mb.REASON_STOP_ACTIVE)
        self.assertEqual(by_ref(verdict.blocked, "step:s1").refs, ("stop:global",))

    def test_scoped_stop_holds_only_its_scope(self):
        ctx = context(scopes=["DEV_CANDIDATE_ONLY", "DEV_OTHER"],
                      stop={"scopes": ["DEV_OTHER"]})
        verdict = mb.validate_plan(
            plan(tool("kept", scope="DEV_CANDIDATE_ONLY"), tool("held", scope="DEV_OTHER")), ctx)
        self.assertEqual(verdict.status, mb.STATUS_STOP)
        self.assertTrue(verdict.stop_active)
        self.assertEqual(verdict.ready_refs, ("step:kept",))
        held = by_ref(verdict.blocked, "step:held")
        self.assertEqual(held.reason, mb.REASON_STOP_SCOPE_ACTIVE)
        self.assertEqual(held.refs, ("stop:DEV_OTHER",))


class NoReplayTests(unittest.TestCase):
    def test_evidenced_step_is_not_proposed_again(self):
        steps = [tool("root", evidence_sha256=SHA_C), tool("child", deps=("root",))]
        ctx = context(completed={"root": {"evidence_sha256": SHA_C, "verified": True}})
        verdict = mb.validate_plan(plan(*steps), ctx)
        self.assertEqual(verdict.status, mb.STATUS_READY)
        self.assertEqual(verdict.ready_refs, ("step:child",))
        self.assertNotIn("step:root", [r.ref for r in verdict.blocked + verdict.unknown])

    def test_fully_evidenced_plan_is_no_change_required(self):
        steps = [tool("root", evidence_sha256=SHA_C)]
        ctx = context(completed={"root": {"evidence_sha256": SHA_C, "verified": True}})
        verdict = mb.validate_plan(plan(*steps), ctx)
        self.assertEqual(verdict.status, mb.STATUS_NO_CHANGE_REQUIRED)
        self.assertEqual(verdict.proposed_steps, ())

    def test_completion_evidence_mismatch_blocks_instead_of_replaying(self):
        steps = [tool("root", evidence_sha256=SHA_A)]
        ctx = context(completed={"root": {"evidence_sha256": SHA_B, "verified": True}})
        verdict = mb.validate_plan(plan(*steps), ctx)
        self.assertEqual(verdict.status, mb.STATUS_BLOCK)
        self.assertEqual(verdict.proposed_steps, ())
        self.assertEqual(by_ref(verdict.blocked, "step:root").reason,
                         mb.REASON_COMPLETED_EVIDENCE_MISMATCH)

    def test_completion_without_predeclared_evidence_blocks(self):
        steps = [tool("root")]
        ctx = context(completed={"root": {"evidence_sha256": SHA_C, "verified": True}})
        verdict = mb.validate_plan(plan(*steps), ctx)
        self.assertEqual(verdict.status, mb.STATUS_BLOCK)
        self.assertEqual(by_ref(verdict.blocked, "step:root").reason,
                         mb.REASON_COMPLETED_EVIDENCE_MISMATCH)

    def test_unverified_completion_is_unknown(self):
        steps = [tool("root", evidence_sha256=SHA_C)]
        ctx = context(completed={"root": {"evidence_sha256": SHA_C, "verified": False}})
        verdict = mb.validate_plan(plan(*steps), ctx)
        self.assertEqual(verdict.status, mb.STATUS_UNKNOWN)
        self.assertEqual(by_ref(verdict.unknown, "step:root").reason,
                         mb.REASON_COMPLETED_EVIDENCE_UNVERIFIED)


class PurityTests(unittest.TestCase):
    def test_no_store_effect_api_or_launch(self):
        with open(mb.__file__, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imported.add(node.module.split(".")[0])
        self.assertEqual(imported, {"__future__", "collections", "dataclasses"})
        banned = {"os", "sys", "socket", "subprocess", "sqlite3", "pathlib", "shutil", "tempfile",
                  "threading", "multiprocessing", "urllib", "http", "requests", "asyncio",
                  "ctypes", "importlib", "pickle", "json", "time", "random", "hashlib",
                  "secrets", "signal", "atexit", "webbrowser", "ftplib", "smtplib"}
        self.assertEqual(imported & banned, set())
        body = plan(terminal("g"), tool("s1", deps=("g",), dep_type="evidence"),
                    tool("s2", deps=("s1",)))
        with mock.patch("builtins.open", side_effect=AssertionError("store forbidden")), \
                mock.patch.object(socket, "socket", side_effect=AssertionError("api forbidden")), \
                mock.patch.object(subprocess, "Popen", side_effect=AssertionError("launch forbidden")):
            verdict = mb.validate_plan(body, context())
        self.assertEqual(verdict.status, mb.STATUS_READY)

    def test_deterministic_pure_and_inputs_untouched(self):
        body = plan(terminal("g"), tool("s1", deps=("g",), dep_type="evidence"),
                    tool("s2", deps=("s1",)), tool("s3", permission="write_fixture"))
        ctx = context()
        body_before, ctx_before = copy.deepcopy(body), copy.deepcopy(ctx)
        first = mb.validate_plan(body, ctx)
        second = mb.validate_plan(body, ctx)
        self.assertEqual(first, second)
        self.assertEqual(body, body_before)
        self.assertEqual(ctx, ctx_before)
        payload = json.dumps(first.to_mapping(), sort_keys=True)
        self.assertEqual(json.loads(payload)["status"], mb.STATUS_READY)
        self.assertEqual(json.loads(payload)["schema"], mb.SCHEMA)
        self.assertIn("proposed_steps", json.loads(payload))


if __name__ == "__main__":
    unittest.main()
