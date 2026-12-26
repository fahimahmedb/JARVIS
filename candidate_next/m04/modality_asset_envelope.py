"""Pure local typed asset envelope bridge to R07 modality descriptors.

DEV candidate only (B68-M04-ASSET-ENVELOPE, goal J1/Multimodal). The caller
provides synthetic byte metadata and its declared hash: this module never reads
a file, never uploads bytes, never contacts a provider and never infers a
modality. It validates the declared envelope and returns one typed descriptor
for the R07 typed capability module (consumer; M06 verifies independently).

Scope boundary: image / audio / video / file modality metadata only. Document
text/CSV projection and export are separate existing scopes and are refused
here. Any mismatch, unknown value, hidden source, oversize or bad format is a
coded refusal, never a guess.

Source: SFD PRODUCT:F10, PRODUCT:F11, PRODUCT:F15, PRODUCT:F23, INT:INT03.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, fields

SCHEMA = "JARVIS-R07-MODALITY-DESCRIPTOR/1"
DESCRIPTOR_SCHEMA = SCHEMA

MODALITIES = ("image", "audio", "video", "file")

MIME_BY_MODALITY = {
    "image": frozenset({"image/png", "image/jpeg", "image/gif", "image/webp"}),
    "audio": frozenset({"audio/mpeg", "audio/wav", "audio/ogg", "audio/flac"}),
    "video": frozenset({"video/mp4", "video/webm"}),
    "file": frozenset({"application/octet-stream", "application/zip", "application/gzip"}),
}

# Document MIME types belong to the existing document text/CSV and export scopes.
DOCUMENT_MIMES = frozenset({
    "application/pdf",
    "application/msword",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
})

MAX_BYTES_BY_MODALITY = {
    "image": 5 * 1024 * 1024,
    "audio": 10 * 1024 * 1024,
    "video": 25 * 1024 * 1024,
    "file": 8 * 1024 * 1024,
}

READ_SCOPE = "asset.read"

MAX_LIFETIME_SECONDS = 7 * 24 * 60 * 60

MIME_RE = re.compile(r"[a-z0-9][a-z0-9.+-]*/[a-z0-9][a-z0-9.+-]*\Z")
HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")

REFUSAL_CODES = frozenset({
    "REFUSED_ENVELOPE_TYPE",
    "REFUSED_CLOCK_INVALID",
    "REFUSED_MODALITY_UNDECLARED",
    "REFUSED_MODALITY_UNKNOWN",
    "REFUSED_FORMAT_MALFORMED",
    "REFUSED_FORMAT_DOCUMENT_SCOPE",
    "REFUSED_FORMAT_UNKNOWN",
    "REFUSED_FORMAT_MISMATCH",
    "REFUSED_LENGTH_INVALID",
    "REFUSED_OVERSIZE",
    "REFUSED_HASH_MALFORMED",
    "REFUSED_PAYLOAD_TYPE",
    "REFUSED_LENGTH_MISMATCH",
    "REFUSED_HASH_MISMATCH",
    "REFUSED_SOURCE_UNDECLARED",
    "REFUSED_SOURCE_MALFORMED",
    "REFUSED_SOURCE_HIDDEN",
    "REFUSED_REVISION_UNDECLARED",
    "REFUSED_RIGHTS_UNDECLARED",
    "REFUSED_PROJECT_UNDECLARED",
    "REFUSED_PROJECT_DENIED",
    "REFUSED_SCOPE_DENIED",
    "REFUSED_LIFETIME_UNDECLARED",
    "REFUSED_LIFETIME_INVALID",
    "REFUSED_LIFETIME_TOO_LONG",
    "REFUSED_LIFETIME_NOT_YET_VALID",
    "REFUSED_LIFETIME_EXPIRED",
})


class EnvelopeRefusal(Exception):
    """Coded refusal; nothing is corrected, completed or inferred."""

    def __init__(self, code, detail=""):
        self.code = code
        self.detail = detail
        super().__init__(code if not detail else f"{code}: {detail}")


@dataclass(frozen=True)
class AssetSource:
    """Declared provenance of synthetic bytes; hidden sources are refused."""

    name: str
    hidden: bool = False


@dataclass(frozen=True)
class ProjectRights:
    """Declared project rights; no scope is granted implicitly."""

    project: str
    scopes: tuple = ()


@dataclass(frozen=True)
class AssetEnvelope:
    """Caller-declared synthetic byte metadata. Nothing here is inferred."""

    modality: str
    mime_type: str
    byte_length: int
    sha256: str
    source: AssetSource
    revision: str
    project: str
    rights: ProjectRights
    issued_at: int
    expires_at: int
    payload: bytes | None = None


@dataclass(frozen=True)
class ModalityDescriptor:
    """Typed R07 modality descriptor handed to the R07 typed capability module."""

    schema: str
    modality: str
    mime_type: str
    byte_length: int
    sha256: str
    source: str
    revision: str
    project: str
    rights_scopes: tuple
    issued_at: int
    expires_at: int
    payload_verified: bool

    def as_dict(self):
        return {field.name: getattr(self, field.name) for field in fields(self)}


def required_scopes(modality):
    """Scopes a ProjectRights must declare for the given modality."""
    if type(modality) is not str or modality not in MODALITIES:
        raise EnvelopeRefusal("REFUSED_MODALITY_UNKNOWN", repr(modality))
    return tuple(sorted((READ_SCOPE, f"asset.{modality}")))


def bridge_to_descriptor(envelope, now):
    """Validate a declared envelope and return its typed R07 modality descriptor.

    `now` is an explicit integer epoch second: the bridge reads no wall clock.
    Every doubtful field is refused with a stable code instead of being guessed.
    """
    if type(envelope) is not AssetEnvelope:
        raise EnvelopeRefusal("REFUSED_ENVELOPE_TYPE", "AssetEnvelope required")
    if type(now) is not int:
        raise EnvelopeRefusal("REFUSED_CLOCK_INVALID", "integer epoch second required")

    modality = _check_modality(envelope.modality)
    mime_type = _check_format(envelope.mime_type, modality)
    byte_length = _check_length(envelope.byte_length, modality)
    sha256 = _check_hash(envelope.sha256)
    payload_verified = _check_payload(envelope.payload, byte_length, sha256)
    source, revision = _check_provenance(envelope.source, envelope.revision)
    project, rights_scopes = _check_rights(envelope.rights, envelope.project, modality)
    issued_at, expires_at = _check_lifetime(envelope.issued_at, envelope.expires_at, now)
    return ModalityDescriptor(
        schema=SCHEMA,
        modality=modality,
        mime_type=mime_type,
        byte_length=byte_length,
        sha256=sha256,
        source=source,
        revision=revision,
        project=project,
        rights_scopes=rights_scopes,
        issued_at=issued_at,
        expires_at=expires_at,
        payload_verified=payload_verified,
    )


def _is_int(value):
    return type(value) is int


def _check_modality(value):
    if value is None or (type(value) is str and not value):
        raise EnvelopeRefusal("REFUSED_MODALITY_UNDECLARED", "declared modality required")
    if type(value) is not str or value not in MODALITIES:
        raise EnvelopeRefusal("REFUSED_MODALITY_UNKNOWN", repr(value))
    return value


def _check_format(value, modality):
    if type(value) is not str or not MIME_RE.fullmatch(value):
        raise EnvelopeRefusal("REFUSED_FORMAT_MALFORMED", repr(value))
    if value.startswith("text/") or value in DOCUMENT_MIMES:
        raise EnvelopeRefusal(
            "REFUSED_FORMAT_DOCUMENT_SCOPE", "document text/CSV and export are separate scopes")
    owners = [m for m in MODALITIES if value in MIME_BY_MODALITY[m]]
    if not owners:
        raise EnvelopeRefusal("REFUSED_FORMAT_UNKNOWN", value)
    if modality not in owners:
        raise EnvelopeRefusal("REFUSED_FORMAT_MISMATCH", f"{value} is not a {modality} format")
    return value


def _check_length(value, modality):
    if not _is_int(value) or value < 1:
        raise EnvelopeRefusal("REFUSED_LENGTH_INVALID", repr(value))
    if value > MAX_BYTES_BY_MODALITY[modality]:
        raise EnvelopeRefusal("REFUSED_OVERSIZE", f"{value} > {MAX_BYTES_BY_MODALITY[modality]}")
    return value


def _check_hash(value):
    if type(value) is not str or not HEX64_RE.fullmatch(value):
        raise EnvelopeRefusal("REFUSED_HASH_MALFORMED", repr(value))
    return value


def _check_payload(payload, byte_length, sha256):
    if payload is None:
        return False
    if type(payload) is not bytes:
        raise EnvelopeRefusal("REFUSED_PAYLOAD_TYPE", type(payload).__name__)
    if len(payload) != byte_length:
        raise EnvelopeRefusal("REFUSED_LENGTH_MISMATCH", f"{len(payload)} != {byte_length}")
    if hashlib.sha256(payload).hexdigest() != sha256:
        raise EnvelopeRefusal("REFUSED_HASH_MISMATCH", "declared hash differs from payload")
    return True


def _check_provenance(source, revision):
    if type(source) is not AssetSource:
        raise EnvelopeRefusal("REFUSED_SOURCE_UNDECLARED", "AssetSource required")
    name = source.name
    if type(name) is not str or not name.strip():
        raise EnvelopeRefusal("REFUSED_SOURCE_UNDECLARED", repr(name))
    if type(source.hidden) is not bool:
        raise EnvelopeRefusal("REFUSED_SOURCE_HIDDEN", "hidden flag must be an explicit boolean")
    if source.hidden:
        raise EnvelopeRefusal("REFUSED_SOURCE_HIDDEN", "hidden source refused")
    if (name != name.strip() or any(ch < " " for ch in name)
            or "/" in name or "\\" in name or ".." in name):
        raise EnvelopeRefusal("REFUSED_SOURCE_MALFORMED", repr(name))
    if name.startswith("."):
        raise EnvelopeRefusal("REFUSED_SOURCE_HIDDEN", "hidden source name refused")
    if type(revision) is not str or not revision.strip():
        raise EnvelopeRefusal("REFUSED_REVISION_UNDECLARED", repr(revision))
    return name, revision


def _check_rights(rights, project, modality):
    if type(rights) is not ProjectRights:
        raise EnvelopeRefusal("REFUSED_RIGHTS_UNDECLARED", "ProjectRights required")
    if type(project) is not str or not project.strip():
        raise EnvelopeRefusal("REFUSED_PROJECT_UNDECLARED", repr(project))
    if type(rights.project) is not str or not rights.project.strip():
        raise EnvelopeRefusal("REFUSED_PROJECT_UNDECLARED", repr(rights.project))
    if rights.project != project:
        raise EnvelopeRefusal("REFUSED_PROJECT_DENIED", f"{rights.project} != {project}")
    scopes = rights.scopes
    if type(scopes) not in (tuple, frozenset, set) or not all(type(s) is str for s in scopes):
        raise EnvelopeRefusal("REFUSED_SCOPE_DENIED", repr(scopes))
    granted = frozenset(scopes)
    missing = set(required_scopes(modality)) - granted
    if missing:
        raise EnvelopeRefusal("REFUSED_SCOPE_DENIED", f"missing {sorted(missing)}")
    return project, tuple(sorted(granted))


def _check_lifetime(issued_at, expires_at, now):
    if not _is_int(issued_at) or not _is_int(expires_at):
        raise EnvelopeRefusal("REFUSED_LIFETIME_UNDECLARED", "integer bounds required")
    if issued_at < 0 or expires_at <= issued_at:
        raise EnvelopeRefusal("REFUSED_LIFETIME_INVALID", f"{issued_at} >= {expires_at}")
    if expires_at - issued_at > MAX_LIFETIME_SECONDS:
        raise EnvelopeRefusal(
            "REFUSED_LIFETIME_TOO_LONG", f"{expires_at - issued_at} > {MAX_LIFETIME_SECONDS}")
    if now < issued_at:
        raise EnvelopeRefusal("REFUSED_LIFETIME_NOT_YET_VALID", f"{now} < {issued_at}")
    if now >= expires_at:
        raise EnvelopeRefusal("REFUSED_LIFETIME_EXPIRED", f"{now} >= {expires_at}")
    return issued_at, expires_at
