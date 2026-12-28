"""M01 numeric type -> M06 digest readback cross-module gate."""
import hashlib, json


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def validate_manifest_numeric_type(manifest):
    """Validate all entries have numeric type field. Reject before readback."""
    if not isinstance(manifest, list):
        raise ValueError('manifest must be a list')
    for entry in manifest:
        if not isinstance(entry, dict):
            raise ValueError('entry must be a mapping')
        if 'type' not in entry:
            raise ValueError('missing declared numeric type')
        t = entry['type']
        if t is None or isinstance(t, bool) or not isinstance(t, int):
            raise ValueError('type field is not numeric')
    return {'status': 'NUMERIC_TYPE_ACCEPTED', 'count': len(manifest)}


def gate_readback(manifest, receipt, handoff, expected_sha256):
    """Cross-module gate: validate M01 numeric type then M06 readback digest.

    Returns pass/fail evidence. Non-numeric type rejects before readback.
    Digest mismatch blocks and records negative evidence.
    """
    numeric = validate_manifest_numeric_type(manifest)
    manifest_digest = _digest(manifest)

    from candidate_next.m06.owner_1227d_review_receipt_digest_readback import read_review_identity
    rb = read_review_identity(receipt, handoff, expected_sha256)

    if not rb.get('positive'):
        return {'status': 'GATE_BLOCKED', 'phase': 'M06_READBACK', 'reason': rb.get('reason'),
                'manifest_digest': manifest_digest, 'numeric': numeric, 'readback': rb}

    received_digest = rb.get('review_sha256')
    if received_digest != expected_sha256:
        return {'status': 'GATE_BLOCKED', 'phase': 'DIGEST_MISMATCH',
                'reason': 'DIGEST_MISMATCH', 'manifest_digest': manifest_digest,
                'expected': expected_sha256, 'received': received_digest,
                'numeric': numeric, 'readback': rb}

    return {'status': 'GATE_PASSED', 'manifest_digest': manifest_digest,
            'retained_digest': expected_sha256, 'numeric': numeric,
            'readback_positive': True, 'cross_module_receipt': {
                'm01_scope': numeric, 'm06_scope': rb.get('scope'),
                'identity': rb.get('identity'), 'digest': expected_sha256}}
