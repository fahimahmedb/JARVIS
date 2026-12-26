"""M05 DEV candidate (B88) - UI-independent media/document result read model.

This module answers one question about a *confirmed* engine result (document or
media): what may be read back about it, and nothing else. The produced read
model carries exactly the accepted disclosure fields:

  * ``preview_type``     - the permitted preview type (decided elsewhere),
  * ``coverage``         - the partial region / time span covered, or ``missing``,
  * ``source_receipt``   - receipt id, receipt binding digest, source digest,
  * ``provenance_link``  - in-scope link to the provenance record,
  * ``format``/``size_bytes`` - declared format and size,
  * ``readback``         - stable readback metadata (schema + readback id),

plus identity binding (``schema``, ``result_id``, ``request_id``, ``recipient``,
``content_kind``, ``content_uri``).

Explicitly out of this module (``OUT_OF_SCOPE_CONCERNS``):

  * B80 permission    - authorization is decided outside; ``Permit`` is consumed
    as already decided and is never granted, extended or un-revoked here,
  * B71 Atelier (UI)  - no visual theme, layout, player and no open, download or
    play capability: no HTML/CSS, no renderer, no route, no content bytes,
  * B47 accessibility - no aria/contrast/label semantics.

DEV candidate only. Pure and deterministic, standard library only: no runtime,
no production surface, no nested provider, no private data, no external effect
and no new permission. The controller alone selects the admitted model and
budget; nothing here implies that authority.

Refusals (``Refusal.reason``), judged in this documented precedence order, the
first reason raised being the reported one:

  1. ``INPUT_INVALID``     - malformed or unadmitted value (call not interpretable),
  2. ``REVOKED``           - permit revoked, or expired at ``now``,
  3. ``UNCONFIRMED``       - engine result not confirmed,
  4. ``URI_OUT_OF_SCOPE``  - content URI or provenance link outside admitted scope,
  5. ``MISMATCH``          - cross-record inconsistency (receipt binding, format,
     size, source digest, coverage extent/kind, provenance receipt, preview).

Coverage semantics (fail closed): ``partial`` is True unless a declared region or
time span is proven to cover the whole source extent. ``missing`` means no region
or time span is declared: it is never a claim that the whole source is disclosed.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import json
import re

SCHEMA = "B88-M05-RESULT-MEDIA-DISCLOSURE/1"
RECEIPT_SCHEMA = "B88-M05-SOURCE-RECEIPT/1"
READBACK_SCHEMA = "B88-M05-RESULT-MEDIA-READBACK/1"

INPUT_INVALID = "INPUT_INVALID"
REVOKED = "REVOKED"
UNCONFIRMED = "UNCONFIRMED"
URI_OUT_OF_SCOPE = "URI_OUT_OF_SCOPE"
MISMATCH = "MISMATCH"
REASONS = (INPUT_INVALID, REVOKED, UNCONFIRMED, URI_OUT_OF_SCOPE, MISMATCH)
REFUSAL_PRECEDENCE = REASONS

OUT_OF_SCOPE_CONCERNS = ("B80_PERMISSION", "B71_ATELIER", "B47_ACCESSIBILITY")
FORBIDDEN_MODEL_TOKENS = frozenset({"theme", "layout", "player", "open", "download", "play"})
FORBIDDEN_SURFACE_TOKENS = frozenset(
    {"theme", "layout", "player", "open", "download", "play", "render", "serve", "route",
     "author", "grant", "permission", "accessib", "aria", "contrast", "caption", "font",
     "provider", "budget", "credential", "secret"}
)

PREVIEW_TEXT_EXCERPT = "text_excerpt"
PREVIEW_IMAGE_STILL = "image_still"
PREVIEW_NONE = "none"
ADMITTED_PREVIEWS = frozenset({PREVIEW_TEXT_EXCERPT, PREVIEW_IMAGE_STILL, PREVIEW_NONE})

CONTENT_DOCUMENT = "document"
CONTENT_MEDIA = "media"
ADMITTED_CONTENT_KINDS = frozenset({CONTENT_DOCUMENT, CONTENT_MEDIA})

COVERAGE_REGION = "region"
COVERAGE_TIME_SPAN = "time_span"
COVERAGE_MISSING = "missing"
ADMITTED_COVERAGE = frozenset({COVERAGE_REGION, COVERAGE_TIME_SPAN, COVERAGE_MISSING})

CONTENT_ROOT = "content"
PROVENANCE_ROOT = "provenance"

TEXT_PREVIEWS = frozenset({PREVIEW_TEXT_EXCERPT, PREVIEW_NONE})
STILL_PREVIEWS = frozenset({PREVIEW_IMAGE_STILL, PREVIEW_NONE})
SILENT_PREVIEWS = frozenset({PREVIEW_NONE})

# format -> (content kind, admitted previews, addressing unit, coverage kind)
#   region unit: text line/page index (text, pdf) or image scanline row (image)
#   time_span unit: media millisecond
FORMATS = {
    "text/plain": (CONTENT_DOCUMENT, TEXT_PREVIEWS, COVERAGE_REGION),
    "text/markdown": (CONTENT_DOCUMENT, TEXT_PREVIEWS, COVERAGE_REGION),
    "application/pdf": (CONTENT_DOCUMENT, TEXT_PREVIEWS, COVERAGE_REGION),
    "image/png": (CONTENT_MEDIA, STILL_PREVIEWS, COVERAGE_REGION),
    "image/jpeg": (CONTENT_MEDIA, STILL_PREVIEWS, COVERAGE_REGION),
    "audio/wav": (CONTENT_MEDIA, SILENT_PREVIEWS, COVERAGE_TIME_SPAN),
    "video/mp4": (CONTENT_MEDIA, STILL_PREVIEWS, COVERAGE_TIME_SPAN),
}
ADMITTED_FORMATS = frozenset(FORMATS)

UNIT_BOUND = 2 ** 53 - 1
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
SHA256 = re.compile(r"[a-f0-9]{64}")
SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
MAX_REFERENCE = 256


class Refusal(Exception):
    """A result that must not be disclosed, with the exact first reason."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


def _require(condition, reason):
    if not condition:
        raise Refusal(reason)


def _is_int(value, minimum, maximum):
    return type(value) is int and minimum <= value <= maximum


def _is_text(value, regex):
    return type(value) is str and bool(regex.fullmatch(value))


def _is_unit(value):
    return _is_int(value, 0, UNIT_BOUND)


@dataclass(frozen=True)
class Receipt:
    """Source receipt as produced by the confirming controller/engine run."""

    receipt_id: str
    source_sha256: str
    format: str
    size_bytes: int

    def __post_init__(self):
        _require(type(self.receipt_id) is str and type(self.source_sha256) is str
                 and type(self.format) is str and _is_int(self.size_bytes, 0, UNIT_BOUND), INPUT_INVALID)


@dataclass(frozen=True)
class Coverage:
    """Partial region / time span, or COVERAGE_MISSING when none is declared."""

    kind: str
    start: int = 0
    end: int = 0

    def __post_init__(self):
        _require(type(self.kind) is str and _is_unit(self.start) and _is_unit(self.end), INPUT_INVALID)


@dataclass(frozen=True)
class Content:
    """Descriptor of the disclosed artifact. No bytes, no accessor."""

    content_uri: str
    format: str
    size_bytes: int
    source_sha256: str
    extent_units: int

    def __post_init__(self):
        _require(type(self.content_uri) is str and type(self.format) is str
                 and _is_int(self.size_bytes, 0, UNIT_BOUND) and type(self.source_sha256) is str
                 and _is_int(self.extent_units, 1, UNIT_BOUND), INPUT_INVALID)


@dataclass(frozen=True)
class Provenance:
    """In-scope link to the provenance record. Never a content accessor."""

    link: str

    def __post_init__(self):
        _require(type(self.link) is str, INPUT_INVALID)


@dataclass(frozen=True)
class Permit:
    """Authorization already decided elsewhere (B80). Consumed, never decided."""

    recipient: str
    request_id: str
    preview_type: str
    revoked: bool = False
    valid_until_epoch: int | None = None

    def __post_init__(self):
        _require(type(self.recipient) is str and type(self.request_id) is str
                 and type(self.preview_type) is str and type(self.revoked) is bool, INPUT_INVALID)
        _require(self.valid_until_epoch is None or _is_unit(self.valid_until_epoch), INPUT_INVALID)


@dataclass(frozen=True)
class EngineResult:
    """One engine result bound to its source receipt."""

    result_id: str
    receipt: Receipt
    receipt_sha256: str
    confirmed: bool
    content: Content
    coverage: Coverage
    provenance: Provenance

    def __post_init__(self):
        _require(type(self.result_id) is str and type(self.receipt) is Receipt
                 and type(self.receipt_sha256) is str and type(self.confirmed) is bool
                 and type(self.content) is Content and type(self.coverage) is Coverage
                 and type(self.provenance) is Provenance, INPUT_INVALID)


def canonical(value) -> str:
    """Canonical JSON, same convention as jarvis.core.canonical (not imported)."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def receipt_record(receipt: Receipt) -> dict:
    return {
        "schema": RECEIPT_SCHEMA,
        "receipt_id": receipt.receipt_id,
        "source_sha256": receipt.source_sha256,
        "format": receipt.format,
        "size_bytes": receipt.size_bytes,
    }


def receipt_digest(receipt: Receipt) -> str:
    return hashlib.sha256(canonical(receipt_record(receipt)).encode("utf-8")).hexdigest()


def _admitted_reference(value: str, root: str) -> bool:
    """True only for a plain relative reference under the admitted root."""
    if not value or len(value) > MAX_REFERENCE:
        return False
    if value.startswith("/") or value.endswith("/"):
        return False
    if "//" in value:
        return False
    parts = value.split("/")
    if len(parts) < 2 or parts[0] != root:
        return False
    return all(SEGMENT.fullmatch(part) for part in parts[1:])


def _check_values(permit: Permit, result: EngineResult, now):
    _require(_is_int(now, 0, UNIT_BOUND), INPUT_INVALID)
    _require(_is_text(permit.recipient, IDENT) and _is_text(permit.request_id, IDENT), INPUT_INVALID)
    _require(permit.preview_type in ADMITTED_PREVIEWS, INPUT_INVALID)
    _require(_is_text(result.result_id, IDENT), INPUT_INVALID)
    receipt = result.receipt
    _require(_is_text(receipt.receipt_id, IDENT) and _is_text(receipt.source_sha256, SHA256), INPUT_INVALID)
    _require(receipt.format in ADMITTED_FORMATS and _is_int(receipt.size_bytes, 0, UNIT_BOUND), INPUT_INVALID)
    _require(_is_text(result.receipt_sha256, SHA256), INPUT_INVALID)
    content = result.content
    _require(content.format in ADMITTED_FORMATS and _is_int(content.size_bytes, 0, UNIT_BOUND), INPUT_INVALID)
    _require(_is_text(content.source_sha256, SHA256) and _is_int(content.extent_units, 1, UNIT_BOUND), INPUT_INVALID)
    _require(result.coverage.kind in ADMITTED_COVERAGE, INPUT_INVALID)


def _check_binding(permit: Permit, result: EngineResult):
    receipt, content, coverage = result.receipt, result.content, result.coverage
    kind, previews, addressing = FORMATS[content.format]
    _require(hmac.compare_digest(result.receipt_sha256, receipt_digest(receipt)), MISMATCH)
    _require(receipt.format == content.format, MISMATCH)
    _require(receipt.size_bytes == content.size_bytes, MISMATCH)
    _require(hmac.compare_digest(receipt.source_sha256, content.source_sha256), MISMATCH)
    _require(result.provenance.link.split("/")[1] == receipt.receipt_id, MISMATCH)
    _require(permit.preview_type in previews, MISMATCH)
    if coverage.kind == COVERAGE_MISSING:
        _require(coverage.start == 0 and coverage.end == 0, MISMATCH)
    else:
        _require(coverage.kind == addressing, MISMATCH)
        if coverage.kind == COVERAGE_REGION:
            _require(1 <= coverage.start <= coverage.end <= content.extent_units, MISMATCH)
        else:
            _require(0 <= coverage.start < coverage.end <= content.extent_units, MISMATCH)
    return kind


def _partial(coverage: Coverage, extent_units: int) -> bool:
    if coverage.kind == COVERAGE_MISSING:
        return True
    first = 1 if coverage.kind == COVERAGE_REGION else 0
    return not (coverage.start == first and coverage.end == extent_units)


def readback_id(model) -> str:
    """Stable readback id: digest of the disclosure body, without its readback block."""
    body = {key: value for key, value in model.items() if key != "readback"}
    return hashlib.sha256(canonical(body).encode("utf-8")).hexdigest()


def disclose(permit: Permit, result: EngineResult, *, now: int = 0) -> dict:
    """Build the UI-independent read model of one result, or refuse it.

    Pure function: no I/O, no state, no content byte and no capability is ever
    produced. The permit is consumed as decided elsewhere and is never changed.
    """
    _require(type(permit) is Permit and type(result) is EngineResult, INPUT_INVALID)
    _check_values(permit, result, now)
    _require(not permit.revoked, REVOKED)
    _require(permit.valid_until_epoch is None or now < permit.valid_until_epoch, REVOKED)
    _require(result.confirmed is True, UNCONFIRMED)
    _require(_admitted_reference(result.content.content_uri, CONTENT_ROOT), URI_OUT_OF_SCOPE)
    _require(_admitted_reference(result.provenance.link, PROVENANCE_ROOT), URI_OUT_OF_SCOPE)
    kind = _check_binding(permit, result)
    receipt, content, coverage = result.receipt, result.content, result.coverage
    body = {
        "schema": SCHEMA,
        "result_id": result.result_id,
        "request_id": permit.request_id,
        "recipient": permit.recipient,
        "content_kind": kind,
        "content_uri": content.content_uri,
        "preview_type": permit.preview_type,
        "coverage": {
            "kind": coverage.kind,
            "start": coverage.start,
            "end": coverage.end,
            "partial": _partial(coverage, content.extent_units),
        },
        "source_receipt": {
            "receipt_id": receipt.receipt_id,
            "receipt_sha256": result.receipt_sha256,
            "source_sha256": receipt.source_sha256,
        },
        "provenance_link": result.provenance.link,
        "format": content.format,
        "size_bytes": content.size_bytes,
    }
    return dict(body, readback={"readback_schema": READBACK_SCHEMA, "readback_id": readback_id(body)})


def verify_readback(model) -> bool:
    """Re-check a read model against its own stable readback metadata."""
    _require(type(model) is dict, INPUT_INVALID)
    expected = {
        "schema", "result_id", "request_id", "recipient", "content_kind", "content_uri",
        "preview_type", "coverage", "source_receipt", "provenance_link", "format",
        "size_bytes", "readback",
    }
    _require(set(model) == expected, MISMATCH)
    readback = model["readback"]
    _require(type(readback) is dict and set(readback) == {"readback_schema", "readback_id"}, MISMATCH)
    _require(readback["readback_schema"] == READBACK_SCHEMA, MISMATCH)
    _require(_is_text(readback["readback_id"], SHA256), MISMATCH)
    _require(hmac.compare_digest(readback["readback_id"], readback_id(model)), MISMATCH)
    return True


def readback_bytes(model) -> bytes:
    """Verified, canonical and stable serialization for cross-device readback."""
    verify_readback(model)
    return canonical(model).encode("utf-8")
