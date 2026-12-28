"""M05 evidence release gate: builds evidence bundles from M04 manifests and
blocks M01 readiness when required evidence is absent, stale, or tampered."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping


class ReleaseGateError(RuntimeError):
    def __init__(self, reason: str, detail: str):
        super().__init__(f'{reason}: {detail}')
        self.reason = reason
        self.detail = detail


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_manifest_digest(manifest: Mapping, expected_sha256: str) -> bool:
    if not isinstance(manifest, Mapping):
        raise ReleaseGateError('INVALID_MANIFEST', 'manifest must be a mapping')
    files = manifest.get('files')
    if not files:
        raise ReleaseGateError('EMPTY_MANIFEST', 'manifest has no file entries')
    payload = canonical({'files': files, 'source_version': manifest.get('source_version', '')})
    actual = digest(payload.encode('utf-8'))
    if actual != expected_sha256:
        raise ReleaseGateError('DIGEST_MISMATCH', f'expected {expected_sha256}, got {actual}')
    return True


def build_evidence_bundle(manifest: Mapping, evidence_entries: list[Mapping]) -> dict:
    if not isinstance(manifest, Mapping):
        raise ReleaseGateError('INVALID_INPUT', 'manifest must be a mapping')
    if not manifest.get('files'):
        raise ReleaseGateError('EMPTY_MANIFEST', 'cannot build bundle from empty manifest')
    if not isinstance(evidence_entries, list):
        raise ReleaseGateError('INVALID_INPUT', 'evidence_entries must be a list')
    manifest_hash = digest(canonical({'files': manifest.get('files', []), 'source_version': manifest.get('source_version', '')}).encode('utf-8'))
    entries = []
    for i, e in enumerate(evidence_entries):
        if not isinstance(e, Mapping):
            raise ReleaseGateError('INVALID_ENTRY', f'evidence_entries[{i}] must be a mapping')
        eid = e.get('id', '')
        status = e.get('status', 'MISSING')
        if not eid:
            raise ReleaseGateError('MISSING_ID', f'evidence_entries[{i}] has no id')
        entries.append({'id': eid, 'status': status, 'artifact': e.get('artifact', ''), 'manifest_sha256': manifest_hash})
    entries.sort(key=lambda x: x['id'])
    bundle_payload = canonical({'schema': 'm05-evidence-bundle-v1', 'manifest_sha256': manifest_hash, 'entries': entries})
    bundle_digest = digest(bundle_payload.encode('utf-8'))
    return {'schema': 'm05-evidence-bundle-v1', 'manifest_sha256': manifest_hash, 'entries': entries, 'bundle_digest': bundle_digest}


def evaluate_release(bundle: Mapping, required_ids: list[str]) -> dict:
    entries_by_id = {e['id']: e for e in bundle.get('entries', [])}
    missing = [rid for rid in required_ids if rid not in entries_by_id]
    stale = [rid for rid in required_ids if rid in entries_by_id and entries_by_id[rid]['status'] == 'STALE']
    not_materialized = [rid for rid in required_ids if rid in entries_by_id and entries_by_id[rid]['status'] not in ('MATERIALIZED', 'STALE')]
    all_blocking = missing + stale + not_materialized
    decision = 'NO_GO' if all_blocking else 'GO'
    return {'decision': decision, 'required': required_ids, 'missing': missing, 'stale': stale, 'not_materialized': not_materialized, 'all_blocking': all_blocking, 'bundle_digest': bundle.get('bundle_digest', ''), 'evidence_complete': len(all_blocking) == 0}


def m01_release_handoff(bundle: Mapping, result: dict, *, base_sha: str = '', source_version: str = '') -> dict:
    evidence_map = {e['id']: e['status'] for e in bundle.get('entries', [])}
    missing_consumer = [rid for rid in result['required'] if evidence_map.get(rid) != 'MATERIALIZED']
    return {'schema': 'm01-release-handoff-v1', 'role': 'M05', 'base_sha': base_sha, 'source_version': source_version, 'inventory_sha256': bundle.get('manifest_sha256', ''), 'bundle_digest': bundle.get('bundle_digest', ''), 'consumer_evidence': evidence_map, 'missing_consumer_evidence': missing_consumer, 'release_decision': result['decision'], 'counts': {'required': len(result['required']), 'blocking': len(result['all_blocking'])}}


def release_gate(manifest: Mapping, expected_manifest_sha256: str, evidence_entries: list[Mapping], required_ids: list[str]) -> dict:
    verify_manifest_digest(manifest, expected_manifest_sha256)
    bundle = build_evidence_bundle(manifest, evidence_entries)
    result = evaluate_release(bundle, required_ids)
    handoff = m01_release_handoff(bundle, result, source_version=manifest.get('source_version', ''))
    return {'release_decision': result['decision'], 'evidence_bundle': bundle, 'assessment': result, 'm01_handoff': handoff}
