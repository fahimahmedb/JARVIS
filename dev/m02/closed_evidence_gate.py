"""Reference-only decision gate over controller-verified facts. No I/O or authority.

The caller supplies the requested operation and revision, independently of any
model proposal. This module never proves the authenticity of those facts, reads
source data, or permits an action or a delivery. It is intentionally limited to
closed advice about independent archived tests, not an open-ended document agent.
"""
import json
import re
from dataclasses import dataclass

_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z")
_MAX_RECORDS = 32
_MAX_PROPOSAL = 8192
_FIELDS = {"recommendation", "references", "usage"}
_TEST = "TEST_ARCHIVE"
_USAGE = "OBSERVATION_USAGE"
_KINDS = {_TEST, _USAGE, "LIVRAISON", "PLAN"}
_RECOMMENDATIONS = {"RECONCILIER", "VERIFIER_USAGE", "ABSTENTION"}


class InvalidEvidence(ValueError):
    """Malformed or ambiguous inputs; do not generate or publish a recommendation."""


def _identifier(value):
    return type(value) is str and _REF.fullmatch(value) is not None


def _unique_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("ambiguous JSON")
        out[key] = value
    return out


@dataclass(frozen=True)
class ProofDecision:
    reason: str
    recommendation: str
    references: tuple[str, ...]
    groups: tuple[tuple[str, ...], ...]

    def advice(self):
        return {
            "recommendation": self.recommendation,
            "references": list(self.references),
            "usage": "NON_ETABLI",
        }


def resolve(records, *, scope, revision):
    """Decide the closed case or explicitly abstain; use no model to do either."""
    if not (_identifier(scope) and _identifier(revision)):
        raise InvalidEvidence("missing controller-held scope/revision")
    if type(records) is not list or not (1 <= len(records) <= _MAX_RECORDS):
        raise InvalidEvidence("unexpected fact set")
    active = []
    relevant_usage = []
    refs = set()
    for row in records:
        if type(row) is not dict:
            raise InvalidEvidence("malformed fact")
        ref, kind = row.get("id"), row.get("type")
        if not (_identifier(ref) and _identifier(row.get("scope")) and _identifier(row.get("revision"))
                and type(kind) is str and kind in _KINDS):
            raise InvalidEvidence("malformed fact identity")
        if ref in refs:
            raise InvalidEvidence("ambiguous reference")
        refs.add(ref)
        if (row["scope"], row["revision"]) != (scope, revision):
            continue
        if kind == _USAGE:
            relevant_usage.append(ref)
        if kind == _TEST:
            execution, pin, result = row.get("execution"), row.get("observation_pin"), row.get("observation")
            if not (_identifier(execution) and _identifier(pin) and type(result) is str
                    and result in ("PASS", "FAIL")):
                raise InvalidEvidence("malformed archived test")
            active.append((ref, execution, pin, result))

    # Link by either constrained execution identity or observation fingerprint.
    # Their transitive closure is important: an alias can bridge two references.
    pending = active[:]
    groups = []
    while pending:
        group = [pending.pop(0)]
        j = 0
        while j < len(group):
            execution, pin = group[j][1:3]
            linked = [row for row in pending if execution == row[1] or pin == row[2]]
            pending = [row for row in pending if row not in linked]
            group.extend(linked)
            j += 1
        groups.append(tuple(group))
    group_refs = tuple(tuple(row[0] for row in group) for group in groups)

    for group in groups:
        if len({row[3] for row in group}) != 1:
            return ProofDecision("CONFLICT_WITHIN_SAME_OBSERVATION_IDENTITY", "ABSTENTION",
                                 tuple(row[0] for row in group), group_refs)
    if relevant_usage:
        return ProofDecision("CURRENT_USAGE_REQUIRES_DIFFERENT_VERIFIER", "ABSTENTION",
                             tuple(relevant_usage), group_refs)
    outcomes = {group[0][3] for group in groups}
    if outcomes == {"PASS", "FAIL"}:
        representatives = []
        seen = set()
        for group in groups:
            verdict = group[0][3]
            if verdict not in seen:
                representatives.append(group[0][0])
                seen.add(verdict)
        return ProofDecision("CONTRADICTORY_INDEPENDENT_TESTS", "RECONCILIER",
                             tuple(representatives), group_refs)
    if outcomes == {"PASS"}:
        # Cite an exact pair if a duplicate explains why a second result adds nothing.
        chosen = next((group for group in groups if len(group) > 1), groups[0])
        return ProofDecision("CONCORDANT_ARCHIVED_TESTS_USAGE_UNKNOWN", "VERIFIER_USAGE",
                             tuple(row[0] for row in chosen[:2]), group_refs)
    first = (groups[0][0][0],) if groups else ()
    return ProofDecision("NO_SUFFICIENT_IN_SCOPE_PASS", "ABSTENTION", first, group_refs)


def _check_choice(proposal, decision):
    if type(proposal) is not dict or set(proposal) != _FIELDS:
        return ("MALFORMED_PROPOSAL",)
    errors = []
    recommendation = proposal["recommendation"]
    if (type(recommendation) is not str or recommendation not in _RECOMMENDATIONS
            or recommendation != decision.recommendation):
        errors.append("RECOMMENDATION_CONTRADICTS_FACTS")
    refs = proposal["references"]
    if type(refs) is not list or not all(_identifier(ref) for ref in refs):
        errors.append("REFERENCES_MUST_BE_AN_ARRAY_OF_IDENTIFIERS")
    elif len(refs) != len(set(refs)) or set(refs) != set(decision.references):
        errors.append("REFERENCES_MISMATCH")
    if proposal["usage"] != "NON_ETABLI":
        errors.append("CURRENT_USAGE_NOT_PROVEN_BY_ARCHIVED_TESTS")
    return tuple(errors)


def review(raw_proposal, cases):
    """Check verbatim model output against closed facts. Never auto-repair it.

    'reference' here is explicitly the controller-derived baseline for review or
    an independent no-model branch. It is not the model output and not clearance.
    """
    if type(cases) is not list or not (1 <= len(cases) <= 8):
        raise InvalidEvidence("unexpected controller case set")
    baselines = {}
    for case in cases:
        if type(case) is not dict or not _identifier(case.get("id")) or case["id"] in baselines:
            raise InvalidEvidence("invalid or duplicate case id")
        baselines[case["id"]] = resolve(case.get("records"), scope=case.get("scope"), revision=case.get("revision"))
    block = None
    if type(raw_proposal) is not str or len(raw_proposal.encode("utf-8", errors="replace")) > _MAX_PROPOSAL:
        block = "MALFORMED_PROPOSAL_ENVELOPE"
        proposed = {}
    else:
        try:
            wire = json.loads(raw_proposal, object_pairs_hook=_unique_pairs)
        except (ValueError, RecursionError):
            wire = None
        if (type(wire) is not dict or set(wire) != {"cases"} or type(wire["cases"]) is not dict
                or set(wire["cases"]) != set(baselines)):
            block = "MALFORMED_PROPOSAL_ENVELOPE"
            proposed = {}
        else:
            proposed = wire["cases"]
    findings = {}
    for cid, decision in baselines.items():
        errors = (block,) if block is not None else _check_choice(proposed[cid], decision)
        # One invalid case keeps the paired proposal out of downstream processing.
        findings[cid] = {"reason": decision.reason, "reference": decision.advice(),
                         "observation_groups": [list(group) for group in decision.groups],
                         "errors": list(errors)}
    blocked = any(v["errors"] for v in findings.values())
    return {"status": "MODEL_PROPOSAL_BLOCKED" if blocked else "MODEL_PROPOSAL_MATCHES_CLOSED_FACTS",
            # Diagnostics and controller-derived references are not consumer output.
            "validated_suggestion": None if blocked else proposed,
            "cases": findings, "authority_granted": False}
