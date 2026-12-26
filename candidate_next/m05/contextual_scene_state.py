"""M05 DEV candidate - contextual scene state (functional pure reducer only).

Exact user request: a dynamic contextual cockpit. Acceptance is functional state
behaviour only: no visual design, no application code, no media or message side
effects, no actual playback. Distinct from B63/B47/B71/B117.

Synthetic metadata only: content ids and playback position descriptors are
strings/numbers supplied by the caller; no owner media is read or stored here.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Optional, Tuple

# Scene kinds.
CALM = "CALM"
VIDEO_PRIMARY = "VIDEO_PRIMARY"
MAIL_PRIMARY = "MAIL_PRIMARY"
STOPPED = "STOPPED"
UNKNOWN = "UNKNOWN"

# Accepted event kinds.
EVT_CALM = "CALM"
EVT_VIDEO_CONTEXT = "VIDEO_CONTEXT"          # authorized relevant video context
EVT_MAIL_INCOMING = "MAIL_INCOMING"          # incoming fictional mail
EVT_MAIL_DISCUSS = "MAIL_DISCUSS"            # explicit mail discussion
EVT_MAIL_TAP = "MAIL_TAP"                    # explicit tap on a mail item
EVT_DISMISS = "DISMISS"                      # dismiss mail primary
EVT_AUTH_REVOKE = "AUTH_REVOKE"              # revokes authorization of content
EVT_AUTH_DENY = "AUTH_DENY"                  # denies a context before use
EVT_STOP = "STOP"                            # STOP state
EVT_REDUCE_MOTION = "REDUCE_MOTION"          # Reduce Motion state (equivalent to STOP)

# Inert / ignored events.
EVT_INACTIVE = "INACTIVE"
EVT_DUPLICATE = "DUPLICATE"


@dataclass(frozen=True)
class ContextDescriptor:
    """Immutable descriptor of a video context (synthetic metadata only)."""

    context_id: str
    position: int = 0


@dataclass(frozen=True)
class SceneState:
    """Opaque scene state. All fields are internal; read via `describe`."""

    scene: str = CALM
    primary: Optional[ContextDescriptor] = None          # primary video context
    primary_mail: Optional[str] = None                   # primary mail id
    secondary_mail: Optional[str] = None                 # non-interrupting secondary mail
    saved_context: Optional[ContextDescriptor] = None    # exact context before mail switch
    stopped: bool = False
    reduce_motion: bool = False
    revoked: Tuple[str, ...] = ()                        # revoked/denied context ids
    unknown: bool = False
    last_event: str = "BOOT"
    changes: int = 0                                     # count of state-affecting events


def _revoked(state: SceneState, context_id: str) -> bool:
    return context_id in state.revoked


def _stop_like(state: SceneState) -> bool:
    return state.stopped or state.reduce_motion


def reduce(state: SceneState, event: str, **payload) -> SceneState:
    """Pure state reducer: returns a new state, never mutates, never has effects."""
    if state.unknown or event in (EVT_INACTIVE,):
        # An unknown state remains UNKNOWN; inactive events never change state.
        return replace(state, last_event=event)

    seen = event == EVT_DUPLICATE or payload.get("duplicate", False)
    if seen:
        return replace(state, last_event=EVT_DUPLICATE)

    if event in (EVT_STOP, EVT_REDUCE_MOTION):
        if _stop_like(state):
            return replace(state, last_event=event)
        # STOP/Reduce Motion state equivalent: no replay of any content.
        return replace(
            state,
            scene=STOPPED,
            primary=None,
            primary_mail=None,
            secondary_mail=None,
            saved_context=None,
            stopped=state.stopped or event == EVT_STOP,
            reduce_motion=state.reduce_motion or event == EVT_REDUCE_MOTION,
            last_event=event,
            changes=state.changes + 1,
        )

    if event == EVT_CALM:
        # Explicit return to calm: transient content is cleared and never
        # replayed. STOP/Reduce Motion is not lifted; UNKNOWN is terminal.
        if _stop_like(state):
            return replace(state, last_event=event)
        if (
            state.scene == CALM
            and state.primary is None
            and state.primary_mail is None
            and state.secondary_mail is None
            and state.saved_context is None
        ):
            return replace(state, last_event=event)
        return replace(
            state,
            scene=CALM,
            primary=None,
            primary_mail=None,
            secondary_mail=None,
            saved_context=None,
            last_event=event,
            changes=state.changes + 1,
        )

    if event == EVT_AUTH_REVOKE or event == EVT_AUTH_DENY:
        context_id = payload.get("context_id", "")
        if not context_id:
            # Same empty-id guard as mail events: an anonymous context cannot be
            # revoked or denied, and no empty id is absorbed into the state.
            return replace(state, last_event=event)
        if context_id in state.revoked:
            # Already revoked/denied: nothing new is hidden.
            return replace(state, last_event=event)
        revoked = tuple(sorted(set(state.revoked) | {context_id}))
        if state.primary is not None and state.primary.context_id == context_id:
            # Revoked hides the visible content right away; inaccessible
            # context never resumes.
            return replace(
                state,
                scene=CALM,
                primary=None,
                saved_context=state.saved_context,
                revoked=revoked,
                last_event=event,
                changes=state.changes + 1,
            )
        if state.saved_context is not None and state.saved_context.context_id == context_id:
            # Only the saved video context is hidden: the mail stays primary and
            # dismissable. The inaccessible context is dropped so dismiss can
            # never resume it (it lands on CALM instead).
            return replace(
                state,
                saved_context=None,
                revoked=revoked,
                last_event=event,
                changes=state.changes + 1,
            )
        # Revocation recorded for a context that is not on screen nor saved.
        return replace(state, revoked=revoked, last_event=event, changes=state.changes + 1)

    if event == EVT_VIDEO_CONTEXT:
        context_id = payload.get("context_id", "")
        if (
            not context_id
            or _stop_like(state)
            or _revoked(state, context_id)
            or not payload.get("authorized", True)
            or not payload.get("relevant", True)
        ):
            return replace(state, last_event=event)
        if state.scene == MAIL_PRIMARY:
            # An explicit mail discussion keeps primary until it is dismissed.
            return replace(state, last_event=event)
        descriptor = ContextDescriptor(context_id, int(payload.get("position", 0)))
        return replace(
            state,
            scene=VIDEO_PRIMARY,
            primary=descriptor,
            primary_mail=None,
            saved_context=None,
            last_event=event,
            changes=state.changes + 1,
        )

    if event == EVT_MAIL_INCOMING:
        mail_id = payload.get("mail_id", "")
        interrupting = bool(payload.get("interrupting", False))
        if _stop_like(state) or not mail_id:
            return replace(state, last_event=event)
        if interrupting:
            # Interrupting mail is out of the proposed non-interrupting policy.
            return replace(state, last_event=event)
        if state.scene == CALM:
            # Incoming mail from calm is a separate transition: calm stays calm.
            return replace(
                state,
                secondary_mail=mail_id,
                last_event=event,
                changes=state.changes + 1,
            )
        if state.scene == VIDEO_PRIMARY:
            # Secondary channel only: primary context is untouched.
            return replace(state, secondary_mail=mail_id, last_event=event, changes=state.changes + 1)
        return replace(state, last_event=event)

    if event in (EVT_MAIL_DISCUSS, EVT_MAIL_TAP):
        mail_id = payload.get("mail_id", state.secondary_mail or "")
        if _stop_like(state) or not mail_id:
            return replace(state, last_event=event)
        if state.scene == MAIL_PRIMARY and state.primary_mail == mail_id:
            return replace(state, last_event=event)
        # Explicit switch to primary: remember the exact prior context and position.
        saved = state.primary if state.primary is not None else state.saved_context
        return replace(
            state,
            scene=MAIL_PRIMARY,
            primary=None,
            primary_mail=mail_id,
            secondary_mail=None,
            saved_context=saved,
            last_event=event,
            changes=state.changes + 1,
        )

    if event == EVT_DISMISS:
        if state.scene != MAIL_PRIMARY:
            return replace(state, last_event=event)
        saved = state.saved_context
        if saved is not None and _revoked(state, saved.context_id):
            # An inaccessible context never resumes.
            return replace(
                state,
                scene=CALM,
                primary=None,
                primary_mail=None,
                saved_context=None,
                last_event=event,
                changes=state.changes + 1,
            )
        # Dismiss restores the prior exact context and its playback position
        # descriptor (descriptor only: no actual playback is performed).
        return replace(
            state,
            scene=VIDEO_PRIMARY if saved is not None else CALM,
            primary=saved,
            primary_mail=None,
            saved_context=None,
            last_event=event,
            changes=state.changes + 1,
        )

    # Unknown event kind: the state becomes and remains UNKNOWN, never guessed.
    return replace(state, unknown=True, scene=UNKNOWN, last_event=event)


def apply_events(state: SceneState, events) -> SceneState:
    for item in events:
        if isinstance(item, tuple):
            payload = item[1] if len(item) > 1 else None
            if payload is None:
                payload = {}
            if not isinstance(payload, Mapping):
                raise ValueError("event payload must be a mapping or None")
            state = reduce(state, item[0], **payload)
        else:
            state = reduce(state, item)
    return state


def describe(state: SceneState) -> dict:
    """Read-only projection of the functional state (no visual information)."""
    return {
        "scene": state.scene,
        "primary": None
        if state.primary is None
        else {"context_id": state.primary.context_id, "position": state.primary.position},
        "primary_mail": state.primary_mail,
        "secondary_mail": state.secondary_mail,
        "saved_context": None
        if state.saved_context is None
        else {
            "context_id": state.saved_context.context_id,
            "position": state.saved_context.position,
        },
        "stopped": state.stopped,
        "reduce_motion": state.reduce_motion,
        "revoked": list(state.revoked),
        "unknown": state.unknown,
        "last_event": state.last_event,
        "changes": state.changes,
    }
