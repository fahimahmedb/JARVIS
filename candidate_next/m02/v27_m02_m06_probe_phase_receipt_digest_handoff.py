"""M02 probe-phase exact counts to M06 review receipt digest handoff."""
import hashlib
import json
import re

_SHA64 = re.compile(r'^[0-9a-f]{64}$')
_SCHEMA = 'jarvis/probe_phase_receipt/v1'
_HANDOFF_SCHEMA = 'jarvis/probe_phase_readback/v1'


def _canonical(payload):
    return json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')


def _sha(obj):
    return hashlib.sha256(_canonical(obj)).hexdigest()


def probe_phase_receipt(family, *, epoch, build, exact_counts, seq=0):
    """Emit a probe-phase receipt carrying exact counts with a content digest."""
    if not isinstance(exact_counts, dict) or not exact_counts:
        raise ValueError('exact_counts must be a non-empty dict')
    if any(type(v) is not int or v < 0 for v in exact_counts.values()):
        raise ValueError('exact_counts values must be non-negative ints')
    body = {
        'schema': _SCHEMA,
        'phase': 'probe',
        'family': family,
        'epoch': epoch,
        'build': build,
        'seq': seq,
        'exact_counts': dict(exact_counts),
        'model_calls': 0,
    }
    body['receipt_sha256'] = _sha(body)
    return body


def probe_phase_digest(receipt):
    """Extract the embedded receipt_sha256 from a probe-phase receipt."""
    if not isinstance(receipt, dict):
        return None
    return receipt.get('receipt_sha256')


def probe_phase_readback(receipt, expected_sha256):
    """Read back receipt identity; fail closed on mismatch or missing reference."""
    base = dict(scope='probe_phase_readback', positive=False, real_review_claimed=False)
    observed = probe_phase_digest(receipt)
    if expected_sha256 is None or expected_sha256 == '':
        return dict(base, reason='EXPECTED_REFERENCE_MISSING', observed_sha256=observed)
    if not isinstance(expected_sha256, str) or not _SHA64.fullmatch(expected_sha256):
        return dict(base, reason='EXPECTED_REFERENCE_INVALID', observed_sha256=observed)
    if observed is None:
        return dict(base, reason='RECEIPT_DIGEST_MISSING', observed_sha256=None)
    body = {k: v for k, v in receipt.items() if k != 'receipt_sha256'}
    if not _SHA64.fullmatch(observed):
        return dict(base, reason='OBSERVED_DIGEST_MALFORMED', observed_sha256=observed)
    if _sha(body) != observed:
        return dict(base, reason='RECEIPT_INTEGRITY_DRIFT', observed_sha256=observed)
    if observed != expected_sha256:
        return dict(base, reason='EXPECTED_REFERENCE_DIFFERENT', observed_sha256=observed)
    return dict(base, positive=True, reason=None, observed_sha256=observed,
                identity_match=True, schema=receipt.get('schema'),
                phase=receipt.get('phase'), family=receipt.get('family'),
                epoch=receipt.get('epoch'), build=receipt.get('build'),
                exact_counts=dict(receipt['exact_counts']))


def probe_phase_handoff(family, *, epoch, build, exact_counts, seq=0):
    """Convenience: produce receipt + readback result in one call."""
    receipt = probe_phase_receipt(family, epoch=epoch, build=build,
                                  exact_counts=exact_counts, seq=seq)
    digest = probe_phase_digest(receipt)
    result = probe_phase_readback(receipt, digest)
    return dict(receipt=receipt, readback=result, digest=digest)
