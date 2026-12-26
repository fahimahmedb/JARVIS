"""B164-R09 delayed settlement receipt regression fixture (DEV_CANDIDATE_ONLY).

Deterministic, append-only, local-only fixture rebuilt from the actual safe
B129/B140 observations recorded in
``controller/evidence/B164-R09-DELAYED-SETTLEMENT-RECEIPT-REGRESSION/negative.json``.
Both batches were PROPOSAL_ONLY_OBSERVED with no product qualification; this
module reproduces only their safe observation fields as synthetic local data.
Fields not present in the safe observations are labelled synthetic scaffolding
in comments and are never presented as evidence.

Semantics proven by this regression fixture:

- The original receipt is immutable. A late settlement is appended next to it
  and never amends it (``ORIGINAL_IMMUTABLE`` / ``CONFLICTING_AMENDMENT``).
- A delayed settlement is admitted only when a terminal state was recorded,
  the pinned model alias matches exactly (``ALIAS_MISMATCH``), the cost is
  exactly zero for the pinned free alias (``PAID_NONZERO_FOR_FREE``), the key
  is revoked (``ACTIVE_KEY``), the state is terminal (``NON_TERMINAL``), and
  the output digest is present and matches (``MISSING_OUTPUT`` /
  ``OUTPUT_MISMATCH``).
- Recording is proposal-only: no replay, retry or legacy re-run is performed
  or scheduled (``REPLAY_NOT_ADMITTED``; results carry ``replay_performed``).
- Idempotence: re-submitting the identical observation appends nothing
  (``NO_CHANGE_REQUIRED``).
- Terminal admission is distinct from semantic/product quality: an admitted
  terminal record yields ``PROPOSAL_ONLY_OBSERVED`` and
  ``product_quality`` is never a qualified verdict.

No network, no runtime import, no live JARVIS state, no time or randomness.
Python standard library only.
"""

from __future__ import annotations

import hashlib
import json
import math
from copy import deepcopy
from types import MappingProxyType

SCHEMA_VERSION = "b164-r09/delayed-settlement-receipt/1"

TERMINAL_STATUSES = frozenset({"success", "failed"})
TERMINAL_ADMITTED_VERDICT = "PROPOSAL_ONLY_OBSERVED"
PRODUCT_QUALITY_NOT_ASSESSED = "NOT_QUALIFIED_PRODUCT_QUALIFICATION_OUT_OF_SCOPE"

REQUIRED_CANDIDATE_KEYS = frozenset({
    "original_receipt_id",
    "terminal_status",
    "model_alias",
    "cost_usd",
    "key_state",
    "output_sha256",
})
OPTIONAL_CANDIDATE_KEYS = frozenset({
    "input_tokens",
    "output_tokens",
    "reasoning_tokens",
    "provider_span_seconds",
    "worker_seconds",
    "replay_requested",
})

# --- Actual safe observations (pinned verbatim from the B164 negative evidence) ---
# B129 original: UNKNOWN USAGE_OR_ALIAS_UNKNOWN, 1 POST, initial rows 0,
# key revoked, worker 27.789183 s. Reported SHA and raw SHA as recorded.
B129_ORIGINAL = {
    "receipt_id": "b129-original",
    "source_batch": "B129",
    "observed_status": "USAGE_OR_ALIAS_UNKNOWN",
    "reported_sha256": "cd0caf3f6464773ae26f1afc7b442a57701db43857860629297956f60b8a714b",
    "raw_sha256": "825bf631fbc947e67d6497ba16c4ff0a036b80677bf76d8a13ab3da29eec04fe",
    "http_posts": 1,
    "initial_rows": 0,
    "key_state_at_observation": "revoked",
    "worker_seconds": 27.789183,
    "disposition": "PROPOSAL_ONLY_OBSERVED",
}

# B129 final DB1: success, Qwenfree, key 0 / nonterminal 0, $0,
# input 4955 / output 3425 / reasoning 2888, provider span 26.556 s,
# output digest as recorded.
B129_SETTLEMENT = {
    "original_receipt_id": "b129-original",
    "terminal_status": "success",
    "model_alias": "Qwenfree",
    "cost_usd": 0.0,
    "key_state": "revoked",
    "output_sha256": "698b4e2b6b18e20c6cdb52e8375de5f5b3cb92d5f1d048a9d7c2fba592dfb861",
    "input_tokens": 4955,
    "output_tokens": 3425,
    "reasoning_tokens": 2888,
    "provider_span_seconds": 26.556,
}

# B140 final 1: Qwenfree, $0, output digest as recorded. terminal_status and
# key_state are synthetic scaffolding (the safe observation recorded the batch
# as final and proposal-only; values chosen so the admission rules apply).
B140_ORIGINAL = {
    "receipt_id": "b140-final-1",
    "source_batch": "B140",
    "observed_status": "FINAL_OBSERVED",
    "reported_output_sha256": "e1baa812f3d58c8ac17a1c622f84d93f11f7d07f3b7cc963338393af18244135",
    "cost_usd": 0.0,
    "disposition": "PROPOSAL_ONLY_OBSERVED",
}

B140_SETTLEMENT = {
    "original_receipt_id": "b140-final-1",
    "terminal_status": "success",
    "model_alias": "Qwenfree",
    "cost_usd": 0.0,
    "key_state": "revoked",
    "output_sha256": "e1baa812f3d58c8ac17a1c622f84d93f11f7d07f3b7cc963338393af18244135",
}

EXPECTED_SETTLEMENTS = MappingProxyType({
    "b129-original": B129_SETTLEMENT,
    "b140-final-1": B140_SETTLEMENT,
})

ORIGINAL_RECEIPTS = (B129_ORIGINAL, B140_ORIGINAL)


class SettlementRefusal(ValueError):
    """Raised when a delayed settlement record is inadmissible.

    The message always contains the stable reason token so callers and tests
    can match on it, mirroring the core ``Refusal`` style."""

    def __init__(self, reason: str, detail: str = ""):
        self.reason = reason
        super().__init__(f"{reason}: {detail}" if detail else reason)


def _canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True).encode("utf-8")


def _entry_digest(entry: dict) -> str:
    body = {key: val for key, val in entry.items() if key != "digest"}
    payload = str(body["seq"]).encode() + b"\0" + str(body["prev_digest"]).encode() + b"\0" + _canonical(body)
    return hashlib.sha256(payload).hexdigest()


def _freeze(value):
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(val) for key, val in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(val) for val in value)
    return value


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_count(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _normalize(candidate: dict) -> dict:
    """Return a normalized copy (numbers coerced to canonical types) or refuse."""
    if not isinstance(candidate, dict):
        raise SettlementRefusal("MALFORMED_RECORD", "candidate must be a mapping")
    keys = set(candidate)
    missing = REQUIRED_CANDIDATE_KEYS - keys
    extra = keys - REQUIRED_CANDIDATE_KEYS - OPTIONAL_CANDIDATE_KEYS
    if missing:
        raise SettlementRefusal("MALFORMED_RECORD", f"missing keys {sorted(missing)}")
    if extra:
        raise SettlementRefusal("MALFORMED_RECORD", f"unknown keys {sorted(extra)}")
    record = dict(candidate)
    for field in ("original_receipt_id", "terminal_status", "model_alias", "key_state"):
        if not isinstance(record[field], str) or not record[field]:
            raise SettlementRefusal("MALFORMED_RECORD", f"{field} must be a non-empty string")
    if not _is_number(record["cost_usd"]) or not math.isfinite(float(record["cost_usd"])):
        raise SettlementRefusal("MALFORMED_RECORD", "cost_usd must be a finite number")
    record["cost_usd"] = float(record["cost_usd"])
    if record["cost_usd"] < 0:
        raise SettlementRefusal("MALFORMED_RECORD", "cost_usd cannot be negative")
    for field in ("input_tokens", "output_tokens", "reasoning_tokens"):
        if field in record and not _is_count(record[field]):
            raise SettlementRefusal("MALFORMED_RECORD", f"{field} must be a non-negative integer")
    for field in ("provider_span_seconds", "worker_seconds"):
        if field in record:
            value = record[field]
            if not _is_number(value) or not math.isfinite(float(value)) or float(value) < 0:
                raise SettlementRefusal("MALFORMED_RECORD", f"{field} must be a finite non-negative number")
            record[field] = float(value)
    return record


class SettlementLedger:
    """Deterministic append-only ledger chaining original receipts and delayed
    settlements with SHA-256 digests. No mutation, deletion or replay API
    exists; originals are frozen after construction."""

    def __init__(self):
        self._entries: list[dict] = []
        self._original_ids: set[str] = set()
        self._settled_by_original: dict[str, str] = {}
        self._settlement_ids: set[str] = set()

    # -- construction -------------------------------------------------------

    def register_original(self, receipt: dict) -> MappingProxyType:
        receipt_id = receipt.get("receipt_id")
        if not isinstance(receipt_id, str) or not receipt_id or receipt_id in self._original_ids:
            raise SettlementRefusal("MALFORMED_RECORD", "receipt_id missing or duplicate")
        entry = {
            "seq": len(self._entries),
            "kind": "ORIGINAL_RECEIPT",
            "prev_digest": self._head_digest(),
            "record": deepcopy(dict(receipt)),
        }
        entry["digest"] = _entry_digest(entry)
        self._entries.append(entry)
        self._original_ids.add(receipt_id)
        return self.original_receipt(receipt_id)

    # -- reads ---------------------------------------------------------------

    def _head_digest(self) -> str:
        if self._entries:
            return self._entries[-1]["digest"]
        return hashlib.sha256(SCHEMA_VERSION.encode("utf-8")).hexdigest()

    @property
    def head_digest(self) -> str:
        return self._head_digest()

    def __len__(self) -> int:
        return len(self._entries)

    def original_receipt(self, receipt_id: str) -> MappingProxyType:
        for entry in self._entries:
            if entry["kind"] == "ORIGINAL_RECEIPT" and entry["record"].get("receipt_id") == receipt_id:
                return _freeze(deepcopy(entry["record"]))
        raise SettlementRefusal("UNKNOWN_ORIGINAL", receipt_id)

    def original_digest(self, receipt_id: str) -> str:
        for entry in self._entries:
            if entry["kind"] == "ORIGINAL_RECEIPT" and entry["record"].get("receipt_id") == receipt_id:
                return entry["digest"]
        raise SettlementRefusal("UNKNOWN_ORIGINAL", receipt_id)

    def settlement_for(self, original_receipt_id: str):
        settlement_id = self._settled_by_original.get(original_receipt_id)
        if settlement_id is None:
            return None
        for entry in self._entries:
            if entry["kind"] == "DELAYED_SETTLEMENT" and entry["record"]["settlement_id"] == settlement_id:
                return _freeze(deepcopy(entry["record"]))
        raise SettlementRefusal("LEDGER_TAMPERED", "missing settlement entry")

    def export_entries(self) -> list:
        return deepcopy(self._entries)

    @staticmethod
    def verify_entries(entries) -> None:
        prev = hashlib.sha256(SCHEMA_VERSION.encode("utf-8")).hexdigest()
        for index, entry in enumerate(entries):
            if entry.get("seq") != index or entry.get("prev_digest") != prev:
                raise SettlementRefusal("LEDGER_TAMPERED", f"chain break at seq {index}")
            if entry.get("digest") != _entry_digest(entry):
                raise SettlementRefusal("LEDGER_TAMPERED", f"digest mismatch at seq {index}")
            prev = entry["digest"]

    def verify_chain(self) -> None:
        self.verify_entries(self._entries)

    # -- the only admissible append ------------------------------------------

    def record_delayed_settlement(self, observation: dict) -> MappingProxyType:
        """Validate and append one proposal-only delayed settlement record.

        Returns ``NO_CHANGE_REQUIRED`` (nothing appended) for the identical
        resubmission, otherwise the appended entry. Never amends or replaces
        any earlier entry, never replays work."""
        if isinstance(observation, dict) and observation.get("amend_original"):
            raise SettlementRefusal("ORIGINAL_IMMUTABLE",
                                    "a late record cannot amend the original receipt")
        candidate = _normalize(observation)
        if candidate.get("replay_requested"):
            raise SettlementRefusal("REPLAY_NOT_ADMITTED",
                                    "proposal only: no replay of legacy runs")
        original_id = candidate["original_receipt_id"]
        if original_id not in self._original_ids:
            raise SettlementRefusal("UNKNOWN_ORIGINAL", original_id)

        terminal_status = candidate["terminal_status"]
        if terminal_status not in TERMINAL_STATUSES:
            raise SettlementRefusal("NON_TERMINAL", f"{terminal_status!r} is not a recorded terminal state")
        if candidate["key_state"] != "revoked":
            raise SettlementRefusal("ACTIVE_KEY", "delayed settlement requires the key to be revoked")

        expected = EXPECTED_SETTLEMENTS.get(original_id)
        if expected is None:
            raise SettlementRefusal("UNKNOWN_ORIGINAL", f"no pinned settlement for {original_id}")
        if candidate["model_alias"] != expected["model_alias"]:
            raise SettlementRefusal("ALIAS_MISMATCH",
                                    f"candidate {candidate['model_alias']!r} != pinned {expected['model_alias']!r}")
        if candidate["cost_usd"] != 0.0:
            raise SettlementRefusal("PAID_NONZERO_FOR_FREE",
                                    f"pinned alias {expected['model_alias']!r} must settle at exactly 0")

        output = candidate["output_sha256"]
        if not output:
            raise SettlementRefusal("MISSING_OUTPUT", "output_sha256 is empty")
        if output != expected["output_sha256"]:
            raise SettlementRefusal("OUTPUT_MISMATCH",
                                    f"candidate {output!r} != pinned {expected['output_sha256']!r}")

        for field, want in expected.items():
            if field == "original_receipt_id":
                continue
            if field in candidate and candidate[field] != want:
                raise SettlementRefusal("OBSERVATION_MISMATCH",
                                        f"{field}: candidate {candidate[field]!r} != pinned {want!r}")

        settlement_id = hashlib.sha256(_canonical(candidate)).hexdigest()
        if settlement_id in self._settlement_ids:
            return MappingProxyType({
                "status": "NO_CHANGE_REQUIRED",
                "settlement_id": settlement_id,
                "original_receipt_id": original_id,
                "verdict": TERMINAL_ADMITTED_VERDICT,
                "replay_performed": False,
            })
        if original_id in self._settled_by_original:
            raise SettlementRefusal("CONFLICTING_AMENDMENT",
                                    f"{original_id} already settled; originals are never updated")

        entry = {
            "seq": len(self._entries),
            "kind": "DELAYED_SETTLEMENT",
            "prev_digest": self._head_digest(),
            "record": {
                "settlement_id": settlement_id,
                "candidate": candidate,
                "verdict": TERMINAL_ADMITTED_VERDICT,
                "terminal_recorded": True,
                "product_quality": PRODUCT_QUALITY_NOT_ASSESSED,
                "replay_performed": False,
                "replay_scheduled": False,
            },
        }
        entry["digest"] = _entry_digest(entry)
        self._entries.append(entry)
        self._settlement_ids.add(settlement_id)
        self._settled_by_original[original_id] = settlement_id
        view = dict(entry["record"])
        view["status"] = "APPENDED"
        return _freeze(view)


def build_fixture_ledger() -> SettlementLedger:
    """Fresh deterministic ledger holding the two pinned original receipts."""
    ledger = SettlementLedger()
    for receipt in ORIGINAL_RECEIPTS:
        ledger.register_original(receipt)
    return ledger
