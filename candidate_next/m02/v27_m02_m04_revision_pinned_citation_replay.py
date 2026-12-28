"""M02-M04 revision-pinned citation replay with stale-source abstention.

Pure stdlib hook set that deploy/conversation/chat.py can call at output time to
gate M02 citations on live source-revision freshness.  Stale or unbound
citations produce an explicit abstention and zero rendered citations.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Callable, List, Optional


@dataclass(frozen=True)
class SourceRevision:
    content_digest: str
    source_id: str

    @classmethod
    def compute(cls, source_id: str, content: str) -> "SourceRevision":
        return cls(hashlib.sha256(content.encode("utf-8")).hexdigest(), source_id)


@dataclass(frozen=True)
class Citation:
    claim: str
    source_revision: Optional[SourceRevision] = None


@dataclass(frozen=True)
class M02GroundedAnswer:
    text: str
    citation: Citation


@dataclass(frozen=True)
class M04RenderResult:
    rendered: bool
    output: str = ""
    abstention_reason: str = ""


@dataclass(frozen=True)
class Rejection:
    reason: str


@dataclass
class ReplayOutcome:
    m04: M04RenderResult
    rejection: Optional[Rejection] = None
    boundary_outcome: str = ""


def validate_m02_output(answer: M02GroundedAnswer) -> Optional[Rejection]:
    """Pre-M04 gate: reject M02 output whose citation has no revision binding."""
    rev = getattr(answer.citation, "source_revision", None)
    if rev is None:
        return Rejection("citation_lacks_revision_binding")
    if not rev.content_digest:
        return Rejection("citation_revision_digest_absent")
    return None


def render_citation(
    citation: Citation,
    live_provider: Callable[[str], str],
) -> M04RenderResult:
    """M04 render: pins citation to the live source revision before emitting."""
    rev = citation.source_revision
    if rev is None:
        return M04RenderResult(False, "", "no_revision_binding")
    if not rev.content_digest:
        return M04RenderResult(False, "", "revision_digest_absent")
    live = SourceRevision.compute(rev.source_id, live_provider(rev.source_id))
    if rev.source_id != live.source_id:
        return M04RenderResult(False, "", "source_id_mismatch")
    if rev.content_digest != live.content_digest:
        return M04RenderResult(False, "", "revision_mismatch")
    return M04RenderResult(True, f"[{citation.claim}] (rev:{live.content_digest[:12]})", "")


def chat_py_render_hook(
    answer: M02GroundedAnswer,
    live_provider: Callable[[str], str],
) -> ReplayOutcome:
    """Entry point used by chat.py: validate M02 output, then delegate to M04."""
    rej = validate_m02_output(answer)
    if rej is not None:
        return ReplayOutcome(
            M04RenderResult(False, "", rej.reason), rej, boundary_outcome=rej.reason
        )
    m04 = render_citation(answer.citation, live_provider)
    boundary = "" if m04.rendered else m04.abstention_reason
    return ReplayOutcome(m04, None, boundary_outcome=boundary)


def replay_pinned_citations(
    answers: List[M02GroundedAnswer],
    live_provider: Callable[[str], str],
) -> List[ReplayOutcome]:
    """Re-evaluate freshness for a batch; stale -> abstention, never stale render."""
    return [chat_py_render_hook(a, live_provider) for a in answers]


def compute_revision(source_id: str, content: str) -> SourceRevision:
    return SourceRevision.compute(source_id, content)


def m02_ground_answer(
    answer_text: str, source_id: str, source_content: str, claim: str
) -> M02GroundedAnswer:
    rev = SourceRevision.compute(source_id, source_content)
    return M02GroundedAnswer(answer_text, Citation(claim, rev))
