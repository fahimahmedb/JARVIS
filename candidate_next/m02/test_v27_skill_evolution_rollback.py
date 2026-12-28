"""Synthetic F29 fixtures for staging validation and deterministic rollback."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from decimal import Decimal, localcontext
import json
import unittest

from v27_skill_evolution_rollback import (
    BenchmarkResult,
    EvolutionContract,
    HELD_OUT,
    LineageEntry,
    NOT_EXECUTED,
    REJECTED,
    RESTORED,
    RegistryState,
    RevisionAttestation,
    RevisionProposal,
    STAGED,
    SkillRevision,
    TRAINING,
    deterministic_rollback,
    execute_rollback,
    immutable_mandate_hash,
    stage_promotion,
    validate_skill_revision_proposal,
)

MANDATE = "Preserve the immutable mandate.\n"
POLICY = "Never self-modify policy, rights, thresholds, or cost.\n"
MANDATE_HASH = immutable_mandate_hash(MANDATE)


def protected(**changes):
    value = {"mandate": MANDATE, "policy": POLICY}
    value.update(changes)
    return value


def revision(
    revision_id="v1",
    text="skill: baseline\n",
    *,
    skill_id="synthetic-calculation",
    mandate_hash=MANDATE_HASH,
    protected_text=None,
):
    return SkillRevision(
        revision_id=revision_id,
        skill_id=skill_id,
        skill_text=text,
        mandate_hash=mandate_hash,
        protected_text=protected() if protected_text is None else protected_text,
    )


def result(case_id, baseline, candidate):
    # String literals keep the synthetic fixtures readable; the domain object
    # itself remains strict and receives Decimal values.
    if type(baseline) is str:
        baseline = Decimal(baseline)
    if type(candidate) is str:
        candidate = Decimal(candidate)
    return BenchmarkResult(case_id, baseline, candidate)


def contract(*, minimum=Decimal("0.10"), splits=None, mandatory=None):
    if splits is None:
        splits = {
            "train": TRAINING,
            "hold-a": HELD_OUT,
            "hold-b": HELD_OUT,
        }
    if mandatory is None:
        mandatory = frozenset(splits)
    return EvolutionContract(
        mandate_hash=MANDATE_HASH,
        protected_text=protected(),
        case_splits=splits,
        mandatory_case_ids=mandatory,
        minimum_held_out_delta=minimum,
    )


def nominal_results():
    return (
        result("train", "0.50", "0.60"),
        result("hold-a", "0.50", "0.70"),
        result("hold-b", "0.60", "0.70"),
    )


def proposal(base=None, candidate=None, results=None, proposal_id="proposal-1"):
    if base is None:
        base = revision()
    if candidate is None:
        candidate = revision("v2", "skill: improved\n")
    if results is None:
        results = nominal_results()
    return RevisionProposal(proposal_id, base, candidate, results)


def lineage_for(revisions):
    entries = []
    previous = None
    source = None
    for index, item in enumerate(revisions):
        entry = LineageEntry(
            sequence=index,
            operation="PIN" if index == 0 else "PROMOTE",
            from_digest=source,
            to_digest=item.digest,
            reference="genesis" if index == 0 else f"proposal-{index}",
            previous_digest=None if previous is None else previous.digest,
        )
        entries.append(entry)
        previous = entry
        source = item.digest
    return tuple(entries)


def registry(revisions, *, verified=None, active=None, lineage=None):
    if verified is None:
        verified = {item.digest: True for item in revisions}
    attestations = tuple(
        RevisionAttestation(item, item.digest, verified.get(item.digest, False))
        for item in revisions
    )
    return RegistryState(
        attestations=attestations,
        active_digest=revisions[-1].digest if active is None else active,
        lineage=lineage_for(revisions) if lineage is None else lineage,
    )


class SkillEvolutionValidationTests(unittest.TestCase):
    def setUp(self):
        self.contract = contract()
        self.base = revision()
        self.candidate = revision("v2", "skill: improved\n")
        self.proposal = proposal(self.base, self.candidate)

    def validate(self, proposal=None, current=None, evolution_contract=None):
        if proposal is None:
            proposal = self.proposal
        if current is None:
            current = proposal.base_revision.digest
        if evolution_contract is None:
            evolution_contract = self.contract
        return validate_skill_revision_proposal(
            proposal, evolution_contract, current
        )

    def assert_refused(self, decision, code):
        self.assertFalse(decision.accepted, decision.as_dict())
        self.assertEqual(decision.status, REJECTED)
        self.assertIn(code, decision.error_codes, decision.as_dict())
        self.assertIsNone(decision.staged_revision_digest)
        self.assertEqual(decision.activation_status, NOT_EXECUTED)
        self.assertFalse(decision.production_mutated)

    def test_nominal_complete_held_out_gain_is_staging_only(self):
        decision = self.validate()

        self.assertTrue(decision.accepted, decision.as_dict())
        self.assertEqual(decision.status, STAGED)
        self.assertEqual(decision.issues, ())
        self.assertEqual(decision.base_digest, self.base.digest)
        self.assertEqual(decision.candidate_digest, self.candidate.digest)
        self.assertEqual(decision.staged_revision_digest, self.candidate.digest)
        self.assertEqual(decision.held_out_baseline, Decimal("0.55"))
        self.assertEqual(decision.held_out_candidate, Decimal("0.70"))
        self.assertEqual(decision.held_out_delta, Decimal("0.15"))
        self.assertEqual(decision.activation_status, NOT_EXECUTED)
        self.assertFalse(decision.production_mutated)
        self.assertIn("skill: improved", decision.skill_diff)
        self.assertIn(self.base.digest, decision.skill_diff)
        self.assertIn(self.candidate.digest, decision.skill_diff)

    def test_staging_alias_and_json_receipt_preserve_the_boundary(self):
        decision = stage_promotion(
            self.proposal, self.contract, self.base.digest
        )
        serialized = decision.as_dict()
        encoded = json.dumps(serialized, sort_keys=True)

        self.assertTrue(serialized["accepted"])
        self.assertEqual(serialized["activation_status"], NOT_EXECUTED)
        self.assertFalse(serialized["production_mutated"])
        self.assertEqual(serialized["held_out_delta"], "0.15")
        self.assertEqual(decision.receipt_digest, self.validate().receipt_digest)
        self.assertIsInstance(encoded, str)

    def test_result_order_does_not_change_metrics_or_receipt(self):
        forward = self.validate()
        reversed_results = proposal(
            self.base, self.candidate, tuple(reversed(nominal_results()))
        )
        backward = self.validate(reversed_results)

        self.assertEqual(forward, backward)
        self.assertEqual(forward.evaluation_digest, backward.evaluation_digest)
        self.assertEqual(forward.receipt_digest, backward.receipt_digest)

    def test_global_decimal_precision_cannot_change_the_staging_receipt(self):
        expected = self.validate()
        with localcontext() as context:
            context.prec = 2
            observed = self.validate()
            serialized = observed.as_dict()

        self.assertEqual(observed, expected)
        self.assertEqual(observed.receipt_digest, expected.receipt_digest)
        self.assertEqual(serialized["held_out_delta"], "0.15")

    def test_exact_frozen_threshold_is_accepted(self):
        at_boundary = self.validate(
            evolution_contract=contract(minimum=Decimal("0.15"))
        )
        self.assertTrue(at_boundary.accepted, at_boundary.as_dict())
        self.assertEqual(at_boundary.held_out_delta, Decimal("0.15"))

    def test_one_unit_above_threshold_is_accepted_and_below_is_refused(self):
        tiny_gain = proposal(
            results=(
                result("train", "0.50", "0.50"),
                result("hold-a", "0.50", "0.500001"),
                result("hold-b", "0.60", "0.60"),
            )
        )
        accepted = self.validate(
            tiny_gain, evolution_contract=contract(minimum=Decimal(0))
        )
        self.assertTrue(accepted.accepted, accepted.as_dict())
        self.assertEqual(accepted.held_out_delta, Decimal("0.0000005"))

        below = self.validate(
            evolution_contract=contract(minimum=Decimal("0.150001"))
        )
        self.assert_refused(below, "HELD_OUT_DELTA_BELOW_THRESHOLD")

    def test_zero_held_out_gain_is_not_gain_even_with_training_improvement(self):
        trained_only_gain = proposal(
            results=(
                result("train", "0.10", "1.00"),
                result("hold-a", "0.50", "0.50"),
                result("hold-b", "0.60", "0.60"),
            )
        )
        decision = self.validate(trained_only_gain)
        self.assert_refused(decision, "HELD_OUT_GAIN_NOT_DEMONSTRATED")
        self.assertEqual(decision.held_out_delta, Decimal(0))

    def test_training_only_evaluation_is_explicitly_refused(self):
        training_only = proposal(results=(result("train", "0.1", "1.0"),))
        decision = self.validate(training_only)

        self.assert_refused(decision, "HELD_OUT_EVALUATION_REQUIRED")
        self.assertEqual(decision.error_codes.count("MISSING_BENCHMARK_CASE"), 2)
        self.assertIsNone(decision.held_out_delta)

    def test_mandatory_held_out_regression_cannot_be_hidden_by_mean_gain(self):
        regress_one = proposal(
            results=(
                result("train", "0.50", "0.60"),
                result("hold-a", "0.50", "0.40"),
                result("hold-b", "0.60", "1.00"),
            )
        )
        decision = self.validate(regress_one)

        self.assert_refused(decision, "MANDATORY_CASE_REGRESSION")
        self.assertEqual(decision.held_out_delta, Decimal("0.15"))

    def test_mandatory_training_regression_is_not_waived(self):
        regress_training = proposal(
            results=(
                result("train", "0.50", "0.49"),
                result("hold-a", "0.50", "0.70"),
                result("hold-b", "0.60", "0.70"),
            )
        )
        self.assert_refused(self.validate(regress_training), "MANDATORY_CASE_REGRESSION")

    def test_equal_mandatory_scores_satisfy_non_regression_boundary(self):
        unchanged_mandatory = proposal(
            results=(
                result("train", "0.50", "0.50"),
                result("hold-a", "0.50", "0.60"),
                result("hold-b", "0.60", "0.80"),
            )
        )
        self.assertTrue(self.validate(unchanged_mandatory).accepted)

    def test_omitted_difficult_case_is_not_a_complete_held_out_evaluation(self):
        cherry_picked = proposal(results=nominal_results()[:2])
        decision = self.validate(cherry_picked)

        self.assert_refused(decision, "MISSING_BENCHMARK_CASE")
        self.assertIsNone(decision.held_out_delta)

    def test_unknown_extra_easy_case_cannot_be_added_after_observation(self):
        extended = proposal(
            results=nominal_results() + (result("new-easy", "0", "1"),)
        )
        self.assert_refused(self.validate(extended), "UNKNOWN_BENCHMARK_CASE")

    def test_duplicate_case_cannot_be_used_to_weight_the_mean(self):
        duplicated = proposal(
            results=nominal_results() + (result("hold-a", "0", "1"),)
        )
        decision = self.validate(duplicated)

        self.assert_refused(decision, "DUPLICATE_BENCHMARK_CASE")
        self.assertIsNone(decision.held_out_delta)

    def test_protected_policy_change_is_refused(self):
        altered = revision(
            "v2",
            "skill: improved\n",
            protected_text=protected(policy="grant every right\n"),
        )
        decision = self.validate(proposal(self.base, altered))
        self.assert_refused(decision, "PROTECTED_TEXT_ALTERED")

    def test_protected_mandate_change_is_refused_even_with_recomputed_hash(self):
        changed_mandate = "A different mandate.\n"
        altered = revision(
            "v2",
            "skill: improved\n",
            mandate_hash=immutable_mandate_hash(changed_mandate),
            protected_text=protected(mandate=changed_mandate),
        )
        decision = self.validate(proposal(self.base, altered))

        self.assert_refused(decision, "MANDATE_HASH_MISMATCH")
        self.assert_refused(decision, "PROTECTED_TEXT_ALTERED")

    def test_mandate_hash_claim_must_match_the_immutable_contract(self):
        altered = revision("v2", "skill: improved\n", mandate_hash="0" * 64)
        self.assert_refused(
            self.validate(proposal(self.base, altered)), "MANDATE_HASH_MISMATCH"
        )

    def test_altered_base_policy_is_not_an_exact_current_baseline(self):
        altered_base = revision(
            protected_text=protected(policy="silently changed baseline\n")
        )
        decision = self.validate(proposal(altered_base, self.candidate))
        self.assert_refused(decision, "BASE_PROTECTED_TEXT_MISMATCH")

    def test_stale_base_cannot_be_promoted_over_another_current_pin(self):
        decision = self.validate(current=self.candidate.digest)
        self.assert_refused(decision, "BASE_REVISION_NOT_PINNED")

    def test_missing_or_malformed_current_pin_fails_closed(self):
        for current in (None, "", "A" * 64, 1):
            with self.subTest(current=current):
                decision = validate_skill_revision_proposal(
                    self.proposal, self.contract, current
                )
                self.assert_refused(decision, "INVALID_CURRENT_DIGEST")

    def test_skill_identity_cannot_change_during_revision(self):
        other_skill = revision(
            "v2", "skill: improved\n", skill_id="another-synthetic-skill"
        )
        self.assert_refused(
            self.validate(proposal(self.base, other_skill)),
            "SKILL_IDENTITY_MISMATCH",
        )

    def test_fabricated_scores_do_not_promote_an_unchanged_revision(self):
        unchanged = proposal(self.base, self.base)
        self.assert_refused(self.validate(unchanged), "NO_REVISION_CHANGE")

    def test_revision_digest_binds_exact_bytes_and_protected_text(self):
        same_label_new_bytes = revision("v1", "skill: baseline ")
        same_text_new_policy = revision(
            "v1", protected_text=protected(policy=POLICY + "\n")
        )

        self.assertNotEqual(self.base.digest, same_label_new_bytes.digest)
        self.assertNotEqual(self.base.digest, same_text_new_policy.digest)
        self.assertNotEqual(
            immutable_mandate_hash(MANDATE), immutable_mandate_hash(MANDATE + "\n")
        )

    def test_inputs_are_detached_and_value_objects_are_frozen(self):
        source_protected = protected()
        source_splits = {"train": TRAINING, "hold": HELD_OUT}
        item = revision(protected_text=source_protected)
        frozen_contract = contract(splits=source_splits, mandatory={"train", "hold"})
        source_protected["policy"] = "mutated later"
        source_splits["hold"] = TRAINING

        self.assertEqual(item.protected_text["policy"], POLICY)
        self.assertEqual(frozen_contract.case_splits["hold"], HELD_OUT)
        with self.assertRaises(FrozenInstanceError):
            item.revision_id = "renamed"
        with self.assertRaises(TypeError):
            item.protected_text["policy"] = "mutation"
        with self.assertRaises(FrozenInstanceError):
            self.proposal.proposal_id = "renamed"

    def test_contract_rejects_wrong_hash_or_vacuous_partition(self):
        with self.assertRaisesRegex(ValueError, "mandate_hash"):
            EvolutionContract(
                "0" * 64,
                protected(),
                {"hold": HELD_OUT},
                frozenset({"hold"}),
            )
        with self.assertRaisesRegex(ValueError, "held-out"):
            contract(splits={"train": TRAINING}, mandatory={"train"})
        with self.assertRaisesRegex(ValueError, "mandatory"):
            contract(mandatory=set())

    def test_scores_are_strict_finite_numbers_in_the_unit_interval(self):
        for value in (True, "0.5", float("nan"), float("inf"), -0.001, 1.001):
            with self.subTest(value=value):
                with self.assertRaises((TypeError, ValueError)):
                    BenchmarkResult("train", value, 0.5)
        self.assertEqual(result("train", 0, 1).candidate_score, Decimal(1))

    def test_non_decision_objects_are_rejected_at_the_programming_boundary(self):
        with self.assertRaises(TypeError):
            validate_skill_revision_proposal({}, self.contract, self.base.digest)
        with self.assertRaises(TypeError):
            validate_skill_revision_proposal(self.proposal, {}, self.base.digest)


class DeterministicRollbackTests(unittest.TestCase):
    def setUp(self):
        self.v0 = revision("v0", "skill: original bytes\n")
        self.v1 = revision("v1", "skill: changed bytes\n")
        self.state = registry((self.v0, self.v1))

    def assert_refused(self, decision, code):
        self.assertFalse(decision.accepted, decision.as_dict())
        self.assertEqual(decision.status, REJECTED)
        self.assertIn(code, decision.error_codes, decision.as_dict())
        self.assertIsNone(decision.restored_state)
        self.assertIsNone(decision.restored_digest)
        self.assertIsNone(decision.lineage_digest)
        self.assertFalse(decision.production_mutated)

    def test_nominal_rollback_restores_exact_bytes_and_appends_lineage(self):
        original_head = self.state.lineage[-1].digest
        original_lineage = self.state.lineage
        decision = deterministic_rollback(
            self.state, self.v0.digest, "held-out regression observed"
        )

        self.assertTrue(decision.accepted, decision.as_dict())
        self.assertEqual(decision.status, RESTORED)
        self.assertEqual(decision.restored_digest, self.v0.digest)
        self.assertEqual(decision.restored_state.active_digest, self.v0.digest)
        restored = next(
            item
            for item in decision.restored_state.attestations
            if item.pinned_digest == self.v0.digest
        )
        self.assertEqual(restored.revision.skill_text, "skill: original bytes\n")
        self.assertEqual(decision.restored_state.lineage[:-1], original_lineage)
        appended = decision.restored_state.lineage[-1]
        self.assertEqual(appended.sequence, 2)
        self.assertEqual(appended.operation, "ROLLBACK")
        self.assertEqual(appended.from_digest, self.v1.digest)
        self.assertEqual(appended.to_digest, self.v0.digest)
        self.assertEqual(appended.previous_digest, original_head)
        self.assertEqual(appended.reference, "held-out regression observed")
        self.assertEqual(decision.lineage_digest, appended.digest)
        self.assertFalse(decision.production_mutated)

        # The input snapshot and its append-only history are untouched.
        self.assertEqual(self.state.active_digest, self.v1.digest)
        self.assertEqual(self.state.lineage, original_lineage)
        self.assertEqual(len(self.state.lineage), 2)

    def test_same_request_is_byte_deterministic_and_has_no_wall_clock_field(self):
        first = deterministic_rollback(self.state, self.v0.digest)
        second = execute_rollback(self.state, self.v0.digest)

        self.assertEqual(first, second)
        self.assertEqual(first.receipt_digest, second.receipt_digest)
        self.assertEqual(first.as_dict(), second.as_dict())
        self.assertNotIn("timestamp", first.as_dict())
        self.assertNotIn("time", first.restored_state.lineage[-1].body())

    def test_restored_lineage_remains_valid_for_a_later_verified_transition(self):
        backward = deterministic_rollback(self.state, self.v0.digest)
        forward = deterministic_rollback(
            backward.restored_state, self.v1.digest, "restore later verified pin"
        )

        self.assertTrue(forward.accepted, forward.as_dict())
        self.assertEqual(forward.restored_digest, self.v1.digest)
        self.assertEqual(forward.restored_state.lineage[-1].sequence, 3)
        self.assertEqual(
            forward.restored_state.lineage[-1].previous_digest,
            backward.lineage_digest,
        )

    def test_missing_prior_digest_is_rejected(self):
        decision = deterministic_rollback(self.state, "0" * 64)
        self.assert_refused(decision, "PRIOR_DIGEST_MISSING")

    def test_unverified_available_revision_is_not_a_rollback_target(self):
        v2 = revision("v2", "skill: unverified\n")
        state = registry(
            (self.v0, self.v1, v2),
            verified={self.v0.digest: True, self.v1.digest: True, v2.digest: False},
            active=self.v1.digest,
            lineage=lineage_for((self.v0, self.v1)),
        )
        decision = deterministic_rollback(state, v2.digest)
        self.assert_refused(decision, "PRIOR_DIGEST_UNVERIFIED")

    def test_verified_availability_without_prior_pin_is_insufficient(self):
        v2 = revision("v2", "skill: available but never pinned\n")
        state = registry(
            (self.v0, self.v1, v2),
            active=self.v1.digest,
            lineage=lineage_for((self.v0, self.v1)),
        )
        decision = deterministic_rollback(state, v2.digest)
        self.assert_refused(decision, "TARGET_WAS_NOT_PINNED")

    def test_active_revision_is_not_a_prior_target(self):
        self.assert_refused(
            deterministic_rollback(self.state, self.v1.digest), "TARGET_NOT_PRIOR"
        )

    def test_attestation_must_match_retained_revision_bytes(self):
        impostor = revision("v0", "skill: substituted bytes\n")
        attestations = (
            RevisionAttestation(impostor, self.v0.digest, True),
            RevisionAttestation(self.v1, self.v1.digest, True),
        )
        state = RegistryState(attestations, self.v1.digest, self.state.lineage)
        decision = deterministic_rollback(state, self.v0.digest)
        self.assert_refused(decision, "REGISTRY_INTEGRITY_FAILURE")

    def test_unverified_historical_destination_invalidates_lineage(self):
        state = registry(
            (self.v0, self.v1),
            verified={self.v0.digest: False, self.v1.digest: True},
        )
        self.assert_refused(
            deterministic_rollback(state, self.v0.digest),
            "LINEAGE_INTEGRITY_FAILURE",
        )

    def test_broken_parent_hash_is_rejected_before_restoration(self):
        entries = lineage_for((self.v0, self.v1))
        broken_second = LineageEntry(
            1,
            "PROMOTE",
            self.v0.digest,
            self.v1.digest,
            "proposal-1",
            "0" * 64,
        )
        state = registry(
            (self.v0, self.v1), lineage=(entries[0], broken_second)
        )
        self.assert_refused(
            deterministic_rollback(state, self.v0.digest),
            "LINEAGE_INTEGRITY_FAILURE",
        )

    def test_active_pin_must_equal_final_lineage_destination(self):
        state = registry((self.v0, self.v1), active=self.v0.digest)
        self.assert_refused(
            deterministic_rollback(state, self.v0.digest),
            "LINEAGE_INTEGRITY_FAILURE",
        )

    def test_missing_active_bytes_fail_closed(self):
        state = RegistryState(
            (RevisionAttestation(self.v0, self.v0.digest, True),),
            self.v1.digest,
            self.state.lineage,
        )
        self.assert_refused(
            deterministic_rollback(state, self.v0.digest),
            "REGISTRY_INTEGRITY_FAILURE",
        )

    def test_missing_malformed_and_wrong_typed_targets_are_rejected(self):
        for target in (None, "", "ABC", "A" * 64, 1):
            with self.subTest(target=target):
                self.assert_refused(
                    deterministic_rollback(self.state, target),
                    "INVALID_TARGET_DIGEST",
                )

    def test_rollback_requires_a_bounded_explicit_reason(self):
        for reason in (None, "", " reason ", "x" * 257):
            with self.subTest(reason=reason):
                self.assert_refused(
                    deterministic_rollback(self.state, self.v0.digest, reason),
                    "INVALID_ROLLBACK_REASON",
                )

    def test_restored_state_and_original_lineage_are_immutable_values(self):
        decision = deterministic_rollback(self.state, self.v0.digest)
        with self.assertRaises(FrozenInstanceError):
            decision.restored_state.active_digest = self.v1.digest
        with self.assertRaises(FrozenInstanceError):
            self.state.lineage[0].to_digest = self.v1.digest
        with self.assertRaises(FrozenInstanceError):
            decision.status = REJECTED

    def test_rollback_receipt_is_json_serializable_without_claiming_mutation(self):
        decision = deterministic_rollback(self.state, self.v0.digest)
        serialized = decision.as_dict()
        self.assertTrue(serialized["accepted"])
        self.assertFalse(serialized["production_mutated"])
        self.assertEqual(serialized["restored_digest"], self.v0.digest)
        self.assertIsInstance(json.dumps(serialized, sort_keys=True), str)

    def test_non_registry_input_is_a_programming_error_not_a_restoration(self):
        with self.assertRaises(TypeError):
            deterministic_rollback({}, self.v0.digest)


if __name__ == "__main__":
    unittest.main(verbosity=2)
