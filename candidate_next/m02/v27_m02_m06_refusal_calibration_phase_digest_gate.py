"""M02 refusal calibration phase label to M06 review receipt digest readback gate."""
import hashlib
import json

SCHEMA = 'v27_m02_m06_refusal_calibration_phase_digest_gate.v1'
_CALIBRATION_LABEL = 'refusal_calibration'


def _sha(obj):
    raw = json.dumps(obj, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()


def build_probe_calibration_receipt(phase_receipts, *, epoch, build, phase_label=None):
    """Build a calibration receipt from M02 probe-phase exact-count receipts."""
    if not isinstance(phase_receipts, list) or len(phase_receipts) == 0:
        raise ValueError('PHASE_RECEIPTS_REQUIRED')
    if phase_label is None:
        phase_label = _CALIBRATION_LABEL
    if not isinstance(phase_label, str) or phase_label == '':
        raise ValueError('PHASE_LABEL_INVALID')
    exact_counts = {}
    for r in phase_receipts:
        if not isinstance(r, dict):
            raise ValueError('RECEIPT_MALFORMED')
        fam = r.get('family')
        if fam is None:
            raise ValueError('RECEIPT_FAMILY_MISSING')
        exact_counts[fam] = exact_counts.get(fam, 0) + 1
    return {
        'schema': SCHEMA,
        'phase_label': phase_label,
        'epoch': epoch,
        'build': build,
        'exact_counts': exact_counts,
        'receipt_count': len(phase_receipts),
    }


def parse_m02_probe_stdout(stdout_json, *, epoch, build, phase_label=None):
    """Parse M02 phase_stdout output into a calibration receipt."""
    if not isinstance(stdout_json, str) or stdout_json == '':
        raise ValueError('PROBE_STDOUT_EMPTY')
    try:
        payload = json.loads(stdout_json)
    except (ValueError, TypeError):
        raise ValueError('PROBE_STDOUT_MALFORMED')
    if not isinstance(payload, dict):
        raise ValueError('PROBE_STDOUT_MALFORMED')
    receipts = payload.get('receipts')
    if not isinstance(receipts, list) or len(receipts) == 0:
        raise ValueError('PROBE_RECEIPTS_MISSING')
    if payload.get('epoch') != epoch:
        raise ValueError('EPOCH_MISMATCH')
    if payload.get('build') != build:
        raise ValueError('BUILD_MISMATCH')
    return build_probe_calibration_receipt(receipts, epoch=epoch, build=build, phase_label=phase_label)


def calibration_digest_readback(receipt, *, expected_label, expected_counts, expected_digest=None):
    """Readback: validate phase label, exact counts, and digest match."""
    base = {'positive': False, 'schema': SCHEMA, 'phase_label': None, 'exact_counts': None,
            'digest': None, 'reason': None}
    if not isinstance(receipt, dict):
        return dict(base, reason='RECEIPT_NOT_DICT')
    if receipt.get('schema') != SCHEMA:
        return dict(base, reason='SCHEMA_MISMATCH')
    label = receipt.get('phase_label')
    if label is None or label == '':
        return dict(base, reason='PHASE_LABEL_MISSING')
    if label != expected_label:
        return dict(base, reason='PHASE_LABEL_MISMATCH', phase_label=label)
    counts = receipt.get('exact_counts')
    if counts is None:
        return dict(base, reason='EXACT_COUNTS_MISSING', phase_label=label)
    if counts != expected_counts:
        return dict(base, reason='EXACT_COUNT_MISMATCH', phase_label=label, exact_counts=counts)
    digest = _sha(receipt)
    if expected_digest is not None and digest != expected_digest:
        return dict(base, reason='DIGEST_MISMATCH', phase_label=label, exact_counts=counts, digest=digest)
    return dict(base, positive=True, phase_label=label, exact_counts=counts,
                digest=digest, reason=None)


def duplicate_label_check(receipts):
    """Return True if any phase_label appears more than once across receipts."""
    seen = set()
    for r in receipts:
        lbl = r.get('phase_label') if isinstance(r, dict) else None
        if lbl in seen:
            return True
        seen.add(lbl)
    return False
