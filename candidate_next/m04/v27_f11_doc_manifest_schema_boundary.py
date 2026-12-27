"""Fail-closed document manifest schema boundary and negative render audit (V27 F11).

The module sits between an untrusted document manifest (raw JSON text) and a
document generator.  Every layer is evaluated in order and stops at the first
failing layer, so nothing is generated before the whole boundary agrees:

* transport: strict JSON decoding with duplicate-key and non-finite constant
  rejection, a bounded payload size, UTF-8 text only, object-only root;
* schema boundary: unknown fields, missing fields, a missing source hash,
  wrong types, non-canonical source refs, reserved-line smuggling and size or
  depth violations are rejected, never normalized, coerced or dropped;
* security boundary: external source refs (any URI scheme or protocol-relative
  form), secret-like metadata and dependencies outside the caller's approved
  set are rejected before any file write;
* render audit: the renderer output is audited against the manifest's declared
  format marker, formula lines and citation lines before anything touches the
  output directory; any drift is ``NON_QUALIFIED`` and the sources are
  retained untouched;
* write-once idempotency: the first valid manifest writes exactly one artifact
  plus one receipt; replaying an identical manifest returns the recorded
  verdict without a second artifact, and a different manifest under an already
  authorized ``document_id`` is refused instead of overwriting.

A rejected, malformed or truncated manifest never writes, replaces or deletes
any file: every rejection path ends before the first filesystem mutation, and
existing authorized artifacts and receipts are read-only inputs.

No network, no model, no wall clock, no secrets, no production path: the only
effect is bounded file creation inside an explicitly supplied scratch output
directory.  Every result keeps the execution boundary explicit:
``execution_status == "NOT_EXECUTED"`` and ``execution_admitted is False``.
Scope: local DEV candidate component (candidate_next/m04) for M04/F11; not a
product qualification, not DOCX/XLSX native rendering (see LIMITS).
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
from enum import Enum
import hashlib
import json
import math
import re
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple
import pathlib

MANIFEST_VERSION = "jarvis.doc-manifest.v1"
RECEIPT_VERSION = "jarvis.doc-receipt.v1"

NOT_EXECUTED = "NOT_EXECUTED"
QUALIFIED = "QUALIFIED"
NON_QUALIFIED = "NON_QUALIFIED"

FORMATS = ("md", "txt")

MAX_PAYLOAD_BYTES = 65536
MAX_DEPTH = 8
MAX_CONTAINER_ITEMS = 256
MAX_STRING_CHARS = 4096
MAX_NUMBER_DIGITS = 32
MAX_DOCUMENT_ID = 64
MAX_TITLE = 200
MAX_HEADING = 200
MAX_BODY = 4000
MAX_FORMULA = 500
MAX_SECTIONS = 64
MAX_SOURCES = 64
MAX_CITATIONS = 16
MAX_DEPENDENCIES = 16

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_REF_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*@[a-z0-9][a-z0-9._-]*$")
_SHA_RE = re.compile(r"^[0-9a-f]{64}$")
_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:")
_SECRET_RE = re.compile(
    r"(password|passwd|api[_-]?key|secret[_-]?key|secret|private[_-]?key"
    r"|private key|authorization|bearer\s|access[_-]?token"
    r"|session[_-]?token|-----?begin)",
    re.IGNORECASE,
)
# Lines with these prefixes would forge renderer audit markers when smuggled
# through free text, so free-text fields must never start a line with them.
_RESERVED_PREFIXES = (
    "#",
    "FORMAT:",
    "FORMULA:",
    "CITATIONS:",
    "TITLE:",
    "SECTION:",
)


class DocCode(str, Enum):
    """Machine-readable codes emitted by this boundary layer."""

    MALFORMED_PAYLOAD = "MALFORMED_PAYLOAD"
    MALFORMED_JSON = "MALFORMED_JSON"
    PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
    OVERSIZED_VALUE = "OVERSIZED_VALUE"
    MALFORMED_BOUNDARY = "MALFORMED_BOUNDARY"
    UNKNOWN_FIELD = "UNKNOWN_FIELD"
    MISSING_FIELD = "MISSING_FIELD"
    MISSING_HASH = "MISSING_HASH"
    WRONG_TYPE = "WRONG_TYPE"
    INVALID_VALUE = "INVALID_VALUE"
    NON_CANONICAL_REF = "NON_CANONICAL_REF"
    EXTERNAL_SOURCE = "EXTERNAL_SOURCE"
    SECRET_LIKE = "SECRET_LIKE"
    SOURCE_NOT_ALLOWED = "SOURCE_NOT_ALLOWED"
    HASH_MISMATCH = "HASH_MISMATCH"
    UNAPPROVED_DEPENDENCY = "UNAPPROVED_DEPENDENCY"
    UNKNOWN_CITATION = "UNKNOWN_CITATION"
    DUPLICATE_CITATION = "DUPLICATE_CITATION"
    DUPLICATE_SOURCE = "DUPLICATE_SOURCE"
    RENDER_NON_QUALIFIED = "RENDER_NON_QUALIFIED"
    FORMAT_MISMATCH = "FORMAT_MISMATCH"
    FORMULA_MISMATCH = "FORMULA_MISMATCH"
    CITATION_MISMATCH = "CITATION_MISMATCH"
    ARTIFACT_CONFLICT = "ARTIFACT_CONFLICT"
    ARTIFACT_STATE_INVALID = "ARTIFACT_STATE_INVALID"
    RECEIPT_INVALID = "RECEIPT_INVALID"
    RECEIPT_MISMATCH = "RECEIPT_MISMATCH"


def _violation(code: Any, path: str, message: str) -> "DocViolation":
    value = code.value if isinstance(code, Enum) else str(code)
    return DocViolation(value, path, message)


@dataclass(frozen=True)
class DocViolation:
    """One deterministic, machine-readable rejection reason."""

    code: str
    path: str
    message: str

    def as_dict(self) -> Dict[str, str]:
        return {"code": self.code, "path": self.path, "message": self.message}


@dataclass(frozen=True)
class DocResult:
    """Verdict of one manifest submission; invalid input is a result, never an exception."""

    accepted: bool
    duplicate: bool
    render_status: Optional[str]
    manifest_sha256: Optional[str]
    violations: Tuple[DocViolation, ...]
    artifact_name: Optional[str] = None
    receipt_name: Optional[str] = None
    artifact_sha256: Optional[str] = None
    citations: Tuple[str, ...] = ()

    @property
    def error_codes(self) -> Tuple[str, ...]:
        return tuple(violation.code for violation in self.violations)

    @property
    def execution_status(self) -> str:
        return NOT_EXECUTED

    @property
    def execution_admitted(self) -> bool:
        return False

    def as_dict(self) -> Dict[str, Any]:
        return {
            "manifest_schema": MANIFEST_VERSION,
            "accepted": self.accepted,
            "duplicate": self.duplicate,
            "render_status": self.render_status,
            "manifest_sha256": self.manifest_sha256,
            "artifact_name": self.artifact_name,
            "receipt_name": self.receipt_name,
            "artifact_sha256": self.artifact_sha256,
            "citations": list(self.citations),
            "execution_status": self.execution_status,
            "execution_admitted": self.execution_admitted,
            "violations": [violation.as_dict() for violation in self.violations],
        }


def _rejected(violations, *, render_status=None, manifest_sha256=None) -> DocResult:
    return DocResult(
        accepted=False,
        duplicate=False,
        render_status=render_status,
        manifest_sha256=manifest_sha256,
        violations=tuple(violations),
    )


# --- policy ---------------------------------------------------------------


class PolicyError(ValueError):
    """Raised once, at construction, when the caller's policy is malformed."""


class DocPolicy:
    """Caller-declared admission set: allowed local sources and dependencies.

    ``allowed_sources`` maps a canonical ``source@revision`` reference to the
    expected sha256 of that local source.  A manifest source is admitted only
    when its reference appears here with the identical hash.  A malformed
    policy fails at construction instead of silently admitting anything.
    """

    def __init__(
        self,
        allowed_sources: Mapping[str, str],
        allowed_dependencies=(),
    ) -> None:
        if not isinstance(allowed_sources, Mapping):
            raise PolicyError("allowed_sources must be a mapping")
        sources: Dict[str, str] = {}
        for ref, digest in allowed_sources.items():
            if not isinstance(ref, str) or not _is_canonical_ref(ref):
                raise PolicyError(f"policy source ref is not canonical: {ref!r}")
            if not isinstance(digest, str) or not _SHA_RE.match(digest):
                raise PolicyError(f"policy source hash is not sha256 hex: {digest!r}")
            sources[ref] = digest
        if isinstance(allowed_dependencies, str) or not isinstance(
            allowed_dependencies, (tuple, list, frozenset, set)
        ):
            raise PolicyError("allowed_dependencies must be an iterable of strings")
        deps = set()
        for dep in allowed_dependencies:
            if not isinstance(dep, str) or not _ID_RE.match(dep):
                raise PolicyError(f"policy dependency is not canonical: {dep!r}")
            deps.add(dep)
        self.allowed_sources: Mapping[str, str] = dict(sources)
        self.allowed_dependencies = frozenset(deps)


# --- helpers --------------------------------------------------------------


def _is_canonical_ref(ref: str) -> bool:
    return (
        type(ref) is str
        and len(ref) <= 128
        and _REF_RE.match(ref) is not None
    )


def _is_clean_line(text: str) -> bool:
    """Free text must be single-line, marker-free and control-character free."""

    if "\n" in text or "\r" in text or "\x00" in text:
        return False
    return not text.startswith(_RESERVED_PREFIXES)


def _is_clean_multiline(text: str) -> bool:
    if "\r" in text or "\x00" in text:
        return False
    return all(not line.startswith(_RESERVED_PREFIXES) for line in text.split("\n"))


def canonical_sha256(payload: Mapping[str, Any]) -> str:
    """Deterministic identity of a manifest: sha256 of canonical JSON."""

    canonical = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _sha256_of_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def cited_sources(payload: Mapping[str, Any]) -> Tuple[str, ...]:
    """Sorted union of every citation appearing in the manifest sections."""

    refs = set()
    for section in payload["sections"]:
        refs.update(section["citations"])
    return tuple(sorted(refs))


def artifact_name_for(payload: Mapping[str, Any]) -> str:
    return f"{payload['document_id']}.{payload['format']}"


def receipt_name_for(payload: Mapping[str, Any]) -> str:
    return f"{payload['document_id']}.receipt.json"


# --- transport boundary ----------------------------------------------------


def _object_without_duplicates(pairs):
    seen = set()
    for key, _value in pairs:
        if key in seen:
            raise ValueError(f"duplicate object key {key!r}")
        seen.add(key)
    return dict(pairs)


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant {value!r}")


def parse_manifest_payload(
    raw: Any,
) -> Tuple[Optional[Dict[str, Any]], Tuple[DocViolation, ...]]:
    """Decode raw input strictly; return ``(payload, ())`` or ``(None, errors)``.

    Nothing is repaired: a duplicate key, a NaN literal, invalid UTF-8 or a
    non-object root fails closed instead of being normalized into input.
    """

    if type(raw) is str:
        text = raw
    elif type(raw) is bytes:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return None, (
                _violation(
                    DocCode.MALFORMED_JSON,
                    "$",
                    "Manifest bytes are not valid UTF-8.",
                ),
            )
    else:
        return None, (
            _violation(
                DocCode.MALFORMED_PAYLOAD,
                "$",
                "Manifest must be str or bytes.",
            ),
        )

    if len(text) > MAX_PAYLOAD_BYTES:
        return None, (
            _violation(
                DocCode.PAYLOAD_TOO_LARGE,
                "$",
                f"Manifest exceeds {MAX_PAYLOAD_BYTES} characters.",
            ),
        )

    try:
        payload = json.loads(
            text,
            object_pairs_hook=_object_without_duplicates,
            parse_constant=_reject_constant,
        )
    except (ValueError, RecursionError):
        return None, (
            _violation(
                DocCode.MALFORMED_JSON,
                "$",
                "Manifest is not strict, well-formed JSON.",
            ),
        )

    if type(payload) is not dict:
        return None, (
            _violation(
                DocCode.MALFORMED_PAYLOAD,
                "$",
                "Manifest root must be a JSON object.",
            ),
        )
    return payload, ()


# --- size / depth boundary --------------------------------------------------


def _walk_boundaries(value: Any, path: str, depth: int, violations) -> None:
    if depth > MAX_DEPTH:
        violations.append(
            _violation(
                DocCode.MALFORMED_BOUNDARY,
                path,
                f"Maximum nesting depth of {MAX_DEPTH} exceeded.",
            )
        )
        return
    if value is None or type(value) is bool:
        return
    if type(value) is str:
        if len(value) > MAX_STRING_CHARS:
            violations.append(
                _violation(
                    DocCode.OVERSIZED_VALUE,
                    path,
                    f"String exceeds {MAX_STRING_CHARS} characters.",
                )
            )
        return
    if type(value) is int:
        if len(str(abs(value))) > MAX_NUMBER_DIGITS:
            violations.append(
                _violation(
                    DocCode.OVERSIZED_VALUE,
                    path,
                    f"Integer exceeds {MAX_NUMBER_DIGITS} digits.",
                )
            )
        return
    if type(value) is float:
        if not math.isfinite(value):
            violations.append(
                _violation(DocCode.OVERSIZED_VALUE, path, "Number must be finite.")
            )
        return
    if type(value) is dict:
        if len(value) > MAX_CONTAINER_ITEMS:
            violations.append(
                _violation(
                    DocCode.MALFORMED_BOUNDARY,
                    path,
                    f"Object exceeds {MAX_CONTAINER_ITEMS} members.",
                )
            )
            return
        for key, item in value.items():
            _walk_boundaries(item, f"{path}.{key}", depth + 1, violations)
        return
    if type(value) is list:
        if len(value) > MAX_CONTAINER_ITEMS:
            violations.append(
                _violation(
                    DocCode.MALFORMED_BOUNDARY,
                    path,
                    f"Array exceeds {MAX_CONTAINER_ITEMS} items.",
                )
            )
            return
        for index, item in enumerate(value):
            _walk_boundaries(item, f"{path}[{index}]", depth + 1, violations)
        return
    violations.append(
        _violation(
            DocCode.MALFORMED_BOUNDARY,
            path,
            "Value type is outside the JSON data model.",
        )
    )


def check_size_boundaries(payload: Any) -> Tuple[DocViolation, ...]:
    violations: List[DocViolation] = []
    _walk_boundaries(payload, "$", 0, violations)
    return tuple(violations)


# --- schema boundary ---------------------------------------------------------

_MANIFEST_FIELDS = ("manifest_version", "document_id", "format", "title",
                    "sections", "sources", "dependencies")
_SECTION_FIELDS = ("heading", "body", "formula", "citations")
_SOURCE_FIELDS = ("source_ref", "sha256")


def _check_exact_fields(obj: Mapping[str, Any], required, path: str, violations) -> None:
    for field in required:
        if field not in obj:
            code = (
                DocCode.MISSING_HASH
                if field == "sha256"
                else DocCode.MISSING_FIELD
            )
            violations.append(
                _violation(code, f"{path}.{field}", f"Required field {field!r} is missing.")
            )
    for field in obj:
        if field not in required:
            violations.append(
                _violation(
                    DocCode.UNKNOWN_FIELD,
                    f"{path}.{field}",
                    f"Field {field!r} is not part of the manifest schema.",
                )
            )


def _check_str(obj: Mapping[str, Any], field: str, path: str, limit: int, violations,
               *, multiline: bool = False) -> Optional[str]:
    if field not in obj:
        return None
    value = obj[field]
    if type(value) is not str:
        violations.append(
            _violation(DocCode.WRONG_TYPE, f"{path}.{field}", f"{field!r} must be a string.")
        )
        return None
    if not value or len(value) > limit:
        violations.append(
            _violation(
                DocCode.INVALID_VALUE,
                f"{path}.{field}",
                f"{field!r} must be 1..{limit} characters.",
            )
        )
        return None
    clean = _is_clean_multiline(value) if multiline else _is_clean_line(value)
    if not clean:
        violations.append(
            _violation(
                DocCode.INVALID_VALUE,
                f"{path}.{field}",
                f"{field!r} must not contain control characters or a reserved "
                f"audit-marker line prefix.",
            )
        )
        return None
    return value


def _check_source_ref(ref: Any, path: str, violations) -> Optional[str]:
    if type(ref) is not str:
        violations.append(
            _violation(DocCode.WRONG_TYPE, path, "Source ref must be a string.")
        )
        return None
    if type(ref) is str and ("://" in ref or ref.startswith("//") or _SCHEME_RE.match(ref)):
        violations.append(
            _violation(
                DocCode.EXTERNAL_SOURCE,
                path,
                "Source ref carries a URI scheme or protocol-relative form; "
                "only canonical local refs are admitted.",
            )
        )
        return None
    if not _is_canonical_ref(ref):
        violations.append(
            _violation(
                DocCode.NON_CANONICAL_REF,
                path,
                "Source ref must match local canonical form "
                "'[a-z0-9][a-z0-9._-]*@[a-z0-9][a-z0-9._-]*'.",
            )
        )
        return None
    return ref


def validate_manifest(payload: Mapping[str, Any]) -> Tuple[DocViolation, ...]:
    """Strict schema verdict for a decoded manifest; nothing is normalized."""

    violations: List[DocViolation] = []

    for field in payload:
        if field not in _MANIFEST_FIELDS:
            violations.append(
                _violation(
                    DocCode.UNKNOWN_FIELD,
                    f"$.{field}",
                    f"Field {field!r} is not part of the manifest schema.",
                )
            )
    for field in _MANIFEST_FIELDS:
        if field not in payload:
            violations.append(
                _violation(
                    DocCode.MISSING_FIELD,
                    f"$.{field}",
                    f"Required field {field!r} is missing.",
                )
            )

    version = payload.get("manifest_version")
    if "manifest_version" in payload:
        if type(version) is not str:
            violations.append(
                _violation(DocCode.WRONG_TYPE, "$.manifest_version",
                           "manifest_version must be a string.")
            )
        elif version != MANIFEST_VERSION:
            violations.append(
                _violation(DocCode.INVALID_VALUE, "$.manifest_version",
                           f"manifest_version must equal {MANIFEST_VERSION!r}.")
            )

    if "document_id" in payload:
        doc_id = payload.get("document_id")
        if type(doc_id) is not str:
            violations.append(
                _violation(DocCode.WRONG_TYPE, "$.document_id",
                           "document_id must be a string.")
            )
        elif not (1 <= len(doc_id) <= MAX_DOCUMENT_ID) or not _ID_RE.match(doc_id):
            violations.append(
                _violation(
                    DocCode.INVALID_VALUE,
                    "$.document_id",
                    "document_id must match '[a-z0-9][a-z0-9._-]*' and be at "
                    f"most {MAX_DOCUMENT_ID} characters.",
                )
            )

    if "format" in payload:
        fmt = payload.get("format")
        if type(fmt) is not str:
            violations.append(
                _violation(DocCode.WRONG_TYPE, "$.format", "format must be a string.")
            )
        elif fmt not in FORMATS:
            violations.append(
                _violation(DocCode.INVALID_VALUE, "$.format",
                           f"format must be one of {FORMATS}.")
            )

    _check_str(payload, "title", "$", MAX_TITLE, violations)

    violations.extend(_validate_sources(payload))
    violations.extend(_validate_sections(payload))
    violations.extend(_validate_dependencies(payload))
    return tuple(violations)


def _validate_sources(payload: Mapping[str, Any]) -> List[DocViolation]:
    violations: List[DocViolation] = []
    if "sources" not in payload:
        return violations
    sources = payload["sources"]
    if type(sources) is not list:
        violations.append(
            _violation(DocCode.WRONG_TYPE, "$.sources", "sources must be a list.")
        )
        return violations
    if not sources or len(sources) > MAX_SOURCES:
        violations.append(
            _violation(
                DocCode.INVALID_VALUE,
                "$.sources",
                f"sources must contain 1..{MAX_SOURCES} entries.",
            )
        )
        return violations
    seen = set()
    for index, source in enumerate(sources):
        path = f"$.sources[{index}]"
        if type(source) is not dict:
            violations.append(
                _violation(DocCode.WRONG_TYPE, path, "source must be an object.")
            )
            continue
        _check_exact_fields(source, _SOURCE_FIELDS, path, violations)
        ref = _check_source_ref(source.get("source_ref"), f"{path}.source_ref",
                                violations)
        if "sha256" in source:
            digest = source["sha256"]
            if type(digest) is not str or not _SHA_RE.match(digest):
                violations.append(
                    _violation(
                        DocCode.INVALID_VALUE,
                        f"{path}.sha256",
                        "sha256 must be 64 lowercase hexadecimal characters.",
                    )
                )
        if ref is not None:
            if ref in seen:
                violations.append(
                    _violation(DocCode.DUPLICATE_SOURCE, f"{path}.source_ref",
                               f"Source ref {ref!r} is declared twice.")
                )
            seen.add(ref)
    return violations


def _validate_sections(payload: Mapping[str, Any]) -> List[DocViolation]:
    violations: List[DocViolation] = []
    if "sections" not in payload:
        return violations
    sections = payload["sections"]
    if type(sections) is not list:
        violations.append(
            _violation(DocCode.WRONG_TYPE, "$.sections", "sections must be a list.")
        )
        return violations
    if not sections or len(sections) > MAX_SECTIONS:
        violations.append(
            _violation(
                DocCode.INVALID_VALUE,
                "$.sections",
                f"sections must contain 1..{MAX_SECTIONS} entries.",
            )
        )
        return violations
    declared = set()
    if type(payload.get("sources")) is list:
        for source in payload["sources"]:
            if type(source) is dict and _is_canonical_ref(source.get("source_ref")):
                declared.add(source["source_ref"])
    for index, section in enumerate(sections):
        path = f"$.sections[{index}]"
        if type(section) is not dict:
            violations.append(
                _violation(DocCode.WRONG_TYPE, path, "section must be an object.")
            )
            continue
        _check_exact_fields(section, _SECTION_FIELDS, path, violations)
        _check_str(section, "heading", path, MAX_HEADING, violations)
        _check_str(section, "body", path, MAX_BODY, violations, multiline=True)
        if "formula" in section:
            formula = section["formula"]
            if type(formula) is not str:
                violations.append(
                    _violation(DocCode.WRONG_TYPE, f"{path}.formula",
                               "formula must be a string ('' when absent).")
                )
            elif formula and (
                len(formula) > MAX_FORMULA or not _is_clean_line(formula)
            ):
                violations.append(
                    _violation(
                        DocCode.INVALID_VALUE,
                        f"{path}.formula",
                        f"formula must be empty or 1..{MAX_FORMULA} characters "
                        "without control characters or reserved prefixes.",
                    )
                )
        if "citations" in section:
            citations = section["citations"]
            if type(citations) is not list:
                violations.append(
                    _violation(DocCode.WRONG_TYPE, f"{path}.citations",
                               "citations must be a list.")
                )
                continue
            if len(citations) > MAX_CITATIONS:
                violations.append(
                    _violation(
                        DocCode.INVALID_VALUE,
                        f"{path}.citations",
                        f"citations must contain at most {MAX_CITATIONS} entries.",
                    )
                )
                continue
            seen = set()
            for cite_index, citation in enumerate(citations):
                cite_path = f"{path}.citations[{cite_index}]"
                ref = _check_source_ref(citation, cite_path, violations)
                if ref is None:
                    continue
                if ref in seen:
                    violations.append(
                        _violation(DocCode.DUPLICATE_CITATION, cite_path,
                                   f"Citation {ref!r} is repeated in the section.")
                    )
                seen.add(ref)
                if ref not in declared:
                    violations.append(
                        _violation(
                            DocCode.UNKNOWN_CITATION,
                            cite_path,
                            f"Citation {ref!r} is not a declared manifest source.",
                        )
                    )
    return violations


def _validate_dependencies(payload: Mapping[str, Any]) -> List[DocViolation]:
    violations: List[DocViolation] = []
    if "dependencies" not in payload:
        return violations
    deps = payload["dependencies"]
    if type(deps) is not list:
        violations.append(
            _violation(DocCode.WRONG_TYPE, "$.dependencies",
                       "dependencies must be a list.")
        )
        return violations
    if len(deps) > MAX_DEPENDENCIES:
        violations.append(
            _violation(
                DocCode.INVALID_VALUE,
                "$.dependencies",
                f"dependencies must contain at most {MAX_DEPENDENCIES} entries.",
            )
        )
        return violations
    for index, dep in enumerate(deps):
        path = f"$.dependencies[{index}]"
        if type(dep) is not str or not _ID_RE.match(dep) or len(dep) > MAX_DOCUMENT_ID:
            violations.append(
                _violation(
                    DocCode.INVALID_VALUE,
                    path,
                    "dependency must match '[a-z0-9][a-z0-9._-]*'.",
                )
            )
    return violations


# --- security boundary -------------------------------------------------------


def _walk_strings(value: Any, path: str, hits) -> None:
    if type(value) is str:
        hit = _SECRET_RE.search(value)
        if hit is not None:
            hits.append((path, hit.group(0)))
        return
    if type(value) is dict:
        for key, item in value.items():
            hit = _SECRET_RE.search(str(key))
            if hit is not None:
                hits.append((path, hit.group(0)))
            _walk_strings(item, f"{path}.{key}", hits)
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _walk_strings(item, f"{path}[{index}]", hits)


def check_secret_like_metadata(payload: Any) -> Tuple[DocViolation, ...]:
    """Reject manifests carrying secret-like metadata in any key or value."""

    hits: List[Tuple[str, str]] = []
    _walk_strings(payload, "$", hits)
    return tuple(
        _violation(
            DocCode.SECRET_LIKE,
            path,
            f"Secret-like metadata pattern {pattern!r} is not admitted.",
        )
        for path, pattern in hits
    )


def check_policy(payload: Mapping[str, Any], policy: DocPolicy) -> Tuple[DocViolation, ...]:
    """Source hashes must match the allowed local source set; dependencies too."""

    violations: List[DocViolation] = []
    for index, source in enumerate(payload["sources"]):
        ref = source.get("source_ref")
        path = f"$.sources[{index}]"
        if not _is_canonical_ref(ref):
            continue  # already rejected by the schema layer
        if ref not in policy.allowed_sources:
            violations.append(
                _violation(
                    DocCode.SOURCE_NOT_ALLOWED,
                    f"{path}.source_ref",
                    f"Source {ref!r} is not in the allowed local source set.",
                )
            )
            continue
        digest = source.get("sha256")
        if type(digest) is str and digest != policy.allowed_sources[ref]:
            violations.append(
                _violation(
                    DocCode.HASH_MISMATCH,
                    f"{path}.sha256",
                    "Declared source hash does not match the allowed source set.",
                )
            )
    for index, dep in enumerate(payload.get("dependencies", [])):
        if type(dep) is str and dep not in policy.allowed_dependencies:
            violations.append(
                _violation(
                    DocCode.UNAPPROVED_DEPENDENCY,
                    f"$.dependencies[{index}]",
                    f"Dependency {dep!r} is not in the approved dependency set.",
                )
            )
    return tuple(violations)


# --- renderer and render audit -------------------------------------------------


def _citation_line(citations) -> str:
    return "CITATIONS: " + (", ".join(sorted(citations)) if citations else "-")


def render_document(payload: Mapping[str, Any]) -> str:
    """Deterministic canonical renderer used when no renderer is injected."""

    lines = [f"FORMAT: {payload['format']}", ""]
    if payload["format"] == "md":
        lines.append(f"# {payload['title']}")
    else:
        lines.append(f"TITLE: {payload['title']}")
    lines.append("")
    for section in payload["sections"]:
        if payload["format"] == "md":
            lines.append(f"## {section['heading']}")
        else:
            lines.append(f"SECTION: {section['heading']}")
        lines.append(section["body"])
        if section["formula"]:
            lines.append(f"FORMULA: {section['formula']}")
        lines.append(_citation_line(section["citations"]))
        lines.append("")
    return "\n".join(lines) + "\n"


def audit_render_output(payload: Mapping[str, Any], rendered: Any) -> Tuple[DocViolation, ...]:
    """Compare rendered output against the declared format, formulas and citations.

    Returns violations when any of the three declared properties drifts; an
    empty tuple means the render is qualified for the manifest.
    """

    if type(rendered) is not str:
        return (
            _violation(
                DocCode.RENDER_NON_QUALIFIED,
                "$.render",
                "Renderer output must be a string.",
            ),
        )

    violations: List[DocViolation] = []
    lines = rendered.split("\n")
    expected_marker = f"FORMAT: {payload['format']}"
    if not lines or lines[0] != expected_marker:
        violations.append(
            _violation(
                DocCode.FORMAT_MISMATCH,
                "$.render",
                f"Rendered output does not open with the declared marker {expected_marker!r}.",
            )
        )

    expected_formulas = [
        f"FORMULA: {section['formula']}"
        for section in payload["sections"]
        if section["formula"]
    ]
    actual_formulas = [line for line in lines if line.startswith("FORMULA:")]
    if actual_formulas != expected_formulas:
        violations.append(
            _violation(
                DocCode.FORMULA_MISMATCH,
                "$.render",
                "Rendered formula lines differ from the formulas declared in the manifest.",
            )
        )

    expected_citations = [
        _citation_line(section["citations"]) for section in payload["sections"]
    ]
    actual_citations = [line for line in lines if line.startswith("CITATIONS:")]
    if actual_citations != expected_citations:
        violations.append(
            _violation(
                DocCode.CITATION_MISMATCH,
                "$.render",
                "Rendered citation lines differ from the citations declared in the manifest.",
            )
        )
    return tuple(violations)


# --- receipt reading -------------------------------------------------------------


def _load_receipt_strict(path: pathlib.Path) -> Tuple[Optional[Dict[str, Any]],
                                                       Optional[DocViolation]]:
    try:
        raw = path.read_bytes().decode("utf-8")
        receipt = json.loads(
            raw,
            object_pairs_hook=_object_without_duplicates,
            parse_constant=_reject_constant,
        )
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return None, _violation(
            DocCode.RECEIPT_INVALID,
            path.name,
            "Existing receipt is unreadable or malformed; existing state is kept.",
        )
    if type(receipt) is not dict:
        return None, _violation(
            DocCode.RECEIPT_INVALID,
            path.name,
            "Existing receipt root is not an object; existing state is kept.",
        )
    return receipt, None


# --- pipeline ----------------------------------------------------------------------


class DocumentPipeline:
    """Write-once document pipeline behind the manifest schema boundary.

    ``process(raw)`` evaluates transport, size boundary, schema, security and
    policy, renders, audits the render against the manifest, and only then
    writes exactly one artifact plus one receipt into ``output_dir``.  An
    identical manifest replayed later (same canonical sha256, same process or
    a fresh pipeline over the same directory) returns the recorded verdict
    with ``duplicate=True`` and writes nothing.  Anything already authorized
    under the same ``document_id`` with a different manifest is refused, never
    overwritten.  A malformed, truncated or rejected manifest never mutates
    any existing file.
    """

    def __init__(
        self,
        policy: DocPolicy,
        output_dir: Any,
        renderer: Optional[Callable[[Mapping[str, Any]], str]] = None,
    ) -> None:
        if not isinstance(policy, DocPolicy):
            raise TypeError("policy must be a DocPolicy instance")
        if not isinstance(output_dir, (str, pathlib.PurePath)):
            raise TypeError("output_dir must be a path or string")
        if renderer is not None and not callable(renderer):
            raise TypeError("renderer must be callable or None")
        self._policy = policy
        self._output_dir = pathlib.Path(output_dir)
        self._renderer = renderer
        self._ledger: Dict[str, DocResult] = {}

    @property
    def output_dir(self) -> pathlib.Path:
        return self._output_dir

    @property
    def accepted_count(self) -> int:
        return len(self._ledger)

    def process(self, raw: Any) -> DocResult:
        payload, violations = parse_manifest_payload(raw)
        if payload is None:
            return _rejected(violations)

        violations = check_size_boundaries(payload)
        if violations:
            return _rejected(violations)

        violations = validate_manifest(payload)
        if violations:
            return _rejected(violations)

        violations = check_secret_like_metadata(payload)
        if violations:
            return _rejected(violations)

        violations = check_policy(payload, self._policy)
        if violations:
            return _rejected(violations)

        renderer = self._renderer if self._renderer is not None else render_document
        rendered = renderer(payload)
        issues = audit_render_output(payload, rendered)
        if issues:
            return _rejected(
                issues,
                render_status=NON_QUALIFIED,
                manifest_sha256=canonical_sha256(payload),
            )

        manifest_sha = canonical_sha256(payload)
        artifact_name = artifact_name_for(payload)
        receipt_name = receipt_name_for(payload)
        citations = cited_sources(payload)

        recorded = self._ledger.get(manifest_sha)
        if recorded is not None:
            return replace(recorded, duplicate=True)

        artifact_path = self._output_dir / artifact_name
        receipt_path = self._output_dir / receipt_name

        if receipt_path.exists():
            return self._replay_from_disk(
                payload, manifest_sha, artifact_name, receipt_name, citations,
                artifact_path, receipt_path,
            )
        if artifact_path.exists():
            return _rejected(
                (
                    _violation(
                        DocCode.ARTIFACT_STATE_INVALID,
                        artifact_name,
                        "An artifact exists without an authorized receipt; "
                        "existing state is kept and nothing is overwritten.",
                    ),
                ),
                render_status=QUALIFIED,
                manifest_sha256=manifest_sha,
            )

        try:
            self._output_dir.mkdir(parents=True, exist_ok=True)
            data = rendered.encode("utf-8")
            with open(artifact_path, "xb") as handle:
                handle.write(data)
                handle.flush()
            artifact_sha = _sha256_of_bytes(artifact_path.read_bytes())
            receipt = {
                "receipt_version": RECEIPT_VERSION,
                "document_id": payload["document_id"],
                "format": payload["format"],
                "manifest_sha256": manifest_sha,
                "artifact_sha256": artifact_sha,
                "citations": list(citations),
                "render_status": QUALIFIED,
                "execution_status": NOT_EXECUTED,
                "execution_admitted": False,
            }
            receipt_text = json.dumps(receipt, sort_keys=True, indent=2) + "\n"
            with open(receipt_path, "xb") as handle:
                handle.write(receipt_text.encode("utf-8"))
        except OSError:
            return _rejected(
                (
                    _violation(
                        DocCode.ARTIFACT_STATE_INVALID,
                        artifact_name,
                        "Output directory refused the bounded artifact write; "
                        "no partial state is claimed.",
                    ),
                ),
                render_status=QUALIFIED,
                manifest_sha256=manifest_sha,
            )

        result = DocResult(
            accepted=True,
            duplicate=False,
            render_status=QUALIFIED,
            manifest_sha256=manifest_sha,
            violations=(),
            artifact_name=artifact_name,
            receipt_name=receipt_name,
            artifact_sha256=artifact_sha,
            citations=citations,
        )
        self._ledger[manifest_sha] = result
        return result

    def _replay_from_disk(
        self,
        payload: Mapping[str, Any],
        manifest_sha: str,
        artifact_name: str,
        receipt_name: str,
        citations: Tuple[str, ...],
        artifact_path: pathlib.Path,
        receipt_path: pathlib.Path,
    ) -> DocResult:
        receipt, invalid = _load_receipt_strict(receipt_path)
        if invalid is not None:
            return _rejected((invalid,), render_status=QUALIFIED,
                             manifest_sha256=manifest_sha)
        if (
            receipt.get("receipt_version") != RECEIPT_VERSION
            or type(receipt.get("manifest_sha256")) is not str
            or type(receipt.get("artifact_sha256")) is not str
            or type(receipt.get("citations")) is not list
        ):
            return _rejected(
                (
                    _violation(
                        DocCode.RECEIPT_INVALID,
                        receipt_name,
                        "Existing receipt does not follow the receipt schema; "
                        "existing state is kept.",
                    ),
                ),
                render_status=QUALIFIED,
                manifest_sha256=manifest_sha,
            )
        if receipt["manifest_sha256"] != manifest_sha:
            return _rejected(
                (
                    _violation(
                        DocCode.ARTIFACT_CONFLICT,
                        artifact_name,
                        "An artifact with this document_id is already authorized "
                        "from a different manifest; it is never overwritten.",
                    ),
                ),
                render_status=QUALIFIED,
                manifest_sha256=manifest_sha,
            )
        if not artifact_path.exists():
            return _rejected(
                (
                    _violation(
                        DocCode.ARTIFACT_STATE_INVALID,
                        artifact_name,
                        "The receipt is present but its artifact is missing; "
                        "state is kept for investigation, nothing is rewritten.",
                    ),
                ),
                render_status=QUALIFIED,
                manifest_sha256=manifest_sha,
            )
        artifact_sha = _sha256_of_bytes(artifact_path.read_bytes())
        if artifact_sha != receipt["artifact_sha256"] or tuple(
            receipt["citations"]
        ) != citations:
            return _rejected(
                (
                    _violation(
                        DocCode.RECEIPT_MISMATCH,
                        receipt_name,
                        "Existing artifact hash or citations no longer match the "
                        "receipt; existing state is kept for investigation.",
                    ),
                ),
                render_status=QUALIFIED,
                manifest_sha256=manifest_sha,
            )
        result = DocResult(
            accepted=True,
            duplicate=True,
            render_status=QUALIFIED,
            manifest_sha256=manifest_sha,
            violations=(),
            artifact_name=artifact_name,
            receipt_name=receipt_name,
            artifact_sha256=artifact_sha,
            citations=citations,
        )
        self._ledger[manifest_sha] = replace(result, duplicate=False)
        return result


__all__ = [
    "DocCode",
    "DocPolicy",
    "DocResult",
    "DocViolation",
    "DocumentPipeline",
    "FORMATS",
    "MANIFEST_VERSION",
    "NON_QUALIFIED",
    "NOT_EXECUTED",
    "PolicyError",
    "QUALIFIED",
    "RECEIPT_VERSION",
    "artifact_name_for",
    "audit_render_output",
    "canonical_sha256",
    "check_policy",
    "check_secret_like_metadata",
    "check_size_boundaries",
    "cited_sources",
    "parse_manifest_payload",
    "receipt_name_for",
    "render_document",
    "validate_manifest",
]
