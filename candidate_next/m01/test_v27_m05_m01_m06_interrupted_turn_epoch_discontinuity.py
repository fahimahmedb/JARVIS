from __future__ import annotations

import copy
import io
import json
import pathlib
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import v27_m05_m01_m06_interrupted_turn_epoch_discontinuity as candidate


def handler_turn(status='unknown', epoch=1, tid='turn-interrupted-1',
                 cid='conv-42', created=1000, finished=2000, attempts=1):
    """Projection of the exact columns the M05 handler owns on `turns`."""
    return {'tid': tid, 'cid': cid, 'epoch': epoch, 'status': status,
            'created': created, 'finished': finished, 'attempts': attempts}


def native_response(prompt=65536, cached=0, output=512, finish='stop',
                    cache_n=None, prompt_n=None, total=None):
    usage_details = {'cached_tokens': cached}
    timings = {'cache_n': cached if cache_n is None else cache_n,
               'prompt_n': (prompt - cached) if prompt_n is None else prompt_n,
               'predicted_n': output}
    return {
        'usage': {'prompt_tokens': prompt,
                  'prompt_tokens_details': usage_details,
                  'completion_tokens': output,
                  'total_tokens': (prompt + output) if total is None else total},
        'timings': timings,
        'choices': [{'finish_reason': finish}],
    }


def accounting(prompt=65536, expected=65536, slot=131072, budget=4096,
               guard=1024, **response_kwargs):
    return {'response': native_response(prompt=prompt, **response_kwargs),
            'slot': slot, 'expected_prompt': expected,
            'output_budget': budget, 'guard': guard}


def same_epoch_evidence(**kwargs):
    turn = kwargs.pop('turn', handler_turn())
    return candidate.build_evidence(
        turn, marker=kwargs.pop('marker', candidate.epoch_marker(
            turn['epoch'], turn['epoch'])),
        accounting=kwargs.pop('accounting', accounting()),
        **kwargs)


def cross_epoch_evidence(turn_epoch=1, observed_epoch=2, status='stopped'):
    turn = handler_turn(status=status, epoch=turn_epoch)
    return candidate.build_evidence(
        turn, marker=candidate.epoch_marker(turn_epoch, observed_epoch),
        accounting=accounting(expected=65536, prompt=70000))


class VersionedContractReuseTests(unittest.TestCase):
    def test_reuses_the_versioned_accounting_not_a_copy(self):
        self.assertEqual(
            pathlib.Path(candidate.ACCOUNTING.__file__).resolve(),
            (ROOT / 'tools' / 'm01_context_accounting.py').resolve())
        self.assertIs(candidate.inspect_chat, candidate.ACCOUNTING.inspect_chat)

    def test_versioned_statuses_are_mapped_not_reimplemented(self):
        verdict = candidate.classify(same_epoch_evidence(
            accounting=accounting(prompt=65536, expected=70000)))
        self.assertEqual(verdict['accounting_status'],
                         'BLOCK_PROMPT_COUNT_MISMATCH')
        self.assertEqual(verdict['classification'], candidate.SLOT_MISMATCH)

    def test_module_declares_the_scope_and_disclaims_qualification(self):
        self.assertEqual(candidate.SCOPE,
                         'interrupted_turn_epoch_discontinuity_diagnostic')
        self.assertEqual(candidate.MARKER_LITERAL,
                         'M06_EPOCH_DISCONTINUITY_MARKER')
        self.assertEqual(candidate.EPOCH_COUNTER, 'policy_epoch')

    def test_turn_projection_matches_the_inspected_handler_columns(self):
        # Columns of deploy/conversation/chat.py `turns` owned by the handler
        # on the interrupted-turn path, inspected at base 69751910.
        self.assertEqual(candidate.TURN_KEYS,
                         {'tid', 'cid', 'epoch', 'status', 'created',
                          'finished', 'attempts'})
        self.assertEqual(candidate.INTERRUPTED_STATUSES, ('unknown', 'stopped'))


class MarkerBuilderTests(unittest.TestCase):
    def test_marker_carries_the_cross_session_counter_reset(self):
        marker = candidate.epoch_marker(1, 2)
        self.assertEqual(marker, {'marker': 'M06_EPOCH_DISCONTINUITY_MARKER',
                                  'counter': 'policy_epoch', 'turn_epoch': 1,
                                  'observed_epoch': 2})

    def test_marker_rejects_a_decreasing_counter(self):
        with self.assertRaises(ValueError):
            candidate.epoch_marker(3, 2)

    def test_marker_rejects_non_positive_and_non_int_epochs(self):
        for value in (0, -1, True, '2', 2.0, None):
            with self.assertRaises(ValueError):
                candidate.epoch_marker(1, value)
            with self.assertRaises(ValueError):
                candidate.epoch_marker(value, 1)


class EvidenceBuilderTests(unittest.TestCase):
    def test_nominal_same_epoch_record_is_hash_bound(self):
        record = same_epoch_evidence()
        self.assertEqual(
            set(record),
            {'m05_turn', 'm06_epoch_marker', 'accounting', 'evidence_sha256'})
        self.assertRegex(record['evidence_sha256'], r'^[0-9a-f]{64}$')

    def test_hash_is_independent_of_key_insertion_order(self):
        turn = handler_turn()
        straight = candidate.build_evidence(turn, marker=None)
        shuffled = candidate.build_evidence(
            {'finished': turn['finished'], 'attempts': turn['attempts'],
             'epoch': turn['epoch'], 'status': turn['status'],
             'created': turn['created'], 'cid': turn['cid'],
             'tid': turn['tid']}, marker=None)
        self.assertEqual(straight['evidence_sha256'],
                         shuffled['evidence_sha256'])

    def test_markerless_record_is_allowed_at_build_and_failed_at_classify(self):
        record = candidate.build_evidence(handler_turn(), marker=None)
        self.assertIsNone(record['m06_epoch_marker'])
        verdict = candidate.classify(record)
        self.assertEqual(verdict['outcome'],
                         candidate.FAIL_MISSING_MARKER)

    def test_builder_rejects_every_invalid_turn_projection(self):
        bad_shapes = [
            {},
            {'tid': 't', 'cid': 'c', 'epoch': 1, 'status': 'unknown',
             'created': 1, 'finished': 2},
            dict(handler_turn(), extra='no'),
            dict(handler_turn(), tid=''),
            dict(handler_turn(), cid=''),
            dict(handler_turn(), tid=7),
            dict(handler_turn(), epoch=0),
            dict(handler_turn(), epoch=True),
            dict(handler_turn(), epoch='1'),
            dict(handler_turn(), created=-1),
            dict(handler_turn(), finished=-1),
            dict(handler_turn(), attempts=-1),
            dict(handler_turn(), attempts=True),
            dict(handler_turn(), created=3000, finished=2000),
            dict(handler_turn(), status=5),
        ]
        for turn in bad_shapes:
            with self.assertRaises(ValueError, msg=repr(turn)):
                candidate.build_evidence(turn)

    def test_builder_rejects_non_interrupted_turn_statuses(self):
        for status in ('queued', 'running', 'done', 'stopped-by-owner', ''):
            with self.assertRaises(ValueError, msg=status):
                candidate.build_evidence(handler_turn(status=status))

    def test_builder_accepts_both_interrupted_turn_statuses(self):
        for status in candidate.INTERRUPTED_STATUSES:
            record = candidate.build_evidence(
                handler_turn(status=status, epoch=2, finished=3000),
                marker=candidate.epoch_marker(2, 2))
            self.assertEqual(record['m05_turn']['status'], status)

    def test_builder_rejects_invalid_markers(self):
        turn = handler_turn()
        for marker in (
                {},
                {'marker': 'OTHER', 'counter': 'policy_epoch',
                 'turn_epoch': 1, 'observed_epoch': 1},
                {'marker': candidate.MARKER_LITERAL, 'counter': 'swap_bytes',
                 'turn_epoch': 1, 'observed_epoch': 1},
                {'marker': candidate.MARKER_LITERAL, 'counter': 'policy_epoch',
                 'turn_epoch': 2, 'observed_epoch': 2},
                {'marker': candidate.MARKER_LITERAL, 'counter': 'policy_epoch',
                 'turn_epoch': 1, 'observed_epoch': 0},
                {'marker': candidate.MARKER_LITERAL, 'counter': 'policy_epoch',
                 'turn_epoch': True, 'observed_epoch': 1},
                {'marker': candidate.MARKER_LITERAL, 'counter': 'policy_epoch',
                 'turn_epoch': 1, 'observed_epoch': 1, 'extra': 1},
                'M06_EPOCH_DISCONTINUITY_MARKER',
                17,
                {'marker': candidate.MARKER_LITERAL, 'counter': 'policy_epoch',
                 'turn_epoch': 3, 'observed_epoch': 2},
                ):
            with self.assertRaises(ValueError, msg=repr(marker)):
                candidate.build_evidence(turn, marker=marker)

    def test_builder_rejects_invalid_accounting_observations(self):
        turn = handler_turn()
        marker = candidate.epoch_marker(1, 1)
        bad = [
            {},
            {'response': native_response()},
            dict(accounting(), extra=1),
            dict(accounting(), response=None),
            dict(accounting(), slot='131072'),
            dict(accounting(), slot=-1),
            dict(accounting(), expected=-2),
            dict(accounting(), budget=True),
            dict(accounting(), guard=0.5),
        ]
        for observation in bad:
            with self.assertRaises(ValueError, msg=repr(observation)):
                candidate.build_evidence(turn, marker=marker,
                                         accounting=observation)


class NominalEpochDiscontinuityTests(unittest.TestCase):
    def test_stopped_turn_across_a_counter_reset_is_an_epoch_discontinuity(self):
        record = cross_epoch_evidence(turn_epoch=1, observed_epoch=2,
                                      status='stopped')
        verdict = candidate.classify(record)
        self.assertEqual(verdict['outcome'], candidate.OUTCOME_CLASSIFIED)
        self.assertTrue(verdict['established'])
        self.assertEqual(verdict['classification'],
                         candidate.EPOCH_DISCONTINUITY)
        self.assertTrue(verdict['epoch_discontinuity'])
        self.assertFalse(verdict['slot_mismatch'])
        self.assertEqual(verdict['m05_status'], 'stopped')
        self.assertEqual(verdict['m06_epoch_marker'], record['m06_epoch_marker'])
        self.assertFalse(verdict['qualified'])

    def test_unknown_turn_observed_after_an_epoch_change_is_discontinuous(self):
        turn = handler_turn(status='unknown', epoch=3, finished=9000)
        record = candidate.build_evidence(
            turn, marker=candidate.epoch_marker(3, 4),
            accounting=accounting(prompt=65536, expected=65536))
        verdict = candidate.classify(record)
        self.assertEqual(verdict['classification'],
                         candidate.EPOCH_DISCONTINUITY)
        # The attached accounting is deliberately not evaluated cross-epoch.
        self.assertEqual(verdict['accounting_status'],
                         candidate.CROSS_EPOCH_UNEVALUATED)

    def test_naive_slot_trap_is_classified_as_epoch_discontinuity(self):
        # The very observation that is a slot mismatch in the same epoch is
        # carried by cross-epoch evidence: the marker wins, never the count.
        trap = accounting(prompt=70000, expected=65536)
        cross = candidate.classify(cross_epoch_evidence())
        same = candidate.classify(candidate.build_evidence(
            handler_turn(), marker=candidate.epoch_marker(1, 1),
            accounting=trap))
        self.assertEqual(cross['classification'], candidate.EPOCH_DISCONTINUITY)
        self.assertFalse(cross['slot_mismatch'])
        self.assertEqual(same['classification'], candidate.SLOT_MISMATCH)

    def test_discontinuity_does_not_require_an_accounting_observation(self):
        record = candidate.build_evidence(
            handler_turn(status='stopped', epoch=1, finished=1500),
            marker=candidate.epoch_marker(1, 5))
        verdict = candidate.classify(record)
        self.assertEqual(verdict['classification'],
                         candidate.EPOCH_DISCONTINUITY)
        self.assertIsNone(verdict['accounting_status'])

    def test_cross_epoch_evidence_with_invalid_accounting_fails_closed(self):
        turn = handler_turn(status='stopped', epoch=1, finished=1500)
        marker = candidate.epoch_marker(1, 2)
        bad = dict(accounting(), slot=-3)
        with self.assertRaises(ValueError):
            candidate.build_evidence(turn, marker=marker, accounting=bad)
        crafted = {'m05_turn': turn, 'm06_epoch_marker': marker,
                   'accounting': bad,
                   'evidence_sha256': '0' * 64}
        verdict = candidate.classify(crafted)
        self.assertNotEqual(verdict['outcome'], candidate.OUTCOME_CLASSIFIED)


class NominalSameEpochTests(unittest.TestCase):
    def test_consistent_same_epoch_accounting_is_not_a_discontinuity(self):
        verdict = candidate.classify(same_epoch_evidence())
        self.assertEqual(verdict['outcome'], candidate.OUTCOME_CLASSIFIED)
        self.assertEqual(verdict['classification'],
                         candidate.SAME_EPOCH_CONSISTENT)
        self.assertFalse(verdict['epoch_discontinuity'])
        self.assertFalse(verdict['slot_mismatch'])
        self.assertEqual(verdict['accounting_status'],
                         'ACCOUNTING_CONSISTENT_UNQUALIFIED')
        self.assertFalse(verdict['qualified'])

    def test_prompt_count_mismatch_is_a_slot_mismatch(self):
        verdict = candidate.classify(same_epoch_evidence(
            accounting=accounting(prompt=70000, expected=65536)))
        self.assertEqual(verdict['classification'], candidate.SLOT_MISMATCH)
        self.assertTrue(verdict['slot_mismatch'])
        self.assertFalse(verdict['epoch_discontinuity'])
        self.assertEqual(verdict['accounting_status'],
                         'BLOCK_PROMPT_COUNT_MISMATCH')

    def test_other_accounting_blocks_stay_explicit_and_same_epoch(self):
        cases = (
            {'finish': 'length'},          # BLOCK_INCOMPLETE_TURN
            {'cache_n': 0, 'cached': 9},   # BLOCK_ACCOUNTING_DIVERGENCE
            {'total': 99},                 # BLOCK_ACCOUNTING_DIVERGENCE
            {'prompt': 1000},              # INSUFFICIENT_CONTEXT
        )
        for kwargs in cases:
            verdict = candidate.classify(same_epoch_evidence(
                accounting=accounting(**kwargs)))
            self.assertEqual(verdict['outcome'], candidate.OUTCOME_CLASSIFIED,
                             msg=repr(kwargs))
            self.assertEqual(verdict['classification'],
                             candidate.SAME_EPOCH_BLOCK, msg=repr(kwargs))
            self.assertFalse(verdict['epoch_discontinuity'])
            self.assertFalse(verdict['slot_mismatch'])
            self.assertNotEqual(verdict['accounting_status'],
                                'ACCOUNTING_CONSISTENT_UNQUALIFIED')

    def test_context_budget_exhaustion_is_not_a_slot_mismatch(self):
        verdict = candidate.classify(same_epoch_evidence(
            accounting=accounting(prompt=65536, expected=65536, slot=70656)))
        self.assertEqual(verdict['accounting_status'], 'BLOCK_CONTEXT_BUDGET')
        self.assertEqual(verdict['classification'], candidate.SAME_EPOCH_BLOCK)


class NegativeSlotMismatchTests(unittest.TestCase):
    def test_same_epoch_slot_mismatch_is_never_an_epoch_discontinuity(self):
        verdict = candidate.classify(same_epoch_evidence(
            accounting=accounting(prompt=70000, expected=65536)))
        self.assertEqual(verdict['classification'], candidate.SLOT_MISMATCH)
        self.assertIsNotNone(verdict['classification'])
        self.assertNotEqual(verdict['classification'],
                            candidate.EPOCH_DISCONTINUITY)
        self.assertFalse(verdict['epoch_discontinuity'])

    def test_same_epoch_mismatch_keeps_the_marker_literally_same_epoch(self):
        record = same_epoch_evidence(
            accounting=accounting(prompt=70000, expected=65536))
        self.assertEqual(record['m06_epoch_marker']['observed_epoch'],
                         record['m05_turn']['epoch'])
        verdict = candidate.classify(record)
        self.assertEqual(verdict['classification'], candidate.SLOT_MISMATCH)

    def test_unclassified_same_epoch_accounting_is_not_a_discontinuity(self):
        verdict = candidate.classify(same_epoch_evidence(
            accounting=accounting(finish='length')))
        self.assertEqual(verdict['classification'], candidate.SAME_EPOCH_BLOCK)
        self.assertNotEqual(verdict['classification'],
                            candidate.EPOCH_DISCONTINUITY)


class NegativeMissingMarkerTests(unittest.TestCase):
    def test_missing_marker_fails_closed_with_an_explicit_outcome(self):
        record = candidate.build_evidence(handler_turn(), marker=None,
                                          accounting=accounting())
        verdict = candidate.classify(record)
        self.assertEqual(verdict['outcome'], candidate.FAIL_MISSING_MARKER)
        self.assertFalse(verdict['established'])
        self.assertIsNone(verdict['classification'])
        self.assertFalse(verdict['epoch_discontinuity'])
        self.assertFalse(verdict['slot_mismatch'])
        self.assertTrue(verdict['reason'].strip())

    def test_missing_marker_is_not_rescued_by_a_mismatching_accounting(self):
        record = candidate.build_evidence(handler_turn(), marker=None,
                                          accounting=accounting(
                                              prompt=70000, expected=65536))
        verdict = candidate.classify(record)
        self.assertEqual(verdict['outcome'], candidate.FAIL_MISSING_MARKER)
        self.assertNotEqual(verdict['classification'], candidate.SLOT_MISMATCH)
        self.assertNotEqual(verdict['classification'],
                            candidate.EPOCH_DISCONTINUITY)

    def test_absent_marker_key_is_a_missing_marker(self):
        record = same_epoch_evidence()
        record.pop('m06_epoch_marker')
        record['evidence_sha256'] = candidate._evidence_hash(record)
        verdict = candidate.classify(record)
        self.assertEqual(verdict['outcome'], candidate.FAIL_MISSING_MARKER)

    def test_missing_marker_does_not_pass_the_integration(self):
        record = candidate.build_evidence(handler_turn(), marker=None)
        verdict = candidate.classify(record)
        self.assertFalse(verdict['established'])
        self.assertIsNone(verdict['classification'])
        self.assertEqual(verdict['m05_status'], 'unknown')


class FailClosedEvidenceTests(unittest.TestCase):
    def test_tampered_record_fails_closed_on_integrity(self):
        record = cross_epoch_evidence()
        tampered = copy.deepcopy(record)
        tampered['m05_turn']['finished'] += 1
        verdict = candidate.classify(tampered)
        self.assertEqual(verdict['outcome'], candidate.FAIL_INTEGRITY)
        self.assertFalse(verdict['established'])
        self.assertIsNone(verdict['classification'])

    def test_hash_substitution_fails_closed(self):
        record = cross_epoch_evidence()
        record['evidence_sha256'] = 'f' * 64
        verdict = candidate.classify(record)
        self.assertEqual(verdict['outcome'], candidate.FAIL_INTEGRITY)

    def test_missing_hash_key_fails_closed(self):
        record = cross_epoch_evidence()
        del record['evidence_sha256']
        verdict = candidate.classify(record)
        self.assertEqual(verdict['outcome'], candidate.FAIL_INTEGRITY)

    def test_non_canonical_content_fails_closed_without_raising(self):
        record = cross_epoch_evidence()
        record['accounting'] = {**record['accounting'],
                                'response': {'usage': {1, 2}}}
        verdict = candidate.classify(record)
        self.assertEqual(verdict['outcome'], candidate.FAIL_INTEGRITY)
        self.assertFalse(verdict['established'])

    def test_unknown_and_missing_keys_fail_closed(self):
        record = cross_epoch_evidence()
        extra = {**record, 'extra': True}
        self.assertEqual(candidate.classify(extra)['outcome'],
                         candidate.FAIL_MALFORMED)
        no_turn = {key: value for key, value in record.items()
                   if key != 'm05_turn'}
        self.assertEqual(candidate.classify(no_turn)['outcome'],
                         candidate.FAIL_MALFORMED)

    def test_non_dict_evidence_fails_closed(self):
        for payload in (None, [], 'record', 17, object()):
            verdict = candidate.classify(payload)
            self.assertEqual(verdict['outcome'], candidate.FAIL_MALFORMED)
            self.assertFalse(verdict['established'])

    def test_done_or_running_turns_are_not_interrupted_turns(self):
        for status in ('done', 'running', 'queued'):
            turn = handler_turn(status=status)
            record = {'m05_turn': turn, 'm06_epoch_marker': None,
                      'accounting': None, 'evidence_sha256': None}
            record['evidence_sha256'] = candidate._evidence_hash(record)
            verdict = candidate.classify(record)
            self.assertEqual(verdict['outcome'],
                             candidate.FAIL_NOT_INTERRUPTED)
            self.assertEqual(verdict['m05_status'], status)

    def test_invalid_marker_fails_closed(self):
        turn = handler_turn()
        marker = {'marker': 'OTHER', 'counter': 'policy_epoch',
                  'turn_epoch': 1, 'observed_epoch': 1}
        record = {'m05_turn': turn, 'm06_epoch_marker': marker,
                  'accounting': None, 'evidence_sha256': None}
        record['evidence_sha256'] = candidate._evidence_hash(record)
        verdict = candidate.classify(record)
        self.assertEqual(verdict['outcome'], candidate.FAIL_INVALID_MARKER)
        self.assertNotEqual(verdict['outcome'], candidate.OUTCOME_CLASSIFIED)

    def test_decreasing_counter_marker_fails_closed(self):
        turn = handler_turn(epoch=3)
        marker = candidate.epoch_marker(3, 3)
        marker['observed_epoch'] = 2  # crafted after the fact
        record = {'m05_turn': turn, 'm06_epoch_marker': marker,
                  'accounting': accounting(), 'evidence_sha256': None}
        record['evidence_sha256'] = candidate._evidence_hash(record)
        verdict = candidate.classify(record)
        self.assertEqual(verdict['outcome'],
                         candidate.FAIL_INCONSISTENT_MARKER)

    def test_same_epoch_without_accounting_fails_closed(self):
        record = candidate.build_evidence(
            handler_turn(), marker=candidate.epoch_marker(1, 1))
        verdict = candidate.classify(record)
        self.assertEqual(verdict['outcome'],
                         candidate.FAIL_ACCOUNTING_NOT_OBSERVED)
        self.assertIsNone(verdict['classification'])
        self.assertFalse(verdict['established'])
        self.assertFalse(verdict['epoch_discontinuity'])
        self.assertFalse(verdict['slot_mismatch'])

    def test_every_fail_closed_outcome_is_explicit_and_unqualified(self):
        records = [
            None, 17,
            candidate.build_evidence(handler_turn(), marker=None),
            candidate.build_evidence(handler_turn()),
            cross_epoch_evidence(),
            same_epoch_evidence(),
        ]
        tampered = cross_epoch_evidence()
        tampered['m05_turn']['cid'] = 'other'
        records.append(tampered)
        for record in records:
            verdict = candidate.classify(record)
            self.assertFalse(verdict['qualified'])
            if verdict['outcome'] != candidate.OUTCOME_CLASSIFIED:
                self.assertFalse(verdict['established'])
                self.assertIsNone(verdict['classification'])
                self.assertTrue(verdict['reason'].strip())


class ReplayTests(unittest.TestCase):
    def test_replay_preserves_the_m05_status_and_the_m06_reset(self):
        record = cross_epoch_evidence(turn_epoch=1, observed_epoch=2,
                                      status='stopped')
        verdict = candidate.classify(record)
        replayed = candidate.replay(record, retained_verdict=verdict)
        self.assertEqual(replayed['classification'],
                         candidate.EPOCH_DISCONTINUITY)
        self.assertTrue(replayed['replay']['m05_status_preserved'])
        self.assertEqual(replayed['m05_status'], 'stopped')
        self.assertIs(replayed['replay']['m06_marker_preserved'], True)
        self.assertEqual(replayed['m06_epoch_marker'],
                         record['m06_epoch_marker'])
        self.assertTrue(replayed['replay']['retained_verdict_match'])
        self.assertEqual(replayed['replay']['evidence_sha256'],
                         record['evidence_sha256'])

    def test_replay_without_a_retained_verdict_still_reproduces(self):
        record = same_epoch_evidence(
            accounting=accounting(prompt=70000, expected=65536))
        first = candidate.replay(record)
        second = candidate.replay(record)
        self.assertEqual(first, second)
        self.assertIsNone(first['replay']['retained_verdict_match'])
        self.assertEqual(first['classification'], candidate.SLOT_MISMATCH)
        self.assertTrue(first['replay']['m05_status_preserved'])

    def test_replay_of_markerless_evidence_keeps_the_status_fail_closed(self):
        record = candidate.build_evidence(handler_turn(), marker=None)
        verdict = candidate.classify(record)
        replayed = candidate.replay(record, retained_verdict=verdict)
        self.assertEqual(replayed['outcome'], candidate.FAIL_MISSING_MARKER)
        self.assertTrue(replayed['replay']['m05_status_preserved'])
        self.assertIsNone(replayed['replay']['m06_marker_preserved'])
        self.assertTrue(replayed['replay']['retained_verdict_match'])

    def test_replay_detects_a_retained_verdict_drift(self):
        record = cross_epoch_evidence()
        verdict = candidate.classify(record)
        drifted = dict(verdict, classification=candidate.SLOT_MISMATCH)
        replayed = candidate.replay(record, retained_verdict=drifted)
        self.assertFalse(replayed['replay']['retained_verdict_match'])
        self.assertEqual(replayed['classification'],
                         candidate.EPOCH_DISCONTINUITY)

    def test_classify_is_pure_and_never_mutates_the_record(self):
        record = same_epoch_evidence(
            accounting=accounting(prompt=70000, expected=65536))
        frozen = copy.deepcopy(record)
        candidate.classify(record)
        candidate.replay(record, retained_verdict=candidate.classify(record))
        self.assertEqual(record, frozen)

    def test_replay_is_deterministic_across_repetitions(self):
        record = cross_epoch_evidence()
        verdicts = {json.dumps(candidate.classify(record), sort_keys=True)
                    for _ in range(3)}
        self.assertEqual(len(verdicts), 1)


class BoundaryTests(unittest.TestCase):
    def test_minimum_policy_epoch_is_accepted(self):
        record = candidate.build_evidence(
            handler_turn(epoch=1, status='stopped'),
            marker=candidate.epoch_marker(1, 1),
            accounting=accounting())
        verdict = candidate.classify(record)
        self.assertEqual(verdict['classification'],
                         candidate.SAME_EPOCH_CONSISTENT)

    def test_single_epoch_step_counts_as_a_discontinuity(self):
        record = candidate.build_evidence(
            handler_turn(status='stopped', epoch=41, finished=3000),
            marker=candidate.epoch_marker(41, 42))
        self.assertEqual(candidate.classify(record)['classification'],
                         candidate.EPOCH_DISCONTINUITY)

    def test_large_epoch_values_are_supported(self):
        big = 2 ** 53
        record = candidate.build_evidence(
            handler_turn(epoch=big, status='stopped', finished=3000),
            marker=candidate.epoch_marker(big, big + 1))
        verdict = candidate.classify(record)
        self.assertEqual(verdict['classification'],
                         candidate.EPOCH_DISCONTINUITY)

    def test_created_equal_to_finished_is_accepted(self):
        turn = handler_turn(created=5000, finished=5000)
        record = candidate.build_evidence(turn, marker=None)
        self.assertEqual(candidate.classify(record)['outcome'],
                         candidate.FAIL_MISSING_MARKER)

    def test_min_context_boundary_is_respected_by_the_versioned_contract(self):
        at_limit = candidate.classify(same_epoch_evidence(
            accounting=accounting(prompt=64000, expected=64000)))
        below = candidate.classify(same_epoch_evidence(
            accounting=accounting(prompt=63999, expected=63999)))
        self.assertEqual(at_limit['classification'],
                         candidate.SAME_EPOCH_CONSISTENT)
        self.assertEqual(below['classification'], candidate.SAME_EPOCH_BLOCK)
        self.assertEqual(below['accounting_status'], 'INSUFFICIENT_CONTEXT')

    def test_slot_budget_boundary_is_respected_by_the_versioned_contract(self):
        # prompt 65536 + budget 4096 + guard 1024 == 70656: exactly the slot
        # is exhausted (>= slot), one token of headroom is consistent.
        exhausted = candidate.classify(same_epoch_evidence(
            accounting=accounting(slot=70656)))
        headroom = candidate.classify(same_epoch_evidence(
            accounting=accounting(slot=70657)))
        self.assertEqual(exhausted['accounting_status'],
                         'BLOCK_CONTEXT_BUDGET')
        self.assertEqual(headroom['classification'],
                         candidate.SAME_EPOCH_CONSISTENT)

    def test_unicode_identifiers_are_supported_and_hash_stable(self):
        turn = handler_turn(tid='tour-interrupte-é-1', cid='conv-ünïcode-42')
        record = candidate.build_evidence(turn, marker=None)
        again = candidate.build_evidence(dict(turn), marker=None)
        self.assertEqual(record['evidence_sha256'], again['evidence_sha256'])
        self.assertEqual(candidate.classify(record)['outcome'],
                         candidate.FAIL_MISSING_MARKER)

    def test_zero_attempts_and_zero_guard_are_accepted(self):
        record = candidate.build_evidence(
            handler_turn(attempts=0),
            marker=candidate.epoch_marker(1, 1),
            accounting=accounting(guard=0))
        verdict = candidate.classify(record)
        self.assertEqual(verdict['classification'],
                         candidate.SAME_EPOCH_CONSISTENT)


class CommandLineTests(unittest.TestCase):
    class _Stdin:
        """Minimal stdin shim exposing the .buffer main() reads."""
        def __init__(self, payload):
            self.buffer = io.BytesIO(payload)

    def run_main(self, payload):
        stdout, stderr = io.StringIO(), io.StringIO()
        original = sys.stdin
        sys.stdin = self._Stdin(payload)
        try:
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = candidate.main()
        finally:
            sys.stdin = original
        return code, stdout.getvalue(), stderr.getvalue()

    def test_cli_classifies_a_nominal_record(self):
        record = cross_epoch_evidence()
        code, out, _ = self.run_main(
            json.dumps(record, ensure_ascii=False).encode('utf-8'))
        self.assertEqual(code, 0)
        verdict = json.loads(out)
        self.assertEqual(verdict['classification'],
                         candidate.EPOCH_DISCONTINUITY)
        self.assertFalse(verdict['qualified'])

    def test_cli_fails_closed_with_exit_code_two(self):
        record = candidate.build_evidence(handler_turn(), marker=None)
        code, out, _ = self.run_main(json.dumps(record).encode('utf-8'))
        self.assertEqual(code, 2)
        verdict = json.loads(out)
        self.assertEqual(verdict['outcome'], candidate.FAIL_MISSING_MARKER)

    def test_cli_rejects_unreadable_input_without_raising(self):
        for payload in (b'not json', b'', b'[]', json.dumps('x').encode()):
            code, out, _ = self.run_main(payload)
            self.assertEqual(code, 2, msg=repr(payload))
            self.assertIn('FAIL_CLOSED', out, msg=repr(payload))

    def test_cli_takes_no_positional_argument(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            self.assertEqual(candidate.main(['evidence.json']), 2)


class NoSkippedTests(unittest.TestCase):
    def test_suite_contains_zero_skipped_tests(self):
        source = pathlib.Path(__file__).read_text(encoding='utf-8')
        forbidden = ('skip' + 'Test', 'skip' + 'Unless', 'skip' + 'If',
                     'expected' + 'Failure', '@unittest.' + 'skip')
        for marker in forbidden:
            self.assertNotIn(marker, source)


if __name__ == '__main__':
    unittest.main()
