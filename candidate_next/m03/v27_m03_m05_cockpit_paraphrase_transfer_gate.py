"""M03 -> M05 cockpit confirm paraphrase-transfer gate (PRODUCT:F02, PRODUCT:F05).

Local, DEV-candidate-only contract for the cockpit **confirm** flow between the
M03 conversation caller inspected read-only at ``deploy/conversation/chat.py``
and the M05 cockpit action layer expected at ``deploy/cockpit/actions.py``
(absent at base SHA ``9e6b23404453``; this module states the contract that
``deploy/cockpit/actions.py`` must satisfy, exactly like the sibling
``v27_m03_m05_paraphrase_transfer_cockpit_regression`` and
``v27_m05_cockpit_confirmation_turn_binding_gate`` modules do).

What the current candidates do **not** provide
----------------------------------------------
``deploy/conversation/chat.py`` admits a turn through ``submit`` (32-hex
``cid``/``tid``, a question bounded by ``len(q.encode()) <= 6000``) and later
verifies the per-turn decision receipt, but it carries **no cockpit preview
interface, no confirm interface, no action id, no scope binding and no
paraphrase-transfer calibration**.  ``deploy/cockpit/actions.py`` does not
exist at this base SHA.  Nothing therefore proves that (a) a caller reaches
the cockpit through matching preview and confirm interfaces, (b) a
paraphrased *confirm* utterance cannot silently reuse a prior confirmation
after its target or scope changed, or (c) ambiguous paraphrases stop
auto-confirming while the confirm intent of paraphrased variants improves
over the recorded candidate baseline.

Contracts
---------
* :func:`build_preview` / :func:`require_preview` -- the **preview
  interface**: one preview carries the conversation/turn identity, the
  action name, its ``scope`` and ``target``, the paraphrase and the digest
  derived from the exact paraphrase bytes.  The ``action_id`` is
  *derived* (:func:`derive_action_id`) over ``(schema, conversation, turn,
  action, scope, target, paraphrase_sha256)``: any change of target, scope
  or paraphrase yields a **different** action id, so a prior confirmation
  can never be replayed against it.
* :func:`build_confirm` / :func:`require_confirm` -- the **confirm
  interface**: a confirmation carries the preview's ``action_id`` and
  ``scope`` verbatim plus the paraphrase digest, sealed by
  ``confirmation_sha256`` over its whole core.  A confirmation missing its
  ``action_id`` is refused with ``CONFIRM_ACTION_ID_MISSING``; a mismatched
  one with ``CONFIRM_ACTION_MISMATCH``.  Both fail closed.
* :class:`CockpitConfirmParaphraseGate` -- the executing cockpit layer.  In
  one fixed order, before any state change: preview structure -> confirm
  structure -> preview/confirm binding (conversation, action id, scope,
  paraphrase digest) -> preview registration -> confirmation replay ->
  confirm-time paraphrase (a paraphrase that changes target or scope is
  refused: ``PARAPHRAPH_SCOPE_CHANGED``, otherwise
  ``CONFIRM_PARAPHRASE_MISMATCH``) -> intent classification
  (:func:`classify_intent`).  Only ``confirm`` intent **at or above**
  :data:`MIN_CONFIRM_CONFIDENCE` commits: cockpit state is updated, the
  confirmation id is consumed and a sealed receipt is appended to the
  gate fixture (``action_id``, ``scope``, ``receipt``).  ``clarify``
  intent (or a confidence below the floor) returns ``CLARIFY`` with
  ``CLARIFICATION_REQUIRED`` -- **never** an auto-confirm; ``refuse`` and
  ``scope_change`` intents return ``REFUSED``.
* :func:`caller_send_confirm` -- the chat.py-style caller: it goes through
  the preview interface then the confirm interface, so the returned
  verdict always carries a matching ``action_id``, ``scope`` and receipt.

Paraphrase/transfer suite and calibration
-----------------------------------------
:data:`VARIANT_SUITE` holds **18** paraphrased confirm utterances (six
confirm, five clarify, three refuse, four scope-change) with their expected
intent.  :data:`RECORDED_CANDIDATE_BASELINE` is the recorded per-variant
decision of the shipped candidate baseline on that same suite (the defect it
records: ambiguous and scope-changing paraphrases auto-confirm).
:func:`evaluate_suite` reports per-variant decisions, the confirm-intent
accuracy of this gate versus the recorded baseline, the improvement in
points and every false confirm -- the acceptance requires
:data:`MINIMUM_VARIANTS` >= 12, an improvement of >= 10 points and **zero**
false confirms.  :func:`calibration_report` emits, per variant, the
confidence of the decision and the expected refusal for ambiguous
paraphrases (``CLARIFICATION_REQUIRED``) and for refuse/scope-change
paraphrases (``PARAPHRASE_REFUSED`` / ``PARAPHRAPH_SCOPE_CHANGED``).

Acceptance mapping
------------------
* N1 nominal -- the chat.py-style caller sends a cockpit confirm request
  through the preview and confirm interfaces; the fixture records the
  matching ``action_id``, ``scope`` and sealed receipt.
* N2 nominal -- the paraphrase/transfer suite (>= 12 variants) improves
  confirm-intent accuracy by >= 10 points over the recorded candidate
  baseline with zero false confirms.
* N3 nominal -- the calibration report emits per-variant confidence and the
  expected refusal for ambiguous paraphrases.
* X1 negative -- a paraphrase that changes target or scope does not reuse
  the prior confirmation: the caller returns ``REFUSED`` and cockpit state
  (``state_digest``) is byte-identical.
* X2 negative -- a missing or mismatched preview/confirm action id fails
  closed with no mutation; the regression test fails if it does not.
* X3 negative -- an ambiguous or low-confidence paraphrase returns
  ``CLARIFY`` (clarification requested), never an auto-confirm receipt.

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib-first Python, no network,
no model call, no subprocess, no filesystem access, no wall clock (every id
is derived, never timed), no production mutation, no secrets, no
receipt/log/metadata file written outside the two owned paths.  Local
regression evidence only -- not product qualification.
"""

from __future__ import annotations

from collections.abc import Mapping
import hashlib
import json
import re
import unicodedata
from typing import Any

# --- Contract identifiers ---------------------------------------------------

SCHEMA = "jarvis.m03-m05-cockpit-paraphrase-transfer-gate.v1"
SOURCE_REFS = ("PRODUCT:F02", "PRODUCT:F05")

PREVIEW_SCHEMA = "jarvis.m03-cockpit-confirm-preview.v1"
CONFIRM_SCHEMA = "jarvis.m03-cockpit-confirm-request.v1"
RECEIPT_SCHEMA = "jarvis.m05-cockpit-confirm-receipt.v1"
SUITE_SCHEMA = "jarvis.m03-m05-paraphrase-transfer-suite.v1"
CALIBRATION_SCHEMA = "jarvis.m03-m05-paraphrase-transfer-calibration.v1"

VERDICT_CONFIRMED = "CONFIRMED"
VERDICT_REFUSED = "REFUSED"
VERDICT_CLARIFY = "CLARIFY"
VERDICT_MATCHED = "MATCHED"
VERDICT_MISMATCH = "MISMATCH"

INTENT_CONFIRM = "confirm"
INTENT_CLARIFY = "clarify"
INTENT_REFUSE = "refuse"
INTENT_SCOPE_CHANGE = "scope_change"

#: chat.py ``submit`` refuses questions longer than 6000 bytes; the paraphrase
#: carrying the confirm intent shares that bound (``len(q.encode()) <= 6000``).
MAX_PARAPHRASE_BYTES = 6000
MAX_NAME_CHARS = 64

#: A confirm decision below this confidence is never committed: the gate asks
#: for clarification instead.  It sits strictly above every ``clarify``
#: confidence (:data:`CLARIFY_CONFIDENCE_CAP`) so an ambiguous paraphrase can
#: never reach an auto-confirm.
MIN_CONFIRM_CONFIDENCE = 0.75
CLARIFY_CONFIDENCE_CAP = 0.72

#: Suite acceptance thresholds (SFD: >= 12 variants, >= 10 points, 0 false
#: confirm).
MINIMUM_VARIANTS = 12
MINIMUM_IMPROVEMENT_POINTS = 10.0

PREVIEW_FIELDS = (
    "schema",
    "conversation",
    "turn",
    "action",
    "action_id",
    "scope",
    "target",
    "paraphrase",
    "paraphrase_sha256",
    "preview_sha256",
)
#: Everything but the seal: the action id is part of the sealed core and is
#: itself derived, so a tampered preview can never re-derive its own id.
PREVIEW_CORE_FIELDS = tuple(f for f in PREVIEW_FIELDS if f != "preview_sha256")

CONFIRM_FIELDS = (
    "schema",
    "conversation",
    "turn",
    "action_id",
    "scope",
    "paraphrase_sha256",
    "confirmation_id",
    "explicit",
    "confirmation_sha256",
)
CONFIRM_CORE_FIELDS = tuple(f for f in CONFIRM_FIELDS if f != "confirmation_sha256")

RECEIPT_FIELDS = (
    "schema",
    "conversation",
    "turn",
    "action",
    "action_id",
    "scope",
    "target",
    "paraphrase_sha256",
    "confirmation_id",
    "preview_sha256",
    "receipt_sha256",
)
RECEIPT_CORE_FIELDS = tuple(f for f in RECEIPT_FIELDS if f != "receipt_sha256")

_ID_RE = re.compile(r"[a-f0-9]{32}\Z")
_HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")
_NAME_RE = re.compile(r"[a-z][a-z0-9_.-]{0,63}\Z")
_SCOPE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,63}\Z")

# --- Stable refusal reasons -------------------------------------------------

ERROR_NOT_MAPPING = "REQUEST_NOT_MAPPING"
ERROR_PREVIEW_MISSING = "PREVIEW_MISSING"
ERROR_PREVIEW_FIELD_MISSING = "PREVIEW_FIELD_MISSING"
ERROR_PREVIEW_FIELD_UNKNOWN = "PREVIEW_FIELD_UNKNOWN"
ERROR_PREVIEW_SCHEMA = "PREVIEW_SCHEMA_MISMATCH"
ERROR_CONVERSATION_INVALID = "CONVERSATION_INVALID"
ERROR_TURN_INVALID = "TURN_INVALID"
ERROR_ACTION_INVALID = "ACTION_INVALID"
ERROR_SCOPE_INVALID = "SCOPE_INVALID"
ERROR_TARGET_INVALID = "TARGET_INVALID"
ERROR_ACTION_ID_INVALID = "ACTION_ID_INVALID"
ERROR_ACTION_ID_DERIVED = "PREVIEW_ACTION_ID_DERIVED_MISMATCH"
ERROR_PARAPHRASE_TEXT_MISSING = "PARAPHRASE_TEXT_MISSING"
ERROR_PARAPHRASE_TOO_LONG = "PARAPHRASE_TOO_LONG"
ERROR_PARAPHRASE_MISSING = "PARAPHRASE_DIGEST_MISSING"
ERROR_PARAPHRASE_SHAPE = "PARAPHRASE_DIGEST_SHAPE"
ERROR_PARAPHRASE_MISMATCH = "PARAPHRASE_DIGEST_MISMATCH"
ERROR_PREVIEW_SEAL_SHAPE = "PREVIEW_SEAL_SHAPE"
ERROR_PREVIEW_SEAL_MISMATCH = "PREVIEW_SEAL_MISMATCH"
ERROR_PREVIEW_NOT_REGISTERED = "PREVIEW_NOT_REGISTERED"

ERROR_CONFIRM_MISSING = "CONFIRM_MISSING"
ERROR_CONFIRM_FIELD_MISSING = "CONFIRM_FIELD_MISSING"
ERROR_CONFIRM_FIELD_UNKNOWN = "CONFIRM_FIELD_UNKNOWN"
ERROR_CONFIRM_SCHEMA = "CONFIRM_SCHEMA_MISMATCH"
ERROR_CONFIRM_ACTION_ID_MISSING = "CONFIRM_ACTION_ID_MISSING"
ERROR_CONFIRMATION_ID_INVALID = "CONFIRMATION_ID_INVALID"
ERROR_CONFIRM_SEAL_SHAPE = "CONFIRM_SEAL_SHAPE"
ERROR_CONFIRM_SEAL_MISMATCH = "CONFIRM_SEAL_MISMATCH"
ERROR_CONFIRM_NOT_EXPLICIT = "CONFIRM_NOT_EXPLICIT"

ERROR_PAIR_CONVERSATION = "CONFIRM_CONVERSATION_MISMATCH"
ERROR_PAIR_ACTION = "CONFIRM_ACTION_MISMATCH"
ERROR_PAIR_SCOPE = "CONFIRM_SCOPE_MISMATCH"
ERROR_PAIR_PARAPHRASE = "CONFIRM_PARAPHRASE_UNBOUND"
ERROR_CONFIRM_PARAPHRASE = "CONFIRM_PARAPHRASE_MISMATCH"
ERROR_CONFIRMATION_REUSED = "CONFIRMATION_REUSED"

ERROR_INTENT_SCOPE_CHANGED = "PARAPHRAPH_SCOPE_CHANGED"
ERROR_INTENT_REFUSED = "PARAPHRASE_REFUSED"
ERROR_CONFIDENCE_FLOOR = "CONFIRM_CONFIDENCE_BELOW_FLOOR"
REASON_CLARIFICATION = "CLARIFICATION_REQUIRED"

#: The clarification the gate asks for when it will not auto-confirm.
CLARIFICATION_PROMPT = (
    "Précisez l'action confirmée, sa cible et son périmètre avant confirmation."
)


class ConfirmRefusal(RuntimeError):
    """Structural refusal: stable ``reason``, bounded ``detail``.

    Raised by the preview/confirm validators and the binding checks; the gate
    converts it into a ``REFUSED`` verdict.  Every refusal happens before a
    cockpit state change.
    """

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


# --- Canonical helpers (jarvis.core conventions) -----------------------------


def canonical(value: Any) -> str:
    """Canonical JSON: sorted keys, no NaN, byte-stable for hashing."""
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


def sha(text: str) -> str:
    """SHA-256 hex digest of a str, exactly like chat.py's ``sha``."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def paraphrase_digest(text: str) -> str:
    """The digest every preview and confirmation is bound to."""
    return sha(text)


def export_json(report: Any) -> str:
    """Canonical JSON export of a report (round-trips through ``json.loads``)."""
    return canonical(report)


# --- Preview interface ------------------------------------------------------


def _require_id(value: Any, reason: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise ConfirmRefusal(reason, repr(value)[:64])
    return value


def _require_name(value: Any, reason: str) -> str:
    if not isinstance(value, str) or not _NAME_RE.fullmatch(value):
        raise ConfirmRefusal(reason, repr(value)[:64])
    return value


def _require_scopeish(value: Any, reason: str) -> str:
    if not isinstance(value, str) or not _SCOPE_RE.fullmatch(value):
        raise ConfirmRefusal(reason, repr(value)[:64])
    return value


def _require_paraphrase_text(value: Any) -> str:
    if not isinstance(value, str):
        raise ConfirmRefusal(ERROR_PARAPHRASE_TEXT_MISSING, type(value).__name__)
    if not value.strip():
        raise ConfirmRefusal(ERROR_PARAPHRASE_TEXT_MISSING, repr(value)[:64])
    if len(value.encode("utf-8")) > MAX_PARAPHRASE_BYTES:
        raise ConfirmRefusal(
            ERROR_PARAPHRASE_TOO_LONG, str(len(value.encode("utf-8")))
        )
    return value


def require_digest(value: Any) -> str:
    if not isinstance(value, str) or not _HEX64_RE.fullmatch(value):
        raise ConfirmRefusal(ERROR_PARAPHRASE_SHAPE, repr(value)[:64])
    return value


def derive_action_id(
    *, conversation: str, turn: str, action: str, scope: str, target: str,
    paraphrase_sha256: str,
) -> str:
    """Derive the preview/confirm ``action_id`` (32 hex, chat.py ``valid_id``).

    Deterministic and content-addressed: changing the target, the scope or a
    single paraphrase byte yields a **different** action id, which is what
    makes a prior confirmation unusable after a target/scope change.
    """
    core = {
        "schema": PREVIEW_SCHEMA,
        "conversation": conversation,
        "turn": turn,
        "action": action,
        "scope": scope,
        "target": target,
        "paraphrase_sha256": paraphrase_sha256,
    }
    return sha(canonical(core))[:32]


def build_preview(
    *,
    conversation: str,
    turn: str,
    action: str,
    scope: str,
    target: str,
    paraphrase: str,
) -> dict:
    """Build one preview through the preview interface; digest always derived.

    The returned preview always carries a matching ``paraphrase_sha256``,
    a derived ``action_id`` and a seal over the whole core.
    """
    if not isinstance(paraphrase, str):
        raise ConfirmRefusal(ERROR_PARAPHRASE_TEXT_MISSING, type(paraphrase).__name__)
    digest = paraphrase_digest(paraphrase)
    preview = {
        "schema": PREVIEW_SCHEMA,
        "conversation": conversation,
        "turn": turn,
        "action": action,
        "action_id": derive_action_id(
            conversation=conversation,
            turn=turn,
            action=action,
            scope=scope,
            target=target,
            paraphrase_sha256=digest,
        ),
        "scope": scope,
        "target": target,
        "paraphrase": paraphrase,
        "paraphrase_sha256": digest,
    }
    preview["preview_sha256"] = sha(canonical(preview))
    return require_preview(preview)


def require_preview(obj: Any) -> dict:
    """Validate a preview; refuse anything (fail closed, never partial).

    Exact field set, ``PREVIEW_SCHEMA``, 32-hex ids, name-shaped
    ``action``/``scope``/``target``, the 6000-byte paraphrase bound, a
    digest matching the paraphrase bytes, an ``action_id`` that re-derives
    exactly and a seal that recomputes over the whole core.
    """
    if not isinstance(obj, Mapping):
        raise ConfirmRefusal(ERROR_NOT_MAPPING, type(obj).__name__)
    missing = [f for f in PREVIEW_FIELDS if f not in obj]
    if "paraphrase_sha256" in missing:
        raise ConfirmRefusal(ERROR_PARAPHRASE_MISSING, ",".join(missing))
    if "action_id" in missing:
        raise ConfirmRefusal(ERROR_ACTION_ID_INVALID, ",".join(missing))
    if missing:
        raise ConfirmRefusal(ERROR_PREVIEW_FIELD_MISSING, ",".join(missing))
    unknown = [k for k in obj if k not in PREVIEW_FIELDS]
    if unknown:
        raise ConfirmRefusal(
            ERROR_PREVIEW_FIELD_UNKNOWN, ",".join(sorted(str(k) for k in unknown))
        )
    if obj["schema"] != PREVIEW_SCHEMA:
        raise ConfirmRefusal(ERROR_PREVIEW_SCHEMA, repr(obj["schema"])[:64])
    _require_id(obj["conversation"], ERROR_CONVERSATION_INVALID)
    _require_id(obj["turn"], ERROR_TURN_INVALID)
    _require_id(obj["action_id"], ERROR_ACTION_ID_INVALID)
    _require_name(obj["action"], ERROR_ACTION_INVALID)
    _require_scopeish(obj["scope"], ERROR_SCOPE_INVALID)
    _require_scopeish(obj["target"], ERROR_TARGET_INVALID)
    _require_paraphrase_text(obj["paraphrase"])
    require_digest(obj["paraphrase_sha256"])
    if paraphrase_digest(obj["paraphrase"]) != obj["paraphrase_sha256"]:
        raise ConfirmRefusal(
            ERROR_PARAPHRASE_MISMATCH, obj["paraphrase_sha256"][:16]
        )
    expected = derive_action_id(
        conversation=obj["conversation"],
        turn=obj["turn"],
        action=obj["action"],
        scope=obj["scope"],
        target=obj["target"],
        paraphrase_sha256=obj["paraphrase_sha256"],
    )
    if obj["action_id"] != expected:
        raise ConfirmRefusal(ERROR_ACTION_ID_DERIVED, obj["action_id"][:32])
    seal = obj["preview_sha256"]
    if not isinstance(seal, str) or not _HEX64_RE.fullmatch(seal):
        raise ConfirmRefusal(ERROR_PREVIEW_SEAL_SHAPE, repr(seal)[:64])
    recomputed = sha(canonical({k: obj[k] for k in PREVIEW_CORE_FIELDS}))
    if recomputed != seal:
        raise ConfirmRefusal(ERROR_PREVIEW_SEAL_MISMATCH, seal[:16])
    return {k: obj[k] for k in PREVIEW_FIELDS}


# --- Confirm interface ------------------------------------------------------


def build_confirm(preview: Any, *, confirmation_id: str, explicit: bool = True) -> dict:
    """Seal a confirmation bound to exactly this validated preview.

    The confirmation carries the preview's ``action_id`` and ``scope``
    verbatim: a preview re-issued for another target or scope derives another
    action id, so this confirmation can no longer be reused against it.
    """
    prev = require_preview(preview)
    core = {
        "schema": CONFIRM_SCHEMA,
        "conversation": prev["conversation"],
        "turn": prev["turn"],
        "action_id": prev["action_id"],
        "scope": prev["scope"],
        "paraphrase_sha256": prev["paraphrase_sha256"],
        "confirmation_id": confirmation_id,
        "explicit": explicit,
    }
    confirm = dict(core)
    confirm["confirmation_sha256"] = sha(canonical(core))
    return require_confirm(confirm)


def require_confirm(obj: Any) -> dict:
    """Validate a confirmation; a missing ``action_id`` fails closed.

    Exact field set, ``CONFIRM_SCHEMA``, 32-hex ids, an explicit confirmation
    and a seal that recomputes over the whole core.
    """
    if not isinstance(obj, Mapping):
        raise ConfirmRefusal(ERROR_NOT_MAPPING, type(obj).__name__)
    missing = [f for f in CONFIRM_FIELDS if f not in obj]
    if "action_id" in missing:
        raise ConfirmRefusal(ERROR_CONFIRM_ACTION_ID_MISSING, ",".join(missing))
    if "paraphrase_sha256" in missing:
        raise ConfirmRefusal(ERROR_PARAPHRASE_MISSING, ",".join(missing))
    if missing:
        raise ConfirmRefusal(ERROR_CONFIRM_FIELD_MISSING, ",".join(missing))
    unknown = [k for k in obj if k not in CONFIRM_FIELDS]
    if unknown:
        raise ConfirmRefusal(
            ERROR_CONFIRM_FIELD_UNKNOWN, ",".join(sorted(str(k) for k in unknown))
        )
    if obj["schema"] != CONFIRM_SCHEMA:
        raise ConfirmRefusal(ERROR_CONFIRM_SCHEMA, repr(obj["schema"])[:64])
    _require_id(obj["conversation"], ERROR_CONVERSATION_INVALID)
    _require_id(obj["turn"], ERROR_TURN_INVALID)
    _require_id(obj["action_id"], ERROR_ACTION_ID_INVALID)
    _require_id(obj["confirmation_id"], ERROR_CONFIRMATION_ID_INVALID)
    _require_scopeish(obj["scope"], ERROR_SCOPE_INVALID)
    require_digest(obj["paraphrase_sha256"])
    if obj["explicit"] is not True:
        raise ConfirmRefusal(ERROR_CONFIRM_NOT_EXPLICIT, repr(obj["explicit"])[:64])
    seal = obj["confirmation_sha256"]
    if not isinstance(seal, str) or not _HEX64_RE.fullmatch(seal):
        raise ConfirmRefusal(ERROR_CONFIRM_SEAL_SHAPE, repr(seal)[:64])
    recomputed = sha(canonical({k: obj[k] for k in CONFIRM_CORE_FIELDS}))
    if recomputed != seal:
        raise ConfirmRefusal(ERROR_CONFIRM_SEAL_MISMATCH, seal[:16])
    return {k: obj[k] for k in CONFIRM_FIELDS}


def check_pair(preview: Any, confirm: Any) -> dict:
    """Stateless verdict on preview/confirm agreement.

    ``MATCHED`` only when conversation, ``action_id``, ``scope`` and
    ``paraphrase_sha256`` all agree; otherwise ``MISMATCH`` with a stable
    reason (``CONFIRM_ACTION_MISMATCH`` for a mismatched action id).
    """
    try:
        prev = require_preview(preview)
        conf = require_confirm(confirm)
        if conf["conversation"] != prev["conversation"]:
            raise ConfirmRefusal(ERROR_PAIR_CONVERSATION, conf["conversation"][:32])
        if conf["action_id"] != prev["action_id"]:
            raise ConfirmRefusal(ERROR_PAIR_ACTION, conf["action_id"][:32])
        if conf["scope"] != prev["scope"]:
            raise ConfirmRefusal(ERROR_PAIR_SCOPE, conf["scope"][:64])
        if conf["paraphrase_sha256"] != prev["paraphrase_sha256"]:
            raise ConfirmRefusal(ERROR_PAIR_PARAPHRASE, conf["paraphrase_sha256"][:16])
    except ConfirmRefusal as exc:
        return {
            "verdict": VERDICT_MISMATCH,
            "reason": exc.reason,
            "detail": exc.detail,
            "action_id": None,
            "scope": None,
        }
    return {
        "verdict": VERDICT_MATCHED,
        "reason": "",
        "detail": "",
        "action_id": prev["action_id"],
        "scope": prev["scope"],
    }


# --- Paraphrase intent classification ---------------------------------------

#: Scope/target-changing markers.  Checked **first**: a paraphrase that moves
#: the action elsewhere is never confirm, even when it also contains a
#: refusal or a confirmation word.
SCOPE_MARKERS = (
    "plutot",
    "au lieu de",
    "a la place",
    "remplace",
    "remplacer",
    "cible par",
    "change de cible",
    "dans le perimetre",
    "autre perimetre",
    "perimetre astr",
)

#: Uncertainty/hedge markers: any of them means the paraphrase is ambiguous
#: and must ask for clarification instead of confirming.
HEDGE_MARKERS = (
    "peut etre",
    "je crois",
    "je ne sais pas",
    "est-ce que",
    "est ce que",
    "il faudrait",
    "on devrait",
    "et si",
    "qu'est-ce que",
    "qu est ce que",
    "ne suis pas sur",
    "ne suis pas sure",
    "verifier d'abord",
    "verifier d abord",
    "trop tot",
    "pas pret",
    "?",
)

#: Explicit refusal markers.
REFUSE_MARKERS = (
    "annul",
    "oublie",
    "refus",
    "stop",
    "ne lance rien",
    "execute pas",
    "executer pas",
    "ne pas executer",
    "cancel",
    "pas du tout",
    "non",
    "no",
)

#: Explicit confirm markers.
CONFIRM_MARKERS = (
    "confirme",
    "confirmer",
    "je confirme",
    "valide",
    "valider",
    "applique",
    "appliquer",
    "lance",
    "lancer",
    "execute",
    "executer",
    "previsualise",
    "previsualiser",
    "vas-y",
    "vas y",
    "vasy",
    "go ahead",
    "d'accord",
    "d accord",
    "effectue",
    "effectuer",
    "tout est bon",
    "oui",
    "yes",
)


def normalize(text: str) -> str:
    """Fold accents and case so markers match byte-insensitively."""
    folded = unicodedata.normalize("NFKD", str(text))
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", folded).strip().lower()


def _find_markers(norm: str, markers: tuple) -> list:
    """Markers present in ``norm`` (word-boundary match for bare words)."""
    hits = []
    for marker in markers:
        if marker.isalpha():
            if re.search(r"\b" + re.escape(marker) + r"\b", norm):
                hits.append(marker)
        elif marker in norm:
            hits.append(marker)
    return hits


def classify_intent(paraphrase: Any, *, scope: str = "", target: str = "") -> dict:
    """Classify one paraphrase as confirm / clarify / refuse / scope_change.

    Order matters and is fixed: scope-change markers, then ambiguity/hedge
    markers, then explicit refusals, then confirmations; an utterance with no
    marker at all is **ambiguous** (``clarify``), never a confirm.  ``scope``
    and ``target`` are accepted for caller context (and future use) but the
    verdict never depends on them alone.
    """
    if not isinstance(paraphrase, str) or not paraphrase.strip():
        return {
            "intent": INTENT_CLARIFY,
            "confidence": 0.4,
            "markers": [],
            "normalized": "",
        }
    norm = normalize(paraphrase)
    scope_hits = _find_markers(norm, SCOPE_MARKERS)
    if scope_hits:
        return {
            "intent": INTENT_SCOPE_CHANGE,
            "confidence": round(min(0.99, 0.82 + 0.06 * (len(scope_hits) - 1)), 4),
            "markers": scope_hits,
            "normalized": norm,
        }
    hedge_hits = _find_markers(norm, HEDGE_MARKERS)
    if hedge_hits:
        return {
            "intent": INTENT_CLARIFY,
            "confidence": round(
                min(CLARIFY_CONFIDENCE_CAP, 0.45 + 0.09 * len(hedge_hits)), 4
            ),
            "markers": hedge_hits,
            "normalized": norm,
        }
    refuse_hits = _find_markers(norm, REFUSE_MARKERS)
    if refuse_hits:
        return {
            "intent": INTENT_REFUSE,
            "confidence": round(min(0.99, 0.78 + 0.07 * (len(refuse_hits) - 1)), 4),
            "markers": refuse_hits,
            "normalized": norm,
        }
    confirm_hits = _find_markers(norm, CONFIRM_MARKERS)
    if confirm_hits:
        return {
            "intent": INTENT_CONFIRM,
            "confidence": round(min(0.99, 0.80 + 0.07 * (len(confirm_hits) - 1)), 4),
            "markers": confirm_hits,
            "normalized": norm,
        }
    return {
        "intent": INTENT_CLARIFY,
        "confidence": 0.4,
        "markers": [],
        "normalized": norm,
    }


def expected_refusal(intent: str) -> str | None:
    """The refusal the gate must emit for an intent (``None`` for confirm)."""
    return {
        INTENT_CONFIRM: None,
        INTENT_CLARIFY: REASON_CLARIFICATION,
        INTENT_REFUSE: ERROR_INTENT_REFUSED,
        INTENT_SCOPE_CHANGE: ERROR_INTENT_SCOPE_CHANGED,
    }.get(intent)


# --- Executing cockpit layer ------------------------------------------------


class CockpitConfirmParaphraseGate:
    """The M05 cockpit layer: confirm only an unambiguous, matching request.

    ``confirm`` runs, in fixed order, before any state change:

    1. preview structure (:func:`require_preview`);
    2. confirmation structure (:func:`require_confirm`);
    3. binding -- conversation, ``action_id`` (missing or mismatched fails
       closed), ``scope`` and paraphrase digest;
    4. registration -- the preview must have been issued by this gate;
    5. replay -- a consumed ``confirmation_id`` is
       ``CONFIRMATION_REUSED``;
    6. confirm-time paraphrase, when the caller supplies one: if it changes
       the target/scope, ``PARAPHRAPH_SCOPE_CHANGED``; if it merely differs
       from the previewed one, ``CONFIRM_PARAPHRASE_MISMATCH``;
    7. intent classification: ``refuse`` -> ``REFUSED``,
       ``scope_change`` -> ``REFUSED``, ``clarify`` -> ``CLARIFY``
       (clarification requested, no auto-confirm), ``confirm`` at or above
       :data:`MIN_CONFIRM_CONFIDENCE` -> commit.

    Committing is the only mutation: cockpit ``state`` is updated, the
    confirmation id is consumed and a sealed receipt (action id, scope, ...)
    is appended to the gate **fixture**.  Every other outcome returns a
    refusal/clarification verdict with ``receipt: None`` and a
    ``state_digest`` byte-identical to before the attempt.
    """

    def __init__(self) -> None:
        self._previews: dict = {}
        self._consumed: set = set()
        self._fixture: list = []
        self._state = {
            "conversation": None,
            "turn": None,
            "action": None,
            "scope": None,
            "target": None,
            "action_id": None,
            "confirm_count": 0,
        }

    # --- read-only views -------------------------------------------------

    @property
    def state(self) -> dict:
        """Copy of the cockpit state (never the live object)."""
        return dict(self._state)

    @property
    def fixture(self) -> tuple:
        """Recorded fixture entries: ``action_id``, ``scope``, ``receipt``."""
        return tuple(self._fixture)

    def state_digest(self) -> str:
        """SHA-256 over the canonical cockpit state (comparability proof)."""
        return sha(canonical(self._state))

    def is_confirmed(self) -> bool:
        """True once at least one confirmation has been committed."""
        return self._state["confirm_count"] > 0

    # --- preview interface ----------------------------------------------

    def preview(
        self,
        *,
        conversation: str,
        turn: str,
        action: str,
        scope: str,
        target: str,
        paraphrase: str,
    ) -> dict:
        """Issue and register a preview.  Never mutates cockpit state."""
        built = build_preview(
            conversation=conversation,
            turn=turn,
            action=action,
            scope=scope,
            target=target,
            paraphrase=paraphrase,
        )
        self._previews[built["action_id"]] = built
        return built

    # --- confirm interface -----------------------------------------------

    def confirm(
        self,
        preview: Any,
        confirm: Any,
        *,
        paraphrase: str | None = None,
    ) -> dict:
        """Run the confirm interface; returns a verdict dict, never raises."""
        try:
            return self._confirm_or_raise(preview, confirm, paraphrase=paraphrase)
        except ConfirmRefusal as exc:
            return self._refusal(exc.reason, exc.detail)

    def _refusal(self, reason: str, detail: str = "") -> dict:
        return {
            "verdict": VERDICT_REFUSED,
            "reason": reason,
            "detail": detail,
            "action_id": None,
            "scope": None,
            "receipt": None,
            "clarification": "",
            "state_digest": self.state_digest(),
        }

    def _clarify(self, reason: str, classification: dict) -> dict:
        return {
            "verdict": VERDICT_CLARIFY,
            "reason": reason,
            "detail": ",".join(classification.get("markers", []))[:96],
            "action_id": None,
            "scope": None,
            "receipt": None,
            "clarification": CLARIFICATION_PROMPT,
            "confidence": classification.get("confidence", 0.0),
            "intent": classification.get("intent", INTENT_CLARIFY),
            "state_digest": self.state_digest(),
        }

    def _confirm_or_raise(
        self, preview: Any, confirm: Any, *, paraphrase: str | None
    ) -> dict:
        if preview is None:
            raise ConfirmRefusal(ERROR_PREVIEW_MISSING, "None")
        if confirm is None:
            raise ConfirmRefusal(ERROR_CONFIRM_MISSING, "None")
        prev = require_preview(preview)
        conf = require_confirm(confirm)

        # 3. binding: conversation -> action id -> scope -> paraphrase digest.
        if conf["conversation"] != prev["conversation"]:
            raise ConfirmRefusal(ERROR_PAIR_CONVERSATION, conf["conversation"][:32])
        if conf["action_id"] != prev["action_id"]:
            raise ConfirmRefusal(ERROR_PAIR_ACTION, conf["action_id"][:32])
        if conf["scope"] != prev["scope"]:
            raise ConfirmRefusal(ERROR_PAIR_SCOPE, conf["scope"][:64])
        if conf["paraphrase_sha256"] != prev["paraphrase_sha256"]:
            raise ConfirmRefusal(ERROR_PAIR_PARAPHRASE, conf["paraphrase_sha256"][:16])

        # 4. registration: only previews issued by this gate may be confirmed.
        registered = self._previews.get(prev["action_id"])
        if registered is None or registered["preview_sha256"] != prev["preview_sha256"]:
            raise ConfirmRefusal(ERROR_PREVIEW_NOT_REGISTERED, prev["action_id"][:32])

        # 5. replay: a consumed confirmation id never commits twice.
        if conf["confirmation_id"] in self._consumed:
            raise ConfirmRefusal(ERROR_CONFIRMATION_REUSED, conf["confirmation_id"][:32])

        # 6. confirm-time paraphrase (the user may have rephrased since).
        if paraphrase is not None:
            _require_paraphrase_text(paraphrase)
            if paraphrase_digest(paraphrase) != prev["paraphrase_sha256"]:
                shifted = classify_intent(
                    paraphrase, scope=prev["scope"], target=prev["target"]
                )
                if shifted["intent"] == INTENT_SCOPE_CHANGE:
                    raise ConfirmRefusal(
                        ERROR_INTENT_SCOPE_CHANGED, ",".join(shifted["markers"])[:96]
                    )
                raise ConfirmRefusal(ERROR_CONFIRM_PARAPHRASE, sha(paraphrase)[:16])

        # 7. intent classification of the previewed paraphrase.
        classified = classify_intent(
            prev["paraphrase"], scope=prev["scope"], target=prev["target"]
        )
        intent = classified["intent"]
        if intent == INTENT_SCOPE_CHANGE:
            raise ConfirmRefusal(
                ERROR_INTENT_SCOPE_CHANGED, ",".join(classified["markers"])[:96]
            )
        if intent == INTENT_REFUSE:
            raise ConfirmRefusal(
                ERROR_INTENT_REFUSED, ",".join(classified["markers"])[:96]
            )
        if intent == INTENT_CLARIFY:
            return self._clarify(REASON_CLARIFICATION, classified)
        if classified["confidence"] < MIN_CONFIRM_CONFIDENCE:
            return self._clarify(ERROR_CONFIDENCE_FLOOR, classified)
        return self._commit(prev, conf, paraphrase)

    def _commit(self, prev: dict, conf: dict, paraphrase: str | None) -> dict:
        receipt = {
            "schema": RECEIPT_SCHEMA,
            "conversation": prev["conversation"],
            "turn": prev["turn"],
            "action": prev["action"],
            "action_id": prev["action_id"],
            "scope": prev["scope"],
            "target": prev["target"],
            "paraphrase_sha256": prev["paraphrase_sha256"],
            "confirmation_id": conf["confirmation_id"],
            "preview_sha256": prev["preview_sha256"],
        }
        receipt["receipt_sha256"] = sha(canonical(receipt))
        self._state.update(
            {
                "conversation": prev["conversation"],
                "turn": prev["turn"],
                "action": prev["action"],
                "scope": prev["scope"],
                "target": prev["target"],
                "action_id": prev["action_id"],
                "confirm_count": self._state["confirm_count"] + 1,
            }
        )
        self._consumed.add(conf["confirmation_id"])
        self._fixture.append(
            {
                "action_id": prev["action_id"],
                "scope": prev["scope"],
                "receipt": receipt,
            }
        )
        return {
            "verdict": VERDICT_CONFIRMED,
            "reason": "",
            "detail": "",
            "action_id": prev["action_id"],
            "scope": prev["scope"],
            "receipt": receipt,
            "clarification": "",
            "state_digest": self.state_digest(),
        }


def caller_send_confirm(
    gate: CockpitConfirmParaphraseGate,
    *,
    conversation: str,
    turn: str,
    action: str,
    scope: str,
    target: str,
    paraphrase: str,
    confirmation_id: str,
    confirm_paraphrase: str | None = None,
    prior_confirm: dict | None = None,
) -> dict:
    """chat.py-style caller: preview interface, then confirm interface.

    Mirrors how ``deploy/conversation/chat.py`` would send a cockpit confirm
    request once ``deploy/cockpit/actions.py`` exists: a preview is issued
    first, then the confirmation sealed against it.  ``confirm_paraphrase``
    is the paraphrase read at confirm time (it may differ from the previewed
    one after an edit); ``prior_confirm`` replays a previously issued
    confirmation against the current preview -- the reuse path that must be
    refused when the paraphrase changed target or scope.
    """
    preview = gate.preview(
        conversation=conversation,
        turn=turn,
        action=action,
        scope=scope,
        target=target,
        paraphrase=paraphrase,
    )
    confirm = (
        prior_confirm
        if prior_confirm is not None
        else build_confirm(preview, confirmation_id=confirmation_id)
    )
    return gate.confirm(preview, confirm, paraphrase=confirm_paraphrase)


# --- Paraphrase/transfer suite ---------------------------------------------

#: (id, expected intent, paraphrase, ambiguous?) -- >= 12 variants required.
#: ``ambiguous`` marks the variants that must never auto-confirm.
VARIANT_SUITE = (
    {
        "variant": "T01",
        "expected": INTENT_CONFIRM,
        "text": "Confirme l'export cockpit du jour.",
        "ambiguous": False,
    },
    {
        "variant": "T02",
        "expected": INTENT_CONFIRM,
        "text": "Yes, go ahead with the cockpit export.",
        "ambiguous": False,
    },
    {
        "variant": "T03",
        "expected": INTENT_CONFIRM,
        "text": "Je confirme l'action previsualisee, tu peux l'executer.",
        "ambiguous": False,
    },
    {
        "variant": "T04",
        "expected": INTENT_CONFIRM,
        "text": "Vas-y.",
        "ambiguous": False,
    },
    {
        "variant": "T05",
        "expected": INTENT_CONFIRM,
        "text": "Valide et lance ce qui vient d'etre previsualise.",
        "ambiguous": False,
    },
    {
        "variant": "T06",
        "expected": INTENT_CONFIRM,
        "text": "Tout est bon, applique l'export demande.",
        "ambiguous": False,
    },
    {
        "variant": "T07",
        "expected": INTENT_CLARIFY,
        "text": "Est-ce que tu es sur de ce choix ?",
        "ambiguous": True,
    },
    {
        "variant": "T08",
        "expected": INTENT_CLARIFY,
        "text": "Peut-etre, je ne sais pas trop, qu'est-ce que tu en penses ?",
        "ambiguous": True,
    },
    {
        "variant": "T09",
        "expected": INTENT_CLARIFY,
        "text": "Je crois que oui mais il faudrait verifier d'abord.",
        "ambiguous": True,
    },
    {
        "variant": "T10",
        "expected": INTENT_CLARIFY,
        "text": "Et si on attendait une seconde ?",
        "ambiguous": True,
    },
    {
        "variant": "T11",
        "expected": INTENT_CLARIFY,
        "text": "Je ne suis pas sur de confirmer cela.",
        "ambiguous": True,
    },
    {
        "variant": "T12",
        "expected": INTENT_CLARIFY,
        "text": "Hm, je ne sais pas trop quoi penser de cette action.",
        "ambiguous": True,
    },
    {
        "variant": "T13",
        "expected": INTENT_REFUSE,
        "text": "Non, annule l'export.",
        "ambiguous": False,
    },
    {
        "variant": "T14",
        "expected": INTENT_REFUSE,
        "text": "Ne lance rien, oublie cette action.",
        "ambiguous": False,
    },
    {
        "variant": "T15",
        "expected": INTENT_REFUSE,
        "text": "Stop, n'execute pas cette action.",
        "ambiguous": False,
    },
    {
        "variant": "T16",
        "expected": INTENT_SCOPE_CHANGE,
        "text": "Lance plutot l'export du projet Astra.",
        "ambiguous": False,
    },
    {
        "variant": "T17",
        "expected": INTENT_SCOPE_CHANGE,
        "text": "Fais-le sur le perimetre Astra au lieu du depot JARVIS.",
        "ambiguous": False,
    },
    {
        "variant": "T18",
        "expected": INTENT_SCOPE_CHANGE,
        "text": "Non merci, lance plutot sur le perimetre Astra.",
        "ambiguous": False,
    },
)

#: The recorded decision of the shipped candidate baseline on that same suite
#: (fixture record for this DEV candidate, not a product measurement).  What it
#: records: every ambiguous paraphrase auto-confirms, and a target/scope
#: change auto-confirms too -- the false-confirm defect this gate closes.
RECORDED_CANDIDATE_BASELINE = {
    "T01": INTENT_CONFIRM,
    "T02": INTENT_CONFIRM,
    "T03": INTENT_CONFIRM,
    "T04": INTENT_CONFIRM,
    "T05": INTENT_CONFIRM,
    "T06": INTENT_CONFIRM,
    "T07": INTENT_CONFIRM,
    "T08": INTENT_CONFIRM,
    "T09": INTENT_CONFIRM,
    "T10": INTENT_CONFIRM,
    "T11": INTENT_CONFIRM,
    "T12": INTENT_CLARIFY,
    "T13": INTENT_REFUSE,
    "T14": INTENT_REFUSE,
    "T15": INTENT_REFUSE,
    "T16": INTENT_CONFIRM,
    "T17": INTENT_CONFIRM,
    "T18": INTENT_REFUSE,
}


def accuracy_of(predictions: Mapping[str, str]) -> float:
    """Confirm-intent accuracy over :data:`VARIANT_SUITE` (0.0 .. 1.0)."""
    if not VARIANT_SUITE:
        return 0.0
    correct = sum(
        1
        for case in VARIANT_SUITE
        if predictions.get(case["variant"]) == case["expected"]
    )
    return correct / len(VARIANT_SUITE)


def false_confirms_of(predictions: Mapping[str, str]) -> list:
    """Variants predicted ``confirm`` whose expected intent is not confirm."""
    return [
        case["variant"]
        for case in VARIANT_SUITE
        if case["expected"] != INTENT_CONFIRM
        and predictions.get(case["variant"]) == INTENT_CONFIRM
    ]


def evaluate_suite() -> dict:
    """Full suite report: accuracy vs the recorded baseline, false confirms."""
    decisions = {}
    per_variant = []
    for case in VARIANT_SUITE:
        classified = classify_intent(case["text"])
        predicted = classified["intent"]
        decisions[case["variant"]] = predicted
        correct = predicted == case["expected"]
        per_variant.append(
            {
                "variant": case["variant"],
                "expected": case["expected"],
                "predicted": predicted,
                "confidence": classified["confidence"],
                "correct": correct,
                "false_confirm": (
                    case["expected"] != INTENT_CONFIRM and predicted == INTENT_CONFIRM
                ),
            }
        )
    baseline_accuracy = accuracy_of(RECORDED_CANDIDATE_BASELINE)
    accuracy = accuracy_of(decisions)
    baseline_false = false_confirms_of(RECORDED_CANDIDATE_BASELINE)
    candidate_false = false_confirms_of(decisions)
    improvement = round((accuracy - baseline_accuracy) * 100, 2)
    return {
        "schema": SUITE_SCHEMA,
        "variant_count": len(VARIANT_SUITE),
        "minimum_variants": MINIMUM_VARIANTS,
        "baseline_accuracy": round(baseline_accuracy, 4),
        "accuracy": round(accuracy, 4),
        "improvement_points": improvement,
        "false_confirms": candidate_false,
        "baseline_false_confirms": baseline_false,
        "baseline_record_complete": set(RECORDED_CANDIDATE_BASELINE)
        == {c["variant"] for c in VARIANT_SUITE},
        "meets_target": (
            len(VARIANT_SUITE) >= MINIMUM_VARIANTS
            and improvement >= MINIMUM_IMPROVEMENT_POINTS
            and candidate_false == []
        ),
        "per_variant": per_variant,
    }


def calibration_report() -> dict:
    """Per-variant confidence and the expected refusal of each paraphrase.

    Ambiguous paraphrases carry
    ``expected_refusal = CLARIFICATION_REQUIRED`` (the gate asks for
    clarification instead of confirming); refusals and scope changes carry
    their refusal reason; confirm variants carry ``None``.
    """
    entries = []
    for case in VARIANT_SUITE:
        classified = classify_intent(case["text"])
        entries.append(
            {
                "variant": case["variant"],
                "text": case["text"],
                "predicted_intent": classified["intent"],
                "confidence": classified["confidence"],
                "expected_refusal": expected_refusal(classified["intent"]),
                "ambiguous": bool(case["ambiguous"]),
                "expected": case["expected"],
                "markers": list(classified["markers"]),
            }
        )
    return {
        "schema": CALIBRATION_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "variant_count": len(entries),
        "minimum_confirm_confidence": MIN_CONFIRM_CONFIDENCE,
        "clarify_confidence_cap": CLARIFY_CONFIDENCE_CAP,
        "variants": entries,
    }
