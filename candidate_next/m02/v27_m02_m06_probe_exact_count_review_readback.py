"""Bridge M02 probe exact-count receipts to M06 review readback validation."""
import hashlib
import json
import re

_SHA64 = re.compile(r'^[0-9a-f]{64}$')
_COUNT_FIELDS = ('model_calls', 'seq')
_POINT_COUNT_FIELDS = ('points_count', 'retirement_present')


def _sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def build_exact_count_receipt(m02_receipt):
    """Extract exact probe counts from an M02 phase receipt into a sealed record."""
    if not isinstance(m02_receipt, dict):
        raise TypeError('m02_receipt must be dict')
    phase = m02_receipt.get('phase')
    if phase not in ('train', 'use'):
        raise ValueError('phase must be train or use')
    counts = {}
    for field in _COUNT_FIELDS:
        val = m02_receipt.get(field)
        if val is None:
            raise KeyError('missing count field: %s' % field)
        if not isinstance(val, int):
            raise TypeError('count field %s must be int' % field)
        counts[field] = val
    points = m02_receipt.get('points', [])
    counts['points_count'] = len(points)
    counts['retirement_present'] = 1 if m02_receipt.get('retirement') is not None else 0
    family = m02_receipt.get('family')
    lesson_tid = m02_receipt.get('lesson_tid')
    if not family or not lesson_tid:
        raise KeyError('family and lesson_tid required')
    identity = _sha({'family': family, 'lesson_tid': lesson_tid, 'phase': phase, **counts})
    return {'count_sha256': identity, 'phase': phase, 'family': family,
            'lesson_tid': lesson_tid, 'counts': dict(counts),
            'receipt_id': m02_receipt.get('receipt_id', '')}


def build_review_readback_context(exact_count_receipt, review_receipt, handoff, expected_sha256):
    """Bind M02 exact counts into M06 review readback and verify identity."""
    base = {'positive': False, 'reason': None, 'check_code': None,
            'real_review_claimed': False, 'authority_granted': False}
    if not isinstance(exact_count_receipt, dict) or 'count_sha256' not in exact_count_receipt:
        return dict(base, reason='M02_EXACT_COUNT_MISSING')
    if not isinstance(review_receipt, dict) or 'review_sha256' not in review_receipt:
        return dict(base, reason='REVIEW_RECEIPT_MALFORMED')
    if expected_sha256 is None or (isinstance(expected_sha256, str) and not _SHA64.fullmatch(expected_sha256)):
        return dict(base, reason='EXPECTED_REFERENCE_INVALID')
    if review_receipt['review_sha256'] != expected_sha256:
        return dict(base, reason='EXPECTED_REFERENCE_DIFFERENT',
                    review_sha256=review_receipt['review_sha256'])
    counts = exact_count_receipt.get('counts', {})
    for field in _COUNT_FIELDS + _POINT_COUNT_FIELDS:
        if field not in counts:
            return dict(base, reason='COUNT_FIELD_MISSING:%s' % field)
    recomputed = _sha({'family': exact_count_receipt['family'],
                       'lesson_tid': exact_count_receipt['lesson_tid'],
                       'phase': exact_count_receipt['phase'], **counts})
    if recomputed != exact_count_receipt['count_sha256']:
        return dict(base, reason='COUNT_IDENTITY_DRIFT')
    return dict(base, positive=True, reason=None, check_code='PASSED',
                review_sha256=review_receipt['review_sha256'],
                count_sha256=exact_count_receipt['count_sha256'],
                counts=dict(counts), exact_phase=exact_count_receipt['phase'])


def readback_with_count_guard(review_receipt, handoff, expected_sha256, exact_count_receipt):
    """M06 readback boundary that refuses without matching M02 exact-count receipt."""
    if exact_count_receipt is None:
        return {'positive': False, 'reason': 'NO_EXACT_COUNT_RECEIPT',
                'check_code': None, 'real_review_claimed': False, 'authority_granted': False}
    return build_review_readback_context(exact_count_receipt, review_receipt, handoff, expected_sha256)
