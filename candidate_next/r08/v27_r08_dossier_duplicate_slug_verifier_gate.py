"""Fail-closed dossier verifier: duplicate mission slugs and reference shape (V27 R08).

A *dossier* is the unit the controller verification caller hands to storage.
Two defects must be caught **before** any storage call:

1. ``missions`` slugs must be unique.  A dossier that repeats a mission slug is
   refused with the explicit ``DUPLICATE_MISSION_SLUG`` diagnostic (message
   starts with ``duplicate mission slug``), so one stored mission can never
   alias, shadow or overwrite another one.  Uniqueness is enforced on the
   case-folded slug: ``M1`` and ``m1`` alias the same stored mission and are
   refused as duplicates.
2. ``source_refs``, ``integration_targets`` and ``deps`` must really be lists
   of non-empty strings.  A malformed reference list fails the schema check
   instead of quietly passing it: a bare string (iterable trap), a tuple, a set,
   a mapping such as the controller receipt ``{"deps": {}}`` shape, or a list
   carrying empty, whitespace-padded, control-tainted or non-string elements is
   refused with its own field code, never normalized or coerced.

Accepted schema (``SCHEMA``)::

    {
      "criterion_id":        non-empty string, no padding, no control chars,
      "missions":            list of {"slug": str, "objective": str?} mappings,
      "source_refs":         list of non-empty strings,
      "integration_targets": list of non-empty strings,
      "deps":                list of non-empty strings
    }

* every listed field is required; an unknown field is refused at dossier level
  and at mission level (``UNSUPPORTED_FIELD``) instead of being silently stored;
* a mission ``slug`` matches ``[A-Za-z0-9][A-Za-z0-9._-]{0,126}[A-Za-z0-9]?`` --
  ASCII, no whitespace, no leading/trailing separator, 1..128 characters;
* a string field or list element must be non-empty, free of leading/trailing
  whitespace and free of control characters;
* size bounds (``LIMIT_EXCEEDED``): ``MAX_MISSIONS`` and ``MAX_LIST_ITEMS``
  entries per list, ``MAX_TEXT_LENGTH`` per text value.  Type and format defects
  get the field code, size bound violations get ``LIMIT_EXCEEDED``;
* an empty list is structurally valid: it holds no malformed element.  Whether
  a dossier must cite at least one source is the caller's policy, not this
  gate's schema rule.

Evaluation order is fixed and the first failing layer returns:

0. root must be a mapping (``MALFORMED_DOSSIER``);
1. missions gate -- shape, slug format, then duplicate detection, so a
   duplicate-slug dossier always fails with the duplicate-slug diagnostic even
   when another field is also broken;
2. exact root field set (``MISSING_FIELD`` / ``UNSUPPORTED_FIELD``);
3. ``criterion_id`` (``MALFORMED_CRITERION_ID``);
4. ``source_refs``, ``integration_targets``, ``deps``
   (``MALFORMED_SOURCE_REFS`` / ``MALFORMED_INTEGRATION_TARGETS`` /
   ``MALFORMED_DEPS``).

``ControllerVerificationCaller.submit`` runs the verifier first and raises
``DossierRejected`` -- carrying the full ``VerificationReport`` -- without ever
touching the storage; only a verified dossier reaches ``storage.store`` (or a
callable storage), unchanged and un-normalized.

Pure, deterministic, stdlib only: no I/O, no wall clock, no model, no side
effect, no credential of any kind.  Every report keeps its execution boundary
explicit: ``execution_status == "NOT_EXECUTED"`` and
``execution_admitted is False``.  Scope: local DEV candidate component for the
dossier storage path; this is not a product or model qualification.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import re
from typing import Any, Callable, Optional, Tuple

SCHEMA = "v27.r08.dossier_duplicate_slug_verifier_gate.v1"
SOURCE_REFS = ("PRODUCT:F01",)
INTEGRATION_TARGETS = ("controller/PREP-ARCH-EXP-73d76cd071c8/verification.json",)

NOT_EXECUTED = "NOT_EXECUTED"

DOSSIER_FIELDS = (
    "criterion_id",
    "missions",
    "source_refs",
    "integration_targets",
    "deps",
)
MISSION_FIELDS = ("slug", "objective")
LIST_FIELDS = ("source_refs", "integration_targets", "deps")

MAX_MISSIONS = 256
MAX_LIST_ITEMS = 256
MAX_TEXT_LENGTH = 1024
MAX_SLUG_LENGTH = 128

SLUG_PATTERN = r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,126}[A-Za-z0-9])?$"

VERIFIED = "VERIFIED"
MALFORMED_DOSSIER = "MALFORMED_DOSSIER"
MISSING_FIELD = "MISSING_FIELD"
UNSUPPORTED_FIELD = "UNSUPPORTED_FIELD"
MALFORMED_CRITERION_ID = "MALFORMED_CRITERION_ID"
MALFORMED_MISSIONS = "MALFORMED_MISSIONS"
MALFORMED_MISSION_SLUG = "MALFORMED_MISSION_SLUG"
DUPLICATE_MISSION_SLUG = "DUPLICATE_MISSION_SLUG"
MALFORMED_SOURCE_REFS = "MALFORMED_SOURCE_REFS"
MALFORMED_INTEGRATION_TARGETS = "MALFORMED_INTEGRATION_TARGETS"
MALFORMED_DEPS = "MALFORMED_DEPS"
LIMIT_EXCEEDED = "LIMIT_EXCEEDED"

LIST_FIELD_CODES = {
    "source_refs": MALFORMED_SOURCE_REFS,
    "integration_targets": MALFORMED_INTEGRATION_TARGETS,
    "deps": MALFORMED_DEPS,
}

_SLUG_RE = re.compile(SLUG_PATTERN)


@dataclass(frozen=True)
class VerificationReport:
    """Outcome of one verification, with a stable code and an explicit detail."""

    ok: bool
    code: str
    detail: str
    duplicates: Tuple[str, ...] = ()
    schema: str = SCHEMA
    execution_status: str = NOT_EXECUTED
    execution_admitted: bool = False

    def as_dict(self) -> dict:
        return {
            "schema": self.schema,
            "ok": self.ok,
            "code": self.code,
            "detail": self.detail,
            "duplicates": list(self.duplicates),
            "execution_status": self.execution_status,
            "execution_admitted": self.execution_admitted,
        }


@dataclass(frozen=True)
class SubmissionOutcome:
    """Result of a successful ``ControllerVerificationCaller.submit``."""

    report: VerificationReport
    stored: bool
    storage_result: Any = None
    execution_status: str = NOT_EXECUTED
    execution_admitted: bool = False


class DossierRejected(Exception):
    """Raised by the caller when the verifier refuses a dossier.

    Carries the full ``VerificationReport``; the message itself keeps the
    explicit diagnostic (for a duplicate-slug dossier it starts with
    ``DUPLICATE_MISSION_SLUG: duplicate mission slug ...``).
    """

    def __init__(self, report: VerificationReport) -> None:
        self.report = report
        super().__init__(f"{report.code}: {report.detail}")


def _type_name(value: Any) -> str:
    return type(value).__name__


def _fail(
    code: str, detail: str, duplicates: Tuple[str, ...] = ()
) -> VerificationReport:
    return VerificationReport(
        ok=False, code=code, detail=detail, duplicates=duplicates
    )


def _has_control(value: str) -> bool:
    return any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value)


def _check_clean_string(
    value: Any, path: str, code: str
) -> Optional[VerificationReport]:
    """One text value: non-empty string, no padding, no control chars, bounded."""
    if not isinstance(value, str):
        return _fail(code, f"{path}: must be a non-empty string, got {_type_name(value)}")
    if not value:
        return _fail(code, f"{path}: must be a non-empty string")
    if value != value.strip():
        return _fail(code, f"{path}: must not carry leading or trailing whitespace")
    if _has_control(value):
        return _fail(code, f"{path}: must not contain control characters")
    if len(value) > MAX_TEXT_LENGTH:
        return _fail(
            LIMIT_EXCEEDED,
            f"{path}: length {len(value)} exceeds the limit of {MAX_TEXT_LENGTH}",
        )
    return None


def _check_slug(value: Any, path: str) -> Optional[VerificationReport]:
    """One mission slug: ASCII identifier shape, 1..128 characters."""
    if not isinstance(value, str):
        return _fail(
            MALFORMED_MISSION_SLUG,
            f"{path}: must be a slug string, got {_type_name(value)}",
        )
    if not value:
        return _fail(MALFORMED_MISSION_SLUG, f"{path}: must be a non-empty slug")
    if len(value) > MAX_SLUG_LENGTH:
        return _fail(
            LIMIT_EXCEEDED,
            f"{path}: length {len(value)} exceeds the limit of {MAX_SLUG_LENGTH}",
        )
    if not _SLUG_RE.fullmatch(value):  # fullmatch: "$" alone would accept "a\n"
        return _fail(
            MALFORMED_MISSION_SLUG,
            f"{path}: must match {SLUG_PATTERN} (ASCII, no whitespace, "
            "no leading or trailing separator)",
        )
    return None


def _check_duplicate_slugs(slugs: Tuple[str, ...]) -> Optional[VerificationReport]:
    """Uniqueness of mission slugs, case-insensitive (slugs are storage keys)."""
    positions: dict = {}
    for index, slug in enumerate(slugs):
        positions.setdefault(slug.casefold(), []).append((index, slug))
    duplicated = [
        (canonical, entries)
        for canonical, entries in positions.items()
        if len(entries) > 1
    ]
    if not duplicated:
        return None
    details = []
    first_spellings: Tuple[str, ...] = ()
    for canonical, entries in duplicated:
        where = ", ".join(f"$.missions[{index}]" for index, _ in entries)
        spellings = tuple(dict.fromkeys(slug for _, slug in entries))
        first_spellings = first_spellings + (spellings[0],)
        if len(spellings) == 1:
            details.append(f"duplicate mission slug {spellings[0]!r} at {where}")
        else:
            aliases = ", ".join(repr(spelling) for spelling in spellings)
            details.append(
                f"duplicate mission slug {spellings[0]!r} (case alias of "
                f"{aliases}) at {where}"
            )
    return _fail(DUPLICATE_MISSION_SLUG, "; ".join(details), first_spellings)


def _check_missions(dossier: Mapping) -> Optional[VerificationReport]:
    """Missions gate: shape and slug format first, then duplicate detection."""
    if "missions" not in dossier:
        return None
    value = dossier["missions"]
    if not isinstance(value, list):
        return _fail(
            MALFORMED_MISSIONS,
            f"$.missions: must be a list of mission mappings, got {_type_name(value)}",
        )
    if len(value) > MAX_MISSIONS:
        return _fail(
            LIMIT_EXCEEDED,
            f"$.missions: {len(value)} entries exceed the limit of {MAX_MISSIONS}",
        )
    slugs = []
    for index, entry in enumerate(value):
        path = f"$.missions[{index}]"
        if not isinstance(entry, Mapping):
            return _fail(
                MALFORMED_MISSIONS,
                f"{path}: must be a mapping with a slug, got {_type_name(entry)}",
            )
        unsupported = sorted(repr(key) for key in entry if key not in MISSION_FIELDS)
        if unsupported:
            return _fail(
                UNSUPPORTED_FIELD,
                f"{path}: unsupported field(s): {', '.join(unsupported)}",
            )
        if "slug" not in entry:
            return _fail(MALFORMED_MISSION_SLUG, f"{path}.slug: required field")
        failure = _check_slug(entry["slug"], f"{path}.slug")
        if failure is not None:
            return failure
        if "objective" in entry:
            failure = _check_clean_string(
                entry["objective"], f"{path}.objective", MALFORMED_MISSIONS
            )
            if failure is not None:
                return failure
        slugs.append(entry["slug"])
    return _check_duplicate_slugs(tuple(slugs))


def _check_string_list(name: str, value: Any) -> Optional[VerificationReport]:
    """One reference list: a real list of clean non-empty strings, bounded."""
    code = LIST_FIELD_CODES[name]
    path = f"$.{name}"
    if not isinstance(value, list):
        return _fail(
            code,
            f"{path}: must be a list of non-empty strings, got {_type_name(value)}",
        )
    if len(value) > MAX_LIST_ITEMS:
        return _fail(
            LIMIT_EXCEEDED,
            f"{path}: {len(value)} items exceed the limit of {MAX_LIST_ITEMS}",
        )
    for index, item in enumerate(value):
        failure = _check_clean_string(item, f"{path}[{index}]", code)
        if failure is not None:
            return failure
    return None


def verify_dossier(dossier: Any) -> VerificationReport:
    """Verify one dossier; never raises, never mutates, never touches storage."""
    if not isinstance(dossier, Mapping):
        return _fail(
            MALFORMED_DOSSIER,
            f"$: dossier must be a mapping, got {_type_name(dossier)}",
        )
    failure = _check_missions(dossier)
    if failure is not None:
        return failure
    missing = [field for field in DOSSIER_FIELDS if field not in dossier]
    if missing:
        return _fail(
            MISSING_FIELD, f"$: missing required field(s): {', '.join(missing)}"
        )
    unsupported = sorted(repr(key) for key in dossier if key not in DOSSIER_FIELDS)
    if unsupported:
        return _fail(
            UNSUPPORTED_FIELD, f"$: unsupported field(s): {', '.join(unsupported)}"
        )
    failure = _check_clean_string(
        dossier["criterion_id"], "$.criterion_id", MALFORMED_CRITERION_ID
    )
    if failure is not None:
        return failure
    for name in LIST_FIELDS:
        failure = _check_string_list(name, dossier[name])
        if failure is not None:
            return failure
    return VerificationReport(
        ok=True, code=VERIFIED, detail="dossier verified: schema ok, mission slugs unique"
    )


class DossierVerifier:
    """Stateless verifier object, injectable into the controller caller."""

    schema = SCHEMA

    def verify(self, dossier: Any) -> VerificationReport:
        return verify_dossier(dossier)


DEFAULT_VERIFIER = DossierVerifier()


def _as_callable(target: Any, method: str) -> Callable[[Any], Any]:
    if callable(target):
        return target
    candidate = getattr(target, method, None)
    if callable(candidate):
        return candidate
    raise TypeError(
        f"{method} target must be callable or expose a callable {method}()"
    )


class ControllerVerificationCaller:
    """Verify-then-store caller: a rejected dossier never reaches storage."""

    def __init__(
        self,
        storage: Any,
        verifier: Any = DEFAULT_VERIFIER,
    ) -> None:
        self._storage = storage
        self._verifier = verifier

    def check(self, dossier: Any) -> VerificationReport:
        """Run the verifier alone (no storage effect)."""
        report = _as_callable(self._verifier, "verify")(dossier)
        if not isinstance(report, VerificationReport):
            raise TypeError(
                "verifier must return a VerificationReport, got "
                f"{_type_name(report)}"
            )
        return report

    def submit(self, dossier: Any) -> SubmissionOutcome:
        """Verify first; store only a verified dossier, unchanged."""
        report = self.check(dossier)
        if not report.ok:
            raise DossierRejected(report)
        result = _as_callable(self._storage, "store")(dossier)
        return SubmissionOutcome(report=report, stored=True, storage_result=result)
