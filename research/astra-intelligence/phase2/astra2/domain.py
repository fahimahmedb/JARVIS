"""Small closed representations. Free text is never evaluated or treated as fact."""

import re
from .reasoning import fee
from .strategy import label, require, strategic_review


def interpret(view, *, contract, current):
    """Recognize only complete lines of a controller-verified M04 find result.
    Accept the two synthetic fee fields in either order. The grant, version,
    unique source schema and absence of hidden exceptions remain external."""
    unknown = dict(status="UNKNOWN", execution_authorized=False)
    if current is not True or contract != "F-3:EUR:integer:unique:v1":
        return unknown
    try:
        require(
            type(view) is dict
            and view["controller_coverage"] == "COMPLETE_VERIFIED"
            and view["model_coverage"] == "EXCERPTS_ONLY"
            and label(view["source_blob"])
        )
        r = view["search"]
        require(
            r["query"] == "F-3"
            and type(r["omitted"]) is int
            and r["omitted"] == 0
            and r["matching_lines"] == r["shown"] == len(r["matches"]) == 2
        )
        fields = {}
        for hit in r["matches"]:
            require(hit["excerpt_truncated"] is False)
            text = hit["excerpt"]
            require(label(text))
            base = re.fullmatch(
                r"F-3 \| base de calcul (0|[1-9][0-9]{0,8}|[1-9][0-9]{0,2}(?: [0-9]{3}){1,2}) EUR",
                text,
            )
            rate = re.fullmatch(r"F-3 \| taux applicable (0|[1-9][0-9]{0,8}) (pb|%)", text)
            if base:
                fields["base"] = int(base[1].replace(" ", ""))
            elif rate:
                fields["rate"] = (int(rate[1]), rate[2])
        result = fee(fields["base"], *fields["rate"])
        return dict(
            status="REPORTED_ONLY",
            amount=(result.numerator, result.denominator),
            currency="EUR",
            input_unit=fields["rate"][1],
            blob=view["source_blob"],
            claim_status="UNKNOWN",
            execution_authorized=False,
        )
    except (KeyError, ValueError, TypeError):
        return unknown


def choose(payload, *, running, current, pilot, policy):
    """Controller passes a verified native projection and a separate trusted
    policy (never extracted from the payload). No model-authored tools or code."""

    def answer(method, result=None):
        return dict(method=method, result=result, execution_authorized=False)

    if running is False:
        return answer("STOP")
    if running is not True or current is not True or type(policy) is not dict:
        return answer("UNKNOWN")
    if policy.get("material_ambiguity") is True:
        return answer("CLARIFY")
    if policy.get("material_ambiguity") is not False:
        return answer("UNKNOWN")
    if policy.get("evidence_complete") is not True:
        return answer("SEARCH" if policy.get("lookup_admitted") is True else "ABSTAIN")
    contract = policy.get("contract")
    if contract == "M02:pilot:v1" and type(payload) is str:
        try:
            rows = pilot.parse_pilot_json(payload)
            return answer("M02_REFERENCE", pilot.reference(rows))
        except (ValueError, TypeError, RecursionError):
            return answer("UNREPRESENTABLE")
    if contract == "M03:serial:v1" and type(payload) is dict:
        result = strategic_review(
            payload,
            policy.get("budget"),
            policy.get("version"),
            reserve=policy.get("reserve"),
            due=policy.get("due"),
            shared=policy.get("shared"),
            confirmed_scope=policy.get("pin"),
            running=running,
            current=current,
            additive=policy.get("additive"),
            evidence=policy.get("evidence"),
            committed=policy.get("open_claims"),
        )
        return answer(
            "PORTFOLIO"
            if result["status"] in ("DEV_ADVICE", "BASELINE_ONLY")
            else result["status"],
            result,
        )
    if contract == "F-3:EUR:integer:unique:v1":
        result = interpret(payload, contract=contract, current=current)
        return answer(
            "EXACT_FEE" if result["status"] == "REPORTED_ONLY" else "UNREPRESENTABLE", result
        )
    return answer("LINGUISTIC" if contract == "text:advice" else "UNREPRESENTABLE")
