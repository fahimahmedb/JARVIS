"""R08 verification gate: role-repo coupling and covered-slug rejection.

Pure stdlib module. No network, no production mutation, no secrets.

Coupling rule (fail closed):
- role ``M06`` (after normalization) may only use repo ``JARVIS-recette``;
  any other role may only use repo ``JARVIS``.
- A dossier whose role and repo do not match this pairing is rejected with an
  explicit ``ROLE_REPO_MISMATCH`` reason even when it passes schema-only
  validation.
- A mission slug already present in the covered-slug registry is rejected with
  a deterministic ``DUPLICATE_SLUG`` failure *before* any storage callback runs;
  a negative receipt cannot waive either rejection.

Check order is fixed and deterministic: schema -> role/repo coupling ->
duplicate slug. Reasons are always emitted in that order.
"""
from __future__ import annotations

import json
from typing import Any, Callable, Iterable, Mapping, Sequence

SCHEMA = "v27.r08.verification_role_repo_coupling_gate.v1"

ROLE_M06 = "M06"
REPO_MAIN = "JARVIS"
REPO_RECETTE = "JARVIS-recette"
KNOWN_REPOS = (REPO_MAIN, REPO_RECETTE)

VERDICT_ALLOW = "ALLOW"
VERDICT_DENY = "DENY"

REASON_NOT_A_MAPPING = "DOSSIER_NOT_A_MAPPING"
REASON_MISSING_ROLE = "MISSING_ROLE"
REASON_INVALID_ROLE = "INVALID_ROLE"
REASON_MISSING_REPO = "MISSING_REPO"
REASON_INVALID_REPO = "INVALID_REPO"
REASON_MISSING_SLUG = "MISSING_SLUG"
REASON_INVALID_SLUG = "INVALID_SLUG"
REASON_ROLE_REPO_MISMATCH = "ROLE_REPO_MISMATCH"
REASON_DUPLICATE_SLUG = "DUPLICATE_SLUG"

FAILURE_ROLE_REPO = "ROLE_REPO_MISMATCH"
FAILURE_DUPLICATE_SLUG = "DUPLICATE_SLUG"

#: The deterministic controller verification argv.  The controller document
#: ``controller/PREP-ARCH-EXP-5768f14f2327/verification.json`` was absent from
#: this workspace at build time (absent from the tree *and* from git history),
#: so this built-in row is the authoritative offline default; when a caller has
#: that document it is parsed with :func:`parse_verification_document` and must
#: match this row.
VERIFY_ARGV: list[list[str]] = [
    [
        "python3",
        "-m",
        "unittest",
        "discover",
        "-s",
        "candidate_next/r08",
        "-p",
        "test_v27_r08_verification_role_repo_coupling_gate.py",
    ]
]

VERIFICATION_DOCUMENT_PATH = "controller/PREP-ARCH-EXP-5768f14f2327/verification.json"


# --------------------------------------------------------------------------- #
# Normalization helpers
# --------------------------------------------------------------------------- #
def normalize_role(role: Any) -> str | None:
    """Return the canonical role token, or ``None`` when unusable.

    Whitespace and case are normalized so ``" m06 "`` cannot bypass the M06
    coupling rule (fail closed).
    """
    if not isinstance(role, str):
        return None
    token = role.strip()
    if not token:
        return None
    return token.upper()


def required_repo(role: Any) -> str:
    """Repo mandated for the given role: recette for M06, main otherwise."""
    if normalize_role(role) == ROLE_M06:
        return REPO_RECETTE
    return REPO_MAIN


def normalize_repo(repo: Any) -> str | None:
    """Return the repo verbatim when it is a usable string (case sensitive)."""
    if not isinstance(repo, str):
        return None
    token = repo.strip()
    if not token:
        return None
    return token


def normalize_slug(slug: Any) -> str | None:
    """Return the trimmed slug, or ``None`` when unusable."""
    if not isinstance(slug, str):
        return None
    token = slug.strip()
    if not token:
        return None
    return token


def slug_key(slug: Any) -> str | None:
    """Case-insensitive comparison key for a slug (fail closed on duplicates)."""
    token = normalize_slug(slug)
    if token is None:
        return None
    return token.casefold()


# --------------------------------------------------------------------------- #
# Individual checks
# --------------------------------------------------------------------------- #
def schema_check(dossier: Any) -> list[str]:
    """Schema-only validation: are ``role``, ``repo`` and ``slug`` present?

    This deliberately knows nothing about coupling or coverage; a dossier with
    role ``M06`` and repo ``JARVIS`` passes this check and must still be
    rejected by :func:`verify_dossier`.
    """
    if not isinstance(dossier, Mapping):
        return [REASON_NOT_A_MAPPING]
    reasons: list[str] = []
    if "role" not in dossier:
        reasons.append(REASON_MISSING_ROLE)
    elif normalize_role(dossier.get("role")) is None:
        reasons.append(REASON_INVALID_ROLE)
    if "repo" not in dossier:
        reasons.append(REASON_MISSING_REPO)
    elif normalize_repo(dossier.get("repo")) is None:
        reasons.append(REASON_INVALID_REPO)
    if "slug" not in dossier:
        reasons.append(REASON_MISSING_SLUG)
    elif normalize_slug(dossier.get("slug")) is None:
        reasons.append(REASON_INVALID_SLUG)
    return reasons


def role_repo_mismatch(dossier: Any) -> bool:
    """True when role and repo do not follow the mandated coupling."""
    if not isinstance(dossier, Mapping):
        return False
    role = normalize_role(dossier.get("role"))
    repo = normalize_repo(dossier.get("repo"))
    if role is None or repo is None:
        return False  # already covered by schema reasons
    return repo != required_repo(role)


def covered_slug_keys(covered: Any) -> frozenset[str]:
    """Normalize any supported covered-slug registry into a key set.

    Accepts an iterable of slug strings, a mapping of slug -> record (as in a
    stored dossier registry), a mapping ``{"covered_slugs": [...]}``, or
    ``None`` (treated as empty).
    """
    if covered is None:
        return frozenset()
    if isinstance(covered, Mapping):
        inner = covered.get("covered_slugs")
        if isinstance(inner, (list, tuple, set, frozenset)):
            source: Iterable[Any] = inner
        else:
            source = covered.keys()
    elif isinstance(covered, (str, bytes)):
        raise TypeError("covered slug registry must be a collection, not a string")
    elif isinstance(covered, Iterable):
        source = covered
    else:
        raise TypeError(f"unsupported covered slug registry: {type(covered).__name__}")
    keys = {slug_key(item) for item in source}
    keys.discard(None)
    return frozenset(keys)


def duplicate_slug_failure(slug: Any) -> str:
    """Deterministic, byte-stable duplicate-slug failure string."""
    token = normalize_slug(slug)
    shown = token if token is not None else ""
    return f"{FAILURE_DUPLICATE_SLUG}:{shown}"


def parse_verification_document(document: Any) -> list[list[str]]:
    """Parse a controller verification document into its argv rows.

    Accepts a JSON string, bytes, or an already-decoded mapping.  Malformed
    documents raise ``ValueError``; well-formed ones return ``argv`` unchanged
    (as a fresh list of fresh string rows).
    """
    if isinstance(document, (bytes, bytearray)):
        document = document.decode("utf-8")
    if isinstance(document, str):
        try:
            document = json.loads(document)
        except ValueError as exc:
            raise ValueError(f"malformed verification document: {exc}") from None
    if not isinstance(document, Mapping):
        raise ValueError("verification document must be a JSON object")
    argv = document.get("argv")
    if not isinstance(argv, list) or not argv:
        raise ValueError("verification document has no argv rows")
    rows: list[list[str]] = []
    for row in argv:
        if not isinstance(row, list) or not row:
            raise ValueError("verification argv rows must be non-empty lists")
        if not all(isinstance(item, str) for item in row):
            raise ValueError("verification argv rows must contain only strings")
        rows.append(list(row))
    return rows


def default_verification_argv() -> list[list[str]]:
    """The authoritative argv used when the controller document is absent."""
    return [list(row) for row in VERIFY_ARGV]


# --------------------------------------------------------------------------- #
# Gate
# --------------------------------------------------------------------------- #
def verify_dossier(
    dossier: Any,
    covered: Any = None,
    *,
    receipt: Mapping | None = None,
    store: Callable[[Mapping], Any] | None = None,
) -> dict:
    """Run the full gate and return a deterministic verdict record.

    Checks, in fixed order: schema-only fields, role/repo coupling, duplicate
    slug.  ``receipt`` (e.g. a negative receipt) never waives a rejection;
    ``store`` is invoked only on ``ALLOW``, so a covered slug fails before
    storage.
    """
    reasons: list[str] = []
    reasons.extend(schema_check(dossier))
    if role_repo_mismatch(dossier):
        reasons.append(REASON_ROLE_REPO_MISMATCH)

    slug = normalize_slug(dossier.get("slug")) if isinstance(dossier, Mapping) else None
    if slug is not None and slug_key(slug) in covered_slug_keys(covered):
        reasons.append(REASON_DUPLICATE_SLUG)

    allowed = not reasons
    failure = ""
    if REASON_ROLE_REPO_MISMATCH in reasons:
        failure = FAILURE_ROLE_REPO
    elif REASON_DUPLICATE_SLUG in reasons:
        failure = duplicate_slug_failure(slug)

    stored = False
    if allowed and store is not None:
        store(dossier)
        stored = True

    return {
        "schema": SCHEMA,
        "verdict": VERDICT_ALLOW if allowed else VERDICT_DENY,
        "reasons": reasons,
        "failure": failure,
        "stored": stored,
        # Explicitly recorded: a negative receipt carries no waiver power.
        "receipt_waived": False,
        "receipt_present": receipt is not None,
    }


def gate_hook(dossier: Any, covered: Any = None) -> bool:
    """Boolean convenience wrapper: ``True`` only when the gate allows."""
    return verify_dossier(dossier, covered)["verdict"] == VERDICT_ALLOW
