"""Journey F19: verified claims visible; evidence disappearance yields explicit unknown."""
import sys, pathlib, json, hashlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m04"))

from v27_grounded_brief_judgment_budget import Refusal as BriefRefusal, claim_token_cost, need
from v27_executive_synthesis_view import (
    project as project_view,
    Refusal as ViewRefusal,
    CRITERIA,
    KIND_VERIFIED,
    KIND_CANDIDATE,
    KIND_PENDING,
)

SCHEMA = "f19/journey_adapter/v1"
_DEFAULT_CRITERION = CRITERIA[0] if CRITERIA else "GENERAL"


def _map_kind(basis: str, has_sha: bool) -> str:
    if basis == "EXPLICIT" and has_sha:
        return KIND_VERIFIED
    if basis == "EXPLICIT":
        return KIND_PENDING
    return KIND_CANDIDATE


def _valid_criterion(topic: str) -> str:
    if topic in CRITERIA:
        return topic
    return _DEFAULT_CRITERION


def brief_to_snapshot(brief: dict, snapshot_id: str, freshness: int = 3600) -> dict:
    """Adapter: convert M04 brief claims into M05 project() snapshot format."""
    need(type(brief) is dict and type(brief.get("claims")) is list, "SNAPSHOT_INPUT_INVALID")
    items = []
    for claim in brief["claims"]:
        need(type(claim) is dict, "SNAPSHOT_INPUT_INVALID")
        citation = claim.get("citation") or {}
        sha = citation.get("receipt_sha256") or None
        basis = claim.get("basis", "EXPLICIT")
        items.append({
            "criterion": _valid_criterion(claim.get("topic", _DEFAULT_CRITERION)),
            "kind": _map_kind(basis, bool(sha)),
            "text": claim.get("statement", ""),
            "observed_at": claim.get("observed_at"),
            "source_sha": sha,
        })
    return {
        "snapshot_id": snapshot_id,
        "source_sha": brief.get("digest") or None,
        "freshness_seconds": freshness,
        "items": items,
    }


def run_journey(brief: dict, snapshot_id: str, now, freshness: int = 3600) -> dict:
    """Full journey: brief -> snapshot -> view. Returns (view_dict, token_cost)."""
    need(type(brief) is dict and type(brief.get("claims")) is list, "BRIEF_MALFORMED")
    cost = sum(claim_token_cost(c) for c in brief["claims"])
    snapshot = brief_to_snapshot(brief, snapshot_id, freshness)
    view = project_view(snapshot, now, freshness)
    return {"view": view.to_dict(), "token_cost": cost}


def claim_digest(claim: dict) -> str:
    raw = json.dumps(claim, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()
