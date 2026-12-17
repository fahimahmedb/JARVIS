"""M05 · In-process document field for the existing R3 DEV consumer, not a route."""
from jarvis.core import Refusal, digest
from jarvis.m04_mission import review_inputs, select_current_projection
from jarvis.m06_review import check_review
from jarvis.model import strict_json


def read_r3_document(packet, review, *, bound, authorization, selection,
                     expected_profiled_fence, expected_attempt_id, expected_review_sha256):
    """Return only the R3 document pair or None for a valid unrequested path.

    A trusted caller supplies the current attempt, policy, selected path and
    review pin independently. No status, user session, permission, finish or
    active channel is created here. On refusal or attempt change, a consumer
    must drop its previous presentation before accepting another response.
    """
    try:
        selected = select_current_projection(packet, bound, authorization, selection=selection,
                                              expected_profiled_fence=expected_profiled_fence)
        handoff, wires = review_inputs(packet)
        if (check_review(review, handoff=handoff, expected_sha256=expected_review_sha256) is not True
                or type(expected_attempt_id) is not str or review["attempt_id"] != expected_attempt_id):
            raise Refusal("R3_REVIEW_MISMATCH")
        path = selection["path"]
        evidence, = (r for r in review["paths"] if r["path"] == path)
        if selected["status"] == "NOT_REQUESTED":
            if (selected["projection"] is not None or path in wires
                    or evidence["review_status"] != "NOT_REQUESTED"):
                raise Refusal("R3_UNREQUESTED_DATA")
            result = None
        else:
            raw = selected["projection"]
            fingerprint = digest(wires[path])
            if (selected["status"] != "ONE_LOCAL_FIXTURE_PROJECTION"
                    or raw.encode("utf-8") != wires[path]
                    or fingerprint != evidence["raw_wire_sha256"]
                    or evidence["review_status"] not in ("BOUND_TEXT_ONLY", "NO_LITERAL_MATCH")):
                raise Refusal("R3_SELECTED_WIRE_DRIFT")
            result = dict(document=strict_json(raw), document_sha256=fingerprint)
        bound.assert_current()
        return result
    except Exception:
        raise Refusal("R3_DOCUMENT_UNAVAILABLE") from None
