"""M05 DEV · UI-independent capability consent read model (B80, DEV_CANDIDATE_ONLY).

Projects one supplied authority snapshot into one structured consent view. This
module never creates, renews, widens or executes authority: it separates an
authorized READ from a merely PROPOSED effect, reports device scope, expiry,
revocation and reason codes, reports per-target model/tool consent, and keeps
the microphone OFF unless a VERIFIED attestation is supplied (F22 stays PARK:
no real microphone, no permission edits, no listener, no visuals, no payload).

Authority is supplied by an authenticated producer; nothing here is a grant.
A view is bound to the authority epoch through a deterministic digest so a
surface can neutralize a stale view on back navigation ("back_navigation").
Distinct from the B57 profile batch and the B47 accessibility batch: no
profile rendering or accessibility fields are defined here.

Sources: PRODUCT:F20, PRODUCT:F21, PRODUCT:F23, PRODUCT:F15, INT:INT03.
Integration with the live server binding stays UNKNOWN (see batch receipt);
this module only reads the snapshot it is handed and returns plain data.
"""
from __future__ import annotations

from dataclasses import dataclass, fields, replace
import hashlib
import json
import re

SCHEMA_AUTHORITY = "jarvis.m05.consent_authority.v1"
SCHEMA_VIEW = "jarvis.m05.consent_view.v1"

# Static allowlist (SFD style): a route outside it is never silently treated
# as a read, an effect, or a permission. An authority grant naming such a
# route changes nothing: the projection answers ROUTE_UNSUPPORTED.
READ_ROUTES = frozenset({"conversation.read", "brief.read", "capability.read"})
EFFECT_ROUTES = frozenset({"work.propose", "priority.change", "tool.dispatch"})

# Displays (stable machine-readable codes; no visuals are implied).
READ_AUTHORIZED = "READ_AUTHORIZED"
READ_BLOCKED = "READ_BLOCKED"
EFFECT_AWAITING_APPROVAL = "EFFECT_PROPOSED_AWAITING_APPROVAL"
EFFECT_BLOCKED = "EFFECT_BLOCKED"
ROUTE_UNSUPPORTED = "ROUTE_UNSUPPORTED"
STALE_VIEW_NEUTRALIZED = "STALE_VIEW_NEUTRALIZED"

# Reason codes (blocking or state-changing facts only; () means nominal).
REASON_ROUTE_UNSUPPORTED = "ROUTE_UNSUPPORTED"
REASON_NO_GRANT = "NO_GRANT"
REASON_DEVICE_OUT_OF_SCOPE = "DEVICE_OUT_OF_SCOPE"
REASON_GRANT_REVOKED = "GRANT_REVOKED"
REASON_GRANT_EXPIRED = "GRANT_EXPIRED"
REASON_PROOF_UNKNOWN = "PROOF_UNKNOWN"
REASON_PROOF_FAILED = "PROOF_FAILED"
REASON_MODEL_CONSENT_MISSING = "MODEL_CONSENT_MISSING"
REASON_MODEL_CONSENT_DENIED = "MODEL_CONSENT_DENIED"
REASON_MODEL_CONSENT_EXPIRED = "MODEL_CONSENT_EXPIRED"
REASON_TOOL_CONSENT_MISSING = "TOOL_CONSENT_MISSING"
REASON_TOOL_CONSENT_DENIED = "TOOL_CONSENT_DENIED"
REASON_TOOL_CONSENT_EXPIRED = "TOOL_CONSENT_EXPIRED"
REASON_STALE_AUTHORITY = "STALE_AUTHORITY"

CONSENT_GRANTED = "GRANTED"
CONSENT_MISSING = "MISSING"
CONSENT_DENIED = "DENIED"
CONSENT_EXPIRED = "EXPIRED"
CONSENT_NOT_APPLICABLE = "NOT_APPLICABLE"

PROOF_MISSING = "MISSING"
PROOF_VERIFIED = "VERIFIED"
PROOF_UNKNOWN = "UNKNOWN"
PROOF_FAILED = "FAILED"

MICROPHONE_OFF = "OFF"
MICROPHONE_AVAILABLE_VERIFIED = "AVAILABLE_VERIFIED"
# This read model never reports an active microphone, even when a VERIFIED
# attestation exists: activation is a permission edit outside this scope.
MICROPHONE_ACTIVE_ALWAYS = False

IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
MAX_RECORDS = 256
MAX_DEVICES_PER_GRANT = 64
MAX_TS = 2**53 - 1

GRANT_FIELDS = frozenset({"grant_id", "route", "devices", "issued_at", "expires_at"})
REVOCATION_FIELDS = frozenset({"grant_id", "epoch"})
CONSENT_FIELDS = frozenset({"subject", "kind", "target", "granted", "expires_at"})
ATTESTATION_FIELDS = frozenset({"capability", "device", "proof_id", "proof_status"})
MICROPHONE_FIELDS = frozenset({"device", "status"})
AUTHORITY_FIELDS = frozenset({"schema", "epoch", "grants", "revocations", "consents",
                              "attestations", "microphones"})
REQUEST_FIELDS = frozenset({"subject", "route", "now", "model", "tool"})
_CONSENT_KINDS = frozenset({"MODEL", "TOOL"})
_PROOF_STATUSES = frozenset({PROOF_VERIFIED, PROOF_UNKNOWN, PROOF_FAILED})
_MIC_STATUSES = frozenset({PROOF_VERIFIED, PROOF_UNKNOWN})


class ConsentReadError(ValueError):
    """Base error: this read model never produced a usable view."""


class ConsentAuthorityError(ConsentReadError):
    """The supplied authority snapshot is malformed; nothing is guessed."""


class ConsentRequestError(ConsentReadError):
    """The projection request is malformed; nothing is guessed."""


@dataclass(frozen=True)
class ConsentView:
    subject: str
    route: str
    route_class: str          # READ | EFFECT | UNSUPPORTED
    display: str
    reasons: tuple[str, ...]
    device_scope: tuple[str, ...]
    expires_at: int | None
    model_proposed: str | None
    tool_proposed: str | None
    model_consent: str
    tool_consent: str
    proof_status: str
    qualification: str
    microphone: str
    microphone_active: bool
    effect_executed: bool
    stale: bool
    binding: str

    def to_record(self) -> dict:
        """Plain deterministic JSON-safe record for any consumer surface."""
        record = {"schema": SCHEMA_VIEW}
        for f in fields(self):
            value = getattr(self, f.name)
            record[f.name] = list(value) if isinstance(value, tuple) else value
        return record


def _ident(value, where):
    if type(value) is not str or not IDENT.fullmatch(value):
        raise ConsentAuthorityError(f"{where}: identifier malformed")
    return value


def _ts(value, where):
    if type(value) is not int or not 0 <= value <= MAX_TS:
        raise ConsentAuthorityError(f"{where}: timestamp malformed")
    return value


def _flag(value, where):
    if type(value) is not bool:
        raise ConsentAuthorityError(f"{where}: boolean malformed")
    return value


def _exact(record, allowed, where):
    if type(record) is not dict or frozenset(record) != allowed:
        raise ConsentAuthorityError(f"{where}: fields not exact")
    return record


def _table(authority, key):
    rows = authority[key]
    if type(rows) is not list or len(rows) > MAX_RECORDS:
        raise ConsentAuthorityError(f"{key}: table malformed")
    return rows


def _check_authority(authority):
    a = _exact(authority, AUTHORITY_FIELDS, "authority")
    if a["schema"] != SCHEMA_AUTHORITY:
        raise ConsentAuthorityError("authority: schema unsupported")
    _ts(a["epoch"], "authority.epoch")
    grants = []
    seen = set()
    for row in _table(a, "grants"):
        g = _exact(row, GRANT_FIELDS, "grant")
        grant_id = _ident(g["grant_id"], "grant.grant_id")
        if grant_id in seen:
            raise ConsentAuthorityError("grant: duplicate grant_id")
        seen.add(grant_id)
        if type(g["route"]) is not str or not g["route"].isascii() or not g["route"]:
            raise ConsentAuthorityError("grant.route malformed")
        devices = g["devices"]
        if type(devices) is not list or not 1 <= len(devices) <= MAX_DEVICES_PER_GRANT:
            raise ConsentAuthorityError("grant.devices malformed")
        devices = tuple(sorted({_ident(d, "grant.devices") for d in devices}))
        if len(devices) != len(g["devices"]):
            raise ConsentAuthorityError("grant.devices: duplicate device")
        issued_at = _ts(g["issued_at"], "grant.issued_at")
        expires_at = _ts(g["expires_at"], "grant.expires_at")
        if issued_at > expires_at:
            raise ConsentAuthorityError("grant: issued_at after expires_at")
        grants.append({"grant_id": grant_id, "route": g["route"], "devices": devices,
                       "issued_at": issued_at, "expires_at": expires_at})
    revocations = []
    seen_rev = set()
    for row in _table(a, "revocations"):
        r = _exact(row, REVOCATION_FIELDS, "revocation")
        grant_id = _ident(r["grant_id"], "revocation.grant_id")
        if grant_id in seen_rev:
            raise ConsentAuthorityError("revocation: duplicate grant_id")
        seen_rev.add(grant_id)
        revocations.append({"grant_id": grant_id, "epoch": _ts(r["epoch"], "revocation.epoch")})
    consents = []
    seen_consent = set()
    for row in _table(a, "consents"):
        c = _exact(row, CONSENT_FIELDS, "consent")
        key = (_ident(c["subject"], "consent.subject"), c["kind"], _ident(c["target"], "consent.target"))
        if type(c["kind"]) is not str or c["kind"] not in _CONSENT_KINDS:
            raise ConsentAuthorityError("consent.kind malformed")
        if key in seen_consent:
            raise ConsentAuthorityError("consent: duplicate (subject,kind,target)")
        seen_consent.add(key)
        consents.append({"subject": key[0], "kind": key[1], "target": key[2],
                         "granted": _flag(c["granted"], "consent.granted"),
                         "expires_at": _ts(c["expires_at"], "consent.expires_at")})
    attestations = []
    seen_attest = set()
    for row in _table(a, "attestations"):
        t = _exact(row, ATTESTATION_FIELDS, "attestation")
        key = (_ident(t["capability"], "attestation.capability"), _ident(t["device"], "attestation.device"))
        if key in seen_attest:
            raise ConsentAuthorityError("attestation: duplicate (capability,device)")
        seen_attest.add(key)
        if type(t["proof_status"]) is not str or t["proof_status"] not in _PROOF_STATUSES:
            raise ConsentAuthorityError("attestation.proof_status malformed")
        attestations.append({"capability": key[0], "device": key[1],
                             "proof_id": _ident(t["proof_id"], "attestation.proof_id"),
                             "proof_status": t["proof_status"]})
    microphones = []
    seen_mic = set()
    for row in _table(a, "microphones"):
        m = _exact(row, MICROPHONE_FIELDS, "microphone")
        device = _ident(m["device"], "microphone.device")
        if device in seen_mic:
            raise ConsentAuthorityError("microphone: duplicate device")
        seen_mic.add(device)
        if type(m["status"]) is not str or m["status"] not in _MIC_STATUSES:
            raise ConsentAuthorityError("microphone.status malformed")
        microphones.append({"device": device, "status": m["status"]})
    return {"epoch": a["epoch"], "grants": grants, "revocations": revocations,
            "consents": consents, "attestations": attestations, "microphones": microphones}


def _check_request(request):
    if type(request) is not dict:
        raise ConsentRequestError("request must be a record")
    missing = REQUEST_FIELDS - frozenset(request)
    extra = frozenset(request) - REQUEST_FIELDS
    if {"subject", "route", "now"} & missing:
        raise ConsentRequestError("request: required fields missing")
    if extra:
        raise ConsentRequestError("request: fields not exact")
    q = dict(request)
    if type(q["subject"]) is not str or not IDENT.fullmatch(q["subject"]):
        raise ConsentRequestError("request.subject malformed")
    if type(q["route"]) is not str or not q["route"].isascii() or not q["route"]:
        raise ConsentRequestError("request.route malformed")
    if type(q["now"]) is not int or not 0 <= q["now"] <= MAX_TS:
        raise ConsentRequestError("request.now malformed")
    for name in ("model", "tool"):
        value = q.get(name)
        if value is None:
            continue
        if type(value) is not str or not IDENT.fullmatch(value):
            raise ConsentRequestError(f"request.{name} malformed")
        q[name] = value
    return {"subject": q["subject"], "route": q["route"], "now": q["now"],
            "model": q.get("model"), "tool": q.get("tool")}


def _route_class(route):
    if route in READ_ROUTES:
        return "READ"
    if route in EFFECT_ROUTES:
        return "EFFECT"
    return "UNSUPPORTED"


def _grant_state(a, subject, route, now):
    """Return (grant|None, blocking_reason|None), deterministic and fail-closed."""
    candidates = [g for g in sorted(a["grants"], key=lambda g: g["grant_id"]) if g["route"] == route]
    if not candidates:
        return None, REASON_NO_GRANT
    covering = [g for g in candidates if subject in g["devices"]]
    if not covering:
        return None, REASON_DEVICE_OUT_OF_SCOPE
    revoked_ids = {r["grant_id"] for r in a["revocations"] if r["epoch"] <= a["epoch"]}
    live = [g for g in covering if g["grant_id"] not in revoked_ids and g["expires_at"] > now]
    if live:
        return max(live, key=lambda g: (g["expires_at"], g["grant_id"])), None
    if any(g["grant_id"] in revoked_ids for g in covering):
        return None, REASON_GRANT_REVOKED
    return None, REASON_GRANT_EXPIRED


def _consent_state(a, subject, kind, target, now):
    if target is None:
        return CONSENT_MISSING
    for c in a["consents"]:
        if c["subject"] == subject and c["kind"] == kind and c["target"] == target:
            if not c["granted"]:
                return CONSENT_DENIED
            if c["expires_at"] <= now:
                return CONSENT_EXPIRED
            return CONSENT_GRANTED
    return CONSENT_MISSING


_CONSENT_REASONS = {
    "MODEL": {CONSENT_MISSING: REASON_MODEL_CONSENT_MISSING, CONSENT_DENIED: REASON_MODEL_CONSENT_DENIED,
              CONSENT_EXPIRED: REASON_MODEL_CONSENT_EXPIRED},
    "TOOL": {CONSENT_MISSING: REASON_TOOL_CONSENT_MISSING, CONSENT_DENIED: REASON_TOOL_CONSENT_DENIED,
             CONSENT_EXPIRED: REASON_TOOL_CONSENT_EXPIRED},
}


def _proof_state(a, route, device):
    for t in a["attestations"]:
        if t["capability"] == route and t["device"] == device:
            return t["proof_status"]
    return PROOF_MISSING


def _microphone_state(a, device):
    for m in a["microphones"]:
        if m["device"] == device and m["status"] == PROOF_VERIFIED:
            return MICROPHONE_AVAILABLE_VERIFIED
    return MICROPHONE_OFF


def _bind(epoch, view):
    payload = view.to_record()
    payload.pop("binding")
    payload["authority_epoch"] = epoch
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def project(authority: dict, request: dict) -> ConsentView:
    """Project the supplied authority onto one frozen consent view.

    Reads need a live, device-scoped grant. Effects are at most a proposal:
    even fully consented, the display stays AWAITING_APPROVAL and
    effect_executed stays False — approval belongs to the authority producer
    at its own commit boundary, never to this read model.
    """
    a = _check_authority(authority)
    q = _check_request(request)
    route = q["route"]
    now = q["now"]
    subject = q["subject"]
    route_class = _route_class(route)
    microphone = _microphone_state(a, subject)
    base = {"subject": subject, "route": route, "route_class": route_class,
            "device_scope": (), "expires_at": None,
            "model_proposed": q["model"], "tool_proposed": q["tool"],
            "model_consent": CONSENT_NOT_APPLICABLE, "tool_consent": CONSENT_NOT_APPLICABLE,
            "proof_status": _proof_state(a, route, subject),
            "qualification": _proof_state(a, route, subject) if route_class != "UNSUPPORTED" else PROOF_MISSING,
            "microphone": microphone, "microphone_active": MICROPHONE_ACTIVE_ALWAYS,
            "effect_executed": False, "stale": False}

    if route_class == "UNSUPPORTED":
        view = ConsentView(display=ROUTE_UNSUPPORTED, reasons=(REASON_ROUTE_UNSUPPORTED,),
                           **base, binding="")
        return replace(view, binding=_bind(a["epoch"], view))

    grant, reason = _grant_state(a, subject, route, now)
    if reason is not None:
        display = READ_BLOCKED if route_class == "READ" else EFFECT_BLOCKED
        view = ConsentView(display=display, reasons=(reason,), **base, binding="")
        return replace(view, binding=_bind(a["epoch"], view))
    base = {**base, "device_scope": grant["devices"], "expires_at": grant["expires_at"]}

    if route_class == "READ":
        view = ConsentView(display=READ_AUTHORIZED, reasons=(), **base, binding="")
        return replace(view, binding=_bind(a["epoch"], view))

    # EFFECT: proposal only. Proof then model/tool consent, deterministic order.
    model_state = _consent_state(a, subject, "MODEL", q["model"], now)
    tool_state = _consent_state(a, subject, "TOOL", q["tool"], now)
    reasons = []
    if base["proof_status"] == PROOF_FAILED:
        reasons.append(REASON_PROOF_FAILED)
    elif base["proof_status"] != PROOF_VERIFIED:
        reasons.append(REASON_PROOF_UNKNOWN)
    for kind, state in (("MODEL", model_state), ("TOOL", tool_state)):
        code = _CONSENT_REASONS[kind].get(state)
        if code is not None:
            reasons.append(code)
    display = EFFECT_BLOCKED if reasons else EFFECT_AWAITING_APPROVAL
    view = ConsentView(display=display, reasons=tuple(reasons),
                       **{**base, "model_consent": model_state, "tool_consent": tool_state},
                       binding="")
    return replace(view, binding=_bind(a["epoch"], view))


def back_navigation(view: ConsentView, authority: dict, now: int) -> ConsentView:
    """Re-check a previously displayed view before showing it again.

    If the authority snapshot no longer binds to this exact view (revocation,
    expiry crossed, epoch bump, scope change), the old view is replaced by a
    neutralized one bound to the current authority; the prior content decision
    is never re-displayed from cache.
    """
    if type(view) is not ConsentView:
        raise ConsentRequestError("back_navigation requires a ConsentView")
    if type(now) is not int or not 0 <= now <= MAX_TS:
        raise ConsentRequestError("back_navigation.now malformed")
    fresh = project(authority, {"subject": view.subject, "route": view.route, "now": now,
                                "model": view.model_proposed, "tool": view.tool_proposed})
    if fresh.binding == view.binding and not fresh.stale:
        return fresh
    return replace(fresh, display=STALE_VIEW_NEUTRALIZED,
                   reasons=(REASON_STALE_AUTHORITY,) + tuple(fresh.reasons),
                   device_scope=(), expires_at=None, stale=True)
