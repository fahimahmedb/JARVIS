"""M02 refusal tie explanation to M06 retained-pilot receipt readback."""
import hashlib
import json
import re

_SHA64 = re.compile(r'^[0-9a-f]{64}$')
SCHEMA = 'm02.v27.refusal_tie_receipt_handoff.v1'
HANDOFF_SCHEMA = 'm06.v27.refusal_tie_handoff.v1'


def _sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def emit_tie_explanation(turn_id, receipt_id, tie_reason):
    if not isinstance(receipt_id, str) or not receipt_id.strip():
        raise ValueError('MISSING_RECEIPT_ID')
    if not isinstance(tie_reason, str) or not tie_reason.strip():
        raise ValueError('MISSING_TIE_REASON')
    if not isinstance(turn_id, str) or not turn_id.strip():
        raise ValueError('MISSING_TURN_ID')
    return {
        'schema': SCHEMA,
        'turn_id': turn_id,
        'receipt_id': receipt_id,
        'tie_reason': tie_reason,
        'source': 'M02',
        'payload_sha256': _sha({'turn_id': turn_id, 'receipt_id': receipt_id, 'tie_reason': tie_reason}),
    }


def handoff_to_m06(explanation):
    if explanation.get('schema') != SCHEMA:
        raise ValueError('SCHEMA_MISMATCH')
    if explanation.get('source') != 'M02':
        raise ValueError('SOURCE_MISMATCH')
    if explanation.get('payload_sha256') != _sha({
        'turn_id': explanation['turn_id'],
        'receipt_id': explanation['receipt_id'],
        'tie_reason': explanation['tie_reason'],
    }):
        raise ValueError('PAYLOAD_DIGEST_DRIFT')
    return {
        'schema': HANDOFF_SCHEMA,
        'turn_id': explanation['turn_id'],
        'receipt_id': explanation['receipt_id'],
        'tie_reason': explanation['tie_reason'],
        'payload_sha256': explanation['payload_sha256'],
    }


def m06_readback(handoff, expected_receipt_id, expected_tie_reason):
    base = {'positive': False, 'scope': 'm06.refusal_tie_readback', 'reason': None}
    if handoff.get('schema') != HANDOFF_SCHEMA:
        return dict(base, reason='HANDOFF_SCHEMA_INVALID')
    if not isinstance(expected_receipt_id, str) or not expected_receipt_id:
        return dict(base, reason='EXPECTED_RECEIPT_ID_MISSING')
    if not isinstance(expected_tie_reason, str) or not expected_tie_reason:
        return dict(base, reason='EXPECTED_TIE_REASON_MISSING')
    if handoff.get('receipt_id') != expected_receipt_id:
        return dict(base, reason='RECEIPT_ID_MISMATCH',
                    observed=handoff.get('receipt_id'), expected=expected_receipt_id)
    if handoff.get('tie_reason') != expected_tie_reason:
        return dict(base, reason='TIE_REASON_MISMATCH',
                    observed=handoff.get('tie_reason'), expected=expected_tie_reason)
    if handoff.get('payload_sha256') != _sha({
        'turn_id': handoff['turn_id'], 'receipt_id': handoff['receipt_id'],
        'tie_reason': handoff['tie_reason'],
    }):
        return dict(base, reason='PAYLOAD_DIGEST_DRIFT')
    return dict(base, positive=True, reason=None,
                receipt_id=handoff['receipt_id'],
                tie_reason=handoff['tie_reason'],
                turn_id=handoff['turn_id'])
