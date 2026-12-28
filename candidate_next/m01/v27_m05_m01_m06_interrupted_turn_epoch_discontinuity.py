#!/usr/bin/env python3
"""Interrupted-turn epoch discontinuity across M05, M01 and M06 (DEV candidate).

Context inspected read-only at base 69751910:

* M05 — ``deploy/conversation/chat.py`` emits the interrupted-turn statuses on
  its ``turns`` table: ``reconcile_interrupted`` closes a ``running`` turn as
  ``unknown`` when the tour was interrupted, and ``disable`` closes queued and
  running turns as ``stopped`` while bumping the policy epoch. The retained
  projection below keeps exactly the handler-owned row columns ``tid``,
  ``cid``, ``epoch``, ``status``, ``created``, ``finished`` and ``attempts``.
* M06 — the cross-session counter of that handler is the policy epoch: it
  starts at 1 and only ``disable`` increments it, so a turn retained under an
  ``observed_epoch`` different from its own ``epoch`` has crossed a session
  boundary. The M06 marker records exactly that counter-reset observation.
* M01 — the context-accounting diagnostic reuses the versioned
  ``tools/m01_context_accounting.py::inspect_chat`` and classifies the
  retained interrupted-turn evidence:

  - an M06 marker showing a counter reset classifies the journey as
    ``EPOCH_DISCONTINUITY`` and never as a slot mismatch: same-slot accounting
    is not interpretable across an epoch boundary, so any accounting
    observation attached to cross-epoch evidence is carried but not evaluated;
  - a same-epoch prompt-count mismatch reported by the versioned accounting is
    ``SLOT_MISMATCH`` and never an epoch discontinuity;
  - a missing or invalid M06 marker fails closed with an explicit outcome:
    the interrupted-turn integration never silently passes, and a mismatching
    accounting observation alone cannot turn missing-marker evidence into a
    classified result.

Scope and limits: local, offline, stdlib-only evidence replay; no network, no
model, no inference, no production mutation, no secret. This candidate does
not modify the read-only conversation handler; ``build_evidence`` is the
retention contract its interrupted-turn path may adopt. A classification is a
local diagnostic, not a product qualification: ``qualified`` stays False.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

SCOPE = 'interrupted_turn_epoch_discontinuity_diagnostic'
REPLAY_SCOPE = 'interrupted_turn_evidence_replay'
ACCOUNTING_SOURCE = 'tools/m01_context_accounting.py::inspect_chat'

# M05 interrupted-turn statuses emitted by deploy/conversation/chat.py:
# 'unknown' from reconcile_interrupted, 'stopped' from disable().
INTERRUPTED_STATUSES = ('unknown', 'stopped')
TURN_KEYS = frozenset(
    {'tid', 'cid', 'epoch', 'status', 'created', 'finished', 'attempts'})

# M06 epoch-discontinuity marker: the cross-session policy-epoch counter reset.
MARKER_LITERAL = 'M06_EPOCH_DISCONTINUITY_MARKER'
EPOCH_COUNTER = 'policy_epoch'
MARKER_KEYS = frozenset({'marker', 'counter', 'turn_epoch', 'observed_epoch'})

# M01 context-accounting observation reusing the versioned contract.
ACCOUNTING_KEYS = frozenset(
    {'response', 'slot', 'expected_prompt', 'output_budget', 'guard'})

RECORD_KEYS = frozenset(
    {'m05_turn', 'm06_epoch_marker', 'accounting', 'evidence_sha256'})

OUTCOME_CLASSIFIED = 'CLASSIFIED'
EPOCH_DISCONTINUITY = 'EPOCH_DISCONTINUITY'
SLOT_MISMATCH = 'SLOT_MISMATCH'
SAME_EPOCH_CONSISTENT = 'SAME_EPOCH_ACCOUNTING_CONSISTENT'
SAME_EPOCH_BLOCK = 'SAME_EPOCH_ACCOUNTING_BLOCK'
CROSS_EPOCH_UNEVALUATED = 'NOT_EVALUATED_CROSS_EPOCH'

FAIL_MISSING_MARKER = 'FAIL_CLOSED_MISSING_EPOCH_MARKER'
FAIL_INVALID_MARKER = 'FAIL_CLOSED_INVALID_EPOCH_MARKER'
FAIL_INCONSISTENT_MARKER = 'FAIL_CLOSED_INCONSISTENT_EPOCH_MARKER'
FAIL_NOT_INTERRUPTED = 'FAIL_CLOSED_NOT_AN_INTERRUPTED_TURN'
FAIL_MALFORMED = 'FAIL_CLOSED_MALFORMED_EVIDENCE'
FAIL_INTEGRITY = 'FAIL_CLOSED_EVIDENCE_INTEGRITY'
FAIL_ACCOUNTING_NOT_OBSERVED = 'FAIL_CLOSED_SAME_EPOCH_ACCOUNTING_NOT_OBSERVED'


def _load_versioned_accounting():
    """Load the exact versioned module whose contract this diagnostic reuses."""
    path = Path(__file__).resolve().parents[2] / 'tools' / 'm01_context_accounting.py'
    if path.is_file():
        spec = importlib.util.spec_from_file_location(
            'jarvis_versioned_m01_context_accounting', path)
        if spec is None or spec.loader is None:
            raise ImportError('versioned context accounting not loadable: ' + str(path))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    from tools import m01_context_accounting  # repository package fallback
    return m01_context_accounting


ACCOUNTING = _load_versioned_accounting()
inspect_chat = ACCOUNTING.inspect_chat


def _canonical(payload):
    return json.dumps(payload, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=False).encode('utf-8')


def _evidence_hash(record):
    """SHA-256 over the retained content, independent of key insertion order."""
    payload = {key: record.get(key) for key in
               ('m05_turn', 'm06_epoch_marker', 'accounting')}
    return hashlib.sha256(_canonical(payload)).hexdigest()


def _positive_int(value):
    return type(value) is int and value >= 0


def _turn_error(turn):
    """None when the projection matches the handler's interrupted-turn shape."""
    if type(turn) is not dict or set(turn) != TURN_KEYS:
        return 'malformed', 'turn projection must carry exactly ' + str(sorted(TURN_KEYS))
    for key in ('tid', 'cid'):
        if type(turn[key]) is not str or not turn[key]:
            return 'malformed', key + ' must be a non-empty string'
    for key in ('epoch', 'created', 'finished', 'attempts'):
        if not _positive_int(turn[key]):
            return 'malformed', key + ' must be a non-negative int'
    if turn['epoch'] < 1:
        return 'malformed', 'epoch must be at least 1 (policy epoch starts at 1)'
    if turn['created'] > turn['finished']:
        return 'malformed', 'created must not be later than finished'
    if type(turn['status']) is not str:
        return 'malformed', 'status must be a string'
    if turn['status'] not in INTERRUPTED_STATUSES:
        return 'not_interrupted', ('status ' + repr(turn['status'])
                                   + ' is not an interrupted-turn status emitted by '
                                   'the conversation handler '
                                   + str(INTERRUPTED_STATUSES))
    return None


def _marker_error(marker, turn):
    """None when the marker is the exact M06 contract bound to the turn."""
    if type(marker) is not dict or set(marker) != MARKER_KEYS:
        return ('INVALID', 'marker must be an object with exactly '
                + str(sorted(MARKER_KEYS)))
    if marker['marker'] != MARKER_LITERAL:
        return 'INVALID', 'marker literal must be ' + MARKER_LITERAL
    if marker['counter'] != EPOCH_COUNTER:
        return 'INVALID', 'marker counter must be ' + EPOCH_COUNTER
    for key in ('turn_epoch', 'observed_epoch'):
        value = marker[key]
        if type(value) is not int or value < 1:
            return 'INVALID', key + ' must be an int >= 1'
    if marker['turn_epoch'] != turn['epoch']:
        return ('INVALID', 'marker turn_epoch ' + str(marker['turn_epoch'])
                + ' is not bound to the retained turn epoch ' + str(turn['epoch']))
    if marker['observed_epoch'] < marker['turn_epoch']:
        return ('INCONSISTENT', 'observed_epoch ' + str(marker['observed_epoch'])
                + ' is below turn_epoch ' + str(marker['turn_epoch'])
                + ': the policy-epoch counter cannot decrease')
    return None


def _accounting_error(accounting):
    """None when the accounting observation matches the versioned oracle shape."""
    if type(accounting) is not dict or set(accounting) != ACCOUNTING_KEYS:
        return 'accounting observation must carry exactly ' + str(sorted(ACCOUNTING_KEYS))
    if type(accounting['response']) is not dict:
        return 'accounting response must be an object'
    for key in ('slot', 'expected_prompt', 'output_budget', 'guard'):
        if not _positive_int(accounting[key]):
            return key + ' must be a non-negative int'
    return None


def epoch_marker(turn_epoch, observed_epoch):
    """Build a valid M06 epoch-discontinuity marker for the given epochs."""
    marker = {'marker': MARKER_LITERAL, 'counter': EPOCH_COUNTER,
              'turn_epoch': turn_epoch, 'observed_epoch': observed_epoch}
    error = _marker_error(marker, {'epoch': turn_epoch})
    if error is not None:
        raise ValueError('invalid epoch marker: ' + error[1])
    return marker


def build_evidence(turn, *, marker=None, accounting=None):
    """Retain the interrupted-turn journey in a replayable, hash-bound record.

    ``turn`` is the M05 interrupted-turn projection of the handler row;
    ``marker`` the M06 epoch-discontinuity marker (None when the handler
    emitted no marker, which the diagnostic fails closed on); ``accounting``
    the optional M01 observation in the versioned oracle shape. Raises
    ValueError on any malformed part: retention never stores unverifiable
    content.
    """
    error = _turn_error(turn)
    if error is not None:
        raise ValueError('invalid interrupted-turn projection: ' + error[1])
    if marker is not None:
        error = _marker_error(marker, turn)
        if error is not None:
            raise ValueError('invalid epoch marker: ' + error[1])
    if accounting is not None:
        error = _accounting_error(accounting)
        if error is not None:
            raise ValueError('invalid accounting observation: ' + error)
    record = {'m05_turn': dict(turn), 'm06_epoch_marker': marker,
              'accounting': accounting}
    record['evidence_sha256'] = _evidence_hash(record)
    return record


def _fail(outcome, reason, record):
    turn = record.get('m05_turn') if type(record) is dict else None
    status = turn.get('status') if type(turn) is dict and type(turn.get('status')) is str else None
    return {
        'scope': SCOPE,
        'qualified': False,
        'outcome': outcome,
        'established': False,
        'classification': None,
        'epoch_discontinuity': False,
        'slot_mismatch': False,
        'm05_status': status,
        'm06_epoch_marker': None,
        'accounting_status': None,
        'reason': reason,
    }


def _classified(reason, *, classification, turn, marker, accounting_status):
    return {
        'scope': SCOPE,
        'qualified': False,
        'outcome': OUTCOME_CLASSIFIED,
        'established': True,
        'classification': classification,
        'epoch_discontinuity': classification == EPOCH_DISCONTINUITY,
        'slot_mismatch': classification == SLOT_MISMATCH,
        'm05_status': turn['status'],
        'm06_epoch_marker': dict(marker) if marker is not None else None,
        'accounting_status': accounting_status,
        'reason': reason,
    }


def _run_accounting(accounting):
    """Evaluate one same-epoch observation with the versioned contract."""
    try:
        result = ACCOUNTING.inspect_chat(
            accounting['response'], slot=accounting['slot'],
            expected_prompt=accounting['expected_prompt'],
            output_budget=accounting['output_budget'],
            guard=accounting['guard'])
        status = result['status']
    except (KeyError, TypeError, ValueError, IndexError):
        status = 'BLOCK_ACCOUNTING_MISSING_OR_INVALID'
    return status


def classify(record):
    """M01 context-accounting diagnostic over one retained journey record.

    Pure and deterministic: the record is never mutated, no external effect is
    performed, and every non-interpretable input ends in an explicit
    ``FAIL_CLOSED_*`` outcome with ``established`` False. ``established`` True
    means the classification is definite, not that anything is qualified.
    """
    if type(record) is not dict:
        return _fail(FAIL_MALFORMED,
                     'retained evidence must be a JSON object', record)
    unknown = set(record) - RECORD_KEYS
    if unknown:
        return _fail(FAIL_MALFORMED,
                     'retained evidence carries unknown keys ' + str(sorted(unknown)),
                     record)
    turn = record.get('m05_turn')
    if type(turn) is not dict:
        return _fail(FAIL_MALFORMED,
                     'retained evidence carries no m05_turn object', record)
    stored = record.get('evidence_sha256')
    try:
        computed = _evidence_hash(record) if type(stored) is str else None
    except (TypeError, ValueError, RecursionError):
        computed = None
    if computed is None or computed != stored:
        return _fail(FAIL_INTEGRITY,
                     'retained evidence hash missing or mismatching: the record '
                     'was altered after retention and is not replayable', record)
    error = _turn_error(turn)
    if error is not None:
        if error[0] == 'not_interrupted':
            return _fail(FAIL_NOT_INTERRUPTED, error[1], record)
        return _fail(FAIL_MALFORMED, 'invalid m05_turn projection: ' + error[1],
                     record)
    marker = record.get('m06_epoch_marker')
    if marker is None:
        return _fail(FAIL_MISSING_MARKER,
                     'm06 epoch marker absent from the retained interrupted-turn '
                     'evidence: an epoch discontinuity cannot be excluded, the '
                     'classification fails closed and the interrupted-turn '
                     'integration does not pass', record)
    error = _marker_error(marker, turn)
    if error is not None:
        outcome = (FAIL_INCONSISTENT_MARKER if error[0] == 'INCONSISTENT'
                   else FAIL_INVALID_MARKER)
        return _fail(outcome, 'm06 epoch marker rejected: ' + error[1], record)
    accounting = record.get('accounting')
    if accounting is not None:
        error = _accounting_error(accounting)
        if error is not None:
            return _fail(FAIL_MALFORMED,
                         'invalid accounting observation: ' + error, record)
    if marker['observed_epoch'] != turn['epoch']:
        return _classified(
            'm06 marker observed a policy-epoch counter reset (turn epoch '
            + str(marker['turn_epoch']) + ' -> observed epoch '
            + str(marker['observed_epoch']) + '): the interrupted turn is '
            'classified as an epoch discontinuity, not a slot mismatch; '
            'same-slot accounting is not comparable across the boundary',
            classification=EPOCH_DISCONTINUITY, turn=turn, marker=marker,
            accounting_status=(CROSS_EPOCH_UNEVALUATED
                               if accounting is not None else None))
    if accounting is None:
        return _fail(FAIL_ACCOUNTING_NOT_OBSERVED,
                     'same-epoch interrupted turn carries no accounting '
                     'observation: a slot mismatch cannot be excluded and the '
                     'classification fails closed', record)
    status = _run_accounting(accounting)
    if status == 'BLOCK_PROMPT_COUNT_MISMATCH':
        return _classified(
            'same-epoch accounting reports ' + status + ': the prompt count '
            'does not match the expected prompt of the declared slot; no epoch '
            'discontinuity is involved',
            classification=SLOT_MISMATCH, turn=turn, marker=marker,
            accounting_status=status)
    if status == 'ACCOUNTING_CONSISTENT_UNQUALIFIED':
        return _classified(
            'same-epoch accounting is consistent (' + status + '): the '
            'interruption is not explained by a slot mismatch or by an epoch '
            'discontinuity',
            classification=SAME_EPOCH_CONSISTENT, turn=turn, marker=marker,
            accounting_status=status)
    return _classified(
        'same-epoch accounting reports ' + status + ': no epoch discontinuity '
        'is involved and the observation is not a prompt-count slot mismatch',
        classification=SAME_EPOCH_BLOCK, turn=turn, marker=marker,
        accounting_status=status)


def replay(record, *, retained_verdict=None):
    """Replay retained evidence and report what survived the round-trip.

    Runs the same pure diagnostic over the stored record. The M05
    interrupted-turn status and the M06 cross-session counter reset are
    carried back out of the record; when the verdict retained at retention
    time is supplied, the replayed classification is compared against it.
    """
    verdict = classify(record)
    turn = record.get('m05_turn') if type(record) is dict else None
    marker = record.get('m06_epoch_marker') if type(record) is dict else None
    status_preserved = (
        type(turn) is dict
        and verdict['m05_status'] == turn.get('status')
        and verdict['m05_status'] in INTERRUPTED_STATUSES)
    if marker is None:
        marker_preserved = None  # nothing was retained to preserve
    else:
        marker_preserved = verdict['m06_epoch_marker'] == marker
    if retained_verdict is None:
        retained_match = None
    else:
        keys = ('outcome', 'classification', 'm05_status')
        retained_match = (
            type(retained_verdict) is dict
            and all(retained_verdict.get(key) == verdict[key] for key in keys))
    return dict(verdict, replay={
        'scope': REPLAY_SCOPE,
        'evidence_sha256': (record.get('evidence_sha256')
                            if type(record) is dict else None),
        'm05_status_preserved': status_preserved,
        'm06_marker_preserved': marker_preserved,
        'retained_verdict_match': retained_match,
    })


def main(argv=None):
    """Offline CLI: read one retained evidence record from stdin, print one
    verdict; exit 0 only when the classification is definite (established)."""
    if argv is not None:
        print('usage: cat evidence.json | python3 '
              'v27_m05_m01_m06_interrupted_turn_epoch_discontinuity.py',
              file=sys.stderr)
        return 2
    try:
        raw = sys.stdin.buffer.read(65537)
        if len(raw) > 65536:
            raise ValueError('oversized evidence record')
        record = json.loads(raw.decode('utf-8'))
    except (ValueError, UnicodeError, RecursionError):
        verdict = _fail(FAIL_MALFORMED, 'retained evidence is not readable JSON',
                        None)
    else:
        verdict = classify(record)
    print(json.dumps(verdict, sort_keys=True, ensure_ascii=False))
    return 0 if verdict['established'] else 2


if __name__ == '__main__':
    sys.exit(main())
