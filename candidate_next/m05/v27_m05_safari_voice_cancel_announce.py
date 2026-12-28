"""M05 Safari iPhone Voice Cancel Focus Announce."""
from __future__ import annotations
import time
from dataclasses import dataclass, field
from typing import Optional, List, Callable, Dict

FOCUS_LATENCY_BASELINE_MS = 120.0
CONSUMERS: Dict[str, List[Callable[["AnnounceEvent"], None]]] = {}


def register_consumer(name: str, handler: Callable[["AnnounceEvent"], None]) -> None:
    CONSUMERS.setdefault(name, []).append(handler)


def dispatch(event: "AnnounceEvent") -> None:
    for h in CONSUMERS.get(event.consumer, []):
        h(event)


@dataclass
class VoiceCancelEvent:
    source: str
    platform: str
    timestamp_ms: float
    focus_retained: bool
    cancel_id: str


@dataclass
class AnnounceEvent:
    event_type: str = "safari_voice_cancel_announce"
    accessible_label: str = "Voice input cancelled"
    source: str = "M05"
    consumer: str = "M06"
    timestamp_ms: float = 0.0
    emitted: bool = False
    linked_cancel_id: str = ""


@dataclass
class SafariComposerState:
    is_open: bool = False
    voice_active: bool = False
    platform: str = "safari_iphone"
    focus_on_element: Optional[str] = None
    focus_latency_ms: float = 0.0
    announce_events: List[AnnounceEvent] = field(default_factory=list)
    cancel_events: List[VoiceCancelEvent] = field(default_factory=list)
    _counter: int = 0

    def next_id(self) -> str:
        self._counter += 1
        return f"evt_{self._counter}"


def open_composer(state: SafariComposerState, platform: str = "safari_iphone") -> None:
    state.is_open = True
    state.voice_active = False
    state.platform = platform
    state.focus_on_element = "composer"


def activate_voice(state: SafariComposerState) -> None:
    state.voice_active = True
    state.focus_on_element = "voice_input"


def cancel_voice(state: SafariComposerState) -> Optional[AnnounceEvent]:
    if not state.voice_active:
        return None
    t0 = time.perf_counter()
    state.voice_active = False
    state.focus_on_element = "composer"
    focus_retained = state.is_open and state.focus_on_element is not None
    cid = state.next_id()
    cancel_evt = VoiceCancelEvent(
        source="user", platform=state.platform,
        timestamp_ms=time.perf_counter() * 1000,
        focus_retained=focus_retained, cancel_id=cid,
    )
    state.cancel_events.append(cancel_evt)
    if state.platform != "safari_iphone":
        return None
    announce = AnnounceEvent(
        timestamp_ms=time.perf_counter() * 1000,
        emitted=True, linked_cancel_id=cid,
    )
    dispatch(announce)
    state.announce_events.append(announce)
    latency_ms = (time.perf_counter() - t0) * 1000
    state.focus_latency_ms = max(state.focus_latency_ms, latency_ms)
    return announce


def verify_m05(state: SafariComposerState) -> dict:
    reasons: List[str] = []
    safari_cancels = [ce for ce in state.cancel_events if ce.platform == "safari_iphone"]
    safari_announces = [ae for ae in state.announce_events if ae.event_type == "safari_voice_cancel_announce"]
    if safari_cancels and not safari_announces:
        reasons.append("Cancel without announce event fails M05")
    for ce in safari_cancels:
        if not ce.focus_retained:
            reasons.append(f"Safari cancel {ce.cancel_id} missing focus_retained")
        if not any(ae.linked_cancel_id == ce.cancel_id for ae in safari_announces):
            reasons.append(f"Safari cancel {ce.cancel_id} has no linked announce")
    for ae in safari_announces:
        if not ae.emitted:
            reasons.append(f"Announce {ae.linked_cancel_id} not emitted")
        if ae.consumer != "M06":
            reasons.append(f"Announce consumer {ae.consumer!r} != M06")
    non_safari_cancels = [ce for ce in state.cancel_events if ce.platform != "safari_iphone"]
    for ce in non_safari_cancels:
        if any(ae.linked_cancel_id == ce.cancel_id for ae in safari_announces):
            reasons.append("Non-Safari voice path must not produce Safari announce")
    if state.focus_latency_ms > FOCUS_LATENCY_BASELINE_MS:
        reasons.append(f"Focus latency {state.focus_latency_ms:.1f}ms exceeds baseline")
    return {"pass": len(reasons) == 0, "reasons": reasons}
