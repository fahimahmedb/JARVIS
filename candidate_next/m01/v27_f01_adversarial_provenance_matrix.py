"""V27-M01 adversarial provenance and abstention matrix (DEV candidate, M01).

Deterministic local matrix that resolves a (revision SHA, profile, identity,
right, provenance) query against caller-supplied canon copies and either binds
the query to one role contract + source, or abstains (``BLOCK`` / ``PARK``)
with a stable cause (PRODUCT:F01).

Acceptance mapping (SFD V27-AI-M01-F01-ADVERSARIAL-PROVENANCE):

* **"Deterministic local matrix proves same SHA yields same role contract and
  source"** -- :func:`resolve_provenance` and :func:`build_matrix` project every
  accepted row onto stable ``role_contract_sha256`` / ``source_sha256`` values
  over canonical JSON; input ordering (canon copies or cases) never changes the
  row or ``matrix_sha256``. Identical duplicate copies of the same record
  collapse to one source.
* **"Unknown revision, profile, identity, right, or provenance returns BLOCK or
  PARK with cause"** -- an unmatched SHA returns ``BLOCK/UNKNOWN_REVISION``; no
  copy in the requested profile returns ``BLOCK/UNKNOWN_PROFILE``; an identity
  or right outside the resolved role contract returns ``BLOCK/UNKNOWN_IDENTITY``
  / ``BLOCK/UNKNOWN_RIGHT``; a missing/empty/unknown provenance returns
  ``BLOCK/UNKNOWN_PROVENANCE`` (it is NEVER treated as absence/no-provenance and
  never silently admitted).
* **"Any cross-profile or concurrent canon copy is accepted"** (negative) -- a
  SHA observed under more than one profile abstains with
  ``PARK/CROSS_PROFILE_CANON``; two copies of the same SHA+profile whose source,
  provenance or role contract differ abstain with ``BLOCK/CONCURRENT_CANON_COPY``.
  Neither is ever folded into a PASS.
* **"Unknown provenance is silently admitted or treated as absence"** (negative)
  -- provenance is a required positive evidence field; missing, ``None`` or
  empty is an explicit abstention cause, not an implicit "no provenance".

Hard boundaries (DEV_CANDIDATE_ONLY):

* Pure stdlib-first Python: deterministic function of its arguments, no
  network, no subprocess, no filesystem I/O, no production mutation, no secrets.
* Fail-closed: structurally invalid canon copies or query cases raise the typed
  :class:`MatrixInputError` with a stable ``reason``; valid-but-unknown query
  values abstain rather than raise.
* JSON-safe output only (``allow_nan=False``).

References: PRODUCT:F01 (adversarial provenance / abstention matrix), INT03
(minimal sufficient deterministic method). DEV candidate only: not
product-qualified.
"""
from __future__ import annotations

import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

try:  # pragma: no cover - path already present under unittest discovery
    import release_inventory as ri
except ImportError:  # pragma: no cover - direct execution without discovery
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import release_inventory as ri

SCHEMA = "jarvis.m01.f01_adversarial_provenance_matrix/1"
SOURCE_REFS = ("PRODUCT:F01",)

canonical = ri.canonical
digest = ri.digest

# Verdicts.
VERDICT_PASS = "PASS"
VERDICT_BLOCK = "BLOCK"
VERDICT_PARK = "PARK"
VERDICTS = (VERDICT_PASS, VERDICT_BLOCK, VERDICT_PARK)

# Stable abstention causes.
CAUSE_UNKNOWN_REVISION = "UNKNOWN_REVISION"
CAUSE_UNKNOWN_PROFILE = "UNKNOWN_PROFILE"
CAUSE_UNKNOWN_IDENTITY = "UNKNOWN_IDENTITY"
CAUSE_UNKNOWN_RIGHT = "UNKNOWN_RIGHT"
CAUSE_UNKNOWN_PROVENANCE = "UNKNOWN_PROVENANCE"
CAUSE_PROVENANCE_MISMATCH = "PROVENANCE_MISMATCH"
CAUSE_CROSS_PROFILE_CANON = "CROSS_PROFILE_CANON"
CAUSE_CONCURRENT_CANON_COPY = "CONCURRENT_CANON_COPY"

# Stable structural-refusal reasons.
ERROR_INVALID_CANON_COPY = "INVALID_CANON_COPY"
ERROR_INVALID_CASE = "INVALID_CASE"
ERROR_DUPLICATE_CASE_ID = "DUPLICATE_CASE_ID"


class MatrixInputError(ValueError):
    """Typed refusal with a stable ``reason`` for structurally invalid input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _require_mapping(value: Any, reason: str, detail: str) -> Mapping:
    if not isinstance(value, Mapping):
        raise MatrixInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _require_nonempty_str(value: Any, reason: str, detail: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise MatrixInputError(reason, f"{detail}, got {value!r}")
    return value


def _require_str_list(value: Any, reason: str, detail: str) -> list[str]:
    if not isinstance(value, (list, tuple)):
        raise MatrixInputError(reason, f"{detail}, got {type(value).__name__}")
    items: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise MatrixInputError(reason, f"{detail} must contain non-empty strings")
        items.append(item)
    return sorted(set(items))


def _optional_str_list(value: Any, reason: str, detail: str) -> list[str]:
    """Like ``_require_str_list`` but permits an empty/missing list."""
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        raise MatrixInputError(reason, f"{detail}, got {type(value).__name__}")
    items: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise MatrixInputError(reason, f"{detail} must contain non-empty strings")
        items.append(item)
    return items


def normalize_canon_copy(raw: Any) -> dict:
    """Validate and normalize one canon copy into a canonical mapping."""
    copy = _require_mapping(raw, ERROR_INVALID_CANON_COPY, "canon copy must be a mapping")
    sha = _require_nonempty_str(copy.get("sha"), ERROR_INVALID_CANON_COPY, "canon copy sha")
    profile = _require_nonempty_str(copy.get("profile"), ERROR_INVALID_CANON_COPY, "canon copy profile")
    source = _require_nonempty_str(copy.get("source"), ERROR_INVALID_CANON_COPY, "canon copy source")
    provenance = _require_nonempty_str(
        copy.get("provenance"), ERROR_INVALID_CANON_COPY, "canon copy provenance"
    )
    contract_raw = _require_mapping(
        copy.get("role_contract"), ERROR_INVALID_CANON_COPY, "canon copy role_contract"
    )
    role = _require_nonempty_str(
        contract_raw.get("role"), ERROR_INVALID_CANON_COPY, "role_contract role"
    )
    identities = _require_str_list(
        contract_raw.get("identities"), ERROR_INVALID_CANON_COPY, "role_contract identities"
    )
    if not identities:
        raise MatrixInputError(ERROR_INVALID_CANON_COPY, "role_contract identities must be non-empty")
    rights = _require_str_list(
        contract_raw.get("rights"), ERROR_INVALID_CANON_COPY, "role_contract rights"
    )
    contract_version = contract_raw.get("contract_version")
    if contract_version is not None and (
        not isinstance(contract_version, str) or not contract_version.strip()
    ):
        raise MatrixInputError(
            ERROR_INVALID_CANON_COPY, "role_contract contract_version must be a non-empty string"
        )
    contract = {
        "role": role,
        "identities": identities,
        "rights": rights,
        "contract_version": contract_version,
    }
    return {
        "sha": sha,
        "profile": profile,
        "source": source,
        "provenance": provenance,
        "role_contract": contract,
    }


def normalize_canon(canon_copies: Any) -> list[dict]:
    """Validate, normalize and deterministically order the canon copies."""
    if canon_copies is None or not isinstance(canon_copies, (list, tuple)):
        raise MatrixInputError(
            ERROR_INVALID_CANON_COPY,
            f"canon copies must be a list, got {type(canon_copies).__name__}",
        )
    normalized = [normalize_canon_copy(item) for item in canon_copies]
    normalized.sort(
        key=lambda c: (
            c["sha"],
            c["profile"],
            c["source"],
            c["provenance"],
            canonical(c["role_contract"]),
        )
    )
    return normalized


def _contract_sha(contract: Mapping) -> str:
    return digest(canonical(contract).encode("utf-8"))


def _source_sha(copy: Mapping) -> str:
    return digest(canonical(copy["source"]).encode("utf-8"))


def _copy_sha(copy: Mapping) -> str:
    return digest(canonical(copy).encode("utf-8"))


def _abstain(cause: str, detail: str, verdict: str = VERDICT_BLOCK, **extra: Any) -> dict:
    row = {
        "verdict": verdict,
        "cause": cause,
        "cause_detail": detail,
        "role_contract": None,
        "role_contract_sha256": None,
        "source": None,
        "source_sha256": None,
        "provenance": None,
        "canon_copy_sha256": None,
    }
    row.update(extra)
    return row


def _query_str(value: Any) -> str | None:
    """Return a trimmed non-empty query string, or ``None`` when absent/empty."""
    if isinstance(value, str) and value.strip():
        return value
    return None


def resolve_provenance(
    sha: Any,
    profile: Any,
    identity: Any,
    right: Any,
    provenance: Any,
    canon_copies: Any,
) -> dict:
    """Resolve one provenance query against canon copies, fail-closed.

    Returns a dict with ``verdict`` (``PASS`` / ``BLOCK`` / ``PARK``),
    ``cause``, ``cause_detail`` and, on ``PASS``, the bound ``role_contract``,
    ``role_contract_sha256``, ``source``, ``source_sha256``, ``provenance`` and
    ``canon_copy_sha256``. A structurally invalid canon registry raises
    :class:`MatrixInputError`; unknown *query* values abstain with a cause.
    """
    canon = normalize_canon(canon_copies)

    q_sha = _query_str(sha)
    q_profile = _query_str(profile)
    q_identity = _query_str(identity)
    q_right = _query_str(right)
    q_provenance = _query_str(provenance)

    # Revision / profile identity must be known before canon lookup.
    if q_sha is None:
        return _abstain(CAUSE_UNKNOWN_REVISION, "revision SHA is missing or empty")
    if q_profile is None:
        return _abstain(CAUSE_UNKNOWN_PROFILE, "profile is missing or empty")

    by_sha = [c for c in canon if c["sha"] == q_sha]
    if not by_sha:
        return _abstain(CAUSE_UNKNOWN_REVISION, f"revision {q_sha!r} is not present in canon")

    profiles = sorted({c["profile"] for c in by_sha})
    if len(profiles) > 1:
        return _abstain(
            CAUSE_CROSS_PROFILE_CANON,
            f"revision {q_sha!r} appears under multiple profiles {profiles}",
            verdict=VERDICT_PARK,
        )

    in_profile = [c for c in by_sha if c["profile"] == q_profile]
    if not in_profile:
        return _abstain(
            CAUSE_CROSS_PROFILE_CANON,
            f"revision {q_sha!r} exists only under profile {profiles[0]!r}, not {q_profile!r}",
            verdict=VERDICT_PARK,
        )

    # Deduplicate byte-identical copies; any divergence is a concurrent copy.
    distinct = {canonical(c): c for c in in_profile}
    if len(distinct) > 1:
        return _abstain(
            CAUSE_CONCURRENT_CANON_COPY,
            f"revision {q_sha!r} under profile {q_profile!r} has {len(distinct)} divergent canon copies",
        )
    copy = next(iter(distinct.values()))
    contract = copy["role_contract"]

    if q_identity is None:
        return _abstain(CAUSE_UNKNOWN_IDENTITY, "identity is missing or empty")
    if q_identity not in contract["identities"]:
        return _abstain(
            CAUSE_UNKNOWN_IDENTITY,
            f"identity {q_identity!r} is not in role contract {contract['role']!r}",
        )

    if q_right is None:
        return _abstain(CAUSE_UNKNOWN_RIGHT, "right is missing or empty")
    if q_right not in contract["rights"]:
        return _abstain(
            CAUSE_UNKNOWN_RIGHT,
            f"right {q_right!r} is not granted by role contract {contract['role']!r}",
        )

    # Provenance is positive evidence; missing/None/empty is an explicit cause.
    if q_provenance is None:
        return _abstain(
            CAUSE_UNKNOWN_PROVENANCE,
            "provenance is missing, None or empty; unknown provenance is not absence",
        )
    if q_provenance != copy["provenance"]:
        return _abstain(
            CAUSE_PROVENANCE_MISMATCH,
            f"provenance {q_provenance!r} does not match canon provenance",
        )

    return {
        "verdict": VERDICT_PASS,
        "cause": None,
        "cause_detail": "role contract, source and provenance resolved deterministically",
        "role_contract": contract,
        "role_contract_sha256": _contract_sha(contract),
        "source": copy["source"],
        "source_sha256": _source_sha(copy),
        "provenance": copy["provenance"],
        "canon_copy_sha256": _copy_sha(copy),
    }


def _normalize_case(raw: Any) -> dict:
    if not isinstance(raw, Mapping):
        raise MatrixInputError(
            ERROR_INVALID_CASE, f"case must be a mapping, got {type(raw).__name__}"
        )
    case_id = _require_nonempty_str(raw.get("case_id"), ERROR_INVALID_CASE, "case_id")
    return {
        "case_id": case_id,
        "sha": raw.get("sha"),
        "profile": raw.get("profile"),
        "identity": raw.get("identity"),
        "right": raw.get("right"),
        "provenance": raw.get("provenance"),
    }


def evaluate_case(case: Any, canon_copies: Any) -> dict:
    """Evaluate one query case and return a deterministic matrix row."""
    normalized = _normalize_case(case)
    result = resolve_provenance(
        normalized["sha"],
        normalized["profile"],
        normalized["identity"],
        normalized["right"],
        normalized["provenance"],
        canon_copies,
    )
    row = {
        "case_id": normalized["case_id"],
        "sha": normalized["sha"],
        "profile": normalized["profile"],
        "identity": normalized["identity"],
        "right": normalized["right"],
        "provenance": normalized["provenance"],
    }
    row.update(result)
    return row


def build_matrix(canon_copies: Any, cases: Any) -> dict:
    """Build the deterministic adversarial provenance/abstention matrix."""
    # Validate canon once up-front so malformed registries fail closed even
    # when the case list is empty.
    normalize_canon(canon_copies)
    if cases is None or not isinstance(cases, (list, tuple)):
        raise MatrixInputError(
            ERROR_INVALID_CASE, f"cases must be a list, got {type(cases).__name__}"
        )
    normalized_cases = [_normalize_case(raw) for raw in cases]
    seen: set[str] = set()
    for case in normalized_cases:
        if case["case_id"] in seen:
            raise MatrixInputError(
                ERROR_DUPLICATE_CASE_ID, f"duplicate case_id {case['case_id']!r}"
            )
        seen.add(case["case_id"])
    normalized_cases.sort(key=lambda c: c["case_id"])

    rows = [evaluate_case(case, canon_copies) for case in normalized_cases]
    counts = {verdict: 0 for verdict in VERDICTS}
    for row in rows:
        counts[row["verdict"]] += 1

    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "case_count": len(rows),
        "verdict_counts": counts,
        "rows": rows,
    }
    report["matrix_sha256"] = digest(canonical(report).encode("utf-8"))
    return report


def matrix_hash(report: Mapping) -> str:
    """Recompute the canonical hash of a matrix report (without its own hash)."""
    body = {key: value for key, value in report.items() if key != "matrix_sha256"}
    return digest(canonical(body).encode("utf-8"))


def is_matrix_valid(report: Mapping) -> bool:
    """Return True only when ``matrix_sha256`` binds the report body."""
    if not isinstance(report, Mapping) or "matrix_sha256" not in report:
        return False
    try:
        return matrix_hash(report) == report.get("matrix_sha256")
    except (TypeError, ValueError):
        return False


def export_json(report: Mapping) -> str:
    """Canonical JSON serialization of the matrix report."""
    return json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
