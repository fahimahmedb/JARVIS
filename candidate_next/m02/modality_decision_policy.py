"""Pure modality route classification over the R09 verified capabilities record.

DEV_CANDIDATE_ONLY. Source requirements: PRODUCT:F04, PRODUCT:F05, PRODUCT:F15,
PRODUCT:F23, INT:INT03. Goal J1 (multimodal). Local nominal/negative tests only:
no live/API/provider/production call, no native qualification without a native
test, no paid route beyond watchdog (this module never admits a paid route at
all), no legacy replay.

Input record shape (the R09 verified capabilities record summary: DS free
text/file, Qwen free image/video/file text output, native speech conditional):

    {"record_id": str, "verification": {"receipt_id": str, "state": str},
     "routes": [{"route": str, "price": "free"|"paid",
                 "cap": {"limit": int, "remaining": int},
                 "input": [modality, ...], "output": modality,
                 "source_policy": [data_class, ...],
                 "auth": {"receipt_id": str, "state": str},
                 "conditional": {"kind": "native_admission",
                                 "admission": {"receipt_id": str,
                                               "state": str}}}]}

Request shape:

    {"modality": str, "output": str,
     "permission": {"state": str, "scopes": [modality, ...]},
     "source": {"data_class": str, "state": str}}

Every route requirement is explicit: exact modality support, user permission and
source policy, a declared price and cap, a verified route auth and, when the
route is conditional, an admitted native admission receipt. Nothing is guessed:
an omitted element stays UNKNOWN (a missing receipt is never evidence of
absence) and an explicit negative (revocation, refusal, cap exhaustion,
unsupported modality, paid price) is never waived. When no verified route/auth
exists the result is BLOCK carrying a proposal addressed to native admission;
this module never yields Director execution and never falls back from a free
route to a paid one.

Deliberately out of scope and distinct: capabilities freshness (B42), queueing
or dispatch (R07), real model evaluation (M06). This module imports nothing,
performs no I/O, calls no model, keeps no state and only classifies.
"""

KIND = "MODALITY_ROUTE_CLASSIFICATION"

ADMITTED = "ADMITTED"
BLOCKED = "BLOCKED"
UNKNOWN = "UNKNOWN"

ROUTE = "ROUTE"
BLOCK = "BLOCK"

OUTPUT_ROUTE = "ROUTE_CLASSIFICATION"
OUTPUT_PROPOSAL = "PROPOSAL_TO_NATIVE_ADMISSION"
OUTPUT_ONLY = "CLASSIFICATION_ONLY"

REQUEST_FIELDS = {"modality", "output", "permission", "source"}
PERMISSION_FIELDS = {"state", "scopes"}
SOURCE_FIELDS = {"data_class", "state"}
RECORD_FIELDS = {"record_id", "verification", "routes"}
ROUTE_FIELDS = {"route", "price", "cap", "input", "output", "source_policy",
                "auth", "conditional"}
CAP_FIELDS = {"limit", "remaining"}
RECEIPT_FIELDS = {"receipt_id", "state"}
CONDITIONAL_FIELDS = {"kind", "admission"}


class PolicyInputError(ValueError):
    """Envelope/schema violation in the caller input; no decision is produced."""


def _envelope(value, label, allowed):
    if type(value) is not dict:
        raise PolicyInputError(label + "_NOT_MAPPING")
    extra = set(value) - allowed
    if extra:
        raise PolicyInputError(label + "_UNKNOWN_FIELD")
    return value


def _list(value, label):
    if type(value) is not list:
        raise PolicyInputError(label + "_NOT_LIST")
    return value


def _text(value):
    return type(value) is str and value != ""


def _count(value):
    return type(value) is int and not isinstance(value, bool) and value >= 0


def _str_list(value):
    return type(value) is list and all(_text(item) for item in value)


def _receipt(entry, label, established="verified"):
    """Return (status, reason) for a receipt-bearing entry, or None when proven.

    A missing or unverifiable receipt is UNKNOWN, never a negative fact: an
    omitted source is not evidence of absence. An explicit refusal counts only
    with its receipt identity (negative evidence cannot be waived, and nothing
    unproven is declared refused either).
    """
    if entry is None:
        return UNKNOWN, label + "_MISSING"
    entry = _envelope(entry, label, RECEIPT_FIELDS)
    if not _text(entry.get("receipt_id")):
        return UNKNOWN, label + "_UNVERIFIED"
    state = entry.get("state")
    if state == established:
        return None
    if state == "refused":
        return BLOCKED, label + "_REFUSED"
    return UNKNOWN, label + "_UNVERIFIED"


def _request_gate(req):
    """(status, reason) for user permission and source policy, or None when ok."""
    permission = req.get("permission")
    if permission is None:
        return UNKNOWN, "PERMISSION_MISSING"
    permission = _envelope(permission, "PERMISSION", PERMISSION_FIELDS)
    state = permission.get("state")
    if state in ("revoked", "refused"):
        return BLOCKED, "PERMISSION_REVOKED"
    if state != "granted":
        return UNKNOWN, "PERMISSION_STATE_UNVERIFIED"
    scopes = permission.get("scopes")
    if scopes is None:
        return UNKNOWN, "PERMISSION_SCOPE_MISSING"
    _list(scopes, "PERMISSION_SCOPE")
    if not _str_list(scopes):
        return UNKNOWN, "PERMISSION_SCOPE_UNVERIFIED"
    if req["modality"] not in scopes:
        return BLOCKED, "PERMISSION_SCOPE_EXCLUDED"

    source = req.get("source")
    if source is None:
        return UNKNOWN, "SOURCE_POLICY_MISSING"
    source = _envelope(source, "SOURCE", SOURCE_FIELDS)
    if source.get("state") in ("revoked", "refused"):
        return BLOCKED, "SOURCE_REVOKED"
    if not _text(source.get("data_class")):
        return UNKNOWN, "SOURCE_POLICY_MISSING"
    if source.get("state") != "active":
        return UNKNOWN, "SOURCE_STATE_UNVERIFIED"
    return None


def _declares(route, modality, request_output):
    """Exact modality declaration only; a partial declaration is UNKNOWN."""
    if route.get("input") is None or route.get("output") is None:
        return False, True
    inputs = _list(route["input"], "ROUTE_INPUT")
    declared_output = route["output"]
    if not _str_list(inputs) or not _text(declared_output):
        return False, True
    return modality in inputs and declared_output == request_output, False


def _route_status(route, data_class):
    """(status, reason) for one declaring route; ADMITTED only when fully proven."""
    if not _text(route.get("route")):
        return UNKNOWN, "ROUTE_NAME_MISSING"

    price = route.get("price")
    if price is None:
        return UNKNOWN, "ROUTE_PRICE_MISSING"
    if price == "paid":
        return BLOCKED, "PAID_ROUTE_NOT_ADMISSIBLE"
    if price != "free":
        return UNKNOWN, "ROUTE_PRICE_UNVERIFIED"

    cap = route.get("cap")
    if cap is None:
        return UNKNOWN, "ROUTE_CAP_MISSING"
    cap = _envelope(cap, "CAP", CAP_FIELDS)
    limit, remaining = cap.get("limit"), cap.get("remaining")
    if not _count(limit) or not _count(remaining):
        return UNKNOWN, "ROUTE_CAP_UNVERIFIED"
    if remaining <= 0:
        return BLOCKED, "CAP_EXHAUSTED"

    policy = route.get("source_policy")
    if policy is None:
        return UNKNOWN, "ROUTE_SOURCE_POLICY_MISSING"
    _list(policy, "ROUTE_SOURCE_POLICY")
    if not _str_list(policy):
        return UNKNOWN, "ROUTE_SOURCE_POLICY_UNVERIFIED"
    if data_class not in policy:
        if data_class == "sensitive":
            return BLOCKED, "SENSITIVE_DATA_NOT_ADMITTED"
        return BLOCKED, "SOURCE_CLASS_NOT_ADMITTED"

    gate = _receipt(route.get("auth"), "ROUTE_AUTH")
    if gate is not None:
        return gate

    conditional = route.get("conditional")
    if conditional is not None:
        conditional = _envelope(conditional, "CONDITIONAL", CONDITIONAL_FIELDS)
        if conditional.get("kind") != "native_admission":
            return UNKNOWN, "CONDITIONAL_KIND_UNVERIFIED"
        gate = _receipt(conditional.get("admission"), "NATIVE_ADMISSION",
                        "admitted")
        if gate is not None:
            return gate
    return ADMITTED, "ROUTE_ADMITTED"


def _decision(decision, state, reason, route, findings, proposal, output_kind):
    return {
        "kind": KIND,
        "decision": decision,
        "state": state,
        "reason": reason,
        "route": route,
        "findings": [dict(finding) for finding in findings],
        "proposal": proposal,
        "output_kind": output_kind,
        "execution_target": None,
        "side_effects": [],
    }


def _proposal(req, reason):
    return {
        "to": "native_admission",
        "action": "REQUEST_NATIVE_ADMISSION",
        "modality": req["modality"],
        "output": req["output"],
        "reason": reason,
    }


def classify(request, record):
    """Classify one request onto one verified route, or BLOCK without guessing.

    Pure function: same inputs give the same decision, neither input is mutated,
    no I/O, no model, no queue, no clock. The decision is a classification, never
    an execution grant: ``execution_target`` is always None and a BLOCK with no
    verified route/auth carries a proposal to native admission, not a Director
    execution.
    """
    if request is None:
        raise PolicyInputError("REQUEST_MISSING")
    req = _envelope(request, "REQUEST", REQUEST_FIELDS)
    if not _text(req.get("modality")) or not _text(req.get("output")):
        raise PolicyInputError("REQUEST_INCOMPLETE")

    gate = _request_gate(req)
    if gate is not None:
        return _decision(BLOCK, gate[0], gate[1], None, [], None, OUTPUT_ONLY)

    if record is None:
        reason = "CAPABILITIES_RECORD_MISSING"
        return _decision(BLOCK, UNKNOWN, reason, None, [],
                         _proposal(req, reason), OUTPUT_PROPOSAL)
    rec = _envelope(record, "RECORD", RECORD_FIELDS)

    gate = _receipt(rec.get("verification"), "CAPABILITIES_VERIFICATION")
    if gate is not None:
        return _decision(BLOCK, gate[0], gate[1], None, [],
                         _proposal(req, gate[1]), OUTPUT_PROPOSAL)

    routes = rec.get("routes")
    if routes is None:
        reason = "CAPABILITIES_ROUTES_MISSING"
        return _decision(BLOCK, UNKNOWN, reason, None, [],
                         _proposal(req, reason), OUTPUT_PROPOSAL)
    _list(routes, "ROUTES")

    candidates = []
    incomplete = False
    for entry in routes:
        route = _envelope(entry, "ROUTE", ROUTE_FIELDS)
        declares, partial = _declares(route, req["modality"], req["output"])
        incomplete = incomplete or partial
        if not declares:
            continue
        status, reason = _route_status(route, req["source"]["data_class"])
        candidates.append((route, status, reason))
    findings = [{"route": route.get("route"), "status": status, "reason": reason}
                for route, status, reason in candidates]

    if not findings:
        if incomplete:
            reason = "MODALITY_SUPPORT_UNVERIFIED"
            state = UNKNOWN
        else:
            reason = "MODALITY_UNSUPPORTED"
            state = BLOCKED
        return _decision(BLOCK, state, reason, None, [],
                         _proposal(req, reason), OUTPUT_PROPOSAL)

    for route, status, reason in candidates:
        if status == ADMITTED:
            cap = route["cap"]
            summary = {
                "route": route["route"],
                "price": route["price"],
                "cap": {"limit": cap["limit"], "remaining": cap["remaining"]},
                "output": route["output"],
            }
            return _decision(ROUTE, ADMITTED, "ROUTE_ADMITTED", summary,
                             findings, None, OUTPUT_ROUTE)

    if any(reason == "PAID_ROUTE_NOT_ADMISSIBLE" for _, _, reason in candidates):
        reason = "NO_FREE_TO_PAID_FALLBACK"
    else:
        reason = candidates[0][2]
    state = BLOCKED if any(status == BLOCKED for _, status, _ in candidates) else UNKNOWN
    return _decision(BLOCK, state, reason, None, findings,
                     _proposal(req, reason), OUTPUT_PROPOSAL)
