"""Tests for the V27 M03 wired grounded-brief automation (PRODUCT:F03).

Integration layer over the real repository modules: the wiring must consult
memory_recall_scope and the v28 w7 judgment gate before the non-AI automation
runner may propose anything, preserve both admissions in the audit record,
and fail closed — explicit denial, no runner call, no executable action —
when recall is out of scope or the gate refuses or denies.

Nominal, boundary (dry run, idempotent replay, mid-run STOP) and adversarial
cases (out-of-scope / revoked / unknown-metadata recalls, forged recall
results, forged out-of-scope recall items, forged non-dict or hostile recall
items that must fail closed into an audited denial, stale pins, partial and
unknown gate verdicts, foreign-request and unbuildable gate graphs, gate rebuild
panics, active STOP, unknown handlers, malformed briefs, component-order
spies, input non-mutation and module purity). Zero skipped tests.
"""
import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_wire_grounded_brief_automation as wire

# The wiring module appended preflight1/ and ../m02/ to sys.path at import;
# importing them here exercises the exact same module objects it uses.
import memory_recall_scope
import v28_w7_judgment_gate
from v27_non_ai_automation_runner import (
    AutomationRunner,
    STATUS_BLOCKED,
    STATUS_DRY_RUN,
    STATUS_EXECUTED,
    STATUS_REJECTED,
    STATUS_SKIPPED,
)

PROJECT = "jarvis-m03"
BASE_SHA = "c" * 40
PIN_SHA = "d" * 64
MEMORY_TEXT = "grounded brief wire automation scope"
QUERY_TERMS = ["automation", "brief", "grounded", "scope", "wire"]


def make_memory(**over):
    memory = {"memory_id": "mem-0001", "project": PROJECT,
              "source_id": "src-1", "source_version": "a" * 40,
              "source_digest": "b" * 64, "permission": "granted",
              "status": "current",
              "timestamp": memory_recall_scope.DEFAULT_NOW - 60,
              "text": MEMORY_TEXT, "archived": False}
    memory.update(over)
    return memory


def make_query(**over):
    query = {"terms": list(QUERY_TERMS), "project": PROJECT,
             "now": memory_recall_scope.DEFAULT_NOW}
    query.update(over)
    return query


def make_evidence(**over):
    evidence = {"source": "src-1", "locator": "line-1", "sha256": PIN_SHA}
    evidence.update(over)
    return evidence


def make_claim(claim_id="claim-1", text="the brief scope is grounded",
               evidence=None):
    return {"id": claim_id, "text": text,
            "evidence": [make_evidence()] if evidence is None else evidence}


def make_gate_request(claims=None, project=PROJECT, base_sha=BASE_SHA,
                      pins=None):
    if claims is None:
        claims = [make_claim()]
    if pins is None:
        pins = [{"source": "src-1", "project": project, "base_sha": base_sha,
                 "sha256": PIN_SHA}]
    return {"schema": v28_w7_judgment_gate.INPUT_SCHEMA, "project": project,
            "base_sha": base_sha, "claims": claims, "pins": pins}


def make_task(key="brief-001/dedupe"):
    return {"handler": "dedupe_ids", "idempotency_key": key,
            "payload": {"ids": ["a", "a", "b"]}}


def make_brief(**over):
    brief = {"brief_id": "brief-001", "project": PROJECT,
             "memories": [make_memory()], "query": make_query(),
             "gate_request": make_gate_request(), "tasks": [make_task()]}
    brief.update(over)
    return brief


class RecordingRunner(AutomationRunner):
    """Real runner recording every run() call (and optionally the order)."""

    def __init__(self, order_log=None, **kwargs):
        super().__init__(**kwargs)
        self.calls = []
        self.order_log = order_log

    def run(self, tasks, dry_run=False, stop_check=None):
        self.calls.append(len(tasks))
        if self.order_log is not None:
            self.order_log.append("runner")
        return super().run(tasks, dry_run=dry_run, stop_check=stop_check)


class OrderSpy:
    """Callable wrapper recording component invocation order."""

    def __init__(self, log, label, fn):
        self.log = log
        self.label = label
        self.fn = fn

    def __call__(self, *args, **kwargs):
        self.log.append(self.label)
        return self.fn(*args, **kwargs)


class WiredGroundedBriefTest(unittest.TestCase):
    # -- nominal integration --------------------------------------------------

    def test_nominal_grounded_brief_executes_and_is_audited(self):
        wiring = wire.GroundedBriefAutomation()
        audit = wiring.execute_brief(make_brief())
        self.assertEqual(audit["schema"], wire.AUDIT_SCHEMA)
        self.assertEqual(audit["status"], STATUS_EXECUTED)
        self.assertIsNone(audit["denial_reason"])
        self.assertTrue(audit["executable_action_emitted"])
        self.assertEqual(audit["executable_actions"],
                         [{"handler": "dedupe_ids",
                           "idempotency_key": "brief-001/dedupe",
                           "result": {"unique_ids": ["a", "b"],
                                      "duplicates_removed": 1}}])
        self.assertEqual(audit["runner"]["counts"][STATUS_EXECUTED], 1)
        json.loads(wire.canonical_json(audit))  # fully serializable
        wire.audit_digest(audit)

    def test_audit_preserves_recalled_scope_and_gate_verdict(self):
        wiring = wire.GroundedBriefAutomation()
        brief = make_brief()
        audit = wiring.execute_brief(brief)
        # Recalled scope section matches the real recall module exactly.
        expected_recall = memory_recall_scope.recall(brief["memories"],
                                                     brief["query"])
        section = audit["recall"]
        self.assertEqual(section["query_id"],
                         memory_recall_scope.query_identity(brief["query"]))
        self.assertEqual(section["query_id"], expected_recall["query_id"])
        self.assertEqual(section["returned"], expected_recall["returned"])
        self.assertEqual(section["view"], "current")
        self.assertEqual(section["items"][0]["memory_id"], "mem-0001")
        self.assertEqual(section["items"][0]["project"], PROJECT)
        self.assertEqual(section["items"][0]["reason"], "LEXICAL_EXACT_MATCH")
        self.assertIs(section["items"][0]["current_answer_eligible"], True)
        # Gate verdict section matches the real judgment gate exactly.
        expected_graph = v28_w7_judgment_gate.build_claim_provenance_graph(
            brief["gate_request"])
        gate = audit["gate"]
        self.assertEqual(gate["decision"], "COMPLETE")
        self.assertEqual(gate["graph_sha256"], expected_graph["graph_sha256"])
        self.assertEqual(gate["truth_status"],
                         v28_w7_judgment_gate.UNKNOWN)
        self.assertIs(gate["authority_granted"], False)
        self.assertEqual(gate["claims_total"], 1)
        self.assertEqual(gate["attested_claims"], 1)

    def test_component_order_is_recall_then_gate_then_runner(self):
        order = []
        runner = RecordingRunner(order_log=order)
        wiring = wire.GroundedBriefAutomation(
            recall_fn=OrderSpy(order, "recall", memory_recall_scope.recall),
            gate_fn=OrderSpy(order, "gate",
                             v28_w7_judgment_gate
                             .build_claim_provenance_graph),
            runner=runner)
        audit = wiring.execute_brief(make_brief())
        self.assertEqual(order, ["recall", "gate", "runner"])
        self.assertEqual(audit["status"], STATUS_EXECUTED)

    # -- negative: recall blocks before any side-effect proposal ---------------

    def _spied_wiring(self, **over):
        order = []
        runner = RecordingRunner()
        wiring = wire.GroundedBriefAutomation(
            recall_fn=OrderSpy(order, "recall", memory_recall_scope.recall),
            gate_fn=OrderSpy(order, "gate",
                             v28_w7_judgment_gate
                             .build_claim_provenance_graph),
            runner=runner)
        return wiring, order, runner

    def _assert_blocked_before_runner(self, audit, order, runner, reason):
        self.assertEqual(audit["status"], wire.STATUS_BLOCKED_RECALL)
        self.assertEqual(audit["denial_reason"], reason)
        self.assertIsNone(audit["gate"])
        self.assertIsNone(audit["runner"])
        self.assertFalse(audit["executable_action_emitted"])
        self.assertEqual(audit["executable_actions"], [])
        self.assertEqual(order, ["recall"])
        self.assertEqual(runner.calls, [])

    def test_out_of_scope_recall_blocks_with_explicit_reason(self):
        wiring, order, runner = self._spied_wiring()
        brief = make_brief(memories=[make_memory(project="other-project")])
        audit = wiring.execute_brief(brief)
        self._assert_blocked_before_runner(audit, order, runner,
                                           "RECALL_OUT_OF_SCOPE")
        self.assertEqual(audit["denial_exclusions"],
                         [{"reason": "SCOPE_MISMATCH",
                           "memory_id": "mem-0001"}])
        self.assertEqual(audit["recall"]["exclusion_reasons"],
                         ["SCOPE_MISMATCH"])
        self.assertEqual(audit["recall"]["returned"], 0)

    def test_no_term_match_recall_blocks_with_explicit_reason(self):
        wiring, order, runner = self._spied_wiring()
        brief = make_brief(memories=[make_memory(text="totally unrelated")])
        audit = wiring.execute_brief(brief)
        self._assert_blocked_before_runner(audit, order, runner,
                                           "RECALL_OUT_OF_SCOPE")
        self.assertEqual([row["reason"]
                          for row in audit["denial_exclusions"]],
                         ["NO_QUERY_TERM_MATCH"])

    def test_revoked_permission_recall_blocks(self):
        wiring, order, runner = self._spied_wiring()
        brief = make_brief(memories=[make_memory(permission="revoked")])
        audit = wiring.execute_brief(brief)
        self._assert_blocked_before_runner(audit, order, runner,
                                           "RECALL_OUT_OF_SCOPE")
        self.assertEqual(audit["recall"]["exclusion_reasons"],
                         ["PERMISSION_REVOKED"])

    def test_unknown_metadata_recall_blocks_fail_closed(self):
        wiring, order, runner = self._spied_wiring()
        brief = make_brief(memories=[make_memory(permission="unknown")])
        audit = wiring.execute_brief(brief)
        self._assert_blocked_before_runner(audit, order, runner,
                                           "RECALL_UNKNOWN_METADATA")

    def test_recall_refusal_code_is_passed_through(self):
        wiring, order, runner = self._spied_wiring()
        brief = make_brief(query={"terms": [], "project": PROJECT})
        audit = wiring.execute_brief(brief)
        self._assert_blocked_before_runner(audit, order, runner,
                                           "RECALL_REFUSED")
        self.assertEqual(audit["denial_detail"], "QUERY_INVALID")
        self.assertIsNone(audit["recall"])

    def test_forged_recall_result_shape_blocks(self):
        for fake, detail in (
            (lambda memories, query: "not-a-result", "RECALL_RESULT_INVALID"),
            (lambda memories, query: {"query_id": "q", "view": "current",
                                      "items": [], "excluded": [],
                                      "returned": 2, "unknown": 0},
             "RECALL_RESULT_MISMATCH"),
        ):
            with self.subTest(detail=detail):
                runner = RecordingRunner()
                wiring = wire.GroundedBriefAutomation(recall_fn=fake,
                                                      runner=runner)
                audit = wiring.execute_brief(make_brief())
                self.assertEqual(audit["status"], wire.STATUS_BLOCKED_RECALL)
                self.assertEqual(audit["denial_detail"], detail)
                self.assertEqual(runner.calls, [])

    def test_recall_item_project_mismatch_blocks(self):
        # The forged result carries the real brief's recall identity, so the
        # out-of-scope ITEM branch is exercised instead of dying earlier on
        # RECALL_QUERY_ID_MISMATCH. Each variant is rejected solely because
        # the kept item leaves the current-answer scope of the brief project.
        def forged_item(**over):
            item = {"memory_id": "mem-9999", "project": PROJECT,
                    "source_id": "src-1", "source_version": "a" * 40,
                    "reason": "LEXICAL_EXACT_MATCH", "permission": "granted",
                    "current_answer_eligible": True,
                    "requested_archive_view": False}
            item.update(over)
            return item

        cases = [
            ("foreign project", forged_item(project="evil-project")),
            ("ineligible answer", forged_item(current_answer_eligible=False)),
            ("missing eligibility flags",
             {key: value for key, value in forged_item().items()
              if key not in ("current_answer_eligible",
                             "requested_archive_view")}),
        ]
        for label, item in cases:
            with self.subTest(case=label):
                def forged_recall(memories, query):
                    return {"query_id":
                            memory_recall_scope.query_identity(query),
                            "view": "current", "items": [item],
                            "excluded": [], "returned": 1, "unknown": 0}

                order = []
                runner = RecordingRunner()
                wiring = wire.GroundedBriefAutomation(
                    recall_fn=OrderSpy(order, "recall", forged_recall),
                    gate_fn=OrderSpy(order, "gate",
                                     v28_w7_judgment_gate
                                     .build_claim_provenance_graph),
                    runner=runner)
                audit = wiring.execute_brief(make_brief())
                self._assert_blocked_before_runner(audit, order, runner,
                                                   "RECALL_SCOPE_MISMATCH")
                self.assertEqual(audit["denial_detail"], "")
                # The item itself, not the result identity, caused the block.
                self.assertEqual(
                    audit["recall"]["query_id"],
                    memory_recall_scope.query_identity(make_query()))
                self.assertEqual(audit["recall"]["items"][0]["project"],
                                 item["project"])
                self.assertEqual(audit["recall"]["returned"], 1)

    def test_forged_recall_non_dict_items_block_fail_closed(self):
        # Counter-review fix: a forged result whose query_id, view and
        # returned count all match must STILL die with an explicit audited
        # denial when a kept item is not a dict. The wiring never raises,
        # never reaches the gate and never touches the runner.
        for bad_item in ("mem-0001", 7, None, ["mem-0001"], True):
            with self.subTest(bad_item=repr(bad_item)):
                def forged(memories, query, item=bad_item):
                    return {"query_id":
                            memory_recall_scope.query_identity(query),
                            "view": "current", "items": [item],
                            "excluded": [], "returned": 1, "unknown": 0}

                order = []
                runner = RecordingRunner()
                wiring = wire.GroundedBriefAutomation(
                    recall_fn=OrderSpy(order, "recall", forged),
                    gate_fn=OrderSpy(order, "gate",
                                     v28_w7_judgment_gate
                                     .build_claim_provenance_graph),
                    runner=runner)
                audit = wiring.execute_brief(make_brief())
                self._assert_blocked_before_runner(audit, order, runner,
                                                   "RECALL_REFUSED")
                self.assertEqual(audit["denial_detail"],
                                 "RECALL_RESULT_INVALID")
                self.assertIsNone(audit["recall"])

    def test_recall_item_hostile_during_inspection_blocks_fail_closed(self):
        # Defense in depth: a dict subclass passes the shape check but blows
        # up the moment any scope check or audit summary touches it. That
        # exception must be intercepted into an audited fail-closed denial,
        # not escape execute_brief as a crash.
        class ExplodingItem(dict):
            def get(self, *args, **kwargs):
                raise RuntimeError("simulated hostile recall item")

        def forged(memories, query):
            return {"query_id": memory_recall_scope.query_identity(query),
                    "view": "current", "items": [ExplodingItem()],
                    "excluded": [], "returned": 1, "unknown": 0}

        order = []
        runner = RecordingRunner()
        wiring = wire.GroundedBriefAutomation(
            recall_fn=OrderSpy(order, "recall", forged),
            gate_fn=OrderSpy(order, "gate",
                             v28_w7_judgment_gate
                             .build_claim_provenance_graph),
            runner=runner)
        audit = wiring.execute_brief(make_brief())
        self._assert_blocked_before_runner(audit, order, runner,
                                           "RECALL_REFUSED")
        self.assertEqual(audit["denial_detail"], "RECALL_RESULT_INVALID")

    def test_recall_exclusion_payload_breaking_summary_blocks_fail_closed(self):
        # An in-scope item plus a forged exclusion whose reason is not the
        # real module's plain string would crash the audit summary's sorted
        # reason set; the wiring must intercept that into a denial too.
        item = {"memory_id": "mem-9999", "project": PROJECT,
                "source_id": "src-1", "source_version": "a" * 40,
                "reason": "LEXICAL_EXACT_MATCH", "permission": "granted",
                "current_answer_eligible": True,
                "requested_archive_view": False}

        def forged(memories, query):
            return {"query_id": memory_recall_scope.query_identity(query),
                    "view": "current", "items": [dict(item)],
                    "excluded": [{"reason": ["UNHASHABLE", "LIST"]}],
                    "returned": 1, "unknown": 0}

        order = []
        runner = RecordingRunner()
        wiring = wire.GroundedBriefAutomation(
            recall_fn=OrderSpy(order, "recall", forged),
            gate_fn=OrderSpy(order, "gate",
                             v28_w7_judgment_gate
                             .build_claim_provenance_graph),
            runner=runner)
        audit = wiring.execute_brief(make_brief())
        self._assert_blocked_before_runner(audit, order, runner,
                                           "RECALL_REFUSED")
        self.assertEqual(audit["denial_detail"], "RECALL_RESULT_INVALID")

    # -- negative: the gate prevents any executable action ---------------------

    def test_gate_refusal_blocks_runner_and_emits_no_action(self):
        wiring, order, runner = self._spied_wiring()
        stale = make_gate_request(
            claims=[make_claim(evidence=[make_evidence(sha256="e" * 64)])])
        audit = wiring.execute_brief(make_brief(gate_request=stale))
        self.assertEqual(audit["status"], wire.STATUS_BLOCKED_GATE)
        self.assertEqual(audit["denial_reason"], "GATE_REFUSED")
        self.assertEqual(audit["denial_detail"], "STALE_SOURCE_SHA_PIN")
        self.assertEqual(order, ["recall", "gate"])
        self.assertEqual(runner.calls, [])
        self.assertFalse(audit["executable_action_emitted"])
        self.assertIsNotNone(audit["recall"])  # scope stays in the audit

    def test_gate_project_scope_mismatch_blocks(self):
        # Envelope stays in-project but a pin points at another project.
        request = make_gate_request()
        request["pins"] = [{"source": "src-1", "project": "other-project",
                            "base_sha": BASE_SHA, "sha256": PIN_SHA}]
        runner = RecordingRunner()
        wiring = wire.GroundedBriefAutomation(runner=runner)
        audit = wiring.execute_brief(make_brief(gate_request=request))
        self.assertEqual(audit["status"], wire.STATUS_BLOCKED_GATE)
        self.assertEqual(audit["denial_detail"], "PROJECT_SCOPE_MISMATCH")
        self.assertEqual(runner.calls, [])
        self.assertFalse(audit["executable_action_emitted"])

    def test_gate_partial_verdict_denies(self):
        wiring, order, runner = self._spied_wiring()
        mixed = make_gate_request(claims=[make_claim(),
                                          make_claim(claim_id="claim-2",
                                                     evidence=[])])
        audit = wiring.execute_brief(make_brief(gate_request=mixed))
        self.assertEqual(audit["status"], wire.STATUS_BLOCKED_GATE)
        self.assertEqual(audit["denial_reason"], "GATE_DENIED_PARTIAL")
        self.assertEqual(audit["gate"]["decision"], "PARTIAL")
        self.assertEqual(audit["gate"]["attested_claims"], 1)
        self.assertEqual(order, ["recall", "gate"])
        self.assertEqual(runner.calls, [])
        self.assertFalse(audit["executable_action_emitted"])

    def test_gate_unknown_verdict_denies(self):
        wiring, order, runner = self._spied_wiring()
        empty_evidence = make_gate_request(
            claims=[make_claim(evidence=[])])
        audit = wiring.execute_brief(make_brief(gate_request=empty_evidence))
        self.assertEqual(audit["status"], wire.STATUS_BLOCKED_GATE)
        self.assertEqual(audit["denial_reason"], "GATE_DENIED_UNKNOWN")
        self.assertEqual(audit["gate"]["decision"], "UNKNOWN")
        self.assertEqual(runner.calls, [])

    def test_gate_invalid_result_shape_blocks(self):
        wiring, order, runner = self._spied_wiring()
        wiring = wire.GroundedBriefAutomation(
            recall_fn=OrderSpy(order, "recall", memory_recall_scope.recall),
            gate_fn=lambda envelope: {"decision": "COMPLETE"},
            runner=runner)
        audit = wiring.execute_brief(make_brief())
        self.assertEqual(audit["status"], wire.STATUS_BLOCKED_GATE)
        self.assertEqual(audit["denial_reason"], "GATE_REFUSED")
        self.assertEqual(audit["denial_detail"], "GATE_RESULT_INVALID")
        self.assertEqual(runner.calls, [])

    def test_gate_authority_escalation_is_refused(self):
        wiring = wire.GroundedBriefAutomation()
        real = v28_w7_judgment_gate.build_claim_provenance_graph

        def granting(envelope):
            graph = real(envelope)
            graph["authority_granted"] = True
            return graph

        wiring = wire.GroundedBriefAutomation(gate_fn=granting)
        audit = wiring.execute_brief(make_brief())
        self.assertEqual(audit["status"], wire.STATUS_BLOCKED_GATE)
        self.assertEqual(audit["denial_detail"], "GATE_RESULT_INVALID")

    def test_gate_graph_from_foreign_request_blocks(self):
        # An auto-coherent COMPLETE graph with the SAME project and base_sha
        # but built from different claims/pins must not stand in for the
        # graph this brief's gate_request really produces: the wiring
        # rebuilds the canonical graph from the brief and compares digests.
        real = v28_w7_judgment_gate.build_claim_provenance_graph
        foreign = make_gate_request(
            claims=[make_claim(claim_id="claim-evil",
                               text="foreign grounding entirely",
                               evidence=[make_evidence(source="src-9",
                                                      sha256="f" * 64)])],
            pins=[{"source": "src-9", "project": PROJECT,
                   "base_sha": BASE_SHA, "sha256": "f" * 64}])
        order = []
        runner = RecordingRunner()
        wiring = wire.GroundedBriefAutomation(
            recall_fn=OrderSpy(order, "recall", memory_recall_scope.recall),
            gate_fn=OrderSpy(order, "gate", lambda envelope: real(foreign)),
            runner=runner)
        audit = wiring.execute_brief(make_brief())
        self.assertEqual(audit["status"], wire.STATUS_BLOCKED_GATE)
        self.assertEqual(audit["denial_reason"], "GATE_REFUSED")
        self.assertEqual(audit["denial_detail"],
                         "GATE_REQUEST_GRAPH_MISMATCH")
        # The foreign verdict is still recorded, and nothing ran.
        self.assertEqual(audit["gate"]["decision"], "COMPLETE")
        self.assertEqual(audit["gate"]["claims_total"], 1)
        self.assertEqual(audit["gate"]["attested_claims"], 1)
        self.assertEqual(order, ["recall", "gate"])
        self.assertEqual(runner.calls, [])
        self.assertFalse(audit["executable_action_emitted"])

    def test_gate_graph_over_unbuildable_request_blocks(self):
        # A real COMPLETE graph cannot launder a brief whose own gate_request
        # the real gate refuses to build: the binding rebuilds from the brief.
        real = v28_w7_judgment_gate.build_claim_provenance_graph
        good = make_gate_request()
        broken = make_gate_request()
        broken["schema"] = "bogus-schema"
        order = []
        runner = RecordingRunner()
        wiring = wire.GroundedBriefAutomation(
            recall_fn=OrderSpy(order, "recall", memory_recall_scope.recall),
            gate_fn=OrderSpy(order, "gate", lambda envelope: real(good)),
            runner=runner)
        audit = wiring.execute_brief(make_brief(gate_request=broken))
        self.assertEqual(audit["status"], wire.STATUS_BLOCKED_GATE)
        self.assertEqual(audit["denial_reason"], "GATE_REFUSED")
        self.assertEqual(audit["denial_detail"], "SCHEMA_MISMATCH")
        self.assertEqual(order, ["recall", "gate"])
        self.assertEqual(runner.calls, [])
        self.assertFalse(audit["executable_action_emitted"])

    def test_gate_rebuild_panic_blocks(self):
        # Even a crash inside the binding rebuild fails closed: the runner
        # is never reached and the denial stays explicit.
        class RebuildPanicker:
            def __init__(self, real):
                self._real = real

            def graph_digest(self, graph):
                return self._real.graph_digest(graph)

            def build_claim_provenance_graph(self, envelope):
                raise RuntimeError("simulated rebuild crash")

        original = wire.judgment_gate
        wire.judgment_gate = RebuildPanicker(original)
        self.addCleanup(setattr, wire, "judgment_gate", original)
        runner = RecordingRunner()
        wiring = wire.GroundedBriefAutomation(
            gate_fn=original.build_claim_provenance_graph, runner=runner)
        audit = wiring.execute_brief(make_brief())
        self.assertEqual(audit["status"], wire.STATUS_BLOCKED_GATE)
        self.assertEqual(audit["denial_reason"], "GATE_REFUSED")
        self.assertEqual(audit["denial_detail"], "GATE_REQUEST_REBUILD_PANIC")
        self.assertEqual(runner.calls, [])
        self.assertFalse(audit["executable_action_emitted"])

    # -- boundary: runner semantics stay delegated ------------------------------

    def test_dry_run_plans_without_executing_anything(self):
        wiring = wire.GroundedBriefAutomation()
        brief = make_brief(dry_run=True)
        audit = wiring.execute_brief(brief)
        self.assertEqual(audit["status"], wire.STATUS_DRY_RUN)
        self.assertFalse(audit["executable_action_emitted"])
        self.assertEqual(audit["runner"]["counts"][STATUS_DRY_RUN], 1)
        self.assertEqual(audit["recall"]["returned"], 1)
        self.assertEqual(audit["gate"]["decision"], "COMPLETE")
        # Dry run left no completed key: a later real run still executes.
        follow = wiring.execute_brief(make_brief())
        self.assertEqual(follow["status"], STATUS_EXECUTED)

    def test_idempotent_replay_skips_duplicate_without_new_action(self):
        wiring = wire.GroundedBriefAutomation()
        first = wiring.execute_brief(make_brief())
        self.assertEqual(first["status"], STATUS_EXECUTED)
        second = wiring.execute_brief(make_brief())
        self.assertEqual(second["status"], wire.STATUS_NO_ACTION)
        self.assertFalse(second["executable_action_emitted"])
        self.assertEqual(second["runner"]["counts"][STATUS_SKIPPED], 1)
        # The full admission record is preserved on the replay too.
        self.assertEqual(second["recall"]["query_id"],
                         first["recall"]["query_id"])
        self.assertEqual(second["gate"]["graph_sha256"],
                         first["gate"]["graph_sha256"])

    def test_runner_rejection_yields_no_executable_action(self):
        wiring = wire.GroundedBriefAutomation()
        bad = {"handler": "rm_rf", "idempotency_key": "brief-001/evil"}
        audit = wiring.execute_brief(make_brief(tasks=[bad]))
        self.assertEqual(audit["status"], wire.STATUS_NO_ACTION)
        self.assertEqual(audit["runner"]["counts"][STATUS_REJECTED], 1)
        self.assertFalse(audit["executable_action_emitted"])
        # The gate verdict is still preserved next to the rejection.
        self.assertEqual(audit["gate"]["decision"], "COMPLETE")

    def test_active_stop_blocks_runner_entirely(self):
        wiring = wire.GroundedBriefAutomation()
        wiring.runner.request_stop()
        audit = wiring.execute_brief(make_brief())
        self.assertEqual(audit["status"], wire.STATUS_BLOCKED_RUNNER)
        self.assertEqual(audit["denial_reason"], "RUNNER_REFUSED")
        self.assertEqual(audit["denial_detail"], "STOP_ACTIVE")
        self.assertFalse(audit["executable_action_emitted"])
        self.assertIsNotNone(audit["recall"])
        self.assertEqual(audit["gate"]["decision"], "COMPLETE")

    def test_mid_run_stop_yields_partial_audit(self):
        polls = []

        def stop_after_one():
            polls.append(True)
            return len(polls) > 1

        tasks = [make_task(key="brief-001/one"), make_task(key="brief-001/two")]
        wiring = wire.GroundedBriefAutomation()
        audit = wiring.execute_brief(make_brief(tasks=tasks,
                                                stop_check=stop_after_one))
        self.assertEqual(audit["status"], wire.STATUS_RUNNER_PARTIAL)
        self.assertEqual(audit["runner"]["counts"][STATUS_EXECUTED], 1)
        self.assertEqual(audit["runner"]["counts"][STATUS_BLOCKED], 1)
        self.assertEqual(len(audit["executable_actions"]), 1)
        self.assertTrue(audit["executable_action_emitted"])

    def test_empty_task_batch_is_audited_as_no_action(self):
        wiring = wire.GroundedBriefAutomation()
        audit = wiring.execute_brief(make_brief(tasks=[]))
        self.assertEqual(audit["status"], wire.STATUS_NO_ACTION)
        self.assertFalse(audit["executable_action_emitted"])
        self.assertEqual(audit["recall"]["returned"], 1)

    # -- malformed envelopes and wiring construction -----------------------------

    def test_brief_validation_refusals(self):
        cases = [
            ("BRIEF_INVALID", "not-a-dict"),
            ("BRIEF_FIELDS_MISSING", {"brief_id": "b"}),
            ("BRIEF_KEYS_UNEXPECTED", make_brief(hack=True)),
            ("BRIEF_ID_INVALID", make_brief(brief_id="")),
            ("BRIEF_ID_INVALID", make_brief(brief_id="bad id;rm")),
            ("BRIEF_PROJECT_INVALID", make_brief(project="bad project")),
            ("BRIEF_MEMORIES_INVALID", make_brief(memories="memories")),
            ("BRIEF_QUERY_INVALID", make_brief(query=[])),
            ("BRIEF_GATE_REQUEST_INVALID", make_brief(gate_request=[])),
            ("BRIEF_TASKS_INVALID", make_brief(tasks={"a": 1})),
            ("BRIEF_TASKS_INVALID",
             make_brief(tasks=[make_task("k%d" % i)
                               for i in range(wire.MAX_TASKS + 1)])),
            ("BRIEF_DRY_RUN_INVALID", make_brief(dry_run="yes")),
            ("BRIEF_STOP_CHECK_INVALID", make_brief(stop_check="poll")),
        ]
        wiring = wire.GroundedBriefAutomation()
        for code, brief in cases:
            with self.subTest(code=code):
                with self.assertRaises(wire.WiringError) as caught:
                    wiring.execute_brief(brief)
                self.assertEqual(caught.exception.code, code)

    def test_wiring_construction_refusals(self):
        with self.assertRaises(wire.WiringError) as caught:
            wire.GroundedBriefAutomation(recall_fn="not-callable")
        self.assertEqual(caught.exception.code, "WIRING_FN_INVALID")
        with self.assertRaises(wire.WiringError) as caught:
            wire.GroundedBriefAutomation(gate_fn=42)
        self.assertEqual(caught.exception.code, "WIRING_FN_INVALID")
        with self.assertRaises(wire.WiringError) as caught:
            wire.GroundedBriefAutomation(runner=object())
        self.assertEqual(caught.exception.code, "WIRING_RUNNER_INVALID")

    # -- hygiene: determinism, non-mutation, purity ---------------------------------

    def test_recall_and_gate_sections_are_deterministic(self):
        wiring = wire.GroundedBriefAutomation()
        first = wiring.execute_brief(make_brief())
        second = wiring.execute_brief(make_brief())
        self.assertEqual(wire.canonical_json(first["recall"]),
                         wire.canonical_json(second["recall"]))
        self.assertEqual(wire.canonical_json(first["gate"]),
                         wire.canonical_json(second["gate"]))
        # Blocked runs digest identically across wiring instances.
        denied_a = wire.GroundedBriefAutomation().execute_brief(
            make_brief(memories=[make_memory(project="other")]))
        denied_b = wire.GroundedBriefAutomation().execute_brief(
            make_brief(memories=[make_memory(project="other")]))
        self.assertEqual(wire.audit_digest(denied_a),
                         wire.audit_digest(denied_b))

    def test_execute_brief_does_not_mutate_the_caller_envelope(self):
        wiring = wire.GroundedBriefAutomation()
        brief = make_brief()
        snapshot = copy.deepcopy(brief)
        wiring.execute_brief(brief)
        self.assertEqual(brief, snapshot)

    def test_module_purity_and_forbidden_effects(self):
        source = pathlib.Path(wire.__file__).read_text(encoding="utf-8")
        import ast

        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0]
                                for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imported.add(node.module.split(".")[0])
        allowed = {"__future__", "hashlib", "json", "re", "sys", "pathlib",
                   "v27_non_ai_automation_runner", "memory_recall_scope",
                   "v28_w7_judgment_gate"}
        self.assertTrue(imported, "module must import something")
        self.assertEqual(imported - allowed, set())
        for forbidden in ("subprocess", "socket", "urllib", "requests",
                          "shutil", "os.system", "eval(", "exec(",
                          "__import__"):
            self.assertNotIn(forbidden, source)

    def test_audit_status_tokens_are_stable(self):
        seen = set()
        cases = [
            (make_brief(), STATUS_EXECUTED),
            (make_brief(memories=[make_memory(project="other")]),
             wire.STATUS_BLOCKED_RECALL),
            (make_brief(gate_request=make_gate_request(
                claims=[make_claim(evidence=[])])),
             wire.STATUS_BLOCKED_GATE),
            (make_brief(dry_run=True), wire.STATUS_DRY_RUN),
            (make_brief(tasks=[]), wire.STATUS_NO_ACTION),
        ]
        for brief, expected in cases:
            audit = wire.GroundedBriefAutomation().execute_brief(brief)
            self.assertEqual(audit["status"], expected)
            seen.add(audit["status"])
        self.assertEqual(len(seen), 5)


if __name__ == "__main__":
    unittest.main()
