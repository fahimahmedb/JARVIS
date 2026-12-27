import hashlib, json, copy, re

VERDICT_PASS = 'PASS'
VERDICT_BLOCK = 'BLOCK'
STATUS_COMMITTED = 'COMMITTED'
STATUS_IDEMPOTENT = 'IDEMPOTENT'
STATUS_STAGED = 'STAGED'
STATUS_REJECTED = 'REJECTED'
STATUS_ROLLED_BACK = 'ROLLED_BACK'
STATUS_NO_STAGED = 'NO_STAGED'
SCHEMA = 'm02.provenance_handoff.v1'
REQUIRED_FIELDS = ('handoff_id', 'source_revision', 'provenance', 'payload_sha256')
HEX40_RE = re.compile(r'^[0-9a-fA-F]{40}$')
HEX64_RE = re.compile(r'^[0-9a-fA-F]{64}$')


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def validate_envelope(envelope):
    if not isinstance(envelope, dict):
        return False, 'SCHEMA_MALFORMED: envelope must be dict'
    for field in REQUIRED_FIELDS:
        if field not in envelope:
            return False, f'SCHEMA_MISSING_FIELD: {field}'
        if not isinstance(envelope[field], str) or not envelope[field].strip():
            return False, f'SCHEMA_EMPTY_FIELD: {field}'
    if not HEX40_RE.match(envelope['source_revision']):
        return False, 'SCHEMA_INVALID_REVISION: source_revision must be 40 hex chars'
    if not HEX64_RE.match(envelope['payload_sha256']):
        return False, 'SCHEMA_INVALID_PAYLOAD: payload_sha256 must be 64 hex chars'
    return True, None


def accept_known_revision(revision, known_revisions):
    if revision not in known_revisions:
        return False, 'STALE_REVISION: not in accepted set'
    return True, None


def new_state():
    st = {'schema': SCHEMA, 'handoffs': {}, 'staged': None}
    st['state_sha256'] = _compute_sha(st)
    return st


def _compute_sha(state):
    body = {k: v for k, v in state.items() if k != 'state_sha256'}
    return _digest(body)


def _finalize(state):
    state['state_sha256'] = _compute_sha(state)
    return state


def _precheck(envelope, known_revisions, current_time, envelope_time):
    valid, err = validate_envelope(envelope)
    if not valid:
        return {'status': STATUS_REJECTED, 'error': err, 'receipt': None}
    ok, err = accept_known_revision(envelope['source_revision'], known_revisions)
    if not ok:
        return {'status': STATUS_REJECTED, 'error': err, 'receipt': None}
    if envelope_time < current_time:
        return {'status': STATUS_REJECTED,
                'error': 'ENVELOPE_EXPIRED: envelope_time before current_time',
                'receipt': None}
    return None


def _make_receipt(envelope):
    return {'handoff_id': envelope['handoff_id'],
            'receipt_sha256': _digest(envelope),
            'source_revision': envelope['source_revision'],
            'payload_sha256': envelope['payload_sha256']}


def _existing_outcome(state, envelope):
    hid = envelope['handoff_id']
    if hid in state['handoffs']:
        existing = state['handoffs'][hid]
        if existing['receipt']['receipt_sha256'] != _digest(envelope):
            return {'status': STATUS_REJECTED,
                    'error': 'IDEMPOTENCY_CONFLICT: full envelope mismatch',
                    'state': state, 'receipt': None}
        return {'status': STATUS_IDEMPOTENT, 'error': None, 'state': state,
                'receipt': existing['receipt']}
    return None


def attempt_handoff(state, envelope, known_revisions, current_time, envelope_time):
    pre = _precheck(envelope, known_revisions, current_time, envelope_time)
    if pre is not None:
        pre['state'] = state
        return pre
    prior = _existing_outcome(state, envelope)
    if prior is not None:
        return prior
    receipt = _make_receipt(envelope)
    new_st = copy.deepcopy(state)
    new_st['handoffs'][envelope['handoff_id']] = {
        'envelope': copy.deepcopy(envelope), 'receipt': receipt}
    new_st['staged'] = None
    _finalize(new_st)
    return {'status': STATUS_COMMITTED, 'error': None, 'state': new_st, 'receipt': receipt}


def replay_handoff(state, envelope, known_revisions, current_time, envelope_time):
    return attempt_handoff(state, envelope, known_revisions, current_time, envelope_time)


def stage_handoff(state, envelope, known_revisions, current_time, envelope_time):
    pre = _precheck(envelope, known_revisions, current_time, envelope_time)
    if pre is not None:
        pre['state'] = state
        return pre
    prior = _existing_outcome(state, envelope)
    if prior is not None:
        return prior
    receipt = _make_receipt(envelope)
    new_st = copy.deepcopy(state)
    new_st['staged'] = {'envelope': copy.deepcopy(envelope), 'receipt': receipt}
    _finalize(new_st)
    return {'status': STATUS_STAGED, 'error': None, 'state': new_st, 'receipt': receipt}


def commit_staged(state):
    if state['staged'] is None:
        return {'status': STATUS_NO_STAGED, 'state': state}
    new_st = copy.deepcopy(state)
    hid = new_st['staged']['receipt']['handoff_id']
    receipt = new_st['staged']['receipt']
    new_st['handoffs'][hid] = copy.deepcopy(new_st['staged'])
    new_st['staged'] = None
    _finalize(new_st)
    return {'status': STATUS_COMMITTED, 'state': new_st, 'receipt': receipt}


def rollback(state):
    if state['staged'] is None:
        return {'status': STATUS_NO_STAGED, 'state': state}
    new_st = copy.deepcopy(state)
    new_st['staged'] = None
    _finalize(new_st)
    return {'status': STATUS_ROLLED_BACK, 'state': new_st}


def inspect_state(state):
    sha_ok = state.get('state_sha256') == _compute_sha(state)
    staged_clear = state['staged'] is None
    return {'consistent': sha_ok and staged_clear, 'staged_is_none': staged_clear,
            'sha_valid': sha_ok, 'handoff_count': len(state['handoffs'])}
