"""M02->M06 refusal calibration receipt ordering gate.

Wired to real v30 receipt constructors and M06 quote_neighbours validator.
Enforces strict train-before-use phase ordering beyond mere monotonic seq.
"""

import sys
import pathlib

_here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_here))
sys.path.insert(0, str(_here.parent / 'm06'))

from v30_owner_probe_phase_receipt_exact_counts import train_receipt, use_receipt
from owner_1227f_l10_receipt_quote_left_right_context import quote_neighbours


def emit_calibration_receipts(family, *, epoch, build, lesson_tid, program,
                              control_tid, points, retirement_tid):
    """Emit ordered M02 receipts via real v30 constructors; train seq < use seq."""
    tr = train_receipt(family, epoch=epoch, build=build, lesson_tid=lesson_tid,
                       program=program, control_tid=control_tid, seq=0)
    ur = use_receipt(family, epoch=epoch, build=build, lesson_tid=lesson_tid,
                     program=program, points=points,
                     retirement_tid=retirement_tid, seq=1)
    return [tr, ur]


def verify_calibration_gate(m02_receipts, m06_confirmation, *, epoch, build):
    """Verify M02->M06 handoff. Enforces train-before-use ordering.

    m06_confirmation must contain confirmed_train_count, confirmed_use_count,
    epoch, and a quote_context string validated by M06 quote_neighbours.
    """
    reasons = []

    if not isinstance(m02_receipts, list) or len(m02_receipts) == 0:
        return {'accepted': False, 'reasons': ['M02_RECEIPT_MISSING']}
    if not isinstance(m06_confirmation, dict):
        return {'accepted': False, 'reasons': ['M06_CONFIRMATION_MALFORMED']}

    seen_ids = set()
    seen_receipts = []
    for r in m02_receipts:
        if not isinstance(r, dict):
            reasons.append('RECEIPT_MALFORMED')
            continue
        rid = r.get('receipt_id')
        if rid in seen_ids:
            reasons.append('REPLAY_DETECTED')
            continue
        seen_ids.add(rid)
        if r.get('epoch') != epoch:
            reasons.append('EPOCH_MISMATCH')
        if r.get('build') != build:
            reasons.append('BUILD_MISMATCH')
        seen_receipts.append(r)

    train_seqs = [r['seq'] for r in seen_receipts if r.get('phase') == 'train']
    use_seqs = [r['seq'] for r in seen_receipts if r.get('phase') == 'use']

    if not train_seqs:
        reasons.append('NO_TRAIN_RECEIPTS')
    if not use_seqs:
        reasons.append('NO_USE_RECEIPTS')
    if train_seqs and use_seqs and max(train_seqs) >= min(use_seqs):
        reasons.append('TRAIN_NOT_BEFORE_USE')

    exact_counts = {'train': len(train_seqs), 'use': len(use_seqs)}

    ctrl_fail = any(
        r.get('phase') == 'train' and
        (not isinstance(r.get('control'), dict) or
         r['control'].get('outcome') != 'refused')
        for r in seen_receipts)
    if ctrl_fail:
        reasons.append('CONTROL_NOT_REFUSED')

    ret_fail = any(
        r.get('phase') == 'use' and
        (not isinstance(r.get('retirement'), dict) or
         not r['retirement'].get('retired'))
        for r in seen_receipts)
    if ret_fail:
        reasons.append('NOT_RETIRED')

    if m06_confirmation.get('epoch') != epoch:
        reasons.append('M06_EPOCH_MISMATCH')
    if m06_confirmation.get('confirmed_train_count') != exact_counts['train']:
        reasons.append('TRAIN_COUNT_MISMATCH')
    if m06_confirmation.get('confirmed_use_count') != exact_counts['use']:
        reasons.append('USE_COUNT_MISMATCH')

    ctx = m06_confirmation.get('quote_context')
    if isinstance(ctx, str):
        try:
            quote_neighbours(ctx, 'refused', refusal=ValueError)
        except (ValueError, Exception):
            reasons.append('M06_QUOTE_CONTEXT_INVALID')
    else:
        reasons.append('M06_QUOTE_CONTEXT_MISSING')

    unique = sorted(set(reasons))
    return {'accepted': len(unique) == 0, 'reasons': unique,
            'exact_counts': exact_counts}
