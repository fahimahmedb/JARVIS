"""Gate M03 conversation restart on M01 paired build manifest drift."""
from __future__ import annotations
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from paired_build_manifest_diff import Artifact, DiffResult, diff_manifests

REASON_DRIFT_DETECTED = 'BUILD_MANIFEST_DRIFT'
REASON_MANIFEST_MISSING = 'BUILD_MANIFEST_MISSING'
REASON_MANIFEST_UNREADABLE = 'BUILD_MANIFEST_UNREADABLE'


class RestartRefusal(Exception):
    def __init__(self, reason: str, detail: str = '') -> None:
        super().__init__(f'{reason}: {detail}' if detail else reason)
        self.reason = reason
        self.detail = detail


def parse_manifest(raw) -> list[Artifact] | None:
    if raw is None or not isinstance(raw, list):
        return None
    artifacts: list[Artifact] = []
    for entry in raw:
        if not isinstance(entry, dict) or 'path' not in entry:
            return None
        try:
            artifacts.append(Artifact(
                path=str(entry['path']),
                sha256=str(entry.get('sha256', '')),
                version=str(entry.get('version', '')),
                abi=str(entry.get('abi', '')),
                license=entry.get('license'),
                timestamp=str(entry.get('timestamp', '')),
                arch=str(entry.get('arch', 'arm64')),
                size=int(entry.get('size', 0)),
            ))
        except (TypeError, ValueError):
            return None
    return artifacts


def gate_restart(active_manifest, prior_manifest) -> bool:
    """Return True if manifests match (no critical drift). Raise on refusal."""
    result = check_restart_gate(active_manifest, prior_manifest)
    return True


def check_restart_gate(active_manifest, prior_manifest) -> DiffResult:
    if active_manifest is None or prior_manifest is None:
        raise RestartRefusal(REASON_MANIFEST_MISSING, 'active or prior manifest is None')
    a = parse_manifest(active_manifest)
    b = parse_manifest(prior_manifest)
    if a is None or b is None:
        raise RestartRefusal(REASON_MANIFEST_UNREADABLE, 'manifest could not be parsed')
    if len(a) == 0 or len(b) == 0:
        raise RestartRefusal(REASON_MANIFEST_MISSING, 'manifest contains zero artifacts')
    result = diff_manifests(a, b)
    if result.critical:
        paths = ', '.join(d.path for d in result.critical[:5])
        raise RestartRefusal(REASON_DRIFT_DETECTED, f'{len(result.critical)} critical divergence(s): {paths}')
    return result


def perform_restart(state_snapshot: dict, store_snapshot: dict,
                    active_manifest, prior_manifest) -> dict:
    """M03 restart entry point. Gate-checks manifests, then resumes state."""
    check_restart_gate(active_manifest, prior_manifest)
    return {'status': 'resumed', 'state': state_snapshot, 'store': store_snapshot}
