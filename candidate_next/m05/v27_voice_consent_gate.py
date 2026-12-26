"""M05 DEV candidate (V27-M05-VOICE-CONSENT-GATE) - FR push-to-talk voice
consent gate with separate license records (PRODUCT:F22, CAPABILITES L09).

This module gates one explicit push-to-talk dictation session end to end and
answers, for F22 (dictée FR, pas de microphone permanent, voix licence
séparée):

  * may the microphone be opened at all   - only explicit push-to-talk with a
    per-session user consent, never always-on or background capture,
  * is the locale French                  - only a well-formed ``fr`` BCP-47
    style tag is admitted,
  * are the two licenses separate records - ``RuntimeLicense`` (the STT/TTS
    runtime, e.g. whisper.cpp / piper / sherpa-onnx) and ``VoiceWeightLicense``
    (the voice weights) are distinct frozen records, each verified on its own,
  * is the session bounded                - every session carries a hard
    deadline; capture stops at the deadline and a due timeout tears the
    session down immediately,
  * is teardown immediate                 - stop, cancel and timeout all clear
    buffered audio metadata in the same call that ends the session,
  * may a transcript mutate anything      - a transcript is never routed
    directly into a mutating command: mutating kinds are refused until a
    confirmation bound to (session, transcript digest, action) is presented.

Explicitly out of this module: any audio byte, any microphone or network I/O,
any runtime, route or production surface, and any execution. ``route`` only
produces an allow/hold decision record; the caller executes nothing that the
gate did not allow, and the gate itself never acts.

DEV candidate only. Pure and deterministic, standard library only: no secrets,
no external effect, no new permission. Refusals (``Refusal.reason``), judged in
this documented precedence order, the first reason raised being the reported
one (open-time reasons first, then lifecycle/routing reasons):

  1. ``INPUT_INVALID``        - malformed or unadmitted value (call not
     interpretable: unknown mic mode, bad duration, unknown action kind, ...),
  2. ``MIC_MODE_PROHIBITED``  - always-on / background / continuous capture,
  3. ``CONSENT_MISSING``      - no per-session explicit consent, consent not
     granted, bound to another session, in the future, or expired,
  4. ``LOCALE_UNSUPPORTED``   - locale is not a well-formed French tag,
  5. ``LICENSE_UNVERIFIED``   - runtime license missing/denied/other component,
     or voice-weight license missing/unverified/other voice (F22 keeps the two
     licenses as separate records, each verified separately),
  6. ``STATE_INVALID``        - lifecycle misuse (double stop, capture after
     close, transcript from a cancelled/timed-out session, ...),
  7. ``DURATION_EXCEEDED``    - capture attempted at or past the hard deadline
     (the timeout teardown runs first, clearing the buffer immediately),
  8. ``CONFIRMATION_REQUIRED``- mutating action without an explicit binding
     confirmation,
  9. ``MISMATCH``             - cross-record binding failure (transcript not
     self-consistent or from another session, confirmation bound elsewhere).

Buffer semantics (fail closed): a session holds only ``AudioChunkMeta``
metadata, never audio bytes, and after any teardown (``stopped``, ``cancelled``
or ``timed_out``) the buffer is empty in the very same call, with no remaining
reference kept by the session.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import json
import re

SCHEMA = "V27-M05-VOICE-CONSENT-GATE/1"
SUMMARY_SCHEMA = "V27-M05-VOICE-SESSION-SUMMARY/1"
ROUTE_SCHEMA = "V27-M05-VOICE-ROUTE-DECISION/1"

INPUT_INVALID = "INPUT_INVALID"
MIC_MODE_PROHIBITED = "MIC_MODE_PROHIBITED"
CONSENT_MISSING = "CONSENT_MISSING"
LOCALE_UNSUPPORTED = "LOCALE_UNSUPPORTED"
LICENSE_UNVERIFIED = "LICENSE_UNVERIFIED"
STATE_INVALID = "STATE_INVALID"
DURATION_EXCEEDED = "DURATION_EXCEEDED"
CONFIRMATION_REQUIRED = "CONFIRMATION_REQUIRED"
MISMATCH = "MISMATCH"
REASONS = (
    INPUT_INVALID, MIC_MODE_PROHIBITED, CONSENT_MISSING, LOCALE_UNSUPPORTED,
    LICENSE_UNVERIFIED, STATE_INVALID, DURATION_EXCEEDED, CONFIRMATION_REQUIRED, MISMATCH,
)
REFUSAL_PRECEDENCE = REASONS

MIC_PUSH_TO_TALK = "push_to_talk"
PROHIBITED_MIC_MODES = frozenset({"always_on", "background", "continuous"})

STATE_ACTIVE = "active"
STATE_CLOSED = "closed"
TERMINATION_STOPPED = "stopped"
TERMINATION_CANCELLED = "cancelled"
TERMINATION_TIMED_OUT = "timed_out"
TERMINATIONS = frozenset({TERMINATION_STOPPED, TERMINATION_CANCELLED, TERMINATION_TIMED_OUT})

OUTCOME_READ_ONLY = "read_only_executed"
OUTCOME_MUTATING = "mutating_executed"

# Action kinds are a closed vocabulary: the mutating property is derived from
# the kind and can never be talked out of by a caller-supplied flag.
KIND_READ_ONLY = frozenset({"read", "query", "preview", "summarize"})
KIND_MUTATING = frozenset({"write", "send", "delete", "execute"})
KNOWN_KINDS = KIND_READ_ONLY | KIND_MUTATING

MAX_DURATION_MS = 1_800_000          # 30 minutes hard bound per session
MAX_CHUNK_DURATION_MS = 60_000       # 1 minute bound per captured chunk
MAX_TRANSCRIPT_CHARS = 100_000       # transcript is text, not a payload
UNIT_BOUND = 2 ** 53 - 1

IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
SHA256 = re.compile(r"[a-f0-9]{64}")
# French BCP-47 style tags only: primary subtag ``fr``, at most one
# script/region subtag, then optional variant subtags.
LOCALE = re.compile(r"fr(?:-[a-z]{4}|-[a-z]{2}|-\d{3})?(?:-[a-z0-9]{5,8})*")


class Refusal(Exception):
    """A voice effect that must not happen, with the exact first reason."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


def _require(condition, reason):
    if not condition:
        raise Refusal(reason)


def _is_int(value, minimum, maximum):
    return type(value) is int and minimum <= value <= maximum


def _is_text(value, regex):
    return type(value) is str and bool(regex.fullmatch(value))


def _normalize_locale(tag) -> str:
    """Lowercased, ``_``-unified, trimmed BCP-47 style tag, or ``""`` if absent."""
    if type(tag) is not str or not tag or len(tag) > 35:
        return ""
    return tag.strip().replace("_", "-").lower()


def is_french_locale(tag) -> bool:
    """True only for a well-formed French tag (primary subtag ``fr``)."""
    normalized = _normalize_locale(tag)
    return bool(normalized) and bool(LOCALE.fullmatch(normalized))


def canonical(value) -> str:
    """Canonical JSON, same convention as jarvis.core.canonical (not imported)."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _digest(value) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def transcript_digest(session_id: str, text: str) -> str:
    """Stable digest binding a transcript text to its session."""
    return _digest({"session_id": session_id, "text": text})


@dataclass(frozen=True)
class Consent:
    """Explicit per-session user consent, granted by a human action."""

    session_id: str
    granted: bool
    granted_epoch_ms: int
    expires_epoch_ms: int | None = None

    def __post_init__(self):
        _require(_is_text(self.session_id, IDENT), INPUT_INVALID)
        _require(type(self.granted) is bool, INPUT_INVALID)
        _require(_is_int(self.granted_epoch_ms, 0, UNIT_BOUND), INPUT_INVALID)
        _require(self.expires_epoch_ms is None or _is_int(self.expires_epoch_ms, 0, UNIT_BOUND),
                 INPUT_INVALID)


@dataclass(frozen=True)
class RuntimeLicense:
    """License record of the STT/TTS runtime (separate from any voice weights)."""

    license_id: str
    component: str
    allowed: bool

    def __post_init__(self):
        _require(_is_text(self.license_id, IDENT) and _is_text(self.component, IDENT), INPUT_INVALID)
        _require(type(self.allowed) is bool, INPUT_INVALID)


@dataclass(frozen=True)
class VoiceWeightLicense:
    """License record of one voice's weights: verified here or unusable."""

    license_id: str
    voice_id: str
    verified: bool

    def __post_init__(self):
        _require(_is_text(self.license_id, IDENT) and _is_text(self.voice_id, IDENT), INPUT_INVALID)
        _require(type(self.verified) is bool, INPUT_INVALID)


@dataclass(frozen=True)
class VoiceRequest:
    """One push-to-talk open request: consent, locale, bounds, both licenses."""

    session_id: str
    mic_mode: str
    locale_tag: str
    max_duration_ms: int
    runtime_component: str
    runtime_license: object
    voice_id: str
    voice_weight_license: object
    consent: object

    def __post_init__(self):
        _require(_is_text(self.session_id, IDENT), INPUT_INVALID)
        _require(type(self.mic_mode) is str, INPUT_INVALID)
        _require(type(self.locale_tag) is str, INPUT_INVALID)
        _require(_is_int(self.max_duration_ms, 1, MAX_DURATION_MS), INPUT_INVALID)
        _require(_is_text(self.runtime_component, IDENT), INPUT_INVALID)
        _require(_is_text(self.voice_id, IDENT), INPUT_INVALID)
        _require(self.consent is None or type(self.consent) is Consent, INPUT_INVALID)
        _require(self.runtime_license is None or type(self.runtime_license) is RuntimeLicense,
                 INPUT_INVALID)
        _require(self.voice_weight_license is None
                 or type(self.voice_weight_license) is VoiceWeightLicense, INPUT_INVALID)


@dataclass(frozen=True)
class AudioChunkMeta:
    """Metadata of one captured chunk. Never audio bytes, never a path."""

    seq: int
    duration_ms: int
    sample_rate_hz: int

    def __post_init__(self):
        _require(_is_int(self.seq, 0, UNIT_BOUND), INPUT_INVALID)
        _require(_is_int(self.duration_ms, 1, MAX_CHUNK_DURATION_MS), INPUT_INVALID)
        _require(_is_int(self.sample_rate_hz, 1, UNIT_BOUND), INPUT_INVALID)


@dataclass(frozen=True)
class Transcript:
    """Caller-side transcript: must bind to its session and to its own digest."""

    session_id: str
    text: str
    transcript_sha256: str

    def __post_init__(self):
        _require(_is_text(self.session_id, IDENT), INPUT_INVALID)
        _require(type(self.text) is str and 0 < len(self.text) <= MAX_TRANSCRIPT_CHARS,
                 INPUT_INVALID)
        _require(_is_text(self.transcript_sha256, SHA256), INPUT_INVALID)


@dataclass(frozen=True)
class Action:
    """One requested follow-up action; mutating status is derived from ``kind``."""

    action_id: str
    kind: str

    def __post_init__(self):
        _require(_is_text(self.action_id, IDENT), INPUT_INVALID)
        _require(type(self.kind) is str, INPUT_INVALID)
        _require(self.kind in KNOWN_KINDS, INPUT_INVALID)


@dataclass(frozen=True)
class Confirmation:
    """Explicit human confirmation bound to one (session, transcript, action)."""

    confirmation_id: str
    session_id: str
    transcript_sha256: str
    action_id: str
    explicit: bool = True

    def __post_init__(self):
        _require(_is_text(self.confirmation_id, IDENT) and _is_text(self.session_id, IDENT),
                 INPUT_INVALID)
        _require(_is_text(self.transcript_sha256, SHA256) and _is_text(self.action_id, IDENT),
                 INPUT_INVALID)
        _require(type(self.explicit) is bool, INPUT_INVALID)


@dataclass
class VoiceSession:
    """One open (or torn-down) push-to-talk session. Metadata buffer only."""

    session_id: str
    locale: str
    runtime_component: str
    voice_id: str
    consent_epoch_ms: int
    start_epoch_ms: int
    deadline_epoch_ms: int
    state: str = STATE_ACTIVE
    termination: str | None = None
    teardown: dict | None = None
    transcript: dict | None = None
    buffer: tuple = ()

    @property
    def buffered_chunks(self) -> int:
        return len(self.buffer)


def open_session(request: VoiceRequest, *, now: int) -> VoiceSession:
    """Open one bounded push-to-talk session, or refuse with the first reason.

    Pure function: opens no device and touches nothing outside the returned
    session record. Consent, mic mode, FR locale and the two license records
    are each verified separately before anything is opened.
    """
    _require(type(request) is VoiceRequest, INPUT_INVALID)
    _require(_is_int(now, 0, UNIT_BOUND), INPUT_INVALID)
    if request.mic_mode != MIC_PUSH_TO_TALK:
        raise Refusal(MIC_MODE_PROHIBITED if request.mic_mode in PROHIBITED_MIC_MODES
                      else INPUT_INVALID)
    consent = request.consent
    _require(type(consent) is Consent, CONSENT_MISSING)
    _require(consent.granted is True, CONSENT_MISSING)
    _require(consent.session_id == request.session_id, CONSENT_MISSING)
    _require(consent.granted_epoch_ms <= now, CONSENT_MISSING)
    _require(consent.expires_epoch_ms is None or now < consent.expires_epoch_ms, CONSENT_MISSING)
    _require(is_french_locale(request.locale_tag), LOCALE_UNSUPPORTED)
    runtime_license = request.runtime_license
    _require(type(runtime_license) is RuntimeLicense, LICENSE_UNVERIFIED)
    _require(runtime_license.allowed is True, LICENSE_UNVERIFIED)
    _require(runtime_license.component == request.runtime_component, LICENSE_UNVERIFIED)
    voice_license = request.voice_weight_license
    _require(type(voice_license) is VoiceWeightLicense, LICENSE_UNVERIFIED)
    _require(voice_license.verified is True, LICENSE_UNVERIFIED)
    _require(voice_license.voice_id == request.voice_id, LICENSE_UNVERIFIED)
    return VoiceSession(
        session_id=request.session_id,
        locale=_normalize_locale(request.locale_tag),
        runtime_component=request.runtime_component,
        voice_id=request.voice_id,
        consent_epoch_ms=consent.granted_epoch_ms,
        start_epoch_ms=now,
        deadline_epoch_ms=now + request.max_duration_ms,
    )


def _teardown(session: VoiceSession, termination: str, now: int) -> int:
    """Close the session and clear buffered audio metadata immediately."""
    cleared = len(session.buffer)
    session.buffer = ()
    session.state = STATE_CLOSED
    session.termination = termination
    session.teardown = {
        "termination": termination,
        "teardown_epoch_ms": now,
        "chunks_captured": cleared,
        "chunks_cleared": cleared,
        "buffer_cleared": True,
    }
    return cleared


def _summary(session: VoiceSession) -> dict:
    teardown = session.teardown
    return {
        "schema": SUMMARY_SCHEMA,
        "session_id": session.session_id,
        "locale": session.locale,
        "mic_mode": MIC_PUSH_TO_TALK,
        "runtime_component": session.runtime_component,
        "voice_id": session.voice_id,
        "consent_epoch_ms": session.consent_epoch_ms,
        "start_epoch_ms": session.start_epoch_ms,
        "deadline_epoch_ms": session.deadline_epoch_ms,
        "termination": teardown["termination"],
        "teardown_epoch_ms": teardown["teardown_epoch_ms"],
        "chunks_captured": teardown["chunks_captured"],
        "chunks_cleared": teardown["chunks_cleared"],
        "buffer_cleared": True,
        "buffer": [],
    }


def expire_if_due(session: VoiceSession, now: int) -> bool:
    """On a tick, tear the session down if its hard deadline is due.

    Returns True when this call performed the timeout teardown (buffer cleared
    immediately in the same call), False otherwise.
    """
    _require(type(session) is VoiceSession, INPUT_INVALID)
    _require(_is_int(now, 0, UNIT_BOUND), INPUT_INVALID)
    if session.state != STATE_ACTIVE or now < session.deadline_epoch_ms:
        return False
    _teardown(session, TERMINATION_TIMED_OUT, now)
    return True


def capture(session: VoiceSession, chunk: AudioChunkMeta, *, now: int) -> dict:
    """Record one chunk's metadata inside the bounded window, or refuse.

    At or past the deadline the timeout teardown runs first (immediately
    clearing the buffer) and then ``DURATION_EXCEEDED`` is raised: nothing is
    captured outside the bounded window.
    """
    _require(type(session) is VoiceSession and type(chunk) is AudioChunkMeta, INPUT_INVALID)
    _require(_is_int(now, 0, UNIT_BOUND), INPUT_INVALID)
    _require(session.state == STATE_ACTIVE, STATE_INVALID)
    _require(now >= session.start_epoch_ms, INPUT_INVALID)
    _require(chunk.seq == len(session.buffer), INPUT_INVALID)
    _require(expire_if_due(session, now) is False, DURATION_EXCEEDED)
    session.buffer = session.buffer + (chunk,)
    return {
        "captured_chunks": len(session.buffer),
        "remaining_ms": session.deadline_epoch_ms - now,
    }


def stop(session: VoiceSession, *, now: int) -> dict:
    """User released push-to-talk: close now and clear the buffer immediately.

    A stop issued at or past the deadline terminates as ``timed_out`` (the
    window was already exceeded); otherwise as ``stopped``.
    """
    _require(type(session) is VoiceSession, INPUT_INVALID)
    _require(_is_int(now, 0, UNIT_BOUND), INPUT_INVALID)
    _require(session.state == STATE_ACTIVE, STATE_INVALID)
    _require(now >= session.start_epoch_ms, INPUT_INVALID)
    termination = TERMINATION_TIMED_OUT if now >= session.deadline_epoch_ms else TERMINATION_STOPPED
    _teardown(session, termination, now)
    return _summary(session)


def cancel(session: VoiceSession, *, now: int) -> dict:
    """User aborted: close now, clear the buffer immediately, trust no text."""

    _require(type(session) is VoiceSession, INPUT_INVALID)
    _require(_is_int(now, 0, UNIT_BOUND), INPUT_INVALID)
    _require(session.state == STATE_ACTIVE, STATE_INVALID)
    _require(now >= session.start_epoch_ms, INPUT_INVALID)
    _teardown(session, TERMINATION_CANCELLED, now)
    return _summary(session)


def finalize_transcript(session: VoiceSession, text: str) -> dict:
    """Bind a transcript text to a cleanly stopped session only, exactly once.

    A ``cancelled`` or ``timed_out`` session has no trusted transcript: its
    audio window was cut short, so routing anything from it is refused.
    """
    _require(type(session) is VoiceSession, INPUT_INVALID)
    _require(type(text) is str and 0 < len(text) <= MAX_TRANSCRIPT_CHARS, INPUT_INVALID)
    _require(session.state == STATE_CLOSED, STATE_INVALID)
    _require(session.termination == TERMINATION_STOPPED, STATE_INVALID)
    _require(session.transcript is None, STATE_INVALID)
    session.transcript = {
        "session_id": session.session_id,
        "text": text,
        "transcript_sha256": transcript_digest(session.session_id, text),
    }
    return dict(session.transcript)


def route(session: VoiceSession, transcript: Transcript, action: Action, *,
          confirmation: Confirmation | None = None) -> dict:
    """Gate a transcript-driven action; never execute anything.

    Read-only kinds are allowed through as an explicit decision record.
    Mutating kinds are refused (``CONFIRMATION_REQUIRED`` / ``MISMATCH``) until
    an explicit confirmation bound to this exact session, transcript digest
    and action is presented: a transcript is never routed directly into a
    mutating command.
    """
    _require(type(session) is VoiceSession and type(transcript) is Transcript
             and type(action) is Action, INPUT_INVALID)
    _require(confirmation is None or type(confirmation) is Confirmation, INPUT_INVALID)
    _require(session.state == STATE_CLOSED and session.termination == TERMINATION_STOPPED,
             STATE_INVALID)
    _require(session.transcript is not None, STATE_INVALID)
    recomputed = transcript_digest(transcript.session_id, transcript.text)
    _require(hmac.compare_digest(recomputed, transcript.transcript_sha256), MISMATCH)
    _require(transcript.session_id == session.session_id, MISMATCH)
    _require(hmac.compare_digest(transcript.transcript_sha256,
                                 session.transcript["transcript_sha256"]), MISMATCH)
    mutating = action.kind in KIND_MUTATING
    decision = {
        "schema": ROUTE_SCHEMA,
        "session_id": session.session_id,
        "transcript_sha256": transcript.transcript_sha256,
        "action_id": action.action_id,
        "action_kind": action.kind,
        "mutating": mutating,
        "confirmation_required": mutating,
        "confirmation_id": None,
        "outcome": None,
    }
    if not mutating:
        decision["outcome"] = OUTCOME_READ_ONLY
        return decision
    _require(confirmation is not None and confirmation.explicit is True, CONFIRMATION_REQUIRED)
    _require(hmac.compare_digest(confirmation.session_id, session.session_id), MISMATCH)
    _require(hmac.compare_digest(confirmation.transcript_sha256,
                                 session.transcript["transcript_sha256"]), MISMATCH)
    _require(hmac.compare_digest(confirmation.action_id, action.action_id), MISMATCH)
    decision["confirmation_id"] = confirmation.confirmation_id
    decision["outcome"] = OUTCOME_MUTATING
    return decision
