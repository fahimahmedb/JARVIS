"""Client-side schema version negotiation for the common entrypoint (DEV candidate).

Lot B83-R07-CLIENT-SCHEMA-NEGOTIATION. Read-only projection of the capability
and release refs carried by one common entrypoint document, after exact
client-side schema version negotiation.

Sources (SFD): PRODUCT:F20, PRODUCT:F21, PRODUCT:F25, PRODUCT:F26, INT:INT03.
Consumers: M01 (platform/deployment) and M05 (surface). This module is a client
adapter only: it does not implement the distinct B76 producer compatibility
contract, it does not change the common entrypoint, and it keeps no registry,
UI, store or second surface of its own.

Guarantees:

- exact source: a projection is produced only for the exact input bytes whose
  SHA-256 matches the caller-held pin (``expected_source_sha256``); byte drift
  is refused, never reinterpreted;
- exact scope: the projection is exactly ``capability_refs`` and
  ``release_refs``; entry metadata is projected out and any unexpected
  entrypoint section is refused instead of being silently dropped;
- no fallback: a schema version this client does not speak is refused with no
  downgrade, no translation and no legacy replay. No call can widen
  ``SUPPORTED_SCHEMA_VERSIONS``;
- stable A/B: equivalent entrypoints negotiate to byte-identical canonical
  projections (refs unique and sorted), independent of wire ordering, so client
  A and client B always render the same refs;
- read-only and side-effect free: pure functions over immutable input bytes, no
  file, network, clock, model or authority access.

DEV candidate fixture only: the upstream B76 producer contract and the real
common entrypoint source were absent from this sandbox, so the document shape
below is an independent synthetic fixture and live integration remains UNKNOWN.
No production, no native qualification, no external effect, no new permission.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import json
import re

# The only entrypoint schema version this client speaks. Legacy "1" is refused,
# never replayed; nothing in this module can add a version at call time.
SCHEMA_VERSION = "2"
SUPPORTED_SCHEMA_VERSIONS = (SCHEMA_VERSION,)
LEGACY_SCHEMA_VERSIONS = ("1",)

MAX_ENTRYPOINT_BYTES = 65536
_FIELDS = frozenset({"schema_version", "capabilities", "releases"})
_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")

__all__ = [
    "Refusal",
    "Negotiation",
    "negotiate",
    "SCHEMA_VERSION",
    "SUPPORTED_SCHEMA_VERSIONS",
    "LEGACY_SCHEMA_VERSIONS",
]


class Refusal(RuntimeError):
    """Fail closed with a stable reason code; never fall back or replay legacy."""


@dataclass(frozen=True)
class Negotiation:
    """Read-only outcome of one negotiation, bound to one exact source."""

    schema_version: str
    source_sha256: str
    capability_refs: tuple[str, ...]
    release_refs: tuple[str, ...]

    def projection(self):
        """Fresh projection of exactly the capability/release refs (read-only)."""
        return {
            "capability_refs": list(self.capability_refs),
            "release_refs": list(self.release_refs),
        }

    def canonical_projection(self):
        """Canonical bytes-stable rendering used for stable A/B display."""
        return _canonical(self.projection())


def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _unique_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("ambiguous JSON")
        out[key] = value
    return out


def _identifier(value) -> bool:
    return type(value) is str and _REF.fullmatch(value) is not None


def _collect(section):
    """Project one section down to its unique sorted refs; entry metadata drops."""
    if type(section) is not list:
        raise Refusal("ENTRYPOINT_MALFORMED")
    refs = []
    for entry in section:
        if type(entry) is not dict or "ref" not in entry:
            raise Refusal("REF_INVALID")
        ref = entry["ref"]
        if not _identifier(ref):
            raise Refusal("REF_INVALID")
        if ref in refs:
            raise Refusal("REF_DUPLICATE")
        refs.append(ref)
    return tuple(sorted(refs))


def negotiate(payload, *, expected_source_sha256):
    """Negotiate the entrypoint schema version and project its refs, or refuse.

    ``payload`` is the exact wire document (bytes) and ``expected_source_sha256``
    is the consumer-held pin of those exact bytes. Every failure raises
    ``Refusal`` with a stable code and produces no partial projection: an
    incompatible version is refused outright, with no fallback and no legacy
    replay.
    """
    if type(payload) not in (bytes, bytearray):
        raise Refusal("ENTRYPOINT_TYPE")
    raw = bytes(payload)
    if not 1 <= len(raw) <= MAX_ENTRYPOINT_BYTES:
        raise Refusal("ENTRYPOINT_SIZE")
    if type(expected_source_sha256) is not str or not _SHA256.fullmatch(expected_source_sha256):
        raise Refusal("SOURCE_PIN_INVALID")
    source_sha256 = _digest(raw)
    if not hmac.compare_digest(source_sha256, expected_source_sha256):
        raise Refusal("SOURCE_MISMATCH")
    try:
        document = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs)
    except (UnicodeDecodeError, ValueError):
        raise Refusal("ENTRYPOINT_MALFORMED") from None
    if type(document) is not dict:
        raise Refusal("ENTRYPOINT_MALFORMED")
    version = document.get("schema_version")
    # Version negotiation comes first and has no fallback path: a legacy or
    # unknown version is refused before any section of it is interpreted.
    if type(version) is not str or version not in SUPPORTED_SCHEMA_VERSIONS:
        raise Refusal("SCHEMA_VERSION_INCOMPATIBLE")
    if frozenset(document) != _FIELDS:
        raise Refusal("ENTRYPOINT_FIELD_SCOPE")
    return Negotiation(
        schema_version=version,
        source_sha256=source_sha256,
        capability_refs=_collect(document["capabilities"]),
        release_refs=_collect(document["releases"]),
    )
