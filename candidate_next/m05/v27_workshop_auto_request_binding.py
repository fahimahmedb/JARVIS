"""M05 DEV candidate (V27-M05-WORKSHOP-AUTO-REQUEST-BINDING) - isolated
consent-presentation verifier for the workshop automatic-activation checkbox,
pinned to the exact trial request.

Question answered: when the atelier dialog sends an automatic trial request,
is the "automatic" value really a fresh user selection bound to *this* exact
request, and is anybody ever tempted to read that proposed selection as a
publication?

Versioned interfaces inspected (read-only, revision pinned by the manifest):

* ``deploy/conversation/workshop.py`` - ``request(db, epoch, data)`` validates
  the payload keys ``id`` (32 lowercase hex), ``target`` (a known target),
  ``auto`` (an exact ``bool``) and optional ``learn_from`` (32 lowercase hex or
  null), then keeps the server idempotency tuple ``(epoch, target, auto)``
  plus the ``learn_from`` link: a repeat carrying the identical tuple is a
  silent no-op, and any different tuple on an already attributed id is refused
  (``Identifiant deja attribue``). The server, never this module, decides
  admission, publication and rollback.
* ``deploy/conversation/app.js`` - the start call is built as
  ``{action:'start', target, id, auto: $('automatic').checked}`` and the
  checkbox is reset right after the request is issued, so an ``auto: true``
  value can only originate from a fresh user selection of that exact request;
  a value inherited from an earlier request is a stale default, not consent.

What this candidate verifies, along one single path (first failure reported,
in this order - see ``REASONS``):

  1. ``INPUT_INVALID``            - payload/trial/consent shape or format
     wrong (missing or unknown key, bad id, unknown target, bad learn_from),
  2. ``AUTO_NOT_BOOLEAN``         - ``auto`` present but not an exact bool
     (``1``, ``0``, ``None``, ``"true"``, ``1.0`` are not consent),
  3. ``EPOCH_UNKNOWN``            - the caller epoch is invalid or absent from
     the known epochs it must be bound to,
  4. ``CONFLICTING_TRIAL``        - the trial id is already attributed to
     another ``(epoch, target, auto, learn_from)`` tuple: stale or
     conflicting id,
  5. ``EPOCH_MISMATCH``           - the consent selection is bound to another
     epoch,
  6. ``CONSENT_REQUIRED``         - an automatic request without any user
     selection,
  7. ``CONSENT_BOUND_ELSEWHERE``  - the selection tuple differs from the exact
     payload (id, target, auto or learn_from),
  8. ``CONSENT_NOT_FRESH``        - no consent ledger presented for a new
     automatic trial, selection unknown to the ledger, already consumed or
     already reset after a previous request, or an explicit
     ``user_selected=False`` value (the default checked value inherited from
     an earlier request),
  9. ``PUBLICATION_NOT_OBSERVED`` - a publication claim on a verdict whose
     observed status is not ``live``.

Proposed selection and actual activation are always distinct verdict fields:
``proposed_auto`` mirrors the requested checkbox value, while ``activation``
is ``ACTIVATION_OBSERVED_LIVE`` only when the caller supplied an observed
trial row whose status is explicitly ``live``; otherwise it is
``ACTIVATION_NOT_OBSERVED`` and ``claim_publication()`` refuses. A new
request has no observed row at all (``observed_status is None``): this
candidate never pretends the server recorded anything.

What this candidate never does: no new endpoint, no HTTP or database call, no
actual request, no trial creation, no activation, no authority mutation, no
production change, no qualification claim. It is a pure, standard-library-only
presentation check over data handed to it; the server remains the only
admission and publication authority, and its own admission gates (budget,
already-active target, evaluation in progress) are deliberately not
replicated here.

DEV candidate only: no secret, no network, no user data, no effect outside its
own return value.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import re
from typing import Optional

SCHEMA = "V27-M05-WORKSHOP-AUTO-REQUEST-BINDING/1"

# Mirror of skills_runtime.TARGETS read on the pinned revision; the candidate
# never imports the deployed modules so that it stays runnable in isolation.
TARGETS = ("bilan", "suite", "preuves")

# Server idempotency tuple as implemented by workshop.request(): the first
# three fields are compared as a tuple, learn_from is compared as the linked
# trial_learning source.
IDEMPOTENCY_FIELDS = ("epoch", "target", "auto", "learn_from")

LIVE = "live"

INPUT_INVALID = "INPUT_INVALID"
AUTO_NOT_BOOLEAN = "AUTO_NOT_BOOLEAN"
EPOCH_UNKNOWN = "EPOCH_UNKNOWN"
CONFLICTING_TRIAL = "CONFLICTING_TRIAL"
EPOCH_MISMATCH = "EPOCH_MISMATCH"
CONSENT_REQUIRED = "CONSENT_REQUIRED"
CONSENT_BOUND_ELSEWHERE = "CONSENT_BOUND_ELSEWHERE"
CONSENT_NOT_FRESH = "CONSENT_NOT_FRESH"
PUBLICATION_NOT_OBSERVED = "PUBLICATION_NOT_OBSERVED"

REASONS = (
    INPUT_INVALID,
    AUTO_NOT_BOOLEAN,
    EPOCH_UNKNOWN,
    CONFLICTING_TRIAL,
    EPOCH_MISMATCH,
    CONSENT_REQUIRED,
    CONSENT_BOUND_ELSEWHERE,
    CONSENT_NOT_FRESH,
    PUBLICATION_NOT_OBSERVED,
)

VERIFIED_NEW_TRIAL = "VERIFIED_NEW_TRIAL"
VERIFIED_MANUAL_ONLY = "VERIFIED_MANUAL_ONLY"
VERIFIED_IDEMPOTENT_ACK = "VERIFIED_IDEMPOTENT_ACK"

DISPOSITIONS = (
    VERIFIED_NEW_TRIAL,
    VERIFIED_MANUAL_ONLY,
    VERIFIED_IDEMPOTENT_ACK,
)

ACTIVATION_OBSERVED_LIVE = "ACTIVATION_OBSERVED_LIVE"
ACTIVATION_NOT_OBSERVED = "ACTIVATION_NOT_OBSERVED"

ACTIVATIONS = (ACTIVATION_OBSERVED_LIVE, ACTIVATION_NOT_OBSERVED)

HEX32 = re.compile(r"[a-f0-9]{32}")


class Refusal(ValueError):
    """Deterministic refusal carrying one documented reason code."""

    def __init__(self, reason: str, detail: str = ""):
        if reason not in REASONS:
            raise ValueError("undocumented refusal reason: %r" % (reason,))
        self.reason = reason
        self.detail = detail
        super().__init__(reason if not detail else "%s: %s" % (reason, detail))


def refuse(reason: str, detail: str = "") -> None:
    raise Refusal(reason, detail)


def _hex32(value) -> bool:
    return isinstance(value, str) and HEX32.fullmatch(value) is not None


def _known_epoch(value) -> bool:
    return type(value) is int and value >= 0


def _exact_bool(value) -> bool:
    return type(value) is bool


def _stored_auto(value) -> bool:
    """SQLite stores auto as INTEGER 0/1; anything else is not a flag."""
    if _exact_bool(value):
        return value
    if type(value) is int and value in (0, 1):
        return bool(value)
    raise Refusal(INPUT_INVALID, "trial auto flag must be a bool or 0/1")


@dataclass(frozen=True)
class RequestPayload:
    """Exact workshop trial request payload."""

    id: str
    target: str
    auto: bool
    learn_from: Optional[str] = None


@dataclass(frozen=True)
class Trial:
    """Observed server trial row (presentation input only, never written)."""

    id: str
    epoch: int
    target: str
    auto: bool
    status: str
    learn_from: Optional[str] = None


@dataclass(frozen=True)
class Consent:
    """One user selection of the automatic checkbox, pinned to one request."""

    nonce: str
    epoch: int
    id: str
    target: str
    auto: bool
    learn_from: Optional[str] = None
    user_selected: bool = True


@dataclass(frozen=True)
class Verdict:
    """Consent-presentation verdict: proposal and observation kept apart."""

    schema: str
    epoch: int
    id: str
    target: str
    learn_from: Optional[str]
    proposed_auto: bool
    consent_nonce: Optional[str]
    disposition: str
    observed_status: Optional[str]
    activation: str

    @property
    def published(self) -> bool:
        return self.activation == ACTIVATION_OBSERVED_LIVE


class ConsentLedger:
    """User-side model of the workshop automatic checkbox.

    ``select()`` issues exactly one fresh selection (the user ticking the
    box), ``reset()`` returns it to unchecked once the request has been
    issued, and ``consume()`` records that the selection has been spent. A
    selection is never re-usable for a new request; only an exact repeat of the
    already-observed request may still present it.
    """

    def __init__(self) -> None:
        self._issued = {}
        self._consumed = set()
        self._selections = 0
        self._checked = False

    @property
    def checked(self) -> bool:
        """Current checkbox state: true only between select() and reset()."""
        return self._checked

    def select(
        self,
        *,
        epoch: int,
        id: str,
        target: str,
        auto: bool = True,
        learn_from: Optional[str] = None,
        user_selected: bool = True,
    ) -> Consent:
        self._selections += 1
        consent = Consent(
            nonce=format(self._selections, "032x"),
            epoch=epoch,
            id=id,
            target=target,
            auto=auto,
            learn_from=learn_from,
            user_selected=user_selected,
        )
        self._issued[consent.nonce] = consent
        self._checked = bool(auto)
        return consent

    def reset(self) -> bool:
        """Checkbox returns to unchecked after the request was issued."""
        self._checked = False
        return not self._checked

    def consume(self, consent: Consent) -> Consent:
        self._issued.get(consent.nonce, consent)
        self._consumed.add(consent.nonce)
        self._checked = False
        return consent

    def issued(self, consent: Consent) -> bool:
        return consent.nonce in self._issued

    def spent(self, consent: Consent) -> bool:
        return consent.nonce in self._consumed


def parse_payload(data) -> RequestPayload:
    """Validate the exact request payload ``(id, target, auto, learn_from?)``."""
    if not isinstance(data, Mapping):
        refuse(INPUT_INVALID, "payload must be a mapping")
    keys = set(data)
    if not {"id", "target", "auto"} <= keys:
        refuse(INPUT_INVALID, "payload must carry id, target and auto")
    if keys - {"id", "target", "auto", "learn_from"}:
        refuse(INPUT_INVALID, "payload carries an unexpected key")
    key, target, auto = data["id"], data["target"], data["auto"]
    source = data.get("learn_from")
    if not _hex32(key):
        refuse(INPUT_INVALID, "id must be 32 lowercase hex characters")
    if not isinstance(target, str) or target not in TARGETS:
        refuse(INPUT_INVALID, "target is not a known workshop target")
    if not _exact_bool(auto):
        refuse(AUTO_NOT_BOOLEAN, "auto must be an exact bool")
    if source is not None and not _hex32(source):
        refuse(INPUT_INVALID, "learn_from must be 32 lowercase hex characters or null")
    return RequestPayload(id=key, target=target, auto=auto, learn_from=source)


def idempotency_tuple(payload: RequestPayload, epoch: int):
    """The tuple the server keeps for this request (server contract mirror)."""
    return (epoch, payload.target, payload.auto, payload.learn_from)


def _trial(item) -> Trial:
    if isinstance(item, Trial):
        row = item
    elif isinstance(item, Mapping):
        if not {"id", "epoch", "target", "auto", "status"} <= set(item):
            refuse(INPUT_INVALID, "trial row is missing a field")
        if set(item) - {"id", "epoch", "target", "auto", "status", "learn_from"}:
            refuse(INPUT_INVALID, "trial row carries an unexpected field")
        row = Trial(
            id=item["id"],
            epoch=item["epoch"],
            target=item["target"],
            auto=item["auto"],
            status=item["status"],
            learn_from=item.get("learn_from"),
        )
    else:
        refuse(INPUT_INVALID, "trial row must be a Trial or a mapping")
    if not _hex32(row.id):
        refuse(INPUT_INVALID, "trial id must be 32 lowercase hex characters")
    if not _known_epoch(row.epoch):
        refuse(INPUT_INVALID, "trial epoch must be a non-negative integer")
    if not isinstance(row.target, str) or row.target not in TARGETS:
        refuse(INPUT_INVALID, "trial target is not a known workshop target")
    if not isinstance(row.status, str) or not row.status:
        refuse(INPUT_INVALID, "trial status must be a non-empty string")
    if row.learn_from is not None and not _hex32(row.learn_from):
        refuse(INPUT_INVALID, "trial learn_from must be 32 lowercase hex or null")
    return Trial(
        id=row.id,
        epoch=row.epoch,
        target=row.target,
        auto=_stored_auto(row.auto),
        status=row.status,
        learn_from=row.learn_from,
    )


def _check_consent_shape(consent) -> None:
    if not isinstance(consent, Consent):
        refuse(INPUT_INVALID, "consent must be a Consent selection record")
    if not _hex32(consent.nonce):
        refuse(INPUT_INVALID, "consent nonce must be 32 lowercase hex characters")
    if not _known_epoch(consent.epoch):
        refuse(INPUT_INVALID, "consent epoch must be a non-negative integer")
    if not _hex32(consent.id):
        refuse(INPUT_INVALID, "consent id must be 32 lowercase hex characters")
    if not isinstance(consent.target, str) or consent.target not in TARGETS:
        refuse(INPUT_INVALID, "consent target is not a known workshop target")
    if not _exact_bool(consent.auto):
        refuse(INPUT_INVALID, "consent auto must be an exact bool")
    if consent.learn_from is not None and not _hex32(consent.learn_from):
        refuse(INPUT_INVALID, "consent learn_from must be 32 lowercase hex or null")
    if not _exact_bool(consent.user_selected):
        refuse(INPUT_INVALID, "consent user_selected must be an exact bool")


def _bind_consent(
    request: RequestPayload,
    epoch: int,
    consent,
    ledger,
    acknowledged: bool,
) -> Optional[str]:
    """Bind the user selection to the exact payload, epoch and observation."""
    if consent is None:
        if request.auto:
            refuse(CONSENT_REQUIRED, "automatic request without a user selection")
        return None
    _check_consent_shape(consent)
    if consent.epoch != epoch:
        refuse(EPOCH_MISMATCH, "selection is bound to another epoch")
    if (
        consent.id,
        consent.target,
        consent.auto,
        consent.learn_from,
    ) != (
        request.id,
        request.target,
        request.auto,
        request.learn_from,
    ):
        refuse(
            CONSENT_BOUND_ELSEWHERE,
            "selection is bound to another id/target/auto/learn_from tuple",
        )
    if not request.auto:
        return consent.nonce
    if not consent.user_selected:
        refuse(
            CONSENT_NOT_FRESH,
            "auto value is an inherited default, not a fresh user selection",
        )
    if ledger is None:
        if not acknowledged:
            refuse(
                CONSENT_NOT_FRESH,
                "a fresh selection must be presented from the consent ledger",
            )
        return consent.nonce
    if not ledger.issued(consent):
        refuse(CONSENT_NOT_FRESH, "selection was not issued by this ledger")
    if acknowledged:
        return consent.nonce
    if ledger.spent(consent):
        refuse(CONSENT_NOT_FRESH, "selection was already spent by a request")
    if not ledger.checked:
        refuse(
            CONSENT_NOT_FRESH,
            "checkbox already reset after an earlier request",
        )
    return consent.nonce


def verify(
    payload,
    *,
    epoch: int,
    consent=None,
    trials=(),
    ledger=None,
    known_epochs=None,
) -> Verdict:
    """Verify one consent presentation bound to the exact trial request.

    Pure: no state is written, no request is sent, nothing is activated. The
    verdict reports the presented proposal (``proposed_auto``), the disposition
    of the presentation, the explicitly observed status when the caller
    supplied the trial row, and an activation value that is never inferred.
    """
    request = payload if isinstance(payload, RequestPayload) else parse_payload(payload)
    if not _known_epoch(epoch):
        refuse(EPOCH_UNKNOWN, "epoch must be a non-negative integer")
    if known_epochs is not None and epoch not in set(known_epochs):
        refuse(EPOCH_UNKNOWN, "epoch is not a known epoch")

    rows = [_trial(item) for item in trials]
    matches = [row for row in rows if row.id == request.id]
    if len(matches) > 1:
        refuse(INPUT_INVALID, "observed state carries the trial id twice")
    row = matches[0] if matches else None
    acknowledged = row is not None
    if acknowledged and idempotency_tuple(request, epoch) != (
        row.epoch,
        row.target,
        row.auto,
        row.learn_from,
    ):
        refuse(
            CONFLICTING_TRIAL,
            "id already attributed to another epoch/target/auto/learn_from tuple",
        )

    nonce = _bind_consent(request, epoch, consent, ledger, acknowledged)

    if acknowledged:
        disposition = VERIFIED_IDEMPOTENT_ACK
    elif request.auto:
        disposition = VERIFIED_NEW_TRIAL
    else:
        disposition = VERIFIED_MANUAL_ONLY
    observed = row.status if row is not None else None
    activation = (
        ACTIVATION_OBSERVED_LIVE
        if row is not None and row.status == LIVE
        else ACTIVATION_NOT_OBSERVED
    )
    return Verdict(
        schema=SCHEMA,
        epoch=epoch,
        id=request.id,
        target=request.target,
        learn_from=request.learn_from,
        proposed_auto=request.auto,
        consent_nonce=nonce,
        disposition=disposition,
        observed_status=observed,
        activation=activation,
    )


def claim_publication(verdict: Verdict) -> Optional[str]:
    """Return the observed live status, or refuse: publication is never inferred."""
    if not isinstance(verdict, Verdict):
        refuse(INPUT_INVALID, "verdict must be a Verdict")
    if verdict.activation != ACTIVATION_OBSERVED_LIVE:
        refuse(
            PUBLICATION_NOT_OBSERVED,
            "observed status is %r, a proposed auto selection is not a publication"
            % (verdict.observed_status,),
        )
    return verdict.observed_status
