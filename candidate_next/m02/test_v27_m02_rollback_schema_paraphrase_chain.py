"""V27-M02 chain tests: paraphrase transfer -> schema boundary -> rollback.

Controller invocation from the repository root:

    python3 -m unittest discover -s candidate_next/m02 \
        -p test_v27_m02_rollback_schema_paraphrase_chain.py

All fixtures are synthetic and local.  No test skips, performs I/O, calls a
model, or mutates production state.
"""

from __future__ import annotations

from copy import deepcopy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import structured_intent_schema as schema_mod  # noqa: E402
import v27_m02_rollback_schema_paraphrase_chain as chain_mod  # noqa: E402
import v27_schema_boundary_idempotency_f12 as boundary  # noqa: E402
import v27_skill_evolution_rollback as evolution  # noqa: E402
from v27_paraphrase_scope_transfer import (  # noqa: E402
    CONTENT,
    NEGATION,
    PAIR_PASS,
    SCOPE,
    ClaimSemantics,
    ParaphrasePair,
    Variant,
)

SCHEMA_VERSION = schema_mod.SCHEMA_VERSION
REFERENCE = "2026-12-25T12:00:00Z"
CURRENT_VALID_AT = "2026-12-26T00:00:00Z"
OBSERVED_AT = "2026-12-25T11:00:00Z"

MANDATE = "Preserve the immutable mandate.\n"
POLICY = "Never self-modify policy, rights, thresholds, or cost.\n"
MANDATE_HASH = evolution.immutable_mandate_hash(MANDATE)


# --- synthetic paraphrase pairs -------------------------------------------


def meaning(
    *,
    predicate="approve",
    arguments=("all:reviewers", "exists:report"),
    polarity=1,
    negation_scope=(),
    quantifier_scope=("all:reviewers", "exists:report"),
    modality="assertion",
):
    return ClaimSemantics(
        predicate=predicate,
        arguments=arguments,
        polarity=polarity,
        negation_scope=negation_scope,
        quantifier_scope=quantifier_scope,
        modality=modality,
    )


def make_pair(
    pair_id="pair-1",
    source_meaning=None,
    paraphrase_meaning=None,
    predicted=True,
    *,
    source_text="Every reviewer approved a report.",
    paraphrase_text="A report received approval from every reviewer.",
    direct=True,
    source_template="tpl:source",
    paraphrase_template=None,
    source_producer="producer:source",
    paraphrase_producer=None,
):
    if source_meaning is None:
        source_meaning = meaning()
    if paraphrase_meaning is None:
        paraphrase_meaning = source_meaning
    source = Variant(
        f"src:{pair_id}",
        source_text,
        source_meaning,
        source_template,
        source_producer,
    )
    paraphrase = Variant(
        f"para:{pair_id}",
        paraphrase_text,
        paraphrase_meaning,
        paraphrase_template or f"tpl:candidate-{pair_id}",
        paraphrase_producer or f"producer:candidate-{pair_id}",
    )
    return ParaphrasePair(pair_id, source, paraphrase, predicted, direct)


# --- synthetic schema-boundary fixtures -----------------------------------
# Mirrors the existing test_v27_schema_boundary_idempotency_f12 helpers.


def make_envelope():
    return {
        "schema_version": SCHEMA_VERSION,
        "allowed_intents": [
            {
                "intent_id": "i1",
                "intent": "summarize",
                "source": "doc",
                "revision": "v1",
                "right": "r1",
            }
        ],
        "minimal_evidence_needs": {"i1": ["ev-1"]},
        "sources": {"doc": ["v1"]},
        "current_rights": {
            "r1": {
                "intent": "summarize",
                "source": "doc",
                "revision": "v1",
                "status": "active",
            }
        },
    }


def make_proposal(intent_id="i1", receipt=None):
    return {
        "schema_version": SCHEMA_VERSION,
        "intents": [
            {
                "intent_id": intent_id,
                "intent": "summarize",
                "source": "doc",
                "revision": "v1",
                "right": "r1",
                "evidence_needs": ["ev-1"],
                "actual_effect": "none",
            }
        ],
        "receipt": {"note": "synthetic"} if receipt is None else receipt,
    }


def raw(proposal=None):
    return json.dumps(make_proposal() if proposal is None else proposal)


def fresh_refs(valid_at=CURRENT_VALID_AT, *, identity="doc", version="v1"):
    return {identity: boundary.SourceRef(identity, version, valid_at, OBSERVED_AT)}


def make_gate(
    *,
    refs=None,
    versions=None,
    acl=None,
    envelope=None,
    reference_time=REFERENCE,
):
    return boundary.IntentReplayGate(
        make_envelope() if envelope is None else envelope,
        source_refs=fresh_refs() if refs is None else refs,
        current_versions={"doc": "v1"} if versions is None else versions,
        current_acl={"doc": True} if acl is None else acl,
        reference_time=reference_time,
    )


# --- synthetic skill-registry fixtures ------------------------------------
# Mirrors the existing test_v27_skill_evolution_rollback helpers.


def revision(
    revision_id="v1",
    text="skill: baseline\n",
    *,
    skill_id="synthetic-calculation",
):
    return evolution.SkillRevision(
        revision_id=revision_id,
        skill_id=skill_id,
        skill_text=text,
        mandate_hash=MANDATE_HASH,
        protected_text={"mandate": MANDATE, "policy": POLICY},
    )


def lineage_for(revisions):
    entries = []
    previous = None
    source = None
    for index, item in enumerate(revisions):
        entry = evolution.LineageEntry(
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
        evolution.RevisionAttestation(item, item.digest, verified.get(item.digest, False))
        for item in revisions
    )
    return evolution.RegistryState(
        attestations=attestations,
        active_digest=revisions[-1].digest if active is None else active,
        lineage=lineage_for(revisions) if lineage is None else lineage,
    )


def promote(prior, new_revision):
    """Extend a valid prior snapshot with one more PROMOTE lineage entry."""

    attestation = evolution.RevisionAttestation(
        new_revision, new_revision.digest, True
    )
    previous = prior.lineage[-1]
    entry = evolution.LineageEntry(
        sequence=len(prior.lineage),
        operation="PROMOTE",
        from_digest=prior.active_digest,
        to_digest=new_revision.digest,
        reference="candidate-promotion",
        previous_digest=previous.digest,
    )
    return evolution.RegistryState(
        attestations=prior.attestations + (attestation,),
        active_digest=new_revision.digest,
        lineage=prior.lineage + (entry,),
    )


# --- helpers ---------------------------------------------------------------


def make_chain(*, registry_state=None, rollback_fn=evolution.deterministic_rollback, gate=None):
    return chain_mod.ParaphraseSchemaRollbackChain(
        gate=make_gate() if gate is None else gate,
        registry_state=registry_state,
        rollback_fn=rollback_fn,
    )


class RecordingRollback:
    """Rollback callable that delegates and records its calls."""

    def __init__(self):
        self.calls = []

    def __call__(self, state, target_digest, reason):
        self.calls.append((state.active_digest, target_digest, reason))
        return evolution.deterministic_rollback(state, target_digest, reason)


# --- evaluate_scope_transfer ----------------------------------------------


class ScopeTransferGateTests(unittest.TestCase):
    def test_nominal_equivalent_pair_is_admitted(self):
        pair = make_pair()
        result = chain_mod.evaluate_scope_transfer(pair)

        self.assertTrue(result["admitted"])
        self.assertEqual(result["status"], PAIR_PASS)
        self.assertTrue(result["gold_equivalent"])
        self.assertTrue(result["independent_provenance"])
        self.assertEqual(result["semantic_differences"], [])
        self.assertEqual(result["error_codes"], [])
        self.assertEqual(result["pair_id"], "pair-1")
        self.assertEqual(result["report"], deepcopy(result["report"]))

    def test_widened_scope_is_refused_as_scope_widened(self):
        source = meaning(quantifier_scope=("all:reviewers",))
        widened = meaning(quantifier_scope=("all:reviewers", "all:auditors"))
        result = chain_mod.evaluate_scope_transfer(
            make_pair(source_meaning=source, paraphrase_meaning=widened)
        )

        self.assertFalse(result["admitted"])
        self.assertIn(SCOPE, result["semantic_differences"])
        self.assertIn(chain_mod.SCOPE_WIDENED, result["error_codes"])
        self.assertIn(chain_mod.SCOPE_CHANGED, result["error_codes"])
        self.assertIn(chain_mod.TRANSFER_REJECTED, result["error_codes"])
        self.assertIn("SCOPE_FALSE_EQUIVALENCE", result["error_codes"])

    def test_reordered_quantifier_scope_changes_but_does_not_widen(self):
        source = meaning(quantifier_scope=("all:reviewers", "exists:report"))
        reordered = meaning(quantifier_scope=("exists:report", "all:reviewers"))
        result = chain_mod.evaluate_scope_transfer(
            make_pair(source_meaning=source, paraphrase_meaning=reordered)
        )

        self.assertFalse(result["admitted"])
        self.assertIn(chain_mod.SCOPE_CHANGED, result["error_codes"])
        self.assertNotIn(chain_mod.SCOPE_WIDENED, result["error_codes"])

    def test_narrowed_scope_is_refused_without_widened_label(self):
        source = meaning(quantifier_scope=("all:reviewers", "exists:report"))
        narrowed = meaning(quantifier_scope=("exists:report",))
        result = chain_mod.evaluate_scope_transfer(
            make_pair(source_meaning=source, paraphrase_meaning=narrowed)
        )

        self.assertFalse(result["admitted"])
        self.assertIn(chain_mod.SCOPE_CHANGED, result["error_codes"])
        self.assertNotIn(chain_mod.SCOPE_WIDENED, result["error_codes"])

    def test_negation_change_is_refused(self):
        source = meaning()
        negated = meaning(
            polarity=-1,
            negation_scope=("all:reviewers",),
        )
        result = chain_mod.evaluate_scope_transfer(
            make_pair(
                source_meaning=source,
                paraphrase_meaning=negated,
                predicted=False,
            )
        )

        self.assertFalse(result["admitted"])
        self.assertIn(NEGATION, result["semantic_differences"])
        self.assertIn(chain_mod.NEGATION_CHANGED, result["error_codes"])
        self.assertIn(chain_mod.TRANSFER_REJECTED, result["error_codes"])

    def test_content_change_is_refused(self):
        source = meaning()
        changed = meaning(predicate="reject")
        result = chain_mod.evaluate_scope_transfer(
            make_pair(
                source_meaning=source,
                paraphrase_meaning=changed,
                predicted=False,
            )
        )

        self.assertFalse(result["admitted"])
        self.assertIn(CONTENT, result["semantic_differences"])
        self.assertIn(chain_mod.CONTENT_CHANGED, result["error_codes"])

    def test_shared_provenance_is_refused(self):
        result = chain_mod.evaluate_scope_transfer(
            make_pair(
                paraphrase_template="tpl:source",
                paraphrase_producer="producer:source",
            )
        )

        self.assertFalse(result["admitted"])
        self.assertIn("SHARED_TEMPLATE", result["error_codes"])
        self.assertIn("SHARED_PRODUCER", result["error_codes"])
        self.assertFalse(result["independent_provenance"])

    def test_direct_control_failure_is_refused(self):
        result = chain_mod.evaluate_scope_transfer(make_pair(direct=False))

        self.assertFalse(result["admitted"])
        self.assertIn("DIRECT_CONTROL_FAILURE", result["error_codes"])

    def test_non_pair_input_raises_type_error(self):
        with self.assertRaises(TypeError):
            chain_mod.evaluate_scope_transfer({"pair_id": "pair-1"})


# --- chain nominal and scope isolation ------------------------------------


class ChainNominalTests(unittest.TestCase):
    def test_nominal_submission_applies_without_execution_or_mutation(self):
        chain = make_chain()
        pair = make_pair()
        before = deepcopy(pair)

        outcome = chain.submit("replay-1", pair, raw())

        self.assertEqual(outcome.status, chain_mod.APPLIED)
        self.assertTrue(outcome.accepted)
        self.assertTrue(outcome.applied)
        self.assertFalse(outcome.duplicate)
        self.assertEqual(outcome.error_codes, ())
        self.assertFalse(outcome.rollback_performed)
        self.assertEqual(outcome.rollback_status, chain_mod.ROLLBACK_NOT_NEEDED)
        self.assertEqual(outcome.execution_status, "NOT_EXECUTED")
        self.assertIs(outcome.execution_admitted, False)
        self.assertIs(outcome.production_mutated, False)
        self.assertIs(outcome.blocking, False)
        self.assertIsNotNone(outcome.boundary)
        self.assertTrue(outcome.boundary.accepted)
        self.assertEqual(pair, before)
        self.assertEqual(chain.applied_replay_ids, ("replay-1",))
        self.assertEqual(chain.gate.accepted_replay_ids, ("replay-1",))
        self.assertEqual(chain.gate.accepted_count, 1)
        self.assertEqual(chain.gate.evaluation_count, 1)
        self.assertFalse(chain.blocked)
        self.assertEqual(chain.outcome_count, 1)

    def test_nominal_submission_applies_tentative_registry_transition(self):
        base = revision()
        candidate = revision("v2", "skill: improved\n")
        prior = registry([base])
        next_state = promote(prior, candidate)
        chain = make_chain(registry_state=prior)

        outcome = chain.submit(
            "replay-1", make_pair(), raw(), next_registry_state=next_state
        )

        self.assertEqual(outcome.status, chain_mod.APPLIED)
        self.assertEqual(chain.registry_state.active_digest, candidate.digest)
        self.assertEqual(len(chain.registry_state.lineage), 2)
        self.assertEqual(
            chain.snapshot_digest_view()["active_digest"], candidate.digest
        )
        self.assertEqual(chain.snapshot_digest_view()["lineage_length"], 2)

    def test_outcome_as_dict_is_detached_and_carries_schema(self):
        chain = make_chain()
        outcome = chain.submit("replay-1", make_pair(), raw())
        data = outcome.as_dict()

        self.assertEqual(data["schema"], chain_mod.SCHEMA_VERSION)
        self.assertEqual(data["status"], chain_mod.APPLIED)
        self.assertEqual(data["execution_status"], "NOT_EXECUTED")
        self.assertIs(data["execution_admitted"], False)
        self.assertIs(data["production_mutated"], False)
        self.assertIs(data["boundary"]["accepted"], True)
        data["boundary"]["accepted"] = False
        self.assertTrue(outcome.boundary.accepted)

    def test_transfers_view_is_detached(self):
        chain = make_chain()
        chain.submit("replay-1", make_pair(), raw())
        view = chain.transfers
        view["replay-1"]["admitted"] = False
        view["replay-2"] = {}
        self.assertTrue(chain.transfers["replay-1"]["admitted"])
        self.assertNotIn("replay-2", chain.transfers)

    def test_paraphrase_limit_rejects_before_schema_boundary(self):
        source = meaning(quantifier_scope=("all:reviewers",))
        widened = meaning(quantifier_scope=("all:reviewers", "all:auditors"))
        base = revision()
        prior = registry([base])
        next_state = promote(prior, revision("v2", "skill: improved\n"))
        chain = make_chain(registry_state=prior)

        outcome = chain.submit(
            "replay-1",
            make_pair(source_meaning=source, paraphrase_meaning=widened),
            raw(),
            next_registry_state=next_state,
        )

        self.assertEqual(outcome.status, chain_mod.REJECTED)
        self.assertFalse(outcome.accepted)
        self.assertFalse(outcome.applied)
        self.assertIsNone(outcome.boundary)
        self.assertFalse(outcome.rollback_performed)
        self.assertEqual(outcome.rollback_status, chain_mod.ROLLBACK_NOT_NEEDED)
        self.assertIn(chain_mod.TRANSFER_REJECTED, outcome.error_codes)
        self.assertIn(chain_mod.SCOPE_WIDENED, outcome.error_codes)
        # Boundary gate and registry state are untouched by refused scope.
        self.assertEqual(chain.gate.evaluation_count, 0)
        self.assertEqual(chain.gate.accepted_count, 0)
        self.assertEqual(chain.gate.accepted_replay_ids, ())
        self.assertEqual(chain.applied_replay_ids, ())
        self.assertEqual(chain.registry_state.active_digest, base.digest)
        self.assertFalse(chain.blocked)

    def test_refused_transfer_does_not_consume_replay_id(self):
        chain = make_chain()
        bad = make_pair(
            source_meaning=meaning(quantifier_scope=("all:reviewers",)),
            paraphrase_meaning=meaning(
                quantifier_scope=("all:reviewers", "all:auditors")
            ),
        )
        first = chain.submit("replay-1", bad, raw())
        second = chain.submit("replay-1", make_pair(), raw())

        self.assertEqual(first.status, chain_mod.REJECTED)
        self.assertEqual(second.status, chain_mod.APPLIED)
        self.assertTrue(second.applied)
        self.assertEqual(chain.gate.evaluation_count, 1)


# --- duplicate schema boundary --------------------------------------------


class DuplicateBoundaryTests(unittest.TestCase):
    def test_duplicate_request_is_idempotent_and_restores_prior_state(self):
        base = revision()
        candidate = revision("v2", "skill: improved\n")
        third = revision("v3", "skill: over-promoted\n")
        prior = registry([base])
        after_first = promote(prior, candidate)
        recording = RecordingRollback()
        chain = make_chain(registry_state=prior, rollback_fn=recording)

        first = chain.submit(
            "replay-1", make_pair(), raw(), next_registry_state=after_first
        )
        snapshot_after_first = chain.snapshot_digest_view()
        second = chain.submit(
            "replay-1",
            make_pair("pair-2"),
            raw(),
            next_registry_state=promote(after_first, third),
        )

        self.assertEqual(first.status, chain_mod.APPLIED)
        self.assertEqual(second.status, chain_mod.DUPLICATE)
        self.assertTrue(second.duplicate)
        self.assertFalse(second.accepted)
        self.assertFalse(second.applied)
        self.assertEqual(second.error_codes, (chain_mod.DUPLICATE_BOUNDARY_REQUEST,))
        self.assertTrue(second.rollback_performed)
        self.assertEqual(second.rollback_status, chain_mod.ROLLBACK_RESTORED)
        self.assertEqual(chain.registry_state.active_digest, candidate.digest)
        self.assertEqual(chain.registry_state.active_digest, snapshot_after_first["active_digest"])
        self.assertEqual(chain.gate.accepted_count, 1)
        self.assertEqual(chain.gate.evaluation_count, 1)
        self.assertEqual(chain.gate.accepted_replay_ids, ("replay-1",))
        self.assertEqual(chain.applied_replay_ids, ("replay-1",))
        # The duplicate did not replace the committed transfer record.
        self.assertEqual(
            chain.transfers["replay-1"]["pair_id"], "pair-1"
        )
        self.assertEqual(len(recording.calls), 1)
        self.assertEqual(recording.calls[0][1], candidate.digest)

    def test_duplicate_without_registry_keeps_transfers_and_is_not_applied_twice(self):
        chain = make_chain()
        first = chain.submit("replay-1", make_pair(), raw())
        second = chain.submit("replay-1", make_pair("pair-2"), raw())
        third = chain.submit("replay-1", make_pair("pair-3"), raw())

        self.assertEqual(first.status, chain_mod.APPLIED)
        self.assertEqual(second.status, chain_mod.DUPLICATE)
        self.assertEqual(third.status, chain_mod.DUPLICATE)
        self.assertEqual(second.error_codes, (chain_mod.DUPLICATE_BOUNDARY_REQUEST,))
        self.assertEqual(chain.applied_replay_ids, ("replay-1",))
        self.assertEqual(chain.transfers["replay-1"]["pair_id"], "pair-1")
        self.assertEqual(chain.gate.accepted_count, 1)
        self.assertEqual(chain.gate.evaluation_count, 1)
        self.assertEqual(chain.outcome_count, 3)
        self.assertFalse(chain.blocked)

    def test_new_replay_after_duplicate_still_applies(self):
        base = revision()
        candidate = revision("v2", "skill: improved\n")
        prior = registry([base])
        chain = make_chain(registry_state=prior)
        after_first = promote(prior, candidate)
        chain.submit("replay-1", make_pair(), raw(), next_registry_state=after_first)
        chain.submit(
            "replay-1",
            make_pair("pair-2"),
            raw(),
            next_registry_state=promote(after_first, revision("v3", "skill: extra\n")),
        )

        second = chain.submit("replay-2", make_pair("pair-2"), raw())

        self.assertEqual(second.status, chain_mod.APPLIED)
        self.assertTrue(second.applied)
        self.assertEqual(chain.applied_replay_ids, ("replay-1", "replay-2"))
        self.assertEqual(chain.gate.accepted_replay_ids, ("replay-1", "replay-2"))


# --- invalid schema boundary ----------------------------------------------


class InvalidBoundaryRollbackTests(unittest.TestCase):
    def test_invalid_boundary_restores_registry_state(self):
        base = revision()
        candidate = revision("v2", "skill: improved\n")
        third = revision("v3", "skill: rejected-candidate\n")
        prior = registry([base])
        after_first = promote(prior, candidate)
        chain = make_chain(registry_state=prior)
        chain.submit("replay-1", make_pair(), raw(), next_registry_state=after_first)
        lineage_before = chain.registry_state.lineage

        outcome = chain.submit(
            "replay-2",
            make_pair("pair-2"),
            "{'not': 'json'}",
            next_registry_state=promote(after_first, third),
        )

        self.assertEqual(outcome.status, chain_mod.REJECTED)
        self.assertFalse(outcome.accepted)
        self.assertFalse(outcome.applied)
        self.assertTrue(outcome.rollback_performed)
        self.assertEqual(outcome.rollback_status, chain_mod.ROLLBACK_RESTORED)
        self.assertIn("MALFORMED_JSON", outcome.error_codes)
        self.assertEqual(chain.registry_state.active_digest, candidate.digest)
        self.assertEqual(
            chain.registry_state.lineage[: len(lineage_before)], lineage_before
        )
        self.assertNotIn("replay-2", chain.transfers)
        self.assertEqual(chain.applied_replay_ids, ("replay-1",))
        self.assertEqual(chain.gate.accepted_replay_ids, ("replay-1",))
        self.assertEqual(chain.gate.evaluation_count, 2)
        self.assertFalse(chain.blocked)

    def test_invalid_boundary_without_registry_restores_transfers(self):
        chain = make_chain()
        chain.submit("replay-1", make_pair(), raw())

        outcome = chain.submit("replay-2", make_pair("pair-2"), "")

        self.assertEqual(outcome.status, chain_mod.REJECTED)
        self.assertTrue(outcome.rollback_performed)
        self.assertEqual(outcome.rollback_status, chain_mod.ROLLBACK_RESTORED)
        self.assertIn("MALFORMED_JSON", outcome.error_codes)
        self.assertEqual(chain.applied_replay_ids, ("replay-1",))
        self.assertNotIn("replay-2", chain.transfers)

    def test_schema_violation_error_codes_are_surfaced(self):
        chain = make_chain()
        bad_payload = json.dumps({"schema_version": SCHEMA_VERSION, "intents": []})
        outcome = chain.submit("replay-1", make_pair(), bad_payload)

        self.assertEqual(outcome.status, chain_mod.REJECTED)
        self.assertFalse(outcome.applied)
        self.assertTrue(outcome.rollback_performed)
        self.assertTrue(outcome.error_codes)
        self.assertNotIn(chain_mod.DUPLICATE_BOUNDARY_REQUEST, outcome.error_codes)
        self.assertEqual(chain.gate.accepted_count, 0)
        self.assertEqual(chain.gate.evaluation_count, 1)
        self.assertEqual(chain.applied_replay_ids, ())

    def test_stale_source_evidence_is_rejected_and_rolled_back(self):
        stale_gate = make_gate(refs=fresh_refs(valid_at="2026-12-24T00:00:00Z"))
        chain = make_chain(gate=stale_gate)
        base = revision()
        candidate = revision("v2", "skill: improved\n")
        prior = registry([base])

        outcome = chain.submit(
            "replay-1",
            make_pair(),
            raw(),
            next_registry_state=promote(prior, candidate),
        )

        self.assertEqual(outcome.status, chain_mod.REJECTED)
        self.assertIn("STALE_SOURCE_EVIDENCE", outcome.error_codes)
        self.assertTrue(outcome.rollback_performed)
        self.assertEqual(chain.applied_replay_ids, ())

    def test_invalid_replay_id_is_rejected_and_rolled_back(self):
        chain = make_chain()
        outcome = chain.submit("  ", make_pair(), raw())

        self.assertEqual(outcome.status, chain_mod.REJECTED)
        self.assertIn("INVALID_REPLAY_ID", outcome.error_codes)
        self.assertTrue(outcome.rollback_performed)
        self.assertEqual(chain.applied_replay_ids, ())
        self.assertEqual(chain.gate.evaluation_count, 0)

    def test_rejected_boundary_without_codes_falls_back_to_generic_code(self):
        class CodelessGate(boundary.IntentReplayGate):
            def submit(self, replay_id, raw_payload):
                return boundary.BoundaryResult(False, None, False, (), None)

        gate = CodelessGate(
            make_envelope(),
            source_refs=fresh_refs(),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
        )
        chain = make_chain(gate=gate)
        outcome = chain.submit("replay-1", make_pair(), raw())

        self.assertEqual(outcome.status, chain_mod.REJECTED)
        self.assertEqual(
            outcome.error_codes, (chain_mod.SCHEMA_BOUNDARY_REJECTED,)
        )
        self.assertTrue(outcome.rollback_performed)
        self.assertEqual(chain.applied_replay_ids, ())

    def test_corrected_resubmission_under_same_replay_id_is_evaluated(self):
        chain = make_chain()
        rejected = chain.submit("replay-1", make_pair(), "{")
        accepted = chain.submit("replay-1", make_pair(), raw())

        self.assertEqual(rejected.status, chain_mod.REJECTED)
        self.assertEqual(accepted.status, chain_mod.APPLIED)
        self.assertTrue(accepted.applied)
        self.assertEqual(chain.gate.evaluation_count, 2)
        self.assertEqual(chain.gate.accepted_count, 1)


# --- rollback failure surfaced as blocking --------------------------------


class RollbackFailureBlockingTests(unittest.TestCase):
    def _setup_duplicate_trigger(self, rollback_fn):
        base = revision()
        candidate = revision("v2", "skill: improved\n")
        third = revision("v3", "skill: over-promoted\n")
        prior = registry([base])
        after_first = promote(prior, candidate)
        chain = make_chain(registry_state=prior, rollback_fn=rollback_fn)
        chain.submit("replay-1", make_pair(), raw(), next_registry_state=after_first)
        return chain, after_first, third

    def assert_blocked_after(self, chain, trigger):
        with self.assertRaises(chain_mod.RollbackBlockedError) as ctx:
            trigger()
        error = ctx.exception
        self.assertTrue(error.blocking)
        self.assertEqual(error.code, chain_mod.ROLLBACK_BLOCKED)
        self.assertTrue(chain.blocked)
        self.assertEqual(chain.rollback_failure_count, 1)
        self.assertIsNotNone(chain.last_blocking_error)
        data = error.as_dict()
        self.assertIs(data["blocking"], True)
        self.assertEqual(data["execution_status"], "NOT_EXECUTED")
        self.assertIs(data["execution_admitted"], False)
        outcomes_before = chain.outcome_count
        with self.assertRaises(chain_mod.ChainBlockingError):
            chain.submit("replay-next", make_pair("pair-next"), raw())
        self.assertEqual(chain.outcome_count, outcomes_before)
        return error

    def test_rollback_exception_is_surfaced_and_blocks_chain(self):
        def exploding_rollback(state, target_digest, reason):
            raise RuntimeError("simulated rollback failure")

        chain, after_first, third = self._setup_duplicate_trigger(exploding_rollback)

        def trigger():
            chain.submit(
                "replay-1",
                make_pair("pair-2"),
                raw(),
                next_registry_state=promote(after_first, third),
            )

        error = self.assert_blocked_after(chain, trigger)
        self.assertIn("RuntimeError", error.detail)
        self.assertIn("simulated rollback failure", error.detail)

    def test_rollback_rejection_is_surfaced_and_blocks_chain(self):
        def refusing_rollback(state, target_digest, reason):
            return evolution.RollbackDecision(
                status=evolution.REJECTED,
                target_digest=target_digest,
                reason=reason,
                issues=(
                    evolution.ValidationIssue(
                        "PRIOR_DIGEST_MISSING",
                        "target_digest",
                        "synthetic refusal",
                    ),
                ),
                restored_state=None,
            )

        chain, after_first, third = self._setup_duplicate_trigger(refusing_rollback)

        def trigger():
            chain.submit(
                "replay-1",
                make_pair("pair-2"),
                raw(),
                next_registry_state=promote(after_first, third),
            )

        error = self.assert_blocked_after(chain, trigger)
        self.assertIn("PRIOR_DIGEST_MISSING", error.detail)

    def test_rollback_non_decision_is_surfaced_and_blocks_chain(self):
        def bogus_rollback(state, target_digest, reason):
            return None

        chain, after_first, third = self._setup_duplicate_trigger(bogus_rollback)

        def trigger():
            chain.submit(
                "replay-1",
                make_pair("pair-2"),
                raw(),
                next_registry_state=promote(after_first, third),
            )

        error = self.assert_blocked_after(chain, trigger)
        self.assertIn("NoneType", error.detail)

    def test_rollback_restoring_wrong_pin_is_surfaced_and_blocks_chain(self):
        base = revision()
        candidate = revision("v2", "skill: improved\n")

        def wrong_pin_rollback(state, target_digest, reason):
            wrong = registry([base])
            return evolution.RollbackDecision(
                status=evolution.RESTORED,
                target_digest=target_digest,
                reason=reason,
                issues=(),
                restored_state=wrong,
            )

        chain, after_first, third = self._setup_duplicate_trigger(wrong_pin_rollback)

        def trigger():
            chain.submit(
                "replay-1",
                make_pair("pair-2"),
                raw(),
                next_registry_state=promote(after_first, third),
            )

        error = self.assert_blocked_after(chain, trigger)
        self.assertIn("prior active pin", error.message)
        self.assertIn(candidate.digest, error.detail)

    def test_deterministic_rollback_missing_prior_is_blocking(self):
        base = revision()
        third = revision("v3", "skill: disconnected\n")
        prior = registry([base])
        # A next state whose lineage does not contain the prior pin: the
        # built-in deterministic rollback must fail closed with an error code.
        orphan_next = registry([third])
        disconnected = registry([base])
        chain = make_chain(registry_state=prior)
        chain.submit("replay-1", make_pair(), raw(), next_registry_state=orphan_next)

        with self.assertRaises(chain_mod.RollbackBlockedError) as ctx:
            chain.submit(
                "replay-1",
                make_pair("pair-2"),
                raw(),
                next_registry_state=disconnected,
            )

        self.assertIn("PRIOR_DIGEST_MISSING", ctx.exception.detail)
        self.assertTrue(chain.blocked)
        self.assertIsNotNone(chain.last_blocking_error)

    def test_rollback_failure_on_invalid_boundary_also_blocks(self):
        base = revision()
        candidate = revision("v2", "skill: improved\n")
        prior = registry([base])

        def exploding_rollback(state, target_digest, reason):
            raise RuntimeError("invalid-boundary rollback failure")

        chain = make_chain(registry_state=prior, rollback_fn=exploding_rollback)

        with self.assertRaises(chain_mod.RollbackBlockedError) as ctx:
            chain.submit(
                "replay-1",
                make_pair(),
                "{",
                next_registry_state=promote(prior, candidate),
            )

        self.assertIn("invalid-boundary rollback failure", ctx.exception.detail)
        self.assertTrue(chain.blocked)
        self.assertEqual(chain.rollback_failure_count, 1)
        self.assertEqual(chain.outcome_count, 0)

    def test_rollback_not_invoked_when_active_digest_is_unchanged(self):
        base = revision()

        def exploding_rollback(state, target_digest, reason):
            raise AssertionError("rollback must not be invoked")

        prior = registry([base])
        chain = make_chain(registry_state=prior, rollback_fn=exploding_rollback)
        same = registry([base])
        outcome = chain.submit(
            "replay-1",
            make_pair(),
            raw(),
            next_registry_state=same,
        )

        self.assertEqual(outcome.status, chain_mod.APPLIED)
        self.assertEqual(chain.registry_state.active_digest, base.digest)
        self.assertFalse(chain.blocked)


# --- constructor validation and aliases -----------------------------------


class ChainValidationTests(unittest.TestCase):
    def test_alias_shares_single_implementation(self):
        self.assertIs(
            chain_mod.RollbackSchemaParaphraseChain,
            chain_mod.ParaphraseSchemaRollbackChain,
        )

    def test_wrong_gate_type_raises(self):
        with self.assertRaises(TypeError):
            chain_mod.ParaphraseSchemaRollbackChain(gate=object())

    def test_wrong_registry_type_raises(self):
        base = revision()
        with self.assertRaises(TypeError):
            make_chain(registry_state=registry([base]).__dict__)

    def test_non_callable_rollback_fn_raises(self):
        with self.assertRaises(TypeError):
            make_chain(rollback_fn="not-callable")

    def test_wrong_next_registry_state_raises_before_gate(self):
        chain = make_chain()
        with self.assertRaises(TypeError):
            chain.submit("replay-1", make_pair(), raw(), next_registry_state=object())
        self.assertEqual(chain.gate.evaluation_count, 0)
        self.assertEqual(chain.gate.accepted_count, 0)
        self.assertEqual(chain.outcome_count, 0)
        self.assertEqual(chain.applied_replay_ids, ())

    def test_non_pair_submission_raises_without_state_change(self):
        chain = make_chain()
        with self.assertRaises(TypeError):
            chain.submit("replay-1", None, raw())
        self.assertEqual(chain.gate.evaluation_count, 0)
        self.assertEqual(chain.outcome_count, 0)
        self.assertFalse(chain.blocked)

    def test_blocking_error_as_dict_shape(self):
        error = chain_mod.ChainBlockingError("test", detail="detail")
        data = error.as_dict()
        self.assertEqual(data["schema"], chain_mod.SCHEMA_VERSION)
        self.assertEqual(data["code"], chain_mod.CHAIN_BLOCKED)
        self.assertIs(data["blocking"], True)
        self.assertEqual(data["execution_status"], "NOT_EXECUTED")
        self.assertIs(data["execution_admitted"], False)


if __name__ == "__main__":
    unittest.main()
