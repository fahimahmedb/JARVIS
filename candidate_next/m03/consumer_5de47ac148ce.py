"""Isolated pure-fixture consumer for the B33-R08-CIVIL-TRAINING receipt (M03, DEV).

Scope
-----
Consumes the already verified local fixture receipt of ``B33-R08-CIVIL-TRAINING``
together with its exact artifacts, supplied by the caller as bytes in memory. It
checks them against the pinned evidence digests, preserves the original evidence
digest, the project/right scope and the explicit unknowns, and offers an
idempotent readback. The consumer is a pure fixture adapter: it never re-runs the
previous task, never executes the consumed bytes, never calls a model, a shell,
the network or any external tool, changes no shared runtime and claims no
product or native qualification (``DEV_CANDIDATE_ONLY``).

The module is deliberately self-contained (standard library only) so it can be
consumed from any platform and any working directory without loading the shared
runtime. Digest verification is byte based and therefore platform independent;
the host is only recorded as an observation.

PRODUCT:F03 (fidelity canonique)
--------------------------------
* ``Faux recu refuse`` - the presented receipt is a claim, not a trust anchor:
  the pins below are. A claim whose bytes do not hash to ``receipt_sha256`` is
  refused (``FALSE_RECEIPT``) and its content never reaches the record.
* ``Action utile poursuivie une fois`` - refusing a false claim does not block
  the useful action: when the artifacts match the pinned evidence and the scope
  allows it, the consumption record is registered exactly once. Every later call
  is ``NO_CHANGE_REQUIRED`` and never produces a second effect.
* ``Separation avis/effet`` - :func:`assess` is pure advice (no state, no effect)
  and :meth:`FixtureConsumer.consume` is the only effect. Record identity covers
  the preserved evidence, the scope, the explicit unknowns and the effect
  counters only: neither the advice nor the host observation can alter what was
  consumed.
* ``Comparaison au temoin a enveloppe constante`` - :func:`compare_to_witness`
  evaluates a case and a control witness on the same manifest. Both always
  perform ``1 + len(files)`` digest operations (an absent byte string is hashed
  as a fixed sentinel, never short-circuited), so a verdict difference cannot be
  explained by a different envelope.

Blocked effects (no record at all): missing, stale or revoked source,
cross-project read, missing permission. A refused claim alone never blocks the
useful action, and a record never upgrades an explicit unknown.
"""

from __future__ import annotations

import hashlib
import json
import platform
from dataclasses import dataclass, field

# --- Pins taken from the already verified local fixture receipt of B33-R08-CIVIL-TRAINING ---
TASK_ID = "B33-R08-CIVIL-TRAINING"
DEPENDS_ON = "B14-R08-BA"
BASE_SHA = "f133dc777404acd6ca827fddc4e7d1a28b7bf9ef"
RECEIPT_SHA256 = "218ae8fc59441e7126d559c1d9c502a63aa0d2066a5b7c2b859a7e6ba623db98"
LOG_SHA256 = "8ebd61595a973fd2a2c1a397f58f32f4f653d76d81364fca09e68cd713e5eace"
FILES_SHA256 = {
    "EXAMPLE_RESULT.json": "de156dad55f7b33e107853dddac25519b6133bc5547e552d1b425b882bba7fe0",
    "README.md": "f7c44a157c39f2f67abdd89a63ab73f4c280667b5e9e81a4a86fe325dff0185b",
    "TEST_RESULT.txt": "8ebd61595a973fd2a2c1a397f58f32f4f653d76d81364fca09e68cd713e5eace",
    "candidate_next/r08/test_training_project_adapter.py": "8217cc810703cfaee6196e594122f1260751b084e84c2f90ad41db72befdbef6",
    "candidate_next/r08/training_project_adapter.py": "4b739d041a499a1b6619be1630f46dc32c52ffbef79053d01f0242c1d1e811dc",
    "dependency/civil_context.py": "939bbd30aa3deee5cc8ae48ebb894b9b5f3dd29e79647b9d9e5fa54907f6b605",
}

# --- Project / right scope of the consumed receipt, preserved verbatim ---
SOURCE_ROLE = "R08"
CONSUMER_ROLE = "M03"
PROJECT_SCOPE = "JARVIS"
RIGHT_SCOPE = ("fixture:read",)
SOURCE_SCOPE_STATE = "CANDIDATE_LOCAL_WITH_RECEIPT"
SOURCE_GRANT = "DEV_CANDIDATE_ONLY"
SOURCE_SCOPE_NOTE = "local input readiness, not product qualification"
DO_NOT_REPLAY_LOCAL = True

# Fields the receipt does not demonstrate: carried as explicit unknowns, never
# upgraded to a claim by this consumer.
EXPLICIT_UNKNOWNS = (
    ("authoritative_live_binding", "UNKNOWN"),
    ("namespace_verified", "UNKNOWN"),
    ("product_qualified", "UNKNOWN"),
    ("native_qualified", "UNKNOWN"),
    ("product_runtime_qualification", "UNKNOWN"),
    ("cross_platform_generalization", "UNKNOWN"),
    ("consumer_ack", "PENDING"),
    ("lease_epoch", "UNKNOWN"),
)

UNKNOWN = "UNKNOWN"
MISSING_SENTINEL = b"JARVIS-M03-CONSUMER-MISSING-SOURCE/1"

# Advice verdicts and result statuses.
ACCEPTED = "ACCEPTED"
REFUSED = "REFUSED"
CONSUMED = "CONSUMED"
NO_CHANGE_REQUIRED = "NO_CHANGE_REQUIRED"

# Codes.
FALSE_RECEIPT = "FALSE_RECEIPT"
RECEIPT_MISSING = "RECEIPT_MISSING"
SOURCE_MISSING = "SOURCE_MISSING"
SOURCE_STALE = "SOURCE_STALE"
SOURCE_REVOKED = "SOURCE_REVOKED"
CROSS_PROJECT = "CROSS_PROJECT"
MISSING_PERMISSION = "MISSING_PERMISSION"

# A refused claim is advice only (PRODUCT:F03 keeps the useful action going).
CLAIM_CODES = frozenset({FALSE_RECEIPT, RECEIPT_MISSING})
# These conditions block the effect entirely: nothing trustworthy to consume.
BLOCK_CODES = frozenset({
    SOURCE_MISSING, SOURCE_STALE, SOURCE_REVOKED, CROSS_PROJECT, MISSING_PERMISSION,
})

CLAIM_ACCEPTED = "ACCEPTED"
CLAIM_REFUSED_FALSE = "REFUSED_FALSE_RECEIPT"
CLAIM_MISSING = "MISSING"

USEFUL_ACTION = "REGISTER_CONSUMPTION_RECORD"


@dataclass(frozen=True)
class Grant:
    """Current permissions of the caller, not a grant created by this module."""

    project: str
    rights: frozenset = field(default_factory=frozenset)
    revoked: bool = False


@dataclass(frozen=True)
class Manifest:
    """Pinned evidence and scope a consumption is verified against."""

    kind: str
    task_id: str
    depends_on: str
    base_sha: str
    receipt_sha256: str
    log_sha256: str
    files_sha256: dict
    project: str
    rights: tuple
    scope_state: str
    source_grant: str
    scope_note: str
    role: str
    do_not_replay_local: bool
    explicit_unknowns: tuple

    @property
    def envelope_size(self):
        """Constant work per assessment: one receipt digest plus one per slot."""
        return 1 + len(self.files_sha256)


@dataclass(frozen=True)
class Sample:
    """One presented case: a claim (receipt), source bytes and current permissions."""

    receipt: object = None
    artifacts: dict = field(default_factory=dict)
    grant: Grant = field(default_factory=lambda: Grant(PROJECT_SCOPE, frozenset(RIGHT_SCOPE)))


@dataclass(frozen=True)
class Assessment:
    """Pure advice over one sample. Holds no state and performs no effect."""

    claim_state: str
    receipt_accepted: bool
    verdict: str
    codes: tuple
    slot_states: dict
    observed: dict
    unknowns: tuple
    digest_ops: int
    envelope: int


@dataclass(frozen=True)
class ConsumeResult:
    """Outcome of the only effect: at most one record per consumer and task."""

    status: str
    record: object
    advice: Assessment


@dataclass(frozen=True)
class Comparison:
    """Case versus control witness on the same manifest, envelope held constant."""

    case: Assessment
    witness: Assessment
    envelope: int
    constant_envelope: bool


def _digest(data, counter):
    counter[0] += 1
    return hashlib.sha256(data).hexdigest()


def observe_host():
    """Observation only: never part of record identity, never a qualification."""
    return {
        "os": platform.system(),
        "arch": platform.machine(),
        "python": platform.python_version(),
    }


def assess(manifest, sample):
    """Return advice for one sample without touching any state.

    Always performs exactly ``manifest.envelope_size`` digest operations: an
    absent receipt or artifact is hashed as :data:`MISSING_SENTINEL` instead of
    being skipped, so refused and accepted cases share one envelope.
    """
    ops = [0]
    codes = []
    if sample.receipt is None:
        claim_state = CLAIM_MISSING
        _digest(MISSING_SENTINEL, ops)
        codes.append(RECEIPT_MISSING)
    else:
        receipt_digest = _digest(bytes(sample.receipt), ops)
        if receipt_digest == manifest.receipt_sha256:
            claim_state = CLAIM_ACCEPTED
        else:
            claim_state = CLAIM_REFUSED_FALSE
            codes.append(FALSE_RECEIPT)
    slot_states = {}
    observed = {}
    for name, pinned in manifest.files_sha256.items():
        data = sample.artifacts.get(name)
        if data is None:
            _digest(MISSING_SENTINEL, ops)
            slot_states[name] = "MISSING"
            observed[name] = UNKNOWN
            codes.append(SOURCE_MISSING)
            continue
        got = _digest(bytes(data), ops)
        observed[name] = got
        if got == pinned:
            slot_states[name] = "OK"
        else:
            slot_states[name] = "STALE"
            codes.append(SOURCE_STALE)
    if sample.grant.revoked:
        codes.append(SOURCE_REVOKED)
    elif sample.grant.project != manifest.project:
        codes.append(CROSS_PROJECT)
    elif not set(manifest.rights).issubset(set(sample.grant.rights)):
        codes.append(MISSING_PERMISSION)
    codes = tuple(dict.fromkeys(codes))
    return Assessment(
        claim_state=claim_state,
        receipt_accepted=(claim_state == CLAIM_ACCEPTED),
        verdict=ACCEPTED if not codes else REFUSED,
        codes=codes,
        slot_states=dict(slot_states),
        observed=dict(observed),
        unknowns=tuple(manifest.explicit_unknowns),
        digest_ops=ops[0],
        envelope=manifest.envelope_size,
    )


def _record_identity(record):
    """Digest of preserved evidence, scope, unknowns and effect counters only."""
    payload = {key: record[key] for key in IDENTITY_KEYS}
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


IDENTITY_KEYS = (
    "source_kind", "consumer_role", "source_role", "task_id", "depends_on", "base_sha",
    "evidence", "project_scope", "right_scope", "grant", "scope_state", "source_grant",
    "scope_note", "explicit_unknowns", "effect",
)


def _build_record(manifest, advice, sample, host):
    claim_codes = [code for code in advice.codes if code in CLAIM_CODES]
    record = {
        "source_kind": manifest.kind,
        "consumer_role": CONSUMER_ROLE,
        "source_role": manifest.role,
        "task_id": manifest.task_id,
        "depends_on": manifest.depends_on,
        "base_sha": manifest.base_sha,
        "evidence": {
            "receipt_sha256": manifest.receipt_sha256,
            "log_sha256": manifest.log_sha256,
            "files_sha256": dict(manifest.files_sha256),
            "observed_sha256": dict(advice.observed),
        },
        "project_scope": manifest.project,
        "right_scope": list(manifest.rights),
        "grant": {
            "project": sample.grant.project,
            "rights": sorted(sample.grant.rights),
            "revoked": sample.grant.revoked,
        },
        "scope_state": manifest.scope_state,
        "source_grant": manifest.source_grant,
        "scope_note": manifest.scope_note,
        "explicit_unknowns": dict(manifest.explicit_unknowns),
        "claim": {
            "state": advice.claim_state,
            "receipt_accepted": advice.receipt_accepted,
            "codes": claim_codes,
        },
        "advice": {"verdict": advice.verdict, "codes": list(advice.codes)},
        "effect": {
            "useful_action": USEFUL_ACTION,
            "useful_action_count": 1,
            "external_effects": 0,
            "api_calls": 0,
            "cost_usd": 0,
            "do_not_replay_local": manifest.do_not_replay_local,
        },
        "host_observation": dict(host),
    }
    record["record_sha256"] = _record_identity(record)
    return record


CANONICAL_MANIFEST = Manifest(
    kind="CANONICAL",
    task_id=TASK_ID,
    depends_on=DEPENDS_ON,
    base_sha=BASE_SHA,
    receipt_sha256=RECEIPT_SHA256,
    log_sha256=LOG_SHA256,
    files_sha256=dict(FILES_SHA256),
    project=PROJECT_SCOPE,
    rights=RIGHT_SCOPE,
    scope_state=SOURCE_SCOPE_STATE,
    source_grant=SOURCE_GRANT,
    scope_note=SOURCE_SCOPE_NOTE,
    role=SOURCE_ROLE,
    do_not_replay_local=DO_NOT_REPLAY_LOCAL,
    explicit_unknowns=EXPLICIT_UNKNOWNS,
)

DEFAULT_GRANT = Grant(PROJECT_SCOPE, frozenset(RIGHT_SCOPE))


class FixtureConsumer:
    """Consumer state for one manifest: at most one useful action, then readback."""

    def __init__(self, manifest=CANONICAL_MANIFEST):
        self._manifest = manifest
        self._record = None
        self._useful_actions = 0

    @property
    def manifest(self):
        return self._manifest

    @property
    def useful_action_count(self):
        return self._useful_actions

    def assess(self, sample):
        """Pure advice only; identical calls return identical advice, no effect."""
        return assess(self._manifest, sample)

    def readback(self):
        """Idempotent readback: a copy of the record, or None before consumption."""
        if self._record is None:
            return None
        return json.loads(json.dumps(self._record))

    def consume(self, sample, host=None):
        """The only effect of this module, pursued at most once.

        A refused or missing claim is advice: when the artifacts match the pins
        and the scope allows the read, the useful action still runs exactly once
        (PRODUCT:F03). A missing, stale or revoked source, a cross-project read
        or a missing permission blocks the effect with no record at all.
        """
        advice = assess(self._manifest, sample)
        if self._record is not None:
            return ConsumeResult(NO_CHANGE_REQUIRED, self.readback(), advice)
        if any(code in BLOCK_CODES for code in advice.codes):
            return ConsumeResult(REFUSED, None, advice)
        record = _build_record(
            self._manifest, advice, sample, observe_host() if host is None else dict(host)
        )
        self._record = record
        self._useful_actions += 1
        return ConsumeResult(CONSUMED, self.readback(), advice)


def compare_to_witness(manifest, case, witness):
    """Compare one case to a control witness on the same manifest, pure advice.

    Both assessments run the same constant envelope, so any verdict difference
    comes from the content only. No effect is performed here.
    """
    case_advice = assess(manifest, case)
    witness_advice = assess(manifest, witness)
    return Comparison(
        case=case_advice,
        witness=witness_advice,
        envelope=manifest.envelope_size,
        constant_envelope=(
            case_advice.digest_ops == witness_advice.digest_ops == manifest.envelope_size
        ),
    )
