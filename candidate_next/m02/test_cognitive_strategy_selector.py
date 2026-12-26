from __future__ import annotations

import json
import unittest

import cognitive_strategy_selector as s


class CognitiveStrategySelectorTests(unittest.TestCase):
    def evidence(self, **overrides):
        values = {
            "source_ref": "SRC:A",
            "observation_ref": "OBS:A",
            "completeness": s.Completeness.COMPLETE,
            "conflict": s.Conflict.NONE,
            "freshness": s.Freshness.CURRENT,
            "covers_aspects": ("ASPECT:answer",),
        }
        values.update(overrides)
        return s.EvidenceDescriptor(**values)

    def request(self, **overrides):
        values = {
            "request_id": "REQ:synthetic",
            "authorization": s.Authorization(s.AuthorityStatus.CURRENT, "AUTH:fixture"),
            "intent": s.IntentDescriptor(
                s.IntentConfidence.CLEAR, ("ASPECT:answer",)
            ),
            "evidence": (self.evidence(),),
        }
        values.update(overrides)
        return s.Request(**values)

    def tool_request(self, **overrides):
        values = {
            "tool_id": "fixture.reader",
            "purpose": s.ToolPurpose.RETRIEVE,
            "actual_effect": s.ToolEffect.READ_ONLY,
            "source_ref": "TOOLREQ:reader",
        }
        values.update(overrides)
        return s.ToolRequest(**values)

    def capability(self, **overrides):
        values = {
            "tool_id": "fixture.reader",
            "purposes": (s.ToolPurpose.RETRIEVE,),
            "permitted_effects": (s.ToolEffect.READ_ONLY,),
            "source_ref": "CAP:reader",
        }
        values.update(overrides)
        return s.ToolCapability(**values)

    def assert_plan(self, decision, *expected):
        self.assertEqual(decision.plan, tuple(expected))
        self.assertLessEqual(len(decision.plan), s.MAX_PLAN_STEPS)
        self.assertIsNone(decision.answer)
        self.assertFalse(decision.authority_granted)
        self.assertFalse(decision.retrieval_executed)
        self.assertFalse(decision.tool_executed)
        self.assertFalse(decision.model_invoked)
        self.assertEqual(
            [step.consumer for step in decision.next_steps],
            [s.Consumer.M03, s.Consumer.M04],
        )
        json.dumps(decision.to_dict(), sort_keys=True)

    def test_nominal_answerable_request_selects_direct_without_supplying_answer(self):
        decision = s.select_strategy(self.request())
        self.assert_plan(decision, s.Strategy.DIRECT_ANSWER)
        self.assertEqual(decision.reasons[0].source_refs, ("SRC:A",))
        self.assertEqual(decision.unknowns, ())
        wire = decision.to_dict()
        self.assertEqual(wire["scope"], "FIXTURE_POLICY_ONLY")
        self.assertIsNone(wire["answer"])
        self.assertNotIn("DIRECT_ANSWER", wire["preconditions"])

    def test_nominal_material_missing_answer_selects_useful_clarification(self):
        ambiguity = s.Ambiguity("QUESTION:deadline", True)
        request = self.request(
            intent=s.IntentDescriptor(
                s.IntentConfidence.PARTIAL,
                ("ASPECT:answer",),
                (ambiguity,),
            )
        )
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.CLARIFY)
        self.assertEqual(decision.clarification_refs, ("QUESTION:deadline",))
        self.assertEqual(decision.reasons[0].code, "MISSING_ANSWER_CHANGES_RESULT")
        self.assertIn("DO_NOT_INFER_MISSING_ANSWER", decision.preconditions)

    def test_material_ambiguity_overrides_unjustified_clear_confidence(self):
        request = self.request(
            intent=s.IntentDescriptor(
                s.IntentConfidence.CLEAR,
                ("ASPECT:answer",),
                (s.Ambiguity("QUESTION:recipient", True),),
            )
        )
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.CLARIFY)

    def test_non_material_ambiguity_does_not_trigger_clarification(self):
        request = self.request(
            intent=s.IntentDescriptor(
                s.IntentConfidence.CLEAR,
                ("ASPECT:answer",),
                (s.Ambiguity("QUESTION:presentation", False),),
            )
        )
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.DIRECT_ANSWER)
        self.assertEqual(decision.unknowns, ("NON_MATERIAL:QUESTION:presentation",))

    def test_uncertain_intent_without_material_question_abstains_not_clarifies(self):
        for confidence in (s.IntentConfidence.PARTIAL, s.IntentConfidence.UNKNOWN):
            with self.subTest(confidence=confidence):
                request = self.request(
                    intent=s.IntentDescriptor(confidence, ("ASPECT:answer",))
                )
                decision = s.select_strategy(request)
                self.assert_plan(decision, s.Strategy.ABSTAIN)
                self.assertEqual(
                    decision.reasons[0].code,
                    "INTENT_UNCERTAINTY_WITHOUT_MATERIAL_QUESTION",
                )

    def test_nominal_source_gap_proposes_bounded_retrieve_then_verify(self):
        decision = s.select_strategy(self.request(evidence=()))
        self.assert_plan(decision, s.Strategy.RETRIEVE, s.Strategy.VERIFY)
        self.assertEqual(decision.reasons[0].code, "NO_PRIMARY_EVIDENCE")
        self.assertIn("NEW_SOURCE_OR_INDEPENDENT_OBSERVATION_REQUIRED", decision.preconditions)
        self.assertFalse(decision.retrieval_executed)

    def test_partial_evidence_is_not_directly_answerable(self):
        request = self.request(
            evidence=(self.evidence(completeness=s.Completeness.PARTIAL),)
        )
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.RETRIEVE, s.Strategy.VERIFY)
        self.assertIn(
            "EVIDENCE_COMPLETENESS_INSUFFICIENT",
            [reason.code for reason in decision.reasons],
        )

    def test_nominal_unresolved_contradiction_requires_independent_verification(self):
        first = self.evidence(
            conflict=s.Conflict.UNRESOLVED,
            conflict_refs=("SRC:B",),
        )
        second = self.evidence(source_ref="SRC:B", observation_ref="OBS:B")
        decision = s.select_strategy(self.request(evidence=(first, second)))
        self.assert_plan(decision, s.Strategy.VERIFY)
        self.assertEqual(decision.reasons[0].code, "UNRESOLVED_EVIDENCE_CONTRADICTION")
        self.assertEqual(decision.reasons[0].source_refs, ("SRC:A", "SRC:B"))
        self.assertIn("DO_NOT_SELECT_A_CONFLICTED_SIDE", decision.preconditions)

    def test_nominal_uncertain_contradiction_is_distinct_from_source_gap(self):
        request = self.request(evidence=(self.evidence(conflict=s.Conflict.UNKNOWN),))
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.VERIFY)
        self.assertEqual(decision.reasons[0].code, "EVIDENCE_CONFLICT_UNCERTAIN")

    def test_stale_evidence_requires_new_source_not_direct_answer(self):
        for freshness in (s.Freshness.STALE, s.Freshness.UNKNOWN):
            with self.subTest(freshness=freshness):
                request = self.request(evidence=(self.evidence(freshness=freshness),))
                decision = s.select_strategy(request)
                self.assert_plan(decision, s.Strategy.RETRIEVE, s.Strategy.VERIFY)
                self.assertEqual(decision.reasons[0].code, "EVIDENCE_NOT_DEMONSTRABLY_FRESH")

    def test_nominal_concrete_complex_dependency_selects_decompose(self):
        work = s.WorkDescriptor(
            s.Complexity.COMPLEX,
            ("DEP:first_decision", "DEP:shared_constraint"),
        )
        decision = s.select_strategy(self.request(work=work))
        self.assert_plan(decision, s.Strategy.DECOMPOSE)
        self.assertEqual(decision.reasons[0].source_refs, work.dependency_grounds)

    def test_actual_grounds_not_complexity_label_drive_decomposition(self):
        work = s.WorkDescriptor(s.Complexity.SIMPLE, ("DEP:ordered_source",))
        decision = s.select_strategy(self.request(work=work))
        self.assert_plan(decision, s.Strategy.DECOMPOSE)

    def test_complexity_label_without_actual_grounds_does_not_decompose(self):
        request = self.request(work=s.WorkDescriptor(s.Complexity.COMPLEX))
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.ABSTAIN)
        self.assertEqual(decision.reasons[0].code, "COMPLEXITY_NOT_GROUNDED")

    def test_unknown_complexity_is_explicit_not_silently_simple(self):
        request = self.request(work=s.WorkDescriptor(s.Complexity.UNKNOWN))
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.ABSTAIN)
        self.assertEqual(decision.reasons[0].code, "COMPLEXITY_UNKNOWN")

    def test_nominal_permitted_read_only_tool_yields_proposal_only(self):
        request = self.request(
            evidence=(),
            tool_request=self.tool_request(),
            tool_capabilities=(self.capability(),),
        )
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.TOOL_PROPOSAL)
        self.assertIsNotNone(decision.tool_proposal)
        self.assertEqual(decision.tool_proposal.tool_id, "fixture.reader")
        self.assertEqual(decision.tool_proposal.capability_ref, "CAP:reader")
        self.assertFalse(decision.tool_proposal.to_dict()["execution_admitted"])
        self.assertIn("EXPLICIT_EXECUTION_ADMISSION_REQUIRED", decision.preconditions)

    def test_material_clarification_precedes_otherwise_permitted_tool(self):
        request = self.request(
            intent=s.IntentDescriptor(
                s.IntentConfidence.PARTIAL,
                ("ASPECT:answer",),
                (s.Ambiguity("QUESTION:scope", True),),
            ),
            tool_request=self.tool_request(),
            tool_capabilities=(self.capability(),),
        )
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.CLARIFY)
        self.assertIsNone(decision.tool_proposal)

    def test_stale_revoked_and_unknown_authority_have_no_fallback(self):
        cases = (
            (s.AuthorityStatus.STALE, s.Strategy.ABSTAIN, "AUTHORITY_STALE"),
            (s.AuthorityStatus.REVOKED, s.Strategy.STOP, "AUTHORITY_REVOKED"),
            (s.AuthorityStatus.UNKNOWN, s.Strategy.ABSTAIN, "AUTHORITY_UNKNOWN"),
        )
        for status, strategy, code in cases:
            with self.subTest(status=status):
                request = self.request(
                    authorization=s.Authorization(status, "AUTH:fixture")
                )
                decision = s.select_strategy(request)
                self.assert_plan(decision, strategy)
                self.assertEqual(decision.reasons[0].code, code)
                self.assertIn("NO_STRATEGY_FALLBACK", decision.preconditions)

    def test_non_fixture_authority_is_stopped(self):
        request = self.request(
            authorization=s.Authorization(
                s.AuthorityStatus.CURRENT, "AUTH:other", "production"
            )
        )
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.STOP)
        self.assertEqual(decision.reasons[0].code, "AUTHORITY_OUTSIDE_FIXTURE_POLICY")

    def test_unknown_or_unsupported_tool_never_falls_back_to_retrieval(self):
        requests = (
            self.request(evidence=(), tool_request=self.tool_request()),
            self.request(
                evidence=(),
                tool_request=self.tool_request(),
                tool_capabilities=(self.capability(supported=False),),
            ),
        )
        expected_codes = ("TOOL_CAPABILITY_UNKNOWN", "TOOL_UNSUPPORTED")
        for request, code in zip(requests, expected_codes):
            with self.subTest(code=code):
                decision = s.select_strategy(request)
                self.assert_plan(decision, s.Strategy.ABSTAIN)
                self.assertEqual(decision.reasons[0].code, code)
                self.assertIsNone(decision.tool_proposal)

    def test_unadmitted_tool_is_stopped(self):
        request = self.request(
            tool_request=self.tool_request(),
            tool_capabilities=(self.capability(admitted=False),),
        )
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.STOP)
        self.assertEqual(decision.reasons[0].code, "TOOL_NOT_ADMITTED")

    def test_unsupported_tool_purpose_abstains_without_substitute(self):
        request = self.request(
            tool_request=self.tool_request(purpose=s.ToolPurpose.VERIFY),
            tool_capabilities=(self.capability(),),
        )
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.ABSTAIN)
        self.assertEqual(decision.reasons[0].code, "TOOL_PURPOSE_UNSUPPORTED")

    def test_unknown_tool_capability_uncertainty_abstains(self):
        request = self.request(
            tool_request=self.tool_request(),
            tool_capabilities=(self.capability(certainty=s.CapabilityCertainty.UNKNOWN),),
        )
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.ABSTAIN)
        self.assertEqual(decision.reasons[0].code, "TOOL_CAPABILITY_UNCERTAIN")

    def test_prohibited_actual_effects_stop_even_if_capability_claims_permission(self):
        for effect in (s.ToolEffect.WRITE, s.ToolEffect.NETWORK, s.ToolEffect.EXECUTE):
            with self.subTest(effect=effect):
                request = self.request(
                    tool_request=self.tool_request(actual_effect=effect),
                    tool_capabilities=(self.capability(permitted_effects=(effect,)),),
                )
                decision = s.select_strategy(request)
                self.assert_plan(decision, s.Strategy.STOP)
                self.assertEqual(decision.reasons[0].code, "PROHIBITED_ACTUAL_EFFECT")
                self.assertFalse(decision.tool_executed)

    def test_ambiguous_actual_effect_stops_despite_read_only_label(self):
        requests = (
            self.tool_request(effect_ambiguous=True),
            self.tool_request(actual_effect=s.ToolEffect.UNKNOWN),
        )
        for tool in requests:
            with self.subTest(tool=tool):
                request = self.request(
                    tool_request=tool,
                    tool_capabilities=(self.capability(),),
                )
                decision = s.select_strategy(request)
                self.assert_plan(decision, s.Strategy.STOP)
                self.assertEqual(decision.reasons[0].code, "AMBIGUOUS_ACTUAL_EFFECT")

    def test_capability_not_permitting_actual_effect_stops(self):
        request = self.request(
            tool_request=self.tool_request(),
            tool_capabilities=(self.capability(permitted_effects=()),),
        )
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.STOP)
        self.assertEqual(decision.reasons[0].code, "TOOL_EFFECT_NOT_PERMITTED")

    def test_duplicate_tool_capabilities_are_ambiguous_not_first_match(self):
        request = self.request(
            tool_request=self.tool_request(),
            tool_capabilities=(
                self.capability(),
                self.capability(source_ref="CAP:reader-2"),
            ),
        )
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.ABSTAIN)
        self.assertEqual(decision.reasons[0].code, "TOOL_CAPABILITY_AMBIGUOUS")

    def test_false_completeness_is_contradicted_by_explicit_coverage(self):
        request = self.request(
            intent=s.IntentDescriptor(
                s.IntentConfidence.CLEAR, ("ASPECT:one", "ASPECT:two")
            ),
            evidence=(self.evidence(covers_aspects=("ASPECT:one",)),),
        )
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.RETRIEVE, s.Strategy.VERIFY)
        self.assertEqual(
            decision.reasons[0].code,
            "DECLARED_COMPLETENESS_CONTRADICTED_BY_COVERAGE",
        )
        self.assertIn("UNCOVERED:ASPECT:two", decision.unknowns)

    def test_repeated_readback_is_not_new_or_independent_evidence(self):
        readback = self.evidence(
            source_ref="SRC:readback",
            completeness=s.Completeness.UNKNOWN,
            conflict=s.Conflict.UNKNOWN,
            freshness=s.Freshness.STALE,
            covers_aspects=(),
            readback_of="SRC:A",
        )
        request = self.request(evidence=(self.evidence(), readback, readback))
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.DIRECT_ANSWER)
        self.assertEqual(
            decision.reasons[-1].code, "READBACKS_EXCLUDED_FROM_INDEPENDENCE"
        )

    def test_readback_cannot_fill_a_coverage_gap(self):
        primary = self.evidence(covers_aspects=("ASPECT:one",))
        readback = self.evidence(
            source_ref="SRC:readback",
            covers_aspects=("ASPECT:one", "ASPECT:two"),
            readback_of="SRC:A",
        )
        request = self.request(
            intent=s.IntentDescriptor(
                s.IntentConfidence.CLEAR, ("ASPECT:one", "ASPECT:two")
            ),
            evidence=(primary, readback),
        )
        decision = s.select_strategy(request)
        self.assert_plan(decision, s.Strategy.RETRIEVE, s.Strategy.VERIFY)
        self.assertIn("UNCOVERED:ASPECT:two", decision.unknowns)

    def test_orphan_or_mismatched_readback_abstains(self):
        orphan = self.evidence(source_ref="SRC:R", readback_of="SRC:missing")
        mismatch = self.evidence(
            source_ref="SRC:R", observation_ref="OBS:other", readback_of="SRC:A"
        )
        cases = (
            ((orphan,), "READBACK_WITHOUT_PRIMARY"),
            ((self.evidence(), mismatch), "READBACK_IDENTITY_CONFLICT"),
        )
        for evidence, code in cases:
            with self.subTest(code=code):
                decision = s.select_strategy(self.request(evidence=evidence))
                self.assert_plan(decision, s.Strategy.ABSTAIN)
                self.assertEqual(decision.reasons[0].code, code)

    def test_duplicate_primary_source_does_not_count_twice(self):
        decision = s.select_strategy(
            self.request(evidence=(self.evidence(), self.evidence()))
        )
        self.assert_plan(decision, s.Strategy.ABSTAIN)
        self.assertEqual(decision.reasons[0].code, "DUPLICATE_PRIMARY_SOURCE")

    def test_output_is_deterministic_json_and_contains_no_execution(self):
        first = s.select_strategy(self.request()).to_dict()
        second = s.select_strategy(self.request()).to_dict()
        self.assertEqual(first, second)
        encoded = json.dumps(first, sort_keys=True, separators=(",", ":"))
        self.assertEqual(encoded, json.dumps(second, sort_keys=True, separators=(",", ":")))
        self.assertIsNone(first["answer"])
        self.assertFalse(first["authority_granted"])
        self.assertFalse(first["retrieval_executed"])
        self.assertFalse(first["tool_executed"])
        self.assertFalse(first["model_invoked"])

    def test_malformed_or_non_identifier_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            s.select_strategy(self.request(request_id="private free-form request text"))
        with self.assertRaises(TypeError):
            s.select_strategy(self.request(evidence=[self.evidence()]))
        with self.assertRaises(ValueError):
            s.select_strategy(
                self.request(
                    evidence=(
                        self.evidence(
                            conflict=s.Conflict.UNRESOLVED,
                        ),
                    )
                )
            )


if __name__ == "__main__":
    unittest.main()
