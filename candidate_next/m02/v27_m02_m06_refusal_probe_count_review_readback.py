"""M02 refusal probe exact-count receipt to M06 review receipt digest readback."""
import hashlib
import json
import re

_SHA64 = re.compile(r'^[0-9a-f]{64}$')
_SCHEMA = 'jarvis.m02.refusal_probe_count.v27'
_READBACK_SCOPE = 'm02_to_m06_probe_count_handoff'
_VALID_PHASES = frozenset(('train', 'use', 'probe'))


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def _observed_digest(receipt):
    if not isinstance(receipt, dict) or 'count_sha256' not in receipt:
        return None
    val = receipt['count_sha256']
    return val if _SHA64.match(val) else None


def build_probe_count_receipt(probes, *, phase, epoch, build):
    """Build an exact-count receipt from probe refusal turns."""
    if phase not in _VALID_PHASES:
        raise ValueError('unknown phase')
    if not isinstance(probes, list):
        raise TypeError('probes must be a list')
    for p in probes:
        if not isinstance(p, dict) or 'outcome' not in p or p['outcome'] != 'refused':
            raise ValueError('all probes must be refused')
    count = len(probes)
    core = {
        'schema': _SCHEMA,
        'phase': phase,
        'epoch': epoch,
        'build': build,
        'count': count,
        'probes_digest': _digest([dict(p) for p in probes]),
    }
    core['count_sha256'] = _digest(core)
    return core


def readback_count_digest(receipt, expected_sha256):
    """Read back the count digest against a retained reference."""
    base = dict(scope=_READBACK_SCOPE, positive=False, reason=None, check_code=None)
    if expected_sha256 is None or expected_sha256 == '':
        return dict(base, reason='EXPECTED_REFERENCE_MISSING')
    if not isinstance(expected_sha256, str) or not _SHA64.match(expected_sha256):
        return dict(base, reason='EXPECTED_REFERENCE_INVALID')
    if not isinstance(receipt, dict):
        return dict(base, reason='RECEIPT_MALFORMED')
    observed = _observed_digest(receipt)
    if observed is None:
        return dict(base, reason='OBSERVED_DIGEST_MISSING')
    if observed != expected_sha256:
        return dict(base, reason='DIGEST_MISMATCH', check_code='MISMATCH')
    return dict(base, positive=True, reason=None, check_code='PASSED')


def handoff_to_review(m02_receipt, m06_readback):
    """Validate M02 exact-count receipt against M06 review digest readback."""
    errors = []
    if not m06_readback.get('positive'):
        errors.append('READBACK_NOT_POSITIVE')
    if m02_receipt.get('count') is None:
        errors.append('M02_COUNT_MISSING')
    phase = m02_receipt.get('phase')
    if phase is None:
        errors.append('M02_PHASE_MISSING')
    elif phase not in _VALID_PHASES:
        errors.append('M02_PHASE_INVALID')
    if m06_readback.get('phase') is not None and m06_readback['phase'] != phase:
        errors.append('PHASE_LABEL_MISMATCH')
    if m06_readback.get('count') is not None and m06_readback['count'] != m02_receipt.get('count'):
        errors.append('COUNT_MISMATCH')
    zero_fill = m02_receipt.get('count') == 0 and m06_readback.get('count', -1) != 0
    if zero_fill:
        errors.append('ZERO_FILL_DETECTED')
    return dict(valid=not errors, errors=errors, phase=phase,
                m02_count=m02_receipt.get('count'),
                m06_count=m06_readback.get('count'))
