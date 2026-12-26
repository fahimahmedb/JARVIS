"""Role manifest provenance for an inherited project role (M01, PRODUCT:F01).

Question answered: *which scope and which revision supplied each effective
field* of a project role that inherits a common profile and applies an
explicit project override -- answered **from the supplied metadata only**.

Hard boundaries (DEV_LOCAL_TEST_ONLY, pure function of its input):

* No file, no network, no clock, no repository and no secrets: the resolver
  never reads a profile body or any other external source.  Profile ``text``
  may travel in the descriptor stream (so its presence can be proven) and is
  dropped from every produced view -- profile text is *consumed, never copied*.
* Deterministic output: the provenance view is a stably ordered mapping, and
  :func:`view_json` emits it with the same canonical JSON / SHA-256 semantics
  as ``jarvis.core.canonical`` / ``jarvis.core.digest`` (reused, not
  re-invented).  Reordering the input descriptors changes nothing.
* This module decides no right, grants no access and performs no product
  qualification: unknown revision, profile, identity, right or provenance is
  refused with an explicit cause; a historical read is allowed but labelled.

Request contract -- ``resolve(request)`` accepts a mapping::

    {
      "identity": {"project": str, "role": str, "mandate_sha": str},
      "entry": "descriptor-name-of-the-role",   # resolution root
      "descriptors": [descriptor, ...],
      "known_revisions": [rev, ...],            # optional allow-list
      "known_sources":   [src, ...],            # optional allow-list
      "registered_identities": [                # optional identity registry
          {"project": p, "role": r[, "mandate_sha": m]} | "p:r", ...],
      "required_rights": [right, ...],          # optional
      "canonical_revision": rev,                 # optional: historical labelling
    }

descriptor = {
    "name": str,                       # unique per version
    "kind": "profile" | "override",
    "project": str,                    # must equal identity.project
    "revision": str,                   # revision that supplied the fields
    "source": str,                     # provenance origin of the descriptor
    "mandate_sha": str,                # required for kind="override"
    "parent": str,                     # profile chain link (overrides)
    "fields": {name: value},           # supplied metadata only
    "rights": [right, ...],
    "withdrawn": True,                 # whole descriptor withdrawn
    "withdrawn_rights": [right, ...],
    "text": str,                       # profile body: never copied
}

Refusals, judged in this documented precedence order -- the first reason
raised is the reported cause and the view stays fully deterministic:

  1. ``unknown_provenance``  - request/descriptor structure unusable (missing
     or ill-typed name, kind, project, revision, source, mandate, fields,
     rights or ``entry``).
  2. ``unknown_identity``    - identity absent, malformed, or absent from
     ``registered_identities``.
  3. ``no_descriptors``      - PARK: nothing supplied to resolve (status PARK).
  4. ``unknown_profile``     - ``entry`` or a ``parent`` not found.
  5. ``ambiguous_parent``    - one name resolves to several distinct versions.
  6. ``cycle``               - the parent chain loops (self-parent included).
  7. per descriptor, walking the chain root -> leaf, in this fixed order:
     ``unknown_kind`` -> ``unknown_source`` -> ``unknown_revision`` ->
     ``cross_project_revision`` (dérive/accès croisés refusés) ->
     ``stale_override`` (override bound to an older mandate) ->
     ``derivation_refused`` (override without a declared parent).
  8. ``withdrawn_permission`` - any chain descriptor is withdrawn, or a
     withdrawn right is granted anywhere in the chain.
  9. ``unknown_right``       - a requested ``required_rights`` entry is not
     granted by the resolved chain.

Everything else resolves to status ``OK`` with the minimal provenance view::

    {
      "schema", "status", "cause", "detail",
      "identity",                       # bound request identity
      "chain": [names root -> leaf],
      "fields": {name: {"scope", "descriptor", "revision",
                         "source", "history"}},
      "contract": {"fields": {...}, "source": leaf source},
      "contract_sha256": ...,           # same inputs -> same contract + source
      "rights": sorted(...), "sources": sorted(...),
      "read_label": "current" | "historical",
    }

``scope`` is ``common_profile`` or ``project_override`` (which kind supplied
the field); ``history`` / ``read_label`` label a historical read whenever a
chain revision differs from ``canonical_revision``.

References: PRODUCT:F01.  Local tests only: no external action, no product
qualification claim.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Any

SCHEMA = "jarvis.role_manifest_provenance/1"

STATUS_OK = "OK"
STATUS_BLOCK = "BLOCK"
STATUS_PARK = "PARK"

KIND_PROFILE = "profile"
KIND_OVERRIDE = "override"
ADMITTED_KINDS = (KIND_PROFILE, KIND_OVERRIDE)

SCOPE_COMMON_PROFILE = "common_profile"
SCOPE_PROJECT_OVERRIDE = "project_override"
_SCOPE_BY_KIND = {
    KIND_PROFILE: SCOPE_COMMON_PROFILE,
    KIND_OVERRIDE: SCOPE_PROJECT_OVERRIDE,
}

HISTORY_CURRENT = "current"
HISTORY_HISTORICAL = "historical"

# Refusal causes (stable strings; see REFUSAL_PRECEDENCE for judging order).
UNKNOWN_PROVENANCE = "unknown_provenance"
UNKNOWN_IDENTITY = "unknown_identity"
UNKNOWN_PROFILE = "unknown_profile"
UNKNOWN_REVISION = "unknown_revision"
UNKNOWN_SOURCE = "unknown_source"
UNKNOWN_RIGHT = "unknown_right"
UNKNOWN_KIND = "unknown_kind"
AMBIGUOUS_PARENT = "ambiguous_parent"
CYCLE = "cycle"
CROSS_PROJECT_REVISION = "cross_project_revision"
STALE_OVERRIDE = "stale_override"
DERIVATION_REFUSED = "derivation_refused"
WITHDRAWN_PERMISSION = "withdrawn_permission"

PARK_CAUSE_NO_DESCRIPTORS = "no_descriptors"

REFUSAL_PRECEDENCE = (
    UNKNOWN_PROVENANCE,
    UNKNOWN_IDENTITY,
    PARK_CAUSE_NO_DESCRIPTORS,
    UNKNOWN_PROFILE,
    AMBIGUOUS_PARENT,
    CYCLE,
    UNKNOWN_KIND,
    UNKNOWN_SOURCE,
    UNKNOWN_REVISION,
    CROSS_PROJECT_REVISION,
    STALE_OVERRIDE,
    DERIVATION_REFUSED,
    WITHDRAWN_PERMISSION,
    UNKNOWN_RIGHT,
)


class ProvenanceRefusal(RuntimeError):
    """Internal refusal carrying a stable cause and the status to report."""

    def __init__(self, cause: str, detail: str, status: str = STATUS_BLOCK):
        super().__init__(f"{cause}: {detail}")
        self.cause = cause
        self.detail = detail
        self.status = status


def canonical(value: Any) -> str:
    """Canonical JSON, identical semantics to ``jarvis.core.canonical``."""
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def digest(data: bytes) -> str:
    """SHA-256 hex digest, identical semantics to ``jarvis.core.digest``."""
    return hashlib.sha256(data).hexdigest()


def view_json(view: Mapping[str, Any]) -> str:
    """Stable serialization of a provenance view (reordering-proof)."""
    return canonical(view)


def resolve(request: Any) -> dict:
    """Resolve role manifest provenance; never raises for a logical refusal.

    Returns the OK view, or a BLOCK/PARK view carrying ``cause`` + ``detail``.
    """
    try:
        return _resolve(request)
    except ProvenanceRefusal as refusal:
        return _refused_view(request, refusal)


# --------------------------------------------------------------------------
# request validation helpers
# --------------------------------------------------------------------------
def _refused_view(request: Any, refusal: "ProvenanceRefusal") -> dict:
    return {
        "schema": SCHEMA,
        "status": refusal.status,
        "cause": refusal.cause,
        "detail": refusal.detail,
        "identity": _safe_identity(request),
        "chain": [],
        "fields": {},
        "contract": None,
        "contract_sha256": None,
        "rights": [],
        "sources": [],
        "read_label": HISTORY_CURRENT,
    }


def _safe_identity(request: Any) -> Any:
    """Best-effort, JSON-safe identity echo for refused views."""
    if not isinstance(request, Mapping):
        return None
    identity = request.get("identity")
    if not isinstance(identity, Mapping):
        return None
    out = {}
    for key in ("project", "role", "mandate_sha"):
        value = identity.get(key)
        if isinstance(value, str):
            out[key] = value
    return out or None


def _require_str(descriptor: Mapping, key: str, context: str) -> str:
    if key not in descriptor:
        raise ProvenanceRefusal(
            UNKNOWN_PROVENANCE, f"{context} is missing required key '{key}'"
        )
    value = descriptor[key]
    if not isinstance(value, str):
        raise ProvenanceRefusal(
            UNKNOWN_PROVENANCE, f"{context} key '{key}' must be a string"
        )
    return value


def _validate_identity(request: Mapping) -> dict:
    identity = request.get("identity")
    if not isinstance(identity, Mapping):
        raise ProvenanceRefusal(UNKNOWN_IDENTITY, "identity mapping is required")
    out = {}
    for key in ("project", "role", "mandate_sha"):
        value = identity.get(key)
        if not isinstance(value, str) or not value:
            raise ProvenanceRefusal(
                UNKNOWN_IDENTITY, f"identity.{key} must be a non-empty string"
            )
        out[key] = value
    registered = request.get("registered_identities")
    if registered is None:
        return out
    if isinstance(registered, (str, bytes)) or not isinstance(registered, Sequence):
        raise ProvenanceRefusal(
            UNKNOWN_PROVENANCE, "registered_identities must be a list"
        )
    if not _identity_registered(out, registered):
        raise ProvenanceRefusal(
            UNKNOWN_IDENTITY,
            f"identity '{out['project']}:{out['role']}' is not registered",
        )
    return out


def _identity_registered(identity: dict, registered: Sequence) -> bool:
    project, role, mandate = identity["project"], identity["role"], identity["mandate_sha"]
    for entry in registered:
        if isinstance(entry, str):
            if entry in (f"{project}:{role}", f"{project}/{role}"):
                return True
            continue
        if not isinstance(entry, Mapping):
            continue
        if entry.get("project") != project or entry.get("role") != role:
            continue
        entry_mandate = entry.get("mandate_sha")
        if entry_mandate is None or entry_mandate == mandate:
            return True
    return False


def _index_descriptors(descriptors: Sequence) -> dict:
    """Name -> {fingerprint: descriptor}. Exact duplicates collapse."""
    index: dict = {}
    for position, descriptor in enumerate(descriptors):
        if not isinstance(descriptor, Mapping):
            raise ProvenanceRefusal(
                UNKNOWN_PROVENANCE, f"descriptor #{position} must be a mapping"
            )
        name = descriptor.get("name")
        if not isinstance(name, str) or not name:
            raise ProvenanceRefusal(
                UNKNOWN_PROVENANCE,
                f"descriptor #{position} needs a non-empty string 'name'",
            )
        try:
            fingerprint = canonical(dict(descriptor))
        except (TypeError, ValueError) as error:
            raise ProvenanceRefusal(
                UNKNOWN_PROVENANCE,
                f"descriptor '{name}' is not canonical-serializable: {error}",
            ) from error
        index.setdefault(name, {})[fingerprint] = descriptor
    return index


def _lookup(index: dict, name: str) -> dict:
    """Single descriptor for ``name``; refuse unknown or ambiguous versions."""
    versions = index.get(name)
    if not versions:
        raise ProvenanceRefusal(UNKNOWN_PROFILE, f"descriptor '{name}' not found")
    if len(versions) > 1:
        raise ProvenanceRefusal(
            AMBIGUOUS_PARENT,
            f"'{name}' resolves to {len(versions)} distinct versions",
        )
    return next(iter(versions.values()))


def _build_chain(index: dict, entry: str) -> list:
    """Entry -> root chain, following ``parent`` links (root first)."""
    path: list = []
    seen: list = []
    current = entry
    while True:
        if current in seen:
            raise ProvenanceRefusal(
                CYCLE, f"parent chain loops at '{current}'"
            )
        seen.append(current)
        descriptor = _lookup(index, current)
        path.append(descriptor)
        parent = descriptor.get("parent")
        if parent is None:
            break
        if not isinstance(parent, str):
            raise ProvenanceRefusal(
                UNKNOWN_PROVENANCE,
                f"descriptor '{current}' key 'parent' must be a string",
            )
        if not parent:
            break
        current = parent
    return list(reversed(path))


def _chain_rights(chain: Sequence) -> set:
    rights: set = set()
    for descriptor in chain:
        for right in descriptor.get("rights") or ():
            rights.add(right)
    return rights


def _validate_chain(chain: Sequence, identity: dict, request: Mapping) -> None:
    known_sources = request.get("known_sources")
    known_revisions = request.get("known_revisions")
    project = identity["project"]
    mandate = identity["mandate_sha"]
    for position, descriptor in enumerate(chain):
        context = f"chain descriptor #{position}"
        _require_str(descriptor, "kind", context)
        _require_str(descriptor, "project", context)
        _require_str(descriptor, "revision", context)
        _require_str(descriptor, "source", context)
        kind = descriptor["kind"]
        if kind == KIND_OVERRIDE:
            _require_str(descriptor, "mandate_sha", f"{context} (override)")
        fields = descriptor.get("fields", {})
        if not isinstance(fields, Mapping):
            raise ProvenanceRefusal(
                UNKNOWN_PROVENANCE, f"{context} key 'fields' must be a mapping"
            )
        if "withdrawn" in descriptor and not isinstance(
            descriptor.get("withdrawn"), bool
        ):
            raise ProvenanceRefusal(
                UNKNOWN_PROVENANCE, f"{context} key 'withdrawn' must be a bool"
            )
        for rights_key in ("rights", "withdrawn_rights"):
            rights_value = descriptor.get(rights_key)
            if rights_value is None:
                continue
            if isinstance(rights_value, (str, bytes)) or not isinstance(
                rights_value, Sequence
            ):
                raise ProvenanceRefusal(
                    UNKNOWN_PROVENANCE,
                    f"{context} key '{rights_key}' must be a list of strings",
                )
            if not all(isinstance(item, str) for item in rights_value):
                raise ProvenanceRefusal(
                    UNKNOWN_PROVENANCE,
                    f"{context} key '{rights_key}' must be a list of strings",
                )
        if kind not in ADMITTED_KINDS:
            raise ProvenanceRefusal(
                UNKNOWN_KIND,
                f"{context} kind '{kind}' is not one of {ADMITTED_KINDS}",
            )
        source = descriptor["source"]
        if not source:
            raise ProvenanceRefusal(UNKNOWN_SOURCE, f"{context} has an empty source")
        if known_sources is not None and source not in known_sources:
            raise ProvenanceRefusal(
                UNKNOWN_SOURCE, f"source '{source}' is not a known source"
            )
        revision = descriptor["revision"]
        if not revision:
            raise ProvenanceRefusal(
                UNKNOWN_REVISION, f"{context} has an empty revision"
            )
        if known_revisions is not None and revision not in known_revisions:
            raise ProvenanceRefusal(
                UNKNOWN_REVISION, f"revision '{revision}' is not a known revision"
            )
        if descriptor["project"] != project:
            raise ProvenanceRefusal(
                CROSS_PROJECT_REVISION,
                f"revision '{revision}' belongs to project "
                f"'{descriptor['project']}', identity is '{project}'",
            )
        if kind == KIND_OVERRIDE:
            if descriptor["mandate_sha"] != mandate:
                raise ProvenanceRefusal(
                    STALE_OVERRIDE,
                    f"override '{descriptor['name']}' is bound to mandate "
                    f"'{descriptor['mandate_sha']}', current is '{mandate}'",
                )
            if not descriptor.get("parent"):
                raise ProvenanceRefusal(
                    DERIVATION_REFUSED,
                    f"override '{descriptor['name']}' declares no parent profile",
                )
    # Withdrawn verdicts: whole-descriptor withdrawal first (chain order),
    # then any withdrawn right granted anywhere in the chain (chain order).
    for descriptor in chain:
        if descriptor.get("withdrawn") is True:
            raise ProvenanceRefusal(
                WITHDRAWN_PERMISSION,
                f"descriptor '{descriptor['name']}' is withdrawn",
            )
    granted = _chain_rights(chain)
    for descriptor in chain:
        withdrawn = descriptor.get("withdrawn_rights") or ()
        clashes = sorted(granted.intersection(withdrawn))
        if clashes:
            raise ProvenanceRefusal(
                WITHDRAWN_PERMISSION,
                f"right(s) {clashes} withdrawn by '{descriptor['name']}' "
                f"but granted by the resolved chain",
            )
    required = request.get("required_rights")
    if required is None:
        return
    if isinstance(required, (str, bytes)) or not isinstance(required, Sequence):
        raise ProvenanceRefusal(
            UNKNOWN_PROVENANCE, "required_rights must be a list of strings"
        )
    for right in required:
        if not isinstance(right, str):
            raise ProvenanceRefusal(
                UNKNOWN_PROVENANCE, "required_rights must be a list of strings"
            )
        if right not in granted:
            raise ProvenanceRefusal(
                UNKNOWN_RIGHT, f"right '{right}' is not granted by the chain"
            )


def _effective_fields(
    chain: Sequence, canonical_revision: Any
) -> dict:
    """Field -> supplying scope/revision/source, leaf descriptor wins."""
    effective: dict = {}
    for descriptor in chain:
        fields = descriptor.get("fields") or {}
        history = (
            HISTORY_CURRENT
            if canonical_revision is None or descriptor.get("revision") == canonical_revision
            else HISTORY_HISTORICAL
        )
        for name in sorted(fields):
            effective[name] = {
                "scope": _SCOPE_BY_KIND[descriptor["kind"]],
                "descriptor": descriptor["name"],
                "revision": descriptor.get("revision"),
                "source": descriptor.get("source"),
                "history": history,
            }
    return effective


def _read_label(chain: Sequence, canonical_revision: Any) -> str:
    if canonical_revision is None:
        return HISTORY_CURRENT
    for descriptor in chain:
        if descriptor.get("revision") != canonical_revision:
            return HISTORY_HISTORICAL
    return HISTORY_CURRENT


def _resolve(request: Any) -> dict:
    if not isinstance(request, Mapping):
        raise ProvenanceRefusal(
            UNKNOWN_PROVENANCE, "request must be a mapping"
        )
    identity = _validate_identity(request)
    descriptors = request.get("descriptors")
    if isinstance(descriptors, (str, bytes)) or not isinstance(descriptors, Sequence):
        raise ProvenanceRefusal(
            UNKNOWN_PROVENANCE, "descriptors must be a list of mappings"
        )
    if not descriptors:
        raise ProvenanceRefusal(
            PARK_CAUSE_NO_DESCRIPTORS,
            "no descriptors supplied; nothing to resolve",
            status=STATUS_PARK,
        )
    entry = request.get("entry")
    if not isinstance(entry, str) or not entry:
        raise ProvenanceRefusal(UNKNOWN_PROVENANCE, "'entry' must be a non-empty string")

    index = _index_descriptors(descriptors)
    chain = _build_chain(index, entry)
    _validate_chain(chain, identity, request)

    canonical_revision = request.get("canonical_revision")
    if canonical_revision is not None and not isinstance(canonical_revision, str):
        raise ProvenanceRefusal(
            UNKNOWN_PROVENANCE, "canonical_revision must be a string"
        )
    effective = _effective_fields(chain, canonical_revision)

    fields_out = {}
    contract_fields = {}
    for name in sorted(effective):
        entry_row = effective[name]
        fields_out[name] = {
            "scope": entry_row["scope"],
            "descriptor": entry_row["descriptor"],
            "revision": entry_row["revision"],
            "source": entry_row["source"],
            "history": entry_row["history"],
        }
        # Contract value comes from the supplying descriptor (leaf wins);
        # profile *text* is never a field and never reaches this view.
        contract_fields[name] = _contract_value(chain, name)

    leaf = chain[-1]
    contract = {"fields": contract_fields, "source": leaf.get("source")}
    contract_sha256 = digest(
        canonical(
            {
                "schema": SCHEMA,
                "identity": identity,
                "fields": contract_fields,
                "source": contract["source"],
            }
        ).encode("utf-8")
    )
    return {
        "schema": SCHEMA,
        "status": STATUS_OK,
        "cause": None,
        "detail": "role manifest provenance resolved",
        "identity": identity,
        "chain": [descriptor["name"] for descriptor in chain],
        "fields": fields_out,
        "contract": contract,
        "contract_sha256": contract_sha256,
        "rights": sorted(_chain_rights(chain)),
        "sources": sorted({d.get("source") for d in chain if d.get("source")}),
        "read_label": _read_label(chain, canonical_revision),
    }


def _contract_value(chain: Sequence, field: str) -> Any:
    value: Any = None
    for descriptor in chain:
        fields = descriptor.get("fields") or {}
        if field in fields:
            value = fields[field]
    return value
