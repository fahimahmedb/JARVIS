"""Span-order fence between the M02 receipt emitter and the M04 residual consumer.

Mission: M02 receipt emitter vs M04 residual consumer span-order mismatch
(PRODUCT:F02).  The named integration targets sit on opposite sides of the
M02/M04 boundary:

* ``candidate_next/m02/v30_owner_probe_phase_receipt_exact_counts.py`` shows the
  receipt side: deterministic, content-identified, order-qualified receipts;
* ``candidate_next/m04/civil_allocation_residual.py`` is the M04 residual
  allocator consumed by the callee side.

Behaviour enforced here:

1. Caller side -- ``M02SpanCompletionEmitter`` issues strictly sequential span
   completion receipts.  A span index that is not the next expected one is
   refused *before* any receipt is built, so out-of-order span completion
   never leaves the caller side; a refusal advances no emitter state.
2. Callee side -- ``M04ResidualConsumer.consume_span_completion`` verifies the
   full span order (presence, schema, epoch, content identity, chain digest,
   duplicates, sequence gaps, chain head, residual grounding) *before*
   committing anything: every refusal leaves ``residual``, ``committed``,
   ``expected_span_index`` and ``chain_head`` untouched.
3. A missing span completion receipt leaves the M04 residual unchanged and
   emits a refusal; a duplicate span completion receipt is refused
   deterministically without mutating the prior residual.

Current-candidate failure mode, preserved for the sibling regression test:
``current_candidate_commit_before_span_order`` reproduces the pre-fix
behaviour of committing an M02 receipt on arrival, without any span-order
verification.  The regression test asserts that this counterexample yields a
commit record for an out-of-order receipt while
``M04ResidualConsumer.consume_span_completion`` refuses the very same receipt
with its residual unchanged -- so that regression test fails on any candidate
whose M04 still commits before verifying the M02 span order.  The
counterexample is a documented non-acceptance path, never called by the fence.

Residual grounding: receipts carry the payload of the sibling
``civil_allocation_residual.allocate_phases`` allocator; the consumer
recomputes the allocation digest itself and refuses any receipt whose claimed
allocation it cannot reproduce.

Pure stdlib Python.  No I/O, network, subprocess, wall clock, randomness,
model call, secret, production mutation or product-qualification claim.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
import hashlib
import hmac
import json
import pathlib
import re
import sys
from decimal import Decimal

_HERE = pathlib.Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from civil_allocation_residual import PhaseInput, allocate_phases  # noqa: E402

SOURCE_REFS = ("PRODUCT:F02",)

RECEIPT_SCHEMA = "JARVIS-M02-SPAN-COMPLETION-RECEIPT/1"
RESULT_SCHEMA = "JARVIS-M02-M04-SPAN-ORDER-RESULT/1"
COMMIT_SCHEMA = "JARVIS-M04-RESIDUAL-COMMIT/1"

ACCEPTED = "ACCEPTED"
REFUSED = "REFUSED"

REASON_MISSING = "MISSING_SPAN_COMPLETION_RECEIPT"
REASON_INVALID = "SPAN_COMPLETION_RECEIPT_INVALID"
REASON_SPAN_INDEX = "SPAN_INDEX_INVALID"
REASON_EPOCH = "SPAN_RECEIPT_EPOCH_MISMATCH"
REASON_RECEIPT_ID = "SPAN_RECEIPT_ID_MISMATCH"
REASON_CHAIN = "SPAN_CHAIN_DIGEST_MISMATCH"
REASON_DUPLICATE = "DUPLICATE_SPAN_COMPLETION"
REASON_OUT_OF_ORDER = "OUT_OF_ORDER_SPAN_COMPLETION"
REASON_PAYLOAD = "RESIDUAL_PAYLOAD_INVALID"
REASON_GROUNDING = "RESIDUAL_GROUNDING_MISMATCH"

PAYLOAD_FIELDS = frozenset({"total_minor_units", "phases"})
PHASE_FIELDS = frozenset({"phase_id", "weight", "currency", "source_date"})
RECEIPT_BODY_FIELDS = frozenset(
    {
        "schema",
        "emitter_id",
        "epoch",
        "span_index",
        "prev_digest",
        "payload",
        "allocation_digest",
    }
)
RECEIPT_FIELDS = RECEIPT_BODY_FIELDS | frozenset({"receipt_id", "digest"})

_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")
_GENESIS = "genesis"

_ALLOCATION_ERRORS = (ArithmeticError, KeyError, TypeError, ValueError)


def canonical(value) -> str:
    """Return byte-stable JSON, rejecting NaN and non-JSON values."""
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _as_dict(value, name: str) -> dict:
    """Return a plain str-keyed dict, or raise ValueError."""
    if not isinstance(value, Mapping):
        raise ValueError(f"{name} must be a mapping")
    result = dict(value)
    if any(type(key) is not str for key in result):
        raise ValueError(f"{name} keys must be strings")
    return result


def _valid_hash(value) -> bool:
    return type(value) is str and _HASH_RE.fullmatch(value) is not None


def span_chain_digest(receipt_id: str, prev_digest) -> str:
    """Chain digest binding a receipt to its predecessor (genesis when None)."""
    head = prev_digest if prev_digest is not None else _GENESIS
    return sha256_text(f"{head}|{receipt_id}")


def _receipt_body(receipt: Mapping) -> dict:
    return {key: receipt[key] for key in RECEIPT_BODY_FIELDS}


def compute_receipt_id(receipt: Mapping) -> str:
    """Recompute the content identity of a span completion receipt."""
    return sha256_text(canonical(_receipt_body(receipt)))


def _validate_payload(residual_payload) -> dict:
    """Return a detached, fully validated residual payload or raise ValueError."""
    if residual_payload is None:
        raise ValueError("a residual payload is required")
    value = _as_dict(residual_payload, "residual payload")
    missing = sorted(PAYLOAD_FIELDS - set(value))
    extra = sorted(set(value) - PAYLOAD_FIELDS)
    if missing or extra:
        raise ValueError(
            f"residual payload fields mismatch: missing={missing}, unexpected={extra}"
        )
    total = value["total_minor_units"]
    if type(total) is not int:
        raise ValueError("total_minor_units must be an int")
    if total < 0:
        raise ValueError("total_minor_units must be non-negative")
    phases = value["phases"]
    if type(phases) is not list or not phases:
        raise ValueError("phases must be a non-empty list")
    normalized = []
    for phase in phases:
        item = _as_dict(phase, "phase")
        missing = sorted(PHASE_FIELDS - set(item))
        extra = sorted(set(item) - PHASE_FIELDS)
        if missing or extra:
            raise ValueError(
                f"phase fields mismatch: missing={missing}, unexpected={extra}"
            )
        phase_id = item["phase_id"]
        currency = item["currency"]
        source_date = item["source_date"]
        weight = item["weight"]
        if type(phase_id) is not str or not phase_id.strip() or "\x00" in phase_id:
            raise ValueError("phase_id must be a non-empty string")
        if type(currency) is not str or not currency.strip():
            raise ValueError("currency must be a non-empty string")
        if type(source_date) is not str or not source_date:
            raise ValueError("source_date must be a non-empty string")
        if type(weight) not in (str, int):
            raise ValueError("phase weight must be a string or an int")
        if type(weight) is str and not weight.strip():
            raise ValueError("phase weight must not be blank")
        try:
            number = Decimal(weight)
        except _ALLOCATION_ERRORS as exc:
            raise ValueError(f"invalid phase weight: {weight!r}") from exc
        if not number.is_finite() or number <= 0:
            raise ValueError(f"phase weight must be positive and finite: {weight!r}")
        normalized.append(
            {
                "phase_id": phase_id,
                "weight": weight,
                "currency": currency,
                "source_date": source_date,
            }
        )
    return {"total_minor_units": total, "phases": normalized}


def compute_allocation(residual_payload) -> tuple[list[dict], int]:
    """Run the sibling M04 civil allocator; raise ValueError on invalid input."""
    value = _validate_payload(residual_payload)
    inputs = [
        PhaseInput(
            phase_id=phase["phase_id"],
            weight=Decimal(str(phase["weight"])),
            currency=phase["currency"],
            source_date=phase["source_date"],
        )
        for phase in value["phases"]
    ]
    allocations, remainder = allocate_phases(value["total_minor_units"], inputs)
    view = [
        {
            "phase_id": item.phase_id,
            "unrounded_share": str(item.unrounded_share),
            "allocated_units": item.allocated_units,
            "residual": item.residual,
        }
        for item in allocations
    ]
    return view, int(remainder)


def allocation_digest(residual_payload) -> str:
    """Ground a residual payload: digest of the M04-computed allocation."""
    allocations, remainder = compute_allocation(residual_payload)
    return sha256_text(canonical({"allocations": allocations, "remainder": remainder}))


def _result(
    status: str,
    *,
    reason: str | None = None,
    detail: str = "",
    span_index: int | None = None,
    receipt: dict | None = None,
    commit: dict | None = None,
) -> dict:
    return {
        "schema": RESULT_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "status": status,
        "accepted": status == ACCEPTED,
        "refused": status == REFUSED,
        "reason": reason,
        "detail": detail,
        "span_index": span_index,
        "span_completion_receipt": receipt,
        "commit": commit,
    }


def _refuse(refusals: list, reason: str, detail: str, span_index=None) -> dict:
    refusals.append(reason)
    return _result(
        REFUSED, reason=reason, detail=detail, span_index=span_index, receipt=None
    )


class M02SpanCompletionEmitter:
    """Caller side: issue strictly sequential M02 span completion receipts.

    Out-of-order span completion is refused before any receipt is built, so a
    refusal never advances ``next_span_index`` or ``chain_head`` (nothing is
    committed on the caller side).
    """

    def __init__(self, emitter_id: str, epoch: str) -> None:
        if type(emitter_id) is not str or not emitter_id.strip():
            raise ValueError("emitter_id must be a non-empty string")
        if type(epoch) is not str or not epoch:
            raise ValueError("epoch must be a non-empty string")
        self.emitter_id = emitter_id
        self.epoch = epoch
        self._next_span_index = 0
        self._chain_head = None
        self._issued: list[dict] = []
        self._refusals: list[str] = []

    @property
    def next_span_index(self) -> int:
        return self._next_span_index

    @property
    def chain_head(self):
        return self._chain_head

    @property
    def issued_receipts(self) -> tuple:
        return tuple(self._issued)

    @property
    def refusals(self) -> tuple:
        return tuple(self._refusals)

    def _refuse(self, reason: str, detail: str, span_index=None) -> dict:
        return _refuse(self._refusals, reason, detail, span_index)

    def emit_span_completion(self, span_index, residual_payload) -> dict:
        """Emit the span completion receipt for the next expected span, or refuse.

        Verification precedes any emission: span identity and span order
        first, residual payload second; only then is the receipt built and the
        emitter state advanced.
        """
        if type(span_index) is not int:
            return self._refuse(
                REASON_SPAN_INDEX,
                "span_index must be a non-negative int",
                None,
            )
        if span_index < 0:
            return self._refuse(
                REASON_SPAN_INDEX,
                "span_index must be a non-negative int",
                span_index,
            )
        if span_index != self._next_span_index:
            if span_index < self._next_span_index:
                return self._refuse(
                    REASON_DUPLICATE,
                    f"span {span_index} already completed; "
                    f"next expected span is {self._next_span_index}",
                    span_index,
                )
            return self._refuse(
                REASON_OUT_OF_ORDER,
                f"span {span_index} out of order; "
                f"next expected span is {self._next_span_index}",
                span_index,
            )
        try:
            payload = _validate_payload(residual_payload)
            declared_allocation = allocation_digest(payload)
        except _ALLOCATION_ERRORS as exc:
            return self._refuse(REASON_PAYLOAD, str(exc), span_index)
        body = {
            "schema": RECEIPT_SCHEMA,
            "emitter_id": self.emitter_id,
            "epoch": self.epoch,
            "span_index": span_index,
            "prev_digest": self._chain_head,
            "payload": payload,
            "allocation_digest": declared_allocation,
        }
        try:
            receipt_id = sha256_text(canonical(body))
            digest = span_chain_digest(receipt_id, self._chain_head)
        except (ArithmeticError, TypeError, UnicodeEncodeError, ValueError) as exc:
            return self._refuse(
                REASON_PAYLOAD, f"receipt must be canonical JSON: {exc}", span_index
            )
        receipt = dict(body)
        receipt["receipt_id"] = receipt_id
        receipt["digest"] = digest
        # Commit only after every verification above succeeded.
        self._issued.append(receipt)
        self._chain_head = digest
        self._next_span_index = span_index + 1
        return _result(
            ACCEPTED,
            detail="span completion receipt emitted",
            span_index=span_index,
            receipt=deepcopy(receipt),
        )


class M04ResidualConsumer:
    """Callee side: verify the M02 span order before any residual commit.

    All verification runs while the residual state is untouched; the commit
    block at the end is reached only when presence, schema, span identity,
    epoch, content identity, chain digest, duplicate, sequence, chain head and
    residual grounding checks have all passed.
    """

    def __init__(self, epoch: str) -> None:
        if type(epoch) is not str or not epoch:
            raise ValueError("epoch must be a non-empty string")
        self.epoch = epoch
        self._expected_span_index = 0
        self._chain_head = None
        self._seen_receipt_ids: set = set()
        self._committed: list[dict] = []
        self._residual = 0
        self._refusals: list[str] = []

    @property
    def expected_span_index(self) -> int:
        return self._expected_span_index

    @property
    def chain_head(self):
        return self._chain_head

    @property
    def residual(self) -> int:
        """Remainder of the most recent committed span; 0 before any commit."""
        return self._residual

    @property
    def committed(self) -> tuple:
        return tuple(self._committed)

    @property
    def refusals(self) -> tuple:
        return tuple(self._refusals)

    def _refuse(self, reason: str, detail: str, span_index=None) -> dict:
        return _refuse(self._refusals, reason, detail, span_index)

    def consume_span_completion(self, receipt) -> dict:
        """Verify an M02 span completion receipt, then commit, or refuse.

        A missing receipt (``None`` or a dict lacking the required fields)
        emits a refusal and leaves the residual unchanged.  An already
        consumed receipt is refused deterministically as a duplicate without
        mutating the prior residual.  Out-of-order span completion is refused
        before any commit.
        """
        # ---- verification phase: no state mutation below this comment ----
        if receipt is None:
            return self._refuse(
                REASON_MISSING, "a span completion receipt is required"
            )
        if not isinstance(receipt, Mapping):
            return self._refuse(
                REASON_INVALID, "span completion receipt must be a mapping"
            )
        try:
            value = _as_dict(receipt, "span completion receipt")
        except ValueError as exc:
            return self._refuse(REASON_INVALID, str(exc))
        missing = sorted(RECEIPT_FIELDS - set(value))
        if missing:
            return self._refuse(
                REASON_MISSING,
                f"span completion receipt is missing required fields: {missing}",
            )
        extra = sorted(set(value) - RECEIPT_FIELDS)
        if extra:
            return self._refuse(
                REASON_INVALID,
                f"span completion receipt has unexpected fields: {extra}",
            )
        if value["schema"] != RECEIPT_SCHEMA:
            return self._refuse(REASON_INVALID, "unexpected span receipt schema")
        span_index = value["span_index"]
        if type(span_index) is not int or span_index < 0:
            return self._refuse(
                REASON_SPAN_INDEX, "span_index must be a non-negative int"
            )
        prev_digest = value["prev_digest"]
        if prev_digest is not None and not _valid_hash(prev_digest):
            return self._refuse(
                REASON_INVALID, "prev_digest must be null or a 64-hex digest"
            )
        if value["epoch"] != self.epoch:
            return self._refuse(
                REASON_EPOCH,
                f"receipt epoch {value['epoch']!r} does not match "
                f"consumer epoch {self.epoch!r}",
                span_index,
            )
        try:
            expected_id = compute_receipt_id(value)
        except (ArithmeticError, TypeError, UnicodeEncodeError, ValueError) as exc:
            return self._refuse(
                REASON_INVALID, f"receipt must be canonical JSON: {exc}"
            )
        declared_id = value["receipt_id"]
        if (
            not _valid_hash(declared_id)
            or not hmac.compare_digest(declared_id, expected_id)
        ):
            return self._refuse(
                REASON_RECEIPT_ID,
                "receipt_id does not match the receipt content",
                span_index,
            )
        declared_digest = value["digest"]
        if (
            not _valid_hash(declared_digest)
            or not hmac.compare_digest(
                declared_digest,
                span_chain_digest(value["receipt_id"], prev_digest),
            )
        ):
            return self._refuse(
                REASON_CHAIN,
                "span chain digest does not match receipt_id and prev_digest",
                span_index,
            )
        if value["receipt_id"] in self._seen_receipt_ids:
            return self._refuse(
                REASON_DUPLICATE,
                f"span completion receipt {value['receipt_id']} already consumed",
                span_index,
            )
        if span_index < self._expected_span_index:
            return self._refuse(
                REASON_DUPLICATE,
                f"span {span_index} already passed; "
                f"expected span is {self._expected_span_index}",
                span_index,
            )
        if span_index > self._expected_span_index:
            return self._refuse(
                REASON_OUT_OF_ORDER,
                f"span {span_index} out of order; "
                f"expected span is {self._expected_span_index}",
                span_index,
            )
        if prev_digest != self._chain_head:
            return self._refuse(
                REASON_OUT_OF_ORDER,
                "span completion receipt does not chain onto the committed head",
                span_index,
            )
        try:
            allocations, remainder = compute_allocation(value["payload"])
        except _ALLOCATION_ERRORS as exc:
            return self._refuse(REASON_PAYLOAD, str(exc), span_index)
        recomputed = sha256_text(
            canonical({"allocations": allocations, "remainder": remainder})
        )
        declared_allocation = value["allocation_digest"]
        if (
            not _valid_hash(declared_allocation)
            or not hmac.compare_digest(declared_allocation, recomputed)
        ):
            return self._refuse(
                REASON_GROUNDING,
                "claimed allocation does not match the M04 recomputation",
                span_index,
            )
        # ---- commit phase: every verification above succeeded ----
        commit = {
            "schema": COMMIT_SCHEMA,
            "span_index": span_index,
            "receipt_id": value["receipt_id"],
            "span_digest": value["digest"],
            "allocations": allocations,
            "remainder": remainder,
        }
        self._committed.append(commit)
        self._residual = remainder
        self._seen_receipt_ids.add(value["receipt_id"])
        self._chain_head = value["digest"]
        self._expected_span_index = span_index + 1
        return _result(
            ACCEPTED,
            detail="span order verified; residual committed",
            span_index=span_index,
            commit=commit,
        )


def current_candidate_commit_before_span_order(span_completion_receipt) -> dict:
    """Pre-fix counterexample: commit an M02 receipt on arrival.

    The current candidate mutates the M04 residual as soon as a span
    completion receipt arrives and verifies the M02 span order only
    afterwards (if at all), so an out-of-order receipt still yields a commit.
    This helper reproduces exactly that behaviour for a well-formed receipt:
    it performs no presence, epoch, duplicate, sequence or chain-head check
    and returns the commit record for *any* span index.

    It is a documented counterexample, not an acceptance path: the fence
    never calls it.  ``RegressionSpanOrderBeforeCommitTests`` asserts that
    this helper returns a commit for an out-of-order receipt while
    ``M04ResidualConsumer.consume_span_completion`` refuses the same receipt
    with its residual unchanged -- hence the regression test fails on any
    candidate whose M04 still commits before verifying the M02 span order.
    """
    value = _as_dict(span_completion_receipt, "span completion receipt")
    if not {"span_index", "receipt_id", "digest"} <= set(value):
        raise ValueError("span completion receipt is missing required fields")
    allocations, remainder = compute_allocation(value["payload"])
    return {
        "schema": COMMIT_SCHEMA,
        "span_index": value["span_index"],
        "receipt_id": value["receipt_id"],
        "span_digest": value["digest"],
        "allocations": allocations,
        "remainder": remainder,
    }


__all__ = [
    "ACCEPTED",
    "COMMIT_SCHEMA",
    "M02SpanCompletionEmitter",
    "M04ResidualConsumer",
    "PAYLOAD_FIELDS",
    "PHASE_FIELDS",
    "REASON_CHAIN",
    "REASON_DUPLICATE",
    "REASON_EPOCH",
    "REASON_GROUNDING",
    "REASON_INVALID",
    "REASON_MISSING",
    "REASON_OUT_OF_ORDER",
    "REASON_PAYLOAD",
    "REASON_RECEIPT_ID",
    "REASON_SPAN_INDEX",
    "RECEIPT_FIELDS",
    "RECEIPT_SCHEMA",
    "REFUSED",
    "RESULT_SCHEMA",
    "SOURCE_REFS",
    "allocation_digest",
    "canonical",
    "compute_allocation",
    "compute_receipt_id",
    "current_candidate_commit_before_span_order",
    "sha256_text",
    "span_chain_digest",
]
