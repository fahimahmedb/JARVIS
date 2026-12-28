"""Restart-safe idempotent release reconciliation with schema boundary gate."""
from __future__ import annotations
import hashlib, json, os
from typing import Any, Mapping
from release_inventory import (InventoryError, build_inventory, canonical, digest,
                                inventory_hash, inventory_payload)

SCHEMA_KEYS_REQUIRED = frozenset(('schema', 'source_version', 'files'))
FILE_KEYS_REQUIRED = frozenset(('path', 'sha256', 'size', 'containment'))
MAX_PATH_LEN = 2048
MAX_FILES = 4096
VALID_SCHEMA = 'release/1'
VALID_CONTAINMENT = frozenset(('package-contained', 'external-ref'))
HEX_DIGITS = frozenset('0123456789abcdef')


class SchemaGateError(RuntimeError):
    def __init__(self, reason: str, detail: str = ''):
        super().__init__(f'{reason}: {detail}' if detail else reason)
        self.reason = reason
        self.detail = detail


def _is_valid_sha256(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != 64:
        return False
    return all(c in HEX_DIGITS for c in value)


def validate_schema(receipt: Mapping) -> None:
    if not isinstance(receipt, Mapping):
        raise SchemaGateError('SCHEMA_REJECTED', f'expected Mapping, got {type(receipt).__name__}')
    missing = SCHEMA_KEYS_REQUIRED - set(receipt.keys())
    if missing:
        raise SchemaGateError('SCHEMA_REJECTED', f'missing keys: {sorted(missing)}')
    if receipt['schema'] != VALID_SCHEMA:
        raise SchemaGateError('SCHEMA_REJECTED', f'schema must be {VALID_SCHEMA!r}, got {receipt["schema"]!r}')
    sv = receipt['source_version']
    if not isinstance(sv, str) or not sv.strip():
        raise SchemaGateError('SCHEMA_REJECTED', 'source_version must be non-empty string')
    files = receipt['files']
    if not isinstance(files, (list, tuple)):
        raise SchemaGateError('SCHEMA_REJECTED', 'files must be a list')
    if len(files) > MAX_FILES:
        raise SchemaGateError('SCHEMA_REJECTED', f'file count {len(files)} exceeds {MAX_FILES}')
    for i, f in enumerate(files):
        if not isinstance(f, Mapping):
            raise SchemaGateError('SCHEMA_REJECTED', f'files[{i}] not a Mapping')
        missing_f = FILE_KEYS_REQUIRED - set(f.keys())
        if missing_f:
            raise SchemaGateError('SCHEMA_REJECTED', f'files[{i}] missing {sorted(missing_f)}')
        path = f.get('path')
        if not isinstance(path, str) or len(path) > MAX_PATH_LEN:
            raise SchemaGateError('SCHEMA_REJECTED', f'files[{i}].path invalid')
        if not _is_valid_sha256(f.get('sha256')):
            raise SchemaGateError('SCHEMA_REJECTED', f'files[{i}].sha256 invalid hex')
        size = f.get('size')
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise SchemaGateError('SCHEMA_REJECTED', f'files[{i}].size invalid')
        if f.get('containment') not in VALID_CONTAINMENT:
            raise SchemaGateError('SCHEMA_REJECTED', f'files[{i}].containment invalid')


class ReconciliationState:
    """Persisted idempotent state surviving process restarts."""

    def __init__(self, state_file: str | None = None) -> None:
        self._state_file = state_file
        self._committed: dict[str, str] = {}
        if state_file and os.path.isfile(state_file):
            try:
                with open(state_file, 'r', encoding='utf-8') as fh:
                    content = fh.read()
                if content:
                    self._committed = json.loads(content)
                    if not isinstance(self._committed, dict):
                        self._committed = {}
            except (json.JSONDecodeError, OSError, ValueError):
                self._committed = {}

    def _persist(self) -> None:
        if self._state_file:
            tmp = self._state_file + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as fh:
                json.dump(self._committed, fh, sort_keys=True)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self._state_file)

    def has(self, task_id: str) -> bool:
        return task_id in self._committed

    def get(self, task_id: str) -> str | None:
        return self._committed.get(task_id)

    def commit(self, task_id: str, inv_hash: str) -> None:
        self._committed[task_id] = inv_hash
        self._persist()


def reconcile(receipt: Mapping, state: ReconciliationState, task_id: str) -> dict:
    """Idempotent release reconciliation: validate schema, build inventory, commit once."""
    validate_schema(receipt)
    if state.has(task_id):
        existing = state.get(task_id)
        pre_inv = build_inventory(dict(receipt))
        inv_h = inventory_hash(pre_inv)
        if inv_h != existing:
            raise SchemaGateError('CONFLICTING_DUPLICATE',
                                  f'task {task_id} committed {existing}, replay demands {inv_h}')
        return {'status': 'NOOP', 'inventory_sha256': existing, 'mutations': 0,
                'inventory': pre_inv}
    inv = build_inventory(dict(receipt))
    inv_h = inventory_hash(inv)
    state.commit(task_id, inv_h)
    return {'status': 'COMMITTED', 'inventory_sha256': inv_h, 'mutations': 1,
            'inventory': inv, 'counts': inv.get('counts', {}), 'files': inv.get('files', [])}
