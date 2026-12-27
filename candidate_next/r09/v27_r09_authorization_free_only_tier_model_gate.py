"""V27 R09 authorization free-only tier/model/cap gate (PRODUCT:F15).

Gate one mission dossier against its ``authorization.json`` **before** the
dossier may be accepted.  The authorization document is the control document
and is parsed strictly; the dossier payload is data that carries unrelated
mission metadata, so only the three gated fields -- ``tier``, ``model`` and
``cap`` -- are read while every other dossier field is tolerated.

Acceptance mapping (criterion V27-AI-R09-R09-AUTHORIZATION-FREE-ONL-e24a9abf):

* **"verification rejects any mission whose tier or model violates
  authorization.json free_only, approved_models, or cap"** --
  :func:`verify_mission` fails closed with the explicit reason codes
  ``TIER_FREE_ONLY_VIOLATION`` / ``TIER_UNKNOWN``, ``MODEL_NOT_APPROVED``
  and ``CAP_EXCEEDED`` (see :func:`verify_paths` for the file-level flow);
* **"verification accepts a free_routine dossier using an approved free
  model within cap 0.01"** -- a ``free_routine`` dossier whose model is in
  ``approved_models`` and whose cap is ``0.01`` (within the authorization cap)
  is accepted with no reasons;
* **"balanced_pro or unapproved-model mission under free_only authorization
  fails closed with explicit reason"** -- ``balanced_pro`` under
  ``free_only: true`` reports ``TIER_FREE_ONLY_VIOLATION: ... balanced_pro
  ... free_only ...`` and an unlisted model reports ``MODEL_NOT_APPROVED:
  ...``;
* **"missing or malformed authorization.json fails closed before dossier
  acceptance"** -- :func:`verify_paths` reads and parses the authorization
  first and converts any :class:`AuthorizationError` into a rejected verdict
  without ever reading or accepting the dossier.

Schema (fail closed; unknown keys are refused in the control document):

* ``authorization.json`` -- required ``free_only`` (JSON boolean),
  ``approved_models`` (array of non-empty strings), ``cap`` (finite number
  ``>= 0``); optional ``paths`` (array of non-empty strings) and
  ``preferred_model`` (non-empty string).  ``preferred_model`` and ``paths``
  are recorded but never gate a mission: ``approved_models`` decides model
  admissibility.
* dossier -- required ``tier`` (non-empty trimmed string), ``model``
  (non-empty trimmed string), ``cap`` (finite number ``>= 0``); all other
  fields are tolerated.
* tiers -- the registry is explicit and closed: ``free_routine`` is the only
  free tier, ``balanced_pro`` is a paid tier.  Any other tier value fails
  closed as ``TIER_UNKNOWN`` regardless of ``free_only``, so a new tier is
  admitted only by extending the registry in code, never by a payload.
* ``free_only: true`` additionally requires the tier to be a free tier;
  ``cap`` on the mission must be ``<=`` the authorization ``cap`` (equality
  is admitted).

Interfaces note: the declared integration targets
``controller/PREP-ARCH-GAP-d143a78bb96b/authorization.json`` and
``candidate_next/r08/dossiers/prep_arch_gap_d143a78bb96b.json`` are not
present in this checkout; their absence is not evidence of absence, so the
gate is validated against fixtures that reproduce the authorization schema
documented above and remains usable by any consumer holding those files.

Pure standard library, deterministic, bounded input sizes, read-only: no
network, no subprocess, no write, no secret, no production mutation, no
execution of the mission.  Scope: local DEV candidate component for R09; not a
product qualification.
"""
from __future__ import annotations

import argparse
from collections.abc import Mapping
from dataclasses import dataclass
import json
import math
import os
import sys
from typing import Any

SCHEMA = "V27-R09-AUTHORIZATION-FREE-ONLY-GATE/1"

AUTHORIZATION_MISSING = "AUTHORIZATION_MISSING"
AUTHORIZATION_MALFORMED = "AUTHORIZATION_MALFORMED"
DOSSIER_MISSING = "DOSSIER_MISSING"
DOSSIER_MALFORMED = "DOSSIER_MALFORMED"
TIER_UNKNOWN = "TIER_UNKNOWN"
TIER_FREE_ONLY_VIOLATION = "TIER_FREE_ONLY_VIOLATION"
MODEL_NOT_APPROVED = "MODEL_NOT_APPROVED"
CAP_EXCEEDED = "CAP_EXCEEDED"

REASON_CODES = (
    AUTHORIZATION_MISSING,
    AUTHORIZATION_MALFORMED,
    DOSSIER_MISSING,
    DOSSIER_MALFORMED,
    TIER_UNKNOWN,
    TIER_FREE_ONLY_VIOLATION,
    MODEL_NOT_APPROVED,
    CAP_EXCEEDED,
)

# Closed tier registry: a tier is free or paid by declaration, never by
# payload.  ``free_only`` authorization can only admit FREE_TIERS members.
FREE_TIERS = ("free_routine",)
PAID_TIERS = ("balanced_pro",)
KNOWN_TIERS = frozenset(FREE_TIERS) | frozenset(PAID_TIERS)

GATED_DOSSIER_FIELDS = ("tier", "model", "cap")
AUTHORIZATION_REQUIRED_FIELDS = ("free_only", "approved_models", "cap")
AUTHORIZATION_OPTIONAL_FIELDS = ("paths", "preferred_model")
AUTHORIZATION_FIELDS = frozenset(AUTHORIZATION_REQUIRED_FIELDS) | frozenset(
    AUTHORIZATION_OPTIONAL_FIELDS
)

MAX_AUTHORIZATION_BYTES = 64 * 1024
MAX_DOSSIER_BYTES = 1024 * 1024


class AuthorizationError(Exception):
    """Fail-closed refusal raised while reading or parsing authorization."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Authorization:
    """Parsed ``authorization.json`` control document."""

    free_only: bool
    approved_models: tuple[str, ...]
    cap: Any
    paths: tuple[str, ...] | None = None
    preferred_model: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "free_only": self.free_only,
            "approved_models": list(self.approved_models),
            "cap": self.cap,
            "paths": None if self.paths is None else list(self.paths),
            "preferred_model": self.preferred_model,
        }


@dataclass(frozen=True)
class Verification:
    """Verdict of one dossier verification; invalid input is never an exception."""

    accepted: bool
    reasons: tuple[str, ...]
    tier: str | None = None
    model: str | None = None
    cap: Any = None

    @property
    def codes(self) -> tuple[str, ...]:
        """Stable reason codes only (``reasons`` are ``CODE: detail``)."""
        return tuple(reason.split(":", 1)[0] for reason in self.reasons)

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "accepted": self.accepted,
            "status": "ACCEPTED" if self.accepted else "REJECTED",
            "tier": self.tier,
            "model": self.model,
            "cap": self.cap,
            "reasons": list(self.reasons),
        }


def _rejected(code: str, message: str, *, tier=None, model=None, cap=None) -> Verification:
    return Verification(False, (f"{code}: {message}",), tier, model, cap)


# --- strict JSON transport --------------------------------------------------


def _object_pairs_no_duplicates(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError(f"duplicate object key {key!r}")
        seen[key] = value
    return seen


def _reject_constant(name: str) -> None:
    raise ValueError(f"non-finite JSON constant {name!r} is not admissible")


def _strict_loads(text: str) -> Any:
    """Parse strict JSON: no duplicate keys, no NaN/Infinity constants."""
    return json.loads(
        text,
        object_pairs_hook=_object_pairs_no_duplicates,
        parse_constant=_reject_constant,
    )


def _is_number(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    return False


# --- authorization document -------------------------------------------------


def parse_authorization(raw: Any) -> Authorization:
    """Parse ``authorization.json`` strictly; every refusal fails closed.

    Accepts JSON text (``str``/``bytes``) or an already-parsed mapping.
    Raises :class:`AuthorizationError` with ``AUTHORIZATION_MALFORMED`` for
    anything that is not a valid control document.
    """
    if isinstance(raw, (str, bytes)):
        if isinstance(raw, bytes):
            if len(raw) > MAX_AUTHORIZATION_BYTES:
                raise AuthorizationError(
                    AUTHORIZATION_MALFORMED,
                    f"authorization document exceeds {MAX_AUTHORIZATION_BYTES} bytes",
                )
            try:
                raw = raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise AuthorizationError(
                    AUTHORIZATION_MALFORMED,
                    f"authorization document is not valid UTF-8: {exc}",
                ) from exc
        elif len(raw) > MAX_AUTHORIZATION_BYTES:
            raise AuthorizationError(
                AUTHORIZATION_MALFORMED,
                f"authorization document exceeds {MAX_AUTHORIZATION_BYTES} bytes",
            )
        try:
            payload = _strict_loads(raw)
        except (ValueError, RecursionError) as exc:
            raise AuthorizationError(
                AUTHORIZATION_MALFORMED,
                f"authorization document is not valid strict JSON: {exc}",
            ) from exc
    elif isinstance(raw, Mapping):
        payload = raw
    else:
        raise AuthorizationError(
            AUTHORIZATION_MALFORMED,
            f"authorization document must be JSON text or an object, got {type(raw).__name__}",
        )

    if not isinstance(payload, Mapping):
        raise AuthorizationError(
            AUTHORIZATION_MALFORMED,
            f"authorization document must be a JSON object, got {type(payload).__name__}",
        )

    unknown = sorted(str(key) for key in set(payload) - AUTHORIZATION_FIELDS)
    if unknown:
        raise AuthorizationError(
            AUTHORIZATION_MALFORMED,
            "unknown authorization field(s): " + ", ".join(unknown),
        )
    missing = sorted(
        field for field in AUTHORIZATION_REQUIRED_FIELDS if field not in payload
    )
    if missing:
        raise AuthorizationError(
            AUTHORIZATION_MALFORMED,
            "missing required authorization field(s): " + ", ".join(missing),
        )

    if type(payload["free_only"]) is not bool:
        raise AuthorizationError(
            AUTHORIZATION_MALFORMED, "authorization free_only must be a JSON boolean"
        )
    models = payload["approved_models"]
    if not isinstance(models, list) or not all(
        type(entry) is str and entry for entry in models
    ):
        raise AuthorizationError(
            AUTHORIZATION_MALFORMED,
            "authorization approved_models must be an array of non-empty strings",
        )
    cap = payload["cap"]
    if not _is_number(cap) or cap < 0:
        raise AuthorizationError(
            AUTHORIZATION_MALFORMED,
            "authorization cap must be a finite number >= 0",
        )

    paths = payload.get("paths")
    if paths is not None:
        if not isinstance(paths, list) or not all(
            type(entry) is str and entry for entry in paths
        ):
            raise AuthorizationError(
                AUTHORIZATION_MALFORMED,
                "authorization paths must be an array of non-empty strings",
            )
        paths = tuple(paths)
    preferred = payload.get("preferred_model")
    if preferred is not None and (type(preferred) is not str or not preferred):
        raise AuthorizationError(
            AUTHORIZATION_MALFORMED,
            "authorization preferred_model must be a non-empty string",
        )

    return Authorization(
        free_only=payload["free_only"],
        approved_models=tuple(models),
        cap=cap,
        paths=paths,
        preferred_model=preferred,
    )


def load_authorization(path: str) -> Authorization:
    """Read and parse ``authorization.json``; absence is ``AUTHORIZATION_MISSING``.

    Any :class:`OSError` (missing file, unreadable path) fails closed as
    ``AUTHORIZATION_MISSING``; anything else fails closed as
    ``AUTHORIZATION_MALFORMED``.  The document is bounded in size.
    """
    try:
        with open(path, "rb") as handle:
            raw = handle.read(MAX_AUTHORIZATION_BYTES + 1)
    except OSError as exc:
        raise AuthorizationError(
            AUTHORIZATION_MISSING,
            f"authorization.json is missing or unreadable at {path!r}: "
            f"{exc.strerror or exc}",
        ) from exc
    return parse_authorization(raw)


# --- dossier transport -----------------------------------------------------


def parse_dossier(raw: Any) -> Mapping[str, Any]:
    """Parse a dossier payload strictly; raises ``ValueError`` on refusal.

    Accepts JSON text/bytes (no duplicate keys, no NaN/Infinity) or an
    already-parsed mapping.  Only :data:`GATED_DOSSIER_FIELDS` are validated
    here; extra mission metadata fields are tolerated.
    """
    if isinstance(raw, (str, bytes)):
        if isinstance(raw, bytes):
            if len(raw) > MAX_DOSSIER_BYTES:
                raise ValueError(f"dossier exceeds {MAX_DOSSIER_BYTES} bytes")
            try:
                raw = raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError(f"dossier is not valid UTF-8: {exc}") from exc
        elif len(raw) > MAX_DOSSIER_BYTES:
            raise ValueError(f"dossier exceeds {MAX_DOSSIER_BYTES} bytes")
        try:
            payload = _strict_loads(raw)
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"dossier is not valid strict JSON: {exc}") from exc
    elif isinstance(raw, Mapping):
        payload = raw
    else:
        raise ValueError(
            f"dossier must be JSON text or an object, got {type(raw).__name__}"
        )
    if not isinstance(payload, Mapping):
        raise ValueError(f"dossier must be a JSON object, got {type(payload).__name__}")
    return payload


# --- verification ----------------------------------------------------------


def verify_mission(mission: Any, authorization: Any) -> Verification:
    """Verify one dossier against one authorization; never raises.

    ``authorization`` may be a parsed :class:`Authorization` or raw
    authorization content (text/bytes/mapping): a malformed authorization is
    converted into a rejected verdict carrying ``AUTHORIZATION_MALFORMED``,
    so fail-closed ordering is preserved for every caller.  ``mission`` may
    be a mapping or raw dossier text.

    Order (first class of problems reported, conformance reasons collected
    deterministically in tier/model/cap order):

    1. authorization parse  -- ``AUTHORIZATION_MISSING`` / ``AUTHORIZATION_MALFORMED``,
    2. dossier schema       -- ``DOSSIER_MALFORMED``,
    3. tier conformance     -- ``TIER_UNKNOWN``, then ``TIER_FREE_ONLY_VIOLATION``
       when ``free_only`` is true and the tier is not a free tier,
    4. model conformance   -- ``MODEL_NOT_APPROVED``,
    5. cap conformance      -- ``CAP_EXCEEDED``.
    """
    if not isinstance(authorization, Authorization):
        try:
            authorization = parse_authorization(authorization)
        except AuthorizationError as exc:
            return _rejected(exc.code, exc.message)

    try:
        payload = parse_dossier(mission)
    except ValueError as exc:
        return _rejected(DOSSIER_MALFORMED, str(exc))

    missing = [field for field in GATED_DOSSIER_FIELDS if field not in payload]
    if missing:
        return _rejected(
            DOSSIER_MALFORMED,
            "dossier is missing required field(s): " + ", ".join(missing),
        )

    tier = payload["tier"]
    if type(tier) is not str or not tier or tier != tier.strip():
        return _rejected(
            DOSSIER_MALFORMED, "dossier tier must be a non-empty trimmed string"
        )
    model = payload["model"]
    if type(model) is not str or not model or model != model.strip():
        return _rejected(
            DOSSIER_MALFORMED, "dossier model must be a non-empty trimmed string"
        )
    cap = payload["cap"]
    if not _is_number(cap) or cap < 0:
        return _rejected(
            DOSSIER_MALFORMED, "dossier cap must be a finite number >= 0"
        )

    reasons: list[str] = []
    if tier not in KNOWN_TIERS:
        reasons.append(
            f"{TIER_UNKNOWN}: tier {tier!r} is not a known tier; the registry is "
            f"closed to {sorted(KNOWN_TIERS)} and fails closed"
        )
    elif authorization.free_only and tier not in FREE_TIERS:
        reasons.append(
            f"{TIER_FREE_ONLY_VIOLATION}: tier {tier!r} is a paid tier but the "
            f"authorization has free_only=true; only free tiers "
            f"{sorted(FREE_TIERS)} are admissible"
        )
    if model not in authorization.approved_models:
        reasons.append(
            f"{MODEL_NOT_APPROVED}: model {model!r} is not listed in the "
            f"authorization approved_models {list(authorization.approved_models)}"
        )
    if cap > authorization.cap:
        reasons.append(
            f"{CAP_EXCEEDED}: mission cap {cap} exceeds the authorization "
            f"cap {authorization.cap}"
        )
    if reasons:
        return Verification(False, tuple(reasons), tier, model, cap)
    return Verification(True, (), tier, model, cap)


def verify_paths(dossier_path: str, authorization_path: str) -> Verification:
    """Verify a dossier file against an ``authorization.json`` file.

    The authorization is read and parsed first: a missing or malformed
    ``authorization.json`` fails closed before the dossier is read or
    accepted.  The dossier is read read-only and bounded; absence reports
    ``DOSSIER_MISSING``.  Never raises.
    """
    try:
        authorization = load_authorization(authorization_path)
    except AuthorizationError as exc:
        return _rejected(exc.code, exc.message)

    try:
        with open(dossier_path, "rb") as handle:
            raw = handle.read(MAX_DOSSIER_BYTES + 1)
    except OSError as exc:
        return _rejected(
            DOSSIER_MISSING,
            f"dossier is missing or unreadable at {dossier_path!r}: "
            f"{exc.strerror or exc}",
        )
    return verify_mission(raw, authorization)


def main(argv: list[str] | None = None) -> int:
    """CLI: print the verdict as JSON; exit 0 when accepted, 1 otherwise."""
    parser = argparse.ArgumentParser(
        prog=os.path.basename(__file__),
        description="Verify a mission dossier against authorization.json "
        "(free-only tier/model/cap gate).",
    )
    parser.add_argument(
        "--authorization", required=True, help="path to authorization.json"
    )
    parser.add_argument("--dossier", required=True, help="path to the mission dossier")
    args = parser.parse_args(argv)
    verdict = verify_paths(args.dossier, args.authorization)
    print(json.dumps(verdict.as_dict(), sort_keys=True))
    return 0 if verdict.accepted else 1


if __name__ == "__main__":
    sys.exit(main())


__all__ = [
    "SCHEMA",
    "AUTHORIZATION_MISSING",
    "AUTHORIZATION_MALFORMED",
    "DOSSIER_MISSING",
    "DOSSIER_MALFORMED",
    "TIER_UNKNOWN",
    "TIER_FREE_ONLY_VIOLATION",
    "MODEL_NOT_APPROVED",
    "CAP_EXCEEDED",
    "REASON_CODES",
    "FREE_TIERS",
    "PAID_TIERS",
    "KNOWN_TIERS",
    "GATED_DOSSIER_FIELDS",
    "MAX_AUTHORIZATION_BYTES",
    "MAX_DOSSIER_BYTES",
    "AuthorizationError",
    "Authorization",
    "Verification",
    "parse_authorization",
    "load_authorization",
    "parse_dossier",
    "verify_mission",
    "verify_paths",
    "main",
]
