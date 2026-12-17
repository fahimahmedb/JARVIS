"""Reconsider a proposed D04 check after a covered negative, without making one."""
from tools import m02_d04_information as astra
from tools import m02_d04_negative_addendum as proof
from tools import m02_d04_next_observation as d04


def assess_followup(basis, *, expected_basis_sha256, controls, astra_source, expected_advice_sha256,
                    offer_id, negative, expected_negative_sha256, controller_binding, requested_bytes):
    """Test whether the advisable original observation is now redundant.

    This function never queues or runs any option, proposes an alternative, clears
    STOP, finishes a task, or treats a negative as a release. The evidence and
    attempt identifiers must come from the trusted controller via separate pins.
    """
    advice=astra.advise(basis,expected_report_sha256=expected_basis_sha256,
                        controls=controls,astra_source=astra_source)
    if advice["status"]=="STOP":
        return proof._out("STOP")
    try:
        d04.need(advice["status"]=="D04_ASTRA_FRONTIER_ONLY"
                 and d04.matches(d04.HEX64,expected_advice_sha256)
                 and advice["advice_sha256"]==expected_advice_sha256,
                 "ORIGINAL_ADVICE_NOT_CURRENT_OR_PINNED")
        offer=next((x for x in advice["options"] if x["offer_id"]==offer_id),None)
        d04.need(offer is not None, "OFFER_NOT_IN_PINNED_FRONTIER")
        # No document/path is taken from the observer's conclusion.
        path, queries, group=proof._single_file_request(requested_bytes,controller_binding["request_digest"],
                                                       lower=1,upper=4)
        d04.need(path==offer["path"] and group==(offer["source_blob"],offer["source_sha256"]),
                 "NEGATIVE_DOES_NOT_MATCH_SELECTED_OFFER")
        witness=(proof.narrow_absence if len(queries)==1 else proof.narrow_grouped_absence)(
            basis,expected_basis_sha256=expected_basis_sha256,negative=negative,
            expected_negative_sha256=expected_negative_sha256,controller_binding=controller_binding,
            requested_bytes=requested_bytes)
        d04.need(witness["status"] in ("LITERAL_BOUNDS_NARROWED","GROUPED_LITERAL_BOUNDS_NARROWED",
                                      "NO_NEW_LITERAL_INFORMATION"), "NEGATIVE_NOT_INDEPENDENTLY_ESTABLISHED")
        checked=set(offer["narrowed_queries"]).intersection(queries)
        d04.need(bool(checked),"NEGATIVE_HAS_NO_USEFUL_LITERAL_IN_SELECTED_OFFER")
        remaining=len(set(offer["narrowed_queries"])-checked)
        return proof._out("NO_RECHECK_NEEDED" if remaining==0 else "SOME_LITERALS_STILL_UNRESOLVED",
                          advice_sha256=expected_advice_sha256,
                          negative_observation_sha256=expected_negative_sha256,
                          covered_original_literals=len(checked), remaining_original_literals=remaining,
                          recommend_repeating_same_offer=False)
    except d04.Refusal as exc:
        return proof._out("UNKNOWN", reason=str(exc))
    except (ValueError,TypeError,KeyError,AttributeError,RecursionError,OverflowError):
        return proof._out("UNKNOWN", reason="UNREPRESENTABLE_POST_NEGATIVE_CONTEXT")
