"""Rollback evidence retention and restart idempotency gate (M01-M06)."""
import hashlib, json, os, re, tempfile
from pathlib import Path

_HEX64 = re.compile(r'^[0-9a-f]{64}$')
STAGES = ('M01', 'M02', 'M03', 'M04', 'M05', 'M06')

class RollbackGateError(RuntimeError):
    def __init__(self, reason: str, detail: str):
        super().__init__(f'{reason}: {detail}')
        self.reason = reason
        self.detail = detail

def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()

def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)

def _validate_record(rec: dict) -> None:
    if not isinstance(rec, dict):
        raise RollbackGateError('CORRUPT_SNAPSHOT', 'record is not a dict')
    d = rec.get('digest')
    if not isinstance(d, str) or not _HEX64.match(d):
        raise RollbackGateError('CORRUPT_SNAPSHOT', f'invalid digest in record: {d!r}')
    if rec.get('stage') not in STAGES:
        raise RollbackGateError('CORRUPT_SNAPSHOT', f'invalid stage in record: {rec.get("stage")!r}')
    if not isinstance(rec.get('step'), str) or not rec['step']:
        raise RollbackGateError('CORRUPT_SNAPSHOT', 'invalid step in record')
    if not isinstance(rec.get('rollback_payload'), dict):
        raise RollbackGateError('CORRUPT_SNAPSHOT', 'invalid rollback_payload in record')

class EvidenceStore:
    """File-backed evidence store; survives process restart via disk persistence."""
    def __init__(self, path: str | None = None):
        self._path = path or os.path.join(tempfile.gettempdir(), f'_rb_ev_{os.getpid()}.json')
        self._records: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if os.path.isfile(self._path):
            try:
                raw = Path(self._path).read_text(encoding='utf-8')
                parsed = json.loads(raw)
            except (json.JSONDecodeError, OSError) as exc:
                raise RollbackGateError('CORRUPT_SNAPSHOT', str(exc))
            if not isinstance(parsed, dict):
                raise RollbackGateError('CORRUPT_SNAPSHOT', 'restored data is not a dict')
            for k, v in parsed.items():
                _validate_record(v)
            self._records = parsed

    def _flush(self) -> None:
        dir_name = os.path.dirname(self._path) or '.'
        fd = None
        tmp_path = None
        try:
            fd, tmp_path = tempfile.mkstemp(dir=dir_name, prefix='.rb_ev_', suffix='.tmp')
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                fd = None
                f.write(_canonical(self._records))
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, self._path)
            tmp_path = None
        finally:
            if fd is not None:
                os.close(fd)
            if tmp_path is not None:
                try: os.unlink(tmp_path)
                except OSError: pass

    @property
    def count(self) -> int:
        return len(self._records)

    @property
    def path(self) -> str:
        return self._path

class RollbackGate:
    """Idempotent rollback evidence gate keyed per (release_id, stage, step)."""
    def __init__(self, store: EvidenceStore | None = None):
        self._store = store or EvidenceStore()

    @property
    def store(self) -> EvidenceStore:
        return self._store

    def _key(self, release_id: str, stage: str, step: str) -> str:
        return _canonical({'release_id': release_id, 'stage': stage, 'step': step})

    def record_rollback(self, release_id: str, stage: str, step: str, rollback_payload: dict) -> str:
        if not release_id or not isinstance(release_id, str):
            raise RollbackGateError('INVALID_ID', 'release_id must be a non-empty string')
        if stage not in STAGES:
            raise RollbackGateError('INVALID_STAGE', f'stage must be one of {STAGES}')
        if not step or not isinstance(step, str):
            raise RollbackGateError('INVALID_STEP', 'step must be a non-empty string')
        if not isinstance(rollback_payload, dict):
            raise RollbackGateError('INVALID_PAYLOAD', 'rollback_payload must be a dict')
        key = self._key(release_id, stage, step)
        if key in self._store._records:
            existing_payload = self._store._records[key]['rollback_payload']
            if _canonical(existing_payload) != _canonical(rollback_payload):
                raise RollbackGateError('PAYLOAD_CONFLICT',
                    f'replay payload mismatch for key {key}')
            return self._store._records[key]['digest']
        raw = _canonical(rollback_payload).encode('utf-8')
        evidence_digest = _sha256(raw)
        self._store._records[key] = {
            'digest': evidence_digest, 'stage': stage, 'step': step,
            'rollback_payload': rollback_payload,
        }
        self._store._flush()
        return evidence_digest

    def get_evidence(self, release_id: str, stage: str, step: str) -> dict:
        key = self._key(release_id, stage, step)
        if key not in self._store._records:
            raise RollbackGateError('NOT_FOUND', f'no evidence for {release_id}/{stage}/{step}')
        return dict(self._store._records[key])

    def verify_digest(self, release_id: str, stage: str, step: str, expected_digest: str) -> bool:
        evidence = self.get_evidence(release_id, stage, step)
        if not isinstance(expected_digest, str) or not _HEX64.match(expected_digest):
            raise RollbackGateError('INVALID_DIGEST', 'expected_digest must be 64 lowercase hex chars')
        return evidence['digest'] == expected_digest
