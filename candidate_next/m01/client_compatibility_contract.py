"""Client-release compatibility contract - B76-M01 (DEV candidate, no install).

Scope DEV_CANDIDATE_ONLY.  Consumer: M05 / R07.  Distinct from B40 inventory and
B74 staging: this module answers exactly one question - may a declared client
release talk to the service, and in which mode - and it never installs,
activates, downloads, or touches the network, a database, a runtime or the
filesystem.  Pure computation over the provided version/receipt refs.

SFD sources: PRODUCT:F25 (observable state and recovery), PRODUCT:F26 (supply
chain: pinned versions and checksums), PRODUCT:F20 / PRODUCT:F21 (mobile client
surface), INT:INT03 (minimal sufficient method, correction on a discriminating
return).

Admission rules, frozen before observation:
  * the declared schema version is inside the supported schema range
    [min_schema, max_schema] (max_schema is the schema the service implements);
  * the declared capability revision is known and never ahead of the service
    capability revision;
  * every declared receipt ref resolves to complete evidence with exact pins
    (rc, test count, log SHA, source SHA, artifact SHAs) and no contradiction.

Everything else is refused:
  * REFUSE_INCOMPATIBLE - demonstrated contradiction (version outside the
    supported range, capability revision ahead, failed receipt rc != 0, pin or
    source SHA conflict).  Negative evidence is never waived.
  * REFUSE_PENDING - evidence declared but not settled yet.
  * REFUSE_UNKNOWN - evidence absent, incomplete or unverifiable.  Absence of
    evidence is never evidence of compatibility.

A backward release inside the range gets an explicit read-only downgrade: the
decision names every enabled and every disabled capability and refuses writes
and install.  Install is refused in every decision, whatever the verdict.

Verdict precedence when several rules fail at once: REFUSE_INCOMPATIBLE, then
REFUSE_PENDING, then REFUSE_UNKNOWN; ``Decision.reasons`` still lists every
failed rule in check order, so no refusal ground is hidden.

Scoped dependency receipts are consumed by exact pins only (no replay of their
tests).  Pin equality never upgrades an integration claim: a dependency whose
pinned sources are absent stays integration UNKNOWN and this module then relies
on independent fixtures.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Mapping, Sequence

CONTRACT_ID = "B76-M01-CLIENT-COMPATIBILITY"
SCOPE = "DEV_CANDIDATE_ONLY"
CONSUMERS = ("M05", "R07")
DISTINCT_FROM = ("B40-inventory", "B74-staging")
SOURCE_SFD = ("PRODUCT:F25", "PRODUCT:F26", "PRODUCT:F20", "PRODUCT:F21", "INT:INT03")

COMPATIBLE_FULL = "COMPATIBLE_FULL"
COMPATIBLE_READ_ONLY_DOWNGRADE = "COMPATIBLE_READ_ONLY_DOWNGRADE"
REFUSE_INCOMPATIBLE = "REFUSE_INCOMPATIBLE"
REFUSE_PENDING = "REFUSE_PENDING"
REFUSE_UNKNOWN = "REFUSE_UNKNOWN"
VERDICTS = (COMPATIBLE_FULL, COMPATIBLE_READ_ONLY_DOWNGRADE,
            REFUSE_INCOMPATIBLE, REFUSE_PENDING, REFUSE_UNKNOWN)

EVIDENCE_VERIFIED = "VERIFIED"
EVIDENCE_PENDING = "PENDING"
EVIDENCE_UNKNOWN = "UNKNOWN"

MODE_FULL = "FULL"
MODE_READ_ONLY = "READ_ONLY"
MODE_NONE = "NONE"

NO_INSTALL = "REFUSED_NO_INSTALL"
INTEGRATION_DEMONSTRATED = "DEMONSTRATED"
INTEGRATION_UNKNOWN = "UNKNOWN"

RELEASE_REF_MALFORMED = "RELEASE_REF_MALFORMED"
VERSION_REF_MALFORMED = "VERSION_REF_MALFORMED"
SCHEMA_REF_MALFORMED = "SCHEMA_REF_MALFORMED"
CAPABILITY_REF_MALFORMED = "CAPABILITY_REF_MALFORMED"
SCHEMA_ABOVE_RANGE = "SCHEMA_ABOVE_RANGE"
SCHEMA_BELOW_RANGE = "SCHEMA_BELOW_RANGE"
CAPABILITY_REVISION_AHEAD = "CAPABILITY_REVISION_AHEAD"
CAPABILITY_REVISION_UNKNOWN = "CAPABILITY_REVISION_UNKNOWN"
DOWNGRADE_NOT_ADMITTED = "DOWNGRADE_NOT_ADMITTED"
EVIDENCE_NONE_DECLARED = "EVIDENCE_NONE_DECLARED"
EVIDENCE_MALFORMED = "EVIDENCE_MALFORMED"
EVIDENCE_MISSING = "EVIDENCE_MISSING"
EVIDENCE_INCOMPLETE = "EVIDENCE_INCOMPLETE"
EVIDENCE_STATE_UNKNOWN = "EVIDENCE_STATE_UNKNOWN"
EVIDENCE_NOT_SETTLED = "EVIDENCE_NOT_SETTLED"
EVIDENCE_NOT_EXECUTED = "EVIDENCE_NOT_EXECUTED"
EVIDENCE_FAILED = "EVIDENCE_FAILED"
EVIDENCE_CONFLICT = "EVIDENCE_CONFLICT"
SOURCE_SHA_CONFLICT = "SOURCE_SHA_CONFLICT"
PIN_INCOMPLETE = "PIN_INCOMPLETE"
PIN_MISMATCH = "PIN_MISMATCH"

BACKWARD_READ_ONLY = "BACKWARD_READ_ONLY_EXPLICIT_DOWNGRADE"

_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+\Z")

PIN_FIELDS = ("rc", "test_count", "log_sha256", "source_sha256")
PIN_REQUIRED = frozenset(PIN_FIELDS)


class Refusal(RuntimeError):
    """A release, a contract or an action is refused.  Mirrors jarvis.core.Refusal."""


# ---------------------------------------------------------------------------
# Capability model (frozen): what the service knows, and what each capability
# revision implements.  "install" and "activate" are in the catalog so an
# explicit downgrade can name them as disabled, but no revision may ever grant
# them: this contract does not install anything.
# ---------------------------------------------------------------------------

CAPABILITY_CATALOG = frozenset({
    "read_status", "read_projects", "read_receipts",
    "submit_task", "request_stop", "install", "activate",
})
READ_ONLY_CAPABILITIES = frozenset({"read_status", "read_projects", "read_receipts"})
NO_INSTALL_CAPABILITIES = frozenset({"install", "activate"})
CAPABILITIES_BY_REVISION = MappingProxyType({
    1: frozenset({"read_status", "read_projects", "submit_task"}),
    2: frozenset({"read_status", "read_projects", "read_receipts", "submit_task"}),
    3: frozenset({"read_status", "read_projects", "read_receipts", "submit_task", "request_stop"}),
})
SERVICE_CAPABILITY_REVISION = 3
SERVICE_SCHEMA = 3
SUPPORTED_SCHEMA_MIN = 1


def _text(value: Any) -> str | None:
    return value if type(value) is str else None


def _integer(value: Any) -> int | None:
    return value if type(value) is int else None


def _sequence(value: Any) -> Sequence | None:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        return None
    return value


def _mapping(value: Any) -> Mapping | None:
    return value if isinstance(value, Mapping) else None


def is_sha256(value: Any) -> bool:
    return type(value) is str and bool(_SHA256.match(value))


@dataclass(frozen=True)
class SchemaSupport:
    """What the service admits: supported schema range and capability revision."""

    min_schema: int
    max_schema: int
    current_schema: int
    capability_revision: int
    capabilities_by_revision: Mapping[int, frozenset] = CAPABILITIES_BY_REVISION
    capability_catalog: frozenset = CAPABILITY_CATALOG
    read_only_capabilities: frozenset = READ_ONLY_CAPABILITIES
    no_install_capabilities: frozenset = NO_INSTALL_CAPABILITIES
    allow_read_only_downgrade: bool = True

    def __post_init__(self):
        for name in ("min_schema", "max_schema", "current_schema", "capability_revision"):
            if _integer(getattr(self, name)) is None or getattr(self, name) < 1:
                raise Refusal(f"CONTRACT_INVALID:{name}")
        if not (self.min_schema <= self.current_schema <= self.max_schema):
            raise Refusal("CONTRACT_INVALID:SCHEMA_RANGE")
        if self.current_schema != self.max_schema:
            # The service cannot honour a schema newer than the one it implements.
            raise Refusal("CONTRACT_INVALID:MAX_SCHEMA_NOT_CURRENT")
        revisions = _mapping(self.capabilities_by_revision) or {}
        if set(revisions) != set(range(1, self.capability_revision + 1)):
            raise Refusal("CONTRACT_INVALID:REVISION_MAP")
        catalog = frozenset(self.capability_catalog)
        if not catalog or type(self.allow_read_only_downgrade) is not bool:
            raise Refusal("CONTRACT_INVALID:CATALOG")
        if not frozenset(self.read_only_capabilities) <= catalog:
            raise Refusal("CONTRACT_INVALID:READ_ONLY_SET")
        no_install = frozenset(self.no_install_capabilities)
        if not no_install <= catalog or not no_install:
            raise Refusal("CONTRACT_INVALID:NO_INSTALL_SET")
        normalized = {}
        for revision, capabilities in sorted(revisions.items()):
            granted = frozenset(capabilities)
            if not granted or not granted <= catalog:
                raise Refusal(f"CONTRACT_INVALID:REVISION_SET:{revision}")
            if granted & no_install:
                # Install is never grantable, whatever the revision claims.
                raise Refusal(f"CONTRACT_INVALID:NO_INSTALL_LEAK:{revision}")
            normalized[revision] = granted
        object.__setattr__(self, "capabilities_by_revision", MappingProxyType(normalized))
        object.__setattr__(self, "capability_catalog", catalog)
        object.__setattr__(self, "read_only_capabilities", frozenset(self.read_only_capabilities))
        object.__setattr__(self, "no_install_capabilities", no_install)

    @property
    def schema_range(self):
        return (self.min_schema, self.max_schema)

    def capabilities(self, revision: int) -> frozenset | None:
        return self.capabilities_by_revision.get(revision)


DEFAULT_SUPPORT = SchemaSupport(
    min_schema=SUPPORTED_SCHEMA_MIN,
    max_schema=SERVICE_SCHEMA,
    current_schema=SERVICE_SCHEMA,
    capability_revision=SERVICE_CAPABILITY_REVISION,
)


@dataclass(frozen=True)
class VersionRef:
    """What a client release declares about itself."""

    version: str
    schema: int
    capability_revision: int
    receipts: tuple = ()
    source_sha256: str | None = None
    receipt_pins: Mapping = field(default_factory=dict)


@dataclass(frozen=True)
class Receipt:
    """Evidence ref for one pinned artifact set (provided, never replayed here)."""

    receipt_id: str
    task_id: str
    state: str
    source_sha256: str
    log_sha256: str
    rc: int
    test_count: int
    artifact_sha256: Mapping
    settlement: str = ""
    integration: str = INTEGRATION_UNKNOWN


def parse_version_ref(ref: Any) -> tuple[VersionRef | None, tuple]:
    """Normalise untrusted release refs without ever raising.  Problems are codes."""
    raw = _mapping(ref)
    if raw is None:
        return None, (RELEASE_REF_MALFORMED,)
    problems = []
    version = _text(raw.get("version"))
    if version is None or not _VERSION.match(version):
        problems.append(VERSION_REF_MALFORMED)
    schema = _integer(raw.get("schema"))
    if schema is None or schema < 1:
        problems.append(SCHEMA_REF_MALFORMED)
    revision = _integer(raw.get("capability_revision"))
    if revision is None or revision < 1:
        problems.append(CAPABILITY_REF_MALFORMED)
    declared = raw.get("receipts", ())
    refs = _sequence(declared)
    if refs is None:
        problems.append(EVIDENCE_MALFORMED)
        refs = ()
    source = raw.get("source_sha256")
    if source is not None and not is_sha256(source):
        problems.append(EVIDENCE_MALFORMED)
        source = None
    pins = raw.get("receipt_pins", {})
    pins = {} if pins is None else pins
    if _mapping(pins) is None:
        problems.append(EVIDENCE_MALFORMED)
        pins = {}
    if problems:
        return None, tuple(dict.fromkeys(problems))
    return VersionRef(version=version, schema=schema, capability_revision=revision,
                      receipts=tuple(refs), source_sha256=source,
                      receipt_pins=MappingProxyType(dict(pins))), ()


SETTLEMENT_VERIFIED_PREFIX = "DONE"
SETTLEMENT_PENDING_PREFIX = "PENDING"


def _evidence_state(raw: Mapping) -> str:
    """Evidence state from the provided vocabulary: explicit "state", else "settlement"."""
    if "state" in raw:
        explicit = _text(raw.get("state"))
        # An explicit state is authoritative; anything unrecognised is unknown.
        return explicit if explicit in (EVIDENCE_VERIFIED, EVIDENCE_PENDING,
                                       EVIDENCE_UNKNOWN) else EVIDENCE_UNKNOWN
    settlement = _text(raw.get("settlement")) or ""
    if settlement.startswith(SETTLEMENT_VERIFIED_PREFIX):
        return EVIDENCE_VERIFIED
    if settlement.startswith(SETTLEMENT_PENDING_PREFIX):
        return EVIDENCE_PENDING
    return EVIDENCE_UNKNOWN


def parse_receipt(ref: Any) -> tuple[Receipt | None, tuple]:
    """Normalise one provided evidence ref without raising.  Problems are refusal codes.

    Identity is "receipt_id", falling back to "task_id" (controller vocabulary);
    the state is "state", else derived from "settlement" (DONE/PENDING prefix).
    """
    raw = _mapping(ref)
    if raw is None:
        return None, (EVIDENCE_MALFORMED,)
    for key in ("source_sha256", "log_sha256", "rc", "test_count", "artifact_sha256"):
        if key not in raw:
            return None, (EVIDENCE_INCOMPLETE,)
    receipt_id = _text(raw.get("receipt_id")) or _text(raw.get("task_id"))
    task_id = _text(raw.get("task_id")) or receipt_id
    if not receipt_id or not task_id:
        return None, (EVIDENCE_INCOMPLETE,)
    state = _evidence_state(raw)
    malformed = []
    source_sha = raw["source_sha256"]
    log_sha = raw["log_sha256"]
    if not is_sha256(source_sha) or not is_sha256(log_sha):
        malformed.append("sha256")
    rc = _integer(raw["rc"])
    test_count = _integer(raw["test_count"])
    if rc is None or rc < 0 or test_count is None or test_count < 0:
        malformed.append("run_counters")
    artifacts = _mapping(raw["artifact_sha256"])
    if artifacts is None or not artifacts:
        malformed.append("artifacts")
    else:
        for name, pin in artifacts.items():
            if not _text(name) or not is_sha256(pin):
                malformed.append("artifacts")
                break
    if malformed:
        return None, (EVIDENCE_MALFORMED,)
    return Receipt(receipt_id=receipt_id, task_id=task_id, state=state,
                   source_sha256=source_sha, log_sha256=log_sha, rc=rc,
                   test_count=test_count,
                   artifact_sha256=MappingProxyType(dict(artifacts)),
                   settlement=_text(raw.get("settlement")) or "",
                   integration=_text(raw.get("integration")) or INTEGRATION_UNKNOWN), ()


def receipt_pins(receipt: Receipt) -> dict:
    """Exact run pins of a receipt: rc, count, log SHA, source SHA, artifact SHAs."""
    return {"rc": receipt.rc, "test_count": receipt.test_count,
            "log_sha256": receipt.log_sha256, "source_sha256": receipt.source_sha256,
            "artifact_sha256": dict(receipt.artifact_sha256)}


def check_pins(receipt: Receipt, expected: Mapping) -> tuple:
    """Compare a receipt against expected pins.  Any difference is a problem code."""
    wanted = _mapping(expected)
    if wanted is None:
        return (PIN_MISMATCH,)
    problems = []
    if not PIN_REQUIRED <= set(wanted):
        problems.append(PIN_INCOMPLETE)
    pins = receipt_pins(receipt)
    for key, value in wanted.items():
        if key not in pins or pins[key] != value:
            problems.append(PIN_MISMATCH)
            break
    return tuple(problems)


@dataclass(frozen=True)
class ExplicitDowngrade:
    """Explicit read-only downgrade granted to a backward release."""

    reason: str
    from_schema: int
    to_schema: int
    from_capability_revision: int
    to_capability_revision: int
    enabled: frozenset
    disabled: frozenset
    mode: str = MODE_READ_ONLY
    explicit: bool = True
    write_refused: bool = True
    install_refused: bool = True


@dataclass(frozen=True)
class Decision:
    """Compatibility verdict for one declared client release."""

    verdict: str
    reasons: tuple
    mode: str
    schema_range: tuple
    client_schema: int | None
    client_capability_revision: int | None
    service_capability_revision: int
    capabilities: frozenset
    downgrade: ExplicitDowngrade | None
    evidence: tuple
    integration: str
    install: str = NO_INSTALL

    @property
    def admitted(self) -> bool:
        return self.verdict in (COMPATIBLE_FULL, COMPATIBLE_READ_ONLY_DOWNGRADE)

    @property
    def read_only(self) -> bool:
        return self.mode == MODE_READ_ONLY

    def permits(self, capability: str) -> bool:
        return capability in self.capabilities

    def as_dict(self) -> dict:
        downgrade = None
        if self.downgrade is not None:
            downgrade = {"explicit": self.downgrade.explicit, "reason": self.downgrade.reason,
                         "mode": self.downgrade.mode, "from_schema": self.downgrade.from_schema,
                         "to_schema": self.downgrade.to_schema,
                         "from_capability_revision": self.downgrade.from_capability_revision,
                         "to_capability_revision": self.downgrade.to_capability_revision,
                         "enabled": sorted(self.downgrade.enabled),
                         "disabled": sorted(self.downgrade.disabled),
                         "write_refused": self.downgrade.write_refused,
                         "install_refused": self.downgrade.install_refused}
        return {"contract_id": CONTRACT_ID, "scope": SCOPE, "verdict": self.verdict,
                "admitted": self.admitted, "reasons": list(self.reasons), "mode": self.mode,
                "schema_range": list(self.schema_range), "client_schema": self.client_schema,
                "client_capability_revision": self.client_capability_revision,
                "service_capability_revision": self.service_capability_revision,
                "capabilities": sorted(self.capabilities), "downgrade": downgrade,
                "evidence": list(self.evidence), "integration": self.integration,
                "install": self.install}


def _refuse(verdict: str, reasons: Sequence[str], support: SchemaSupport,
            integration: str = INTEGRATION_UNKNOWN, evidence: Sequence[str] = (),
            client_schema=None, client_revision=None) -> Decision:
    return Decision(verdict=verdict, reasons=tuple(dict.fromkeys(reasons)), mode=MODE_NONE,
                    schema_range=support.schema_range, client_schema=client_schema,
                    client_capability_revision=client_revision,
                    service_capability_revision=support.capability_revision,
                    capabilities=frozenset(), downgrade=None, evidence=tuple(evidence),
                    integration=integration)


def evaluate(release_ref: Any, support: SchemaSupport = DEFAULT_SUPPORT,
             receipts: Mapping | None = None) -> Decision:
    """Decide admission for one declared client release.  Never raises, never effects."""
    incompatible = []
    pending = []
    unknown = []
    release, problems = parse_version_ref(release_ref)
    if release is None:
        # Untrusted content is data: refuse instead of crashing.  Every problem
        # raised while normalising a release ref is unverifiable, never a proof.
        unknown.extend(problems)
        return _finish(support, incompatible, pending, unknown)

    index = _mapping(receipts) or {}
    if release.schema > support.max_schema:
        incompatible.append(SCHEMA_ABOVE_RANGE)
    if release.schema < support.min_schema:
        incompatible.append(SCHEMA_BELOW_RANGE)
    client_capabilities = support.capabilities(release.capability_revision)
    if release.capability_revision > support.capability_revision:
        incompatible.append(CAPABILITY_REVISION_AHEAD)
    if client_capabilities is None:
        unknown.append(CAPABILITY_REVISION_UNKNOWN)

    seen_pins = {}
    verified = []
    integration = INTEGRATION_DEMONSTRATED
    if not release.receipts:
        unknown.append(EVIDENCE_NONE_DECLARED)
        integration = INTEGRATION_UNKNOWN
    for ref_id in release.receipts:
        if type(ref_id) is not str or not ref_id:
            unknown.append(EVIDENCE_MALFORMED)
            integration = INTEGRATION_UNKNOWN
            continue
        raw = index.get(ref_id)
        if raw is None:
            unknown.append(EVIDENCE_MISSING)
            integration = INTEGRATION_UNKNOWN
            continue
        receipt, problems = parse_receipt(raw)
        if receipt is None:
            unknown.extend(problems)
            integration = INTEGRATION_UNKNOWN
            continue
        if receipt.state == EVIDENCE_PENDING:
            pending.append(EVIDENCE_NOT_SETTLED)
            integration = INTEGRATION_UNKNOWN
            continue
        if receipt.state != EVIDENCE_VERIFIED:
            unknown.append(EVIDENCE_STATE_UNKNOWN)
            integration = INTEGRATION_UNKNOWN
            continue
        if receipt.rc != 0:
            # Negative evidence: the pinned run failed and cannot be waived.
            incompatible.append(EVIDENCE_FAILED)
            continue
        if receipt.test_count < 1:
            # Nothing was executed: a summary is not a proof.
            unknown.append(EVIDENCE_NOT_EXECUTED)
            integration = INTEGRATION_UNKNOWN
            continue
        for name, pin in receipt.artifact_sha256.items():
            if name in seen_pins and seen_pins[name] != pin:
                incompatible.append(EVIDENCE_CONFLICT)
                break
            seen_pins[name] = pin
        if release.source_sha256 is not None and release.source_sha256 != receipt.source_sha256:
            incompatible.append(SOURCE_SHA_CONFLICT)
            continue
        expected = release.receipt_pins.get(ref_id)
        if expected is not None:
            problems = check_pins(receipt, expected)
            for problem in problems:
                if problem == PIN_INCOMPLETE:
                    # Claim not fully checkable: unverifiable, not contradictory.
                    unknown.append(problem)
                    integration = INTEGRATION_UNKNOWN
                else:
                    incompatible.append(problem)
            if problems:
                continue
        verified.append(receipt.receipt_id)
        if receipt.integration != INTEGRATION_DEMONSTRATED:
            integration = INTEGRATION_UNKNOWN

    return _finish(support, incompatible, pending, unknown,
                   tuple(dict.fromkeys(verified)), integration,
                   release.schema, release.capability_revision, client_capabilities)


def _finish(support: SchemaSupport, incompatible, pending, unknown, evidence=(),
            integration=INTEGRATION_UNKNOWN, client_schema=None, client_revision=None,
            client_capabilities=None) -> Decision:
    if integration is None:
        integration = INTEGRATION_UNKNOWN
    if incompatible:
        return _refuse(REFUSE_INCOMPATIBLE, [*incompatible, *pending, *unknown], support,
                       integration, evidence, client_schema, client_revision)
    if pending:
        return _refuse(REFUSE_PENDING, [*pending, *unknown], support,
                       integration, evidence, client_schema, client_revision)
    if unknown:
        return _refuse(REFUSE_UNKNOWN, unknown, support,
                       integration, evidence, client_schema, client_revision)
    granted = frozenset(client_capabilities or ())
    backward = client_schema is not None and client_revision is not None and (
        client_schema < support.current_schema or client_revision < support.capability_revision)
    if not backward:
        return Decision(verdict=COMPATIBLE_FULL, reasons=(), mode=MODE_FULL,
                        schema_range=support.schema_range, client_schema=client_schema,
                        client_capability_revision=client_revision,
                        service_capability_revision=support.capability_revision,
                        capabilities=granted - support.no_install_capabilities,
                        downgrade=None, evidence=tuple(evidence), integration=integration)
    if not support.allow_read_only_downgrade:
        return _refuse(REFUSE_INCOMPATIBLE, (DOWNGRADE_NOT_ADMITTED,), support,
                       integration, evidence, client_schema, client_revision)
    enabled = (granted & support.read_only_capabilities) - support.no_install_capabilities
    disabled = support.capability_catalog - enabled
    downgrade = ExplicitDowngrade(reason=BACKWARD_READ_ONLY,
                                 from_schema=support.current_schema,
                                 to_schema=client_schema,
                                 from_capability_revision=support.capability_revision,
                                 to_capability_revision=client_revision,
                                 enabled=enabled, disabled=disabled)
    return Decision(verdict=COMPATIBLE_READ_ONLY_DOWNGRADE,
                    reasons=(BACKWARD_READ_ONLY,), mode=MODE_READ_ONLY,
                    schema_range=support.schema_range, client_schema=client_schema,
                    client_capability_revision=client_revision,
                    service_capability_revision=support.capability_revision,
                    capabilities=enabled, downgrade=downgrade,
                    evidence=tuple(evidence), integration=integration)


def admit(release_ref: Any, support: SchemaSupport = DEFAULT_SUPPORT,
          receipts: Mapping | None = None) -> Decision:
    """Gate for consumers: return the decision, or raise Refusal with its grounds."""
    decision = evaluate(release_ref, support, receipts)
    if not decision.admitted:
        raise Refusal(f"{decision.verdict}:{','.join(decision.reasons)}")
    return decision


def install(*args, **kwargs):
    """Install is out of scope for this contract and is always refused."""
    raise Refusal(NO_INSTALL)


# ---------------------------------------------------------------------------
# Scoped dependency receipts, consumed by exact pins only (no replay).
# Verbatim controller payload for B31-R07-CONSUMER-ADAPTER, plus the M01
# integration qualification: the pinned sources are absent from this workspace,
# so integration stays UNKNOWN and this lot uses independent fixtures.
# ---------------------------------------------------------------------------

SCOPED_DEPENDENCY_RECEIPTS = MappingProxyType({
    "B31-R07-CONSUMER-ADAPTER": MappingProxyType({
        "receipt": MappingProxyType({
            "artifact_sha256": MappingProxyType({
                "B31-tests.log": "facb5513bb65424372a6e06d12e78e080a7d89acf279ef366d668e036a799500",
                "README.md": "74966d03458f9f94ad0ce7dd5ea70fc866a0688b895de4929f06fbe2b68b285c",
                "candidate_next/r07/consumer_ack_adapter.py":
                    "91b310d8d4212aac354e1cf77d6fa305d417c4b9e17b159712da66039a4f5874",
                "candidate_next/r07/test_consumer_ack_adapter.py":
                    "0ec7087c61525d9d5bc975e3b47910db07058e275de05536d7cb55d34367e428",
                "evidence/handoff.json": "ee19da159d2dedb428f5e836ba4b066403d44711956350438ebb2c7e866d82a7",
                "evidence/stage.json": "357b69a91e7958ba8650963e7c35e5cd89b0e73e816eb212f4b271f15213d0ba",
            }),
            "base_sha": "61ce3728c34bafa7499c798ceb2b5c31b3e5e39d",
            "consumer_ack": "ACTUAL_PENDING M01/M03/M06",
            "host_os_arch": "Linux/x86_64",
            "lease_epoch": "LOCAL_ISOLATED_NO_LIVE_LEASE",
            "log_sha256": "facb5513bb65424372a6e06d12e78e080a7d89acf279ef366d668e036a799500",
            "model_calls": 0,
            "oracle_negative": "mismatch/stale/missing/auth/conflicting/replay",
            "oracle_nominal": "exact stage/handoff pins, synthetic current authenticated ACK",
            "rc": 0,
            "runtime_versions": "3.12.16",
            "settlement": "DONE_LOCAL_NOT_LIVE_NOT_QUALIFIED",
            "source_sha256": "d393638648ba05ecd2b83cf7d033713ee33fd86f90e14baf2bc168f03896e837",
            "spend_usd": 0,
            "task_id": "B31-R07-CONSUMER-ADAPTER",
            "test_count": 12,
        }),
        "scope": "LOCAL_INPUT_ONLY_NOT_PRODUCT_Q",
        "source_sha256": "d393638648ba05ecd2b83cf7d033713ee33fd86f90e14baf2bc168f03896e837",
        # M01 qualification, not controller payload: pin equality is reuse, not proof.
        "integration": INTEGRATION_UNKNOWN,
        "integration_reason": "PINNED_SOURCES_ABSENT_FROM_WORKSPACE_INDEPENDENT_FIXTURE_USED",
    }),
})


def dependency_integration(task_id: str) -> str:
    """Integration claim of a scoped dependency.  UNKNOWN unless demonstrated."""
    entry = _mapping(SCOPED_DEPENDENCY_RECEIPTS.get(task_id)) or {}
    claim = _text(entry.get("integration"))
    return claim if claim in (INTEGRATION_DEMONSTRATED, INTEGRATION_UNKNOWN) else INTEGRATION_UNKNOWN
