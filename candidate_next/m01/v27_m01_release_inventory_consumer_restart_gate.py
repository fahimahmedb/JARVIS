"""M01 release inventory consumer partial-write restart gate."""
from __future__ import annotations
import copy, hashlib, json, re, sys, pathlib
from typing import Any, Mapping

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from release_inventory import normalize_path, InventoryError, canonical, digest as inv_digest

INVENTORY_SCHEMA = 'm01-release-inventory-v1'
_SHA256_RE = re.compile(r'^[0-9a-f]{64}$')
_REQUIRED_INVENTORY_KEYS = ('schema', 'source_version', 'files', 'inventory_sha256', 'counts')
_REQUIRED_FILE_KEYS = ('path', 'sha256', 'size', 'containment', 'source_version')
_VALID_CONTAINMENT = frozenset(('package-contained', 'external-ref'))


class PartialWriteDetected(RuntimeError):
    def __init__(self, reason: str, detail: str = ''):
        super().__init__(f'{reason}: {detail}' if detail else reason)
        self.reason = reason
        self.detail = detail


class RestartGate:
    def __init__(self) -> None:
        self._handed_off: dict[str, dict] = {}
        self._refusals: list[str] = []

    def _normalize_path(self, raw: Any) -> str:
        try:
            return normalize_path(raw)
        except InventoryError as e:
            reason = 'INVALID_PATH' if 'traversal' in e.detail or 'absolute' in e.detail else 'MISSING_PATH'
            raise PartialWriteDetected(reason, e.detail) from e

    def _validate_size(self, size: Any, where: str) -> int:
        if isinstance(size, bool) or not isinstance(size, int):
            raise PartialWriteDetected('INVALID_SIZE', f'{where}.size must be int')
        if size < 0:
            raise PartialWriteDetected('INVALID_SIZE', f'{where}.size is negative')
        return size

    def _validate_counts(self, counts: Any, files_len: int, inventory: Mapping) -> None:
        if not isinstance(counts, Mapping):
            raise PartialWriteDetected('INVALID_COUNTS', 'counts must be a mapping')
        total = counts.get('total')
        pc = counts.get('package_contained')
        er = counts.get('external_refs')
        for name, val in (('total', total), ('package_contained', pc), ('external_refs', er)):
            if isinstance(val, bool) or not isinstance(val, int) or val < 0:
                raise PartialWriteDetected('INVALID_COUNTS', f'counts.{name} invalid')
        if pc + er != total:
            raise PartialWriteDetected('COUNTS_MISMATCH', f'pc+er!=total')
        if total != files_len:
            raise PartialWriteDetected('COUNTS_MISMATCH', f'total!=len(files)')
        actual_pc = sum(1 for f in inventory['files'] if f.get('containment') == 'package-contained')
        actual_er = sum(1 for f in inventory['files'] if f.get('containment') == 'external-ref')
        if actual_pc != pc:
            raise PartialWriteDetected('COUNTS_MISMATCH', f'declared pc mismatch')
        if actual_er != er:
            raise PartialWriteDetected('COUNTS_MISMATCH', f'declared er mismatch')

    def validate(self, inventory: Any) -> None:
        if not isinstance(inventory, Mapping):
            raise PartialWriteDetected('NOT_A_MAPPING', f'got {type(inventory).__name__}')
        for key in _REQUIRED_INVENTORY_KEYS:
            if key not in inventory:
                raise PartialWriteDetected('MISSING_SCHEMA_VERSION' if key == 'schema' else 'PARTIAL_WRITE', f'missing {key!r}')
        if inventory['schema'] != INVENTORY_SCHEMA:
            raise PartialWriteDetected('INVALID_SCHEMA_VALUE', f'expected {INVENTORY_SCHEMA!r}')
        sv = inventory['source_version']
        if not isinstance(sv, str) or not sv:
            raise PartialWriteDetected('PARTIAL_WRITE', 'source_version empty')
        files = inventory['files']
        if not isinstance(files, (list, tuple)):
            raise PartialWriteDetected('PARTIAL_WRITE', 'files must be a list')
        if len(files) == 0:
            raise PartialWriteDetected('PARTIAL_WRITE', 'files list is empty')
        seen_paths: set[str] = set()
        for i, f in enumerate(files):
            where = f'files[{i}]'
            if not isinstance(f, Mapping):
                raise PartialWriteDetected('PARTIAL_WRITE', f'{where} not a mapping')
            for k in _REQUIRED_FILE_KEYS:
                if k not in f:
                    raise PartialWriteDetected('PARTIAL_WRITE', f'{where} missing {k!r}')
            norm = self._normalize_path(f['path'])
            sha = f['sha256']
            if not isinstance(sha, str) or not _SHA256_RE.match(sha):
                raise PartialWriteDetected('PARTIAL_WRITE', f'{where}.sha256 malformed')
            self._validate_size(f['size'], where)
            containment = f['containment']
            if not isinstance(containment, str) or containment not in _VALID_CONTAINMENT:
                raise PartialWriteDetected('INVALID_CONTAINMENT', f'{where}.containment invalid')
            fsv = f['source_version']
            if not isinstance(fsv, str) or not fsv:
                raise PartialWriteDetected('INVALID_SOURCE_VERSION', f'{where}.source_version invalid')
            if fsv != sv:
                raise PartialWriteDetected('SOURCE_VERSION_MISMATCH', f'{where} version mismatch')
            if norm in seen_paths:
                raise PartialWriteDetected('DUPLICATE_PATH', f'{where} duplicates {norm!r}')
            seen_paths.add(norm)
        self._validate_counts(inventory['counts'], len(files), inventory)
        inv_hash = inventory['inventory_sha256']
        if not isinstance(inv_hash, str) or not _SHA256_RE.match(inv_hash):
            raise PartialWriteDetected('PARTIAL_WRITE', 'inventory_sha256 malformed')
        expected = compute_hash(inventory)
        if inv_hash != expected:
            raise PartialWriteDetected('DIGEST_DRIFT', f'expected {expected}, got {inv_hash}')

    def handoff(self, inventory: Mapping, *, task_id: str = 'M01-GATE') -> dict:
        try:
            self.validate(inventory)
        except PartialWriteDetected:
            self._refusals.append(task_id)
            raise
        key = inventory['inventory_sha256']
        if key in self._handed_off:
            return {**self._handed_off[key], 'duplicate': True}
        result = {'task_id': task_id, 'status': 'HANDED_OFF', 'inventory_sha256': key}
        self._handed_off[key] = copy.deepcopy(result)
        return dict(result)

    def snapshot(self) -> tuple:
        return (len(self._handed_off), len(self._refusals))

    def refusal_count(self) -> int:
        return len(self._refusals)


def compute_hash(inventory: Mapping) -> str:
    payload = {'schema': inventory['schema'], 'source_version': inventory['source_version'], 'files': [dict(f) for f in inventory['files']]}
    return inv_digest(canonical(payload).encode('utf-8'))
