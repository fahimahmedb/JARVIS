"""M01 isolated pure fixture consumer for the verified B31-R07-CONSUMER-ADAPTER receipt.

Scope of this module (task ebf043277869, role M01, DEV_CANDIDATE_ONLY):

* Consume the already-verified local fixture receipt produced by R07 for task
  B31-R07-CONSUMER-ADAPTER. The receipt is embedded below, byte-for-byte as
  pinned by the controller evidence (controller receipt deps). The previous
  task is NOT rerun: nothing from ``candidate_next/r07`` is imported or
  executed, no test of R07 is replayed, only the recorded evidence is read.
* Preserve the original evidence digests verbatim (``source_sha256``,
  ``log_sha256``, ``artifact_sha256`` map, ``base_sha``) and the original
  project/right scope (scope, settlement, consumer_ack, zero-cost guards).
* Keep live/product/native qualification explicitly UNKNOWN: the consumed
  settlement is ``DONE_LOCAL_NOT_LIVE_NOT_QUALIFIED`` and no product or native
  qualification is claimed by this consumer.
* Provide an idempotent readback: repeated reads of the same consumption
  return an identical record, and a duplicate receipt is acknowledged as a
  duplicate without any double integration effect.
* Fail closed on absence of data: a missing, malformed, revoked, stale or
  tampered source is refused, nothing is recorded, and the readback keeps
  reporting an explicit UNKNOWN fail-closed state.

Isolation guarantees: pure in-memory fixture adapter, standard library only
(json, hashlib, copy), no network, no subprocess, no filesystem access, no
shared runtime change, zero external action, zero cost.
"""

from __future__ import annotations

import copy
import hashlib
import json

__all__ = [
    "CONSUMER_TASK",
    "CONSUMER_ROLE",
    "CONSUMED_TASK_ID",
    "ORIGINAL_FIXTURE",
    "ORIGINAL_SOURCE_SHA256",
    "ORIGINAL_SCOPE",
    "ORIGINAL_SETTLEMENT",
    "ORIGINAL_CONSUMER_ACK",
    "PINNED_FIXTURE_SHA256",
    "ConsumptionRefused",
    "Consumer",
    "canonical_bytes",
    "sha256_hex",
    "original_fixture",
]

CONSUMER_TASK = "B31-M01-CONSUMER-EBF043277869"
CONSUMER_ROLE = "M01"
CONSUMED_TASK_ID = "B31-R07-CONSUMER-ADAPTER"

# --- Pinned original fixture receipt (controller evidence, preserved verbatim) ---

ORIGINAL_FIXTURE = {
    "receipt": {
        "artifact_sha256": {
            "B31-tests.log": "facb5513bb65424372a6e06d12e78e080a7d89acf279ef366d668e036a799500",
            "README.md": "74966d03458f9f94ad0ce7dd5ea70fc866a0688b895de4929f06fbe2b68b285c",
            "candidate_next/r07/consumer_ack_adapter.py": "91b310d8d4212aac354e1cf77d6fa305d417c4b9e17b159712da66039a4f5874",
            "candidate_next/r07/test_consumer_ack_adapter.py": "0ec7087c61525d9d5bc975e3b47910db07058e275de05536d7cb55d34367e428",
            "evidence/handoff.json": "ee19da159d2dedb428f5e836ba4b066403d44711956350438ebb2c7e866d82a7",
            "evidence/stage.json": "357b69a91e7958ba8650963e7c35e5cd89b0e73e816eb212f4b271f15213d0ba",
        },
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
        "spend_usd": 0,
        "task_id": "B31-R07-CONSUMER-ADAPTER",
        "test_count": 12,
    },
    "scope": "LOCAL_INPUT_ONLY_NOT_PRODUCT_Q",
    "source_sha256": "d393638648ba05ecd2b83cf7d033713ee33fd86f90e14baf2bc168f03896e837",
}

# Original evidence digests and scope pins (single source of truth for gates).
ORIGINAL_SOURCE_SHA256 = ORIGINAL_FIXTURE["source_sha256"]
ORIGINAL_SCOPE = ORIGINAL_FIXTURE["scope"]
ORIGINAL_SETTLEMENT = ORIGINAL_FIXTURE["receipt"]["settlement"]
ORIGINAL_CONSUMER_ACK = ORIGINAL_FIXTURE["receipt"]["consumer_ack"]

# Consumer-side canonical digest of the exact pinned fixture. Any presented
# source whose canonical form does not hash to this value is refused as a
# tampered/mismatched variant of the original evidence.
PINNED_FIXTURE_SHA256 = "e5b45455865ab8f95063946c91cd4b36e77497c02dfb44e3fe9fd58a32b8ab58"

# Required structure: absence of any of these fields is a missing source.
_TOP_REQUIRED = ("receipt", "scope", "source_sha256")
_RECEIPT_REQUIRED = (
    "artifact_sha256",
    "base_sha",
    "consumer_ack",
    "host_os_arch",
    "lease_epoch",
    "log_sha256",
    "model_calls",
    "oracle_negative",
    "oracle_nominal",
    "rc",
    "runtime_versions",
    "settlement",
    "spend_usd",
    "task_id",
    "test_count",
)

_CONSUMED_STATUS = "CONSUMED_LOCAL_FIXTURE_NOT_RERUN"
_FAIL_CLOSED_STATUS = "NO_CONSUMPTION_FAIL_CLOSED"
_UNKNOWN_QUALIFICATION = {"live": "UNKNOWN", "product": "UNKNOWN", "native": "UNKNOWN"}


class ConsumptionRefused(Exception):
    """Raised when a source is refused; carries the machine-readable reason."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def canonical_bytes(obj) -> bytes:
    """Deterministic canonical serialization used for integrity digests."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def original_fixture():
    """Return a private deep copy of the pinned fixture for test mutation."""
    return copy.deepcopy(ORIGINAL_FIXTURE)


def _decode(record):
    """Accept a dict or canonical JSON bytes; refuse anything undecodable."""
    if record is None:
        raise ConsumptionRefused("SOURCE_MISSING")
    if isinstance(record, (bytes, bytearray)):
        try:
            record = json.loads(bytes(record).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ConsumptionRefused("SOURCE_MISSING") from None
    if not isinstance(record, dict):
        raise ConsumptionRefused("SOURCE_MISSING")
    return record


class Consumer:
    """Isolated M01 consumer of the verified R07 fixture receipt.

    Pure in-memory object: no I/O, no network, no shared state outside the
    instance. ``consume`` verifies the presented source against the pinned
    original (structure, identity, revocation, staleness, scope/rights, then
    canonical digest) and records at most one consumption per distinct
    evidence digest. Refusals fail closed and never mutate prior state.
    """

    def __init__(self) -> None:
        self._ledger = {}  # evidence digest -> stored consumption record
        self._consume_calls = 0
        self._readback_calls = 0

    # -- public API ---------------------------------------------------------

    def consume(self, record):
        """Consume a presented fixture source (dict or canonical JSON bytes).

        Returns the consumption record; duplicates return the stored record
        with ``duplicate`` set to True and no double integration effect.
        Raises ConsumptionRefused (fail closed) on missing/revoked/stale/
        out-of-scope/tampered sources.
        """
        self._consume_calls += 1
        source = _decode(record)

        # Gate 1: structure/presence — fail closed on absence of data.
        for key in _TOP_REQUIRED:
            if key not in source:
                raise ConsumptionRefused("SOURCE_MISSING")
        receipt = source["receipt"]
        if not isinstance(receipt, dict):
            raise ConsumptionRefused("SOURCE_MISSING")
        for key in _RECEIPT_REQUIRED:
            if key not in receipt:
                raise ConsumptionRefused("SOURCE_MISSING")
        if not isinstance(receipt["artifact_sha256"], dict) or not receipt["artifact_sha256"]:
            raise ConsumptionRefused("SOURCE_MISSING")

        # Gate 2: task identity.
        if receipt["task_id"] != CONSUMED_TASK_ID:
            raise ConsumptionRefused("WRONG_TASK")

        # Gate 3: explicit revocation wins over every later check.
        if source.get("revoked") is True or str(receipt.get("settlement", "")).startswith("REVOKED"):
            raise ConsumptionRefused("REVOKED_SOURCE")

        # Gate 4: staleness — the declared source digest must be the original.
        if source["source_sha256"] != ORIGINAL_SOURCE_SHA256:
            raise ConsumptionRefused("STALE_SOURCE")

        # Gate 5: project/right scope — preserved exactly, no product claim.
        if source["scope"] != ORIGINAL_SCOPE:
            raise ConsumptionRefused("SCOPE_RIGHTS_REFUSED")
        if receipt["settlement"] != ORIGINAL_SETTLEMENT:
            raise ConsumptionRefused("SCOPE_RIGHTS_REFUSED")
        if receipt["consumer_ack"] != ORIGINAL_CONSUMER_ACK or CONSUMER_ROLE not in _ack_roles(receipt["consumer_ack"]):
            raise ConsumptionRefused("SCOPE_RIGHTS_REFUSED")
        if receipt["spend_usd"] != 0 or receipt["model_calls"] != 0 or receipt["rc"] != 0:
            raise ConsumptionRefused("SCOPE_RIGHTS_REFUSED")

        # Gate 6: canonical evidence digest — anything else is a tampered copy.
        evidence_digest = sha256_hex(canonical_bytes(source))
        if evidence_digest != PINNED_FIXTURE_SHA256:
            raise ConsumptionRefused("EVIDENCE_DIGEST_MISMATCH")

        stored = self._ledger.get(evidence_digest)
        if stored is None:
            stored = self._build_consumption(source, receipt, evidence_digest)
            self._ledger[evidence_digest] = stored
            duplicate = False
        else:
            duplicate = True
        result = copy.deepcopy(stored)
        result["duplicate"] = duplicate
        return result

    def readback(self):
        """Idempotent readback of the single recorded consumption.

        Returns a deep copy: callers cannot mutate the stored record. When
        nothing was consumed, returns an explicit fail-closed record with
        UNKNOWN qualification (fail closed on absence of data).
        """
        self._readback_calls += 1
        if not self._ledger:
            return {
                "consumer_task": CONSUMER_TASK,
                "consumer_role": CONSUMER_ROLE,
                "consumed_task_id": CONSUMED_TASK_ID,
                "status": _FAIL_CLOSED_STATUS,
                "evidence_digest": None,
                "qualification": copy.deepcopy(_UNKNOWN_QUALIFICATION),
                "qualification_note": "nothing consumed; no qualification claim",
                "external_actions": 0,
                "rerun": False,
            }
        # Exactly one admissible fixture by construction; keep insertion order.
        return copy.deepcopy(next(iter(self._ledger.values())))

    def usage(self):
        """Usage proof and client counters; refusals are counted, not hidden."""
        return {
            "consumer_task": CONSUMER_TASK,
            "consume_calls": self._consume_calls,
            "readback_calls": self._readback_calls,
            "consumed_unique": len(self._ledger),
            "external_actions": 0,
            "rerun": False,
            "shared_runtime_changed": False,
        }

    # -- internals ----------------------------------------------------------

    @staticmethod
    def _build_consumption(source, receipt, evidence_digest):
        return {
            "consumer_task": CONSUMER_TASK,
            "consumer_role": CONSUMER_ROLE,
            "consumed_task_id": receipt["task_id"],
            "status": _CONSUMED_STATUS,
            "duplicate": False,
            "rerun": False,
            "external_actions": 0,
            "shared_runtime_changed": False,
            "consumer_ack_effect": "LOCAL_RECORD_ONLY_NO_SHARED_STATE",
            "evidence_digest": evidence_digest,
            # Original evidence digests preserved verbatim.
            "original_source_sha256": source["source_sha256"],
            "original_log_sha256": receipt["log_sha256"],
            "original_base_sha": receipt["base_sha"],
            "original_artifact_sha256": copy.deepcopy(receipt["artifact_sha256"]),
            # Original project/right scope preserved verbatim.
            "original_scope": source["scope"],
            "original_settlement": receipt["settlement"],
            "original_consumer_ack": receipt["consumer_ack"],
            # Full verbatim preservation of the consumed receipt (cross-platform
            # evidence host_os_arch/runtime_versions included).
            "original_receipt": copy.deepcopy(receipt),
            # Explicit unknowns: no live/product/native qualification claimed.
            "qualification": copy.deepcopy(_UNKNOWN_QUALIFICATION),
            "qualification_note": (
                "consumed settlement is DONE_LOCAL_NOT_LIVE_NOT_QUALIFIED; "
                "live/product/native qualification remain UNKNOWN by construction"
            ),
            "consumption_seq": 1,
        }


def _ack_roles(consumer_ack: str):
    """Parse 'ACTUAL_PENDING M01/M03/M06' into the pending consumer roles."""
    parts = str(consumer_ack).split()
    if len(parts) < 2 or parts[0] != "ACTUAL_PENDING":
        return []
    roles = []
    for token in parts[1:]:
        roles.extend(role for role in token.split("/") if role)
    return roles
