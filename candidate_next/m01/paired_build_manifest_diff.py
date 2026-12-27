"""Paired build manifest diff – compare two build inventories for reproducibility divergence."""
from __future__ import annotations
import hashlib
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional


class DivergenceType(Enum):
    METADATA_ONLY = "metadata_only"
    TIMESTAMP_SHIFT = "timestamp_shift"
    DEPENDENCY_VERSION = "dependency_version"
    ABI_CHANGE = "abi_change"
    LICENSE_MISSING = "license_missing"
    BINARY_DIFF = "binary_diff"
    ARCH_MISMATCH = "arch_mismatch"
    UNKNOWN_RESTORATION = "unknown_restoration"


@dataclass
class Artifact:
    path: str
    sha256: str = ""
    version: str = ""
    abi: str = ""
    license: Optional[str] = None
    timestamp: str = ""
    arch: str = "arm64"
    size: int = 0


@dataclass
class Divergence:
    seq: int
    kind: DivergenceType
    path: str
    detail: str


@dataclass
class DiffResult:
    divergences: List[Divergence] = field(default_factory=list)
    metadata_only: List[Divergence] = field(default_factory=list)
    critical: List[Divergence] = field(default_factory=list)
    first_critical_seq: Optional[int] = None


def _norm(p: str) -> str:
    return p.strip().replace("\\", "/")


def _build_map(arts: List[Artifact]) -> dict:
    """First-wins dedup by normalized path."""
    m: dict[str, Artifact] = {}
    for art in arts:
        key = _norm(art.path)
        if key not in m:
            m[key] = art
    return m


def diff_manifests(a: List[Artifact], b: List[Artifact]) -> DiffResult:
    """Compare two artifact lists for the same source revision / ARM target."""
    a_map = _build_map(a)
    b_map = _build_map(b)

    all_paths = sorted(set(a_map) | set(b_map))
    result = DiffResult()
    seq = 0

    for path in all_paths:
        aa = a_map.get(path)
        bb = b_map.get(path)
        if aa is None or bb is None:
            seq += 1
            d = Divergence(seq, DivergenceType.BINARY_DIFF, path, "missing in one build")
            result.divergences.append(d)
            result.critical.append(d)
            continue

        if aa.arch != bb.arch:
            seq += 1
            d = Divergence(seq, DivergenceType.ARCH_MISMATCH, path,
                           f"{aa.arch} vs {bb.arch}")
            result.divergences.append(d)
            result.critical.append(d)

        if aa.sha256 != bb.sha256:
            seq += 1
            d = Divergence(seq, DivergenceType.BINARY_DIFF, path,
                           f"sha256 {aa.sha256[:12]} vs {bb.sha256[:12]}")
            result.divergences.append(d)
            result.critical.append(d)
            continue

        if aa.version != bb.version:
            seq += 1
            d = Divergence(seq, DivergenceType.DEPENDENCY_VERSION, path,
                           f"{aa.version} -> {bb.version}")
            result.divergences.append(d)
            result.critical.append(d)

        if aa.abi != bb.abi:
            seq += 1
            d = Divergence(seq, DivergenceType.ABI_CHANGE, path,
                           f"{aa.abi} -> {bb.abi}")
            result.divergences.append(d)
            result.critical.append(d)

        if aa.license is not None and bb.license is None:
            seq += 1
            d = Divergence(seq, DivergenceType.LICENSE_MISSING, path,
                           "license evidence lost")
            result.divergences.append(d)
            result.critical.append(d)

        if aa.license == "UNKNOWN" or bb.license == "UNKNOWN":
            seq += 1
            d = Divergence(seq, DivergenceType.UNKNOWN_RESTORATION, path,
                           "restoration status unknown")
            result.divergences.append(d)
            result.critical.append(d)

        if aa.timestamp != bb.timestamp and aa.sha256 == bb.sha256:
            seq += 1
            d = Divergence(seq, DivergenceType.TIMESTAMP_SHIFT, path,
                           f"{aa.timestamp} -> {bb.timestamp}")
            result.divergences.append(d)
            result.metadata_only.append(d)

    if result.critical:
        result.first_critical_seq = result.critical[0].seq
    return result
