"""Scoped tool stale-revision reconcile gate (PRODUCT:F03/F04)."""
from __future__ import annotations
import copy
import hashlib
import json
from typing import Any

class StaleRevisionRefusal(ValueError):
    def __init__(self, reason: str, detail: str = '') -> None:
        super().__init__(f'{reason}: {detail}' if detail else reason)
        self.reason = reason
        self.detail = detail

REASON_MISSING_REVISION = 'missing_revision'
REASON_STALE_REVISION = 'stale_revision'
REASON_INVALID_REVISION = 'invalid_revision'
REASON_INVALID_CURRENT = 'invalid_current_revision'
RECEIPT_REFUSED = 'refused'

def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)

def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()

def _validate_revision_field(value: Any, label: str = 'revision') -> int:
    if type(value) is not int or type(value) is bool:
        raise StaleRevisionRefusal(REASON_INVALID_REVISION if label == 'revision' else REASON_INVALID_CURRENT,
                                   f'{label} must be int, got {type(value).__name__}')
    if value < 0:
        raise StaleRevisionRefusal(REASON_INVALID_REVISION if label == 'revision' else REASON_INVALID_CURRENT,
                                   f'{label} must be non-negative')
    return value

def validate_scoped_result(scoped: Any) -> dict:
    if type(scoped) is not dict:
        raise StaleRevisionRefusal(REASON_INVALID_REVISION, 'scoped result must be a dict')
    if 'revision' not in scoped:
        raise StaleRevisionRefusal(REASON_MISSING_REVISION, 'scoped result lacks revision field')
    revision = _validate_revision_field(scoped['revision'])
    return {'tool_id': str(scoped.get('tool_id', '')), 'file_path': str(scoped.get('file_path', '')),
            'revision': revision, 'payload': copy.deepcopy(scoped.get('payload', {}))}

def build_refusal_receipt(normalized: dict, current_revision: int, reason: str) -> dict:
    receipt = {'status': RECEIPT_REFUSED, 'reason': reason, 'tool_id': normalized['tool_id'],
               'file_path': normalized['file_path'], 'submitted_revision': normalized['revision'],
               'current_revision': current_revision, 'stale_by': current_revision - normalized['revision']}
    receipt['receipt_sha256'] = sha256_hex(canonical_json(receipt))
    return receipt

class ScopedToolReconciler:
    def __init__(self) -> None:
        self.file_revisions: dict[str, int] = {}
        self.refusal_receipts: list[dict] = []
        self.mutation_count: int = 0

    def set_file_revision(self, file_path: str, revision: int) -> None:
        self.file_revisions[file_path] = _validate_revision_field(revision, 'current_revision')

    def get_file_revision(self, file_path: str) -> int:
        raw = self.file_revisions.get(file_path, 0)
        return _validate_revision_field(raw, 'current_revision')

    def apply(self, scoped: Any) -> dict:
        normalized = validate_scoped_result(scoped)
        file_path = normalized['file_path']
        current = self.get_file_revision(file_path)
        if normalized['revision'] < current:
            receipt = build_refusal_receipt(normalized, current, REASON_STALE_REVISION)
            self.refusal_receipts.append(receipt)
            raise StaleRevisionRefusal(REASON_STALE_REVISION, f'{file_path}@{current} > submitted {normalized["revision"]}')
        self.file_revisions[file_path] = normalized['revision'] + 1
        self.mutation_count += 1
        return {'status': 'applied', 'new_revision': normalized['revision'] + 1, 'file_path': file_path}

def reconcile(scoped: Any, current_revision: Any) -> dict:
    validated_current = _validate_revision_field(current_revision, 'current_revision')
    normalized = validate_scoped_result(scoped)
    if normalized['revision'] < validated_current:
        return build_refusal_receipt(normalized, validated_current, REASON_STALE_REVISION)
    return {'status': 'applied', 'new_revision': normalized['revision'] + 1, 'file_path': normalized['file_path']}
