"""Rerank only useful D04 fixture work after a covered negative or a changed basis.

A current verified export and current offers are supplied independently. A prior
negative is never carried across an export boundary. Advisory only; no queue,
admission, terminal receipt, source read, or shared state mutation.
"""
from dataclasses import dataclass
import json

from tools import m02_d04_information as astra
from tools import m02_d04_negative_addendum as proof
from tools import m02_d04_next_observation as d04


@dataclass(frozen=True)
class CoveredAbsence:
    manifest: bytes
    manifest_pin: str
    witness: bytes
    witness_pin: str
    controller_binding: dict
    admitted_request: bytes


_MANIFEST_FIELDS = {
    "schema", "project", "task_id", "source_commit", "objective_version", "request_digest",
    "queue_order_sha256", "origin_sha256", "work_budget", "verification_reserve",
    "basis_task_id", "basis_report_sha256",
}


def _manifest(a):
    d04.need(type(a) is CoveredAbsence and type(a.manifest) is bytes and 0 < len(a.manifest) <= 16_384
             and d04.matches(d04.HEX64, a.manifest_pin) and d04._hash(a.manifest) == a.manifest_pin,
             "ADDENDUM_MANIFEST_PIN_REQUIRED")
    m = json.loads(a.manifest.decode("utf-8"), object_pairs_hook=d04._unique,
                   parse_constant=d04._nonfinite)
    d04.need(type(m) is dict and m.keys() == _MANIFEST_FIELDS
             and m["schema"] == "JARVIS-M03-D04-ADVISORY-MANIFEST/1"
             and d04.matches(d04.HEX64, m["basis_task_id"])
             and d04.matches(d04.HEX64, m["basis_report_sha256"])
             and m["task_id"] != m["basis_task_id"]
             and type(m["objective_version"]) is int and 0 < m["objective_version"] < 2**31
             and type(m["work_budget"]) is type(m["verification_reserve"]) is int
             and 0 <= m["verification_reserve"] < m["work_budget"] <= 128,
             "ADDENDUM_MANIFEST_INVALID")
    return m


def _apply_current_absence(current, pin, a, findings, identity, results, observations):
    path, queries, group = proof._single_file_request(
        a.admitted_request, a.controller_binding["request_digest"], lower=1, upper=4)
    reduce = proof.narrow_absence if len(queries) == 1 else proof.narrow_grouped_absence
    result = reduce(current, expected_basis_sha256=pin, negative=a.witness,
                    expected_negative_sha256=a.witness_pin,
                    controller_binding=a.controller_binding, requested_bytes=a.admitted_request)
    d04.need(result["status"] in ("LITERAL_BOUNDS_NARROWED", "GROUPED_LITERAL_BOUNDS_NARROWED",
                                  "NO_NEW_LITERAL_INFORMATION"), "CURRENT_ABSENCE_NOT_ESTABLISHED")
    updated = 0
    for query in queries:
        d04.need(query in findings and identity.get(path) == group, "CURRENT_ABSENCE_OUTSIDE_SUBJECT")
        if group in observations[query]:
            # The pinned reducer already refused positive contradictions.
            continue
        row = results[query]
        lower, upper, threshold = (row["matching_contents_min"],
                                    row["matching_contents_max"] - 1, row["threshold"])
        d04.need(0 <= lower <= upper, "CURRENT_ABSENCE_BOUNDS_NOT_COHERENT")
        row["matching_contents_max"] = upper
        row["literal_verdict"] = "MET" if lower >= threshold else "BELOW" if upper < threshold else "UNKNOWN"
        observations[query].add(group)
        updated += 1
    return updated


def _prepare(current, expected_current_sha256, controls, astra_source, addendum):
    brief, findings, identity = d04._open_capture(current, expected_current_sha256)
    budget, reserve, offers = astra._controls(controls, expected_current_sha256, identity, findings)
    results = {q: d04._next(*f, identity, brief["minimum_distinct_contents"])
               for q, f in findings.items()}
    observations = {q: {identity[p] for p in set(got) | absent}
                    for q, (_, got, absent, _) in findings.items()}
    updates, witness_pin, context = 0, None, "CURRENT_EXPORT_ONLY"
    if addendum is not None:
        manifest = _manifest(addendum)
        if manifest["basis_report_sha256"] == expected_current_sha256:
            b = addendum.controller_binding
            d04.need(manifest["basis_task_id"] == brief["task_id"]
                     and d04.canonical([manifest[k] for k in ("project", "task_id", "source_commit",
                                                               "objective_version", "request_digest", "origin_sha256")])
                     == d04.canonical([b[k] for k in ("project", "task_id", "source_commit",
                                                     "objective_version", "request_digest", "origin_sha256")])
                     and manifest["queue_order_sha256"] == b["queue_contract_sha256"],
                     "ADDENDUM_MANIFEST_SUBJECT_CHANGED")
            updates = _apply_current_absence(current, expected_current_sha256, addendum, findings,
                                               identity, results, observations)
            witness_pin, context = addendum.witness_pin, "CURRENT_EXPORT_WITH_VERIFIED_ADDENDUM"
        else:
            # Not even a matching path/literal or task/generation can bridge
            # independently pinned exports. Ignore rather than apply it.
            context = "CHANGED_EXPORT_RECOMPUTED_WITHOUT_OLD_ADDENDUM"
    options, skipped = astra._rank(offers, budget - reserve, identity, results, observations, astra_source)
    unresolved = sum(f["literal_verdict"] == "UNKNOWN" for f in results.values())
    status = ("D04_REDECISION_ADVICE_ONLY" if options else
              "PARK_UNRESOLVED_WITHOUT_USEFUL_OFFER" if unresolved else "NO_NEW_LITERAL_READ_NEEDED")
    body = proof._out(status, context=context, current_report_sha256=expected_current_sha256,
                      project=brief["project"], source_commit=brief["commit"],
                      objective_version=brief["objective_version"], task_id=brief["task_id"],
                      request_digest=brief["request_digest"], astra_blob=astra.ASTRA_BLOB,
                      verified_current_addendum_sha256=witness_pin, newly_covered_terms=updates,
                      unresolved_literal_count=unresolved, work_budget=budget, verification_reserve=reserve,
                      options=options, skipped=skipped)
    state = dict(body, redecision_sha256=d04._hash(d04.canonical((body, offers))))
    return state, brief, identity, offers, results, observations


def redecide(current, *, expected_current_sha256, controls, astra_source, addendum=None):
    """Offer only a fresh recommendation; an unresolved question stays unresolved.

    The caller must pass the known current SHA, current controls, and, for an
    optional negative, the independently secured controller pins. That snapshot
    is not a lease; live STOP/provenance checks are still the controller's job.
    """
    if type(controls) is dict and controls.get("running") is False:
        return proof._out("STOP")
    try:
        return _prepare(current, expected_current_sha256, controls, astra_source, addendum)[0]
    except d04.Refusal as exc:
        return proof._out("UNKNOWN", reason=str(exc))
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError, AttributeError):
        return proof._out("UNKNOWN", reason="UNREPRESENTABLE_D04_CURRENT_CONTEXT")


def certify_current(current, *, expected_current_sha256, controls, astra_source, addendum=None,
                    expected_redecision_sha256, query, astra_information):
    """Certify a named current question, never schedule its conditional reads."""
    if type(controls) is dict and controls.get("running") is False:
        return proof._out("STOP")
    try:
        redecision, brief, identity, offers, results, observations = _prepare(
            current, expected_current_sha256, controls, astra_source, addendum)
        d04.need(d04.matches(d04.HEX64, expected_redecision_sha256)
                 and redecision["redecision_sha256"] == expected_redecision_sha256,
                 "CONDITIONAL_REDECISION_CHANGED")
        d04.need(d04.query_valid(query) and query in results, "CONDITIONAL_LITERAL_NOT_IN_CURRENT_REPORT")
        p = astra._certify_facts(brief, identity, offers, results[query], observations[query],
                                 query=query, report_pin=expected_current_sha256,
                                 budget=redecision["work_budget"], reserve=redecision["verification_reserve"],
                                 astra_information=astra_information)
        p.update(redecision_sha256=expected_redecision_sha256,
                 verified_current_addendum_sha256=redecision["verified_current_addendum_sha256"],
                 planned_reads_are_conditional=True, automatic_followup=False)
        if p["status"] == "D04_ADAPTIVE_CERTIFICATE_ONLY":
            # Every disclosed first read has the same worst-case optimal cost.
            # Report lower immediate work among ties, without deleting alternatives.
            first = p["choices"]["possible_reads"]
            d04.need(bool(first), "CONDITIONAL_CERTIFICATE_HAS_NO_FIRST_READ")
            least = min(x["work_units"] for x in first)
            p["least_first_work_units"] = least
            p["least_first_offers"] = sorted({o["offer_id"] for x in first if x["work_units"] == least
                                              for o in x["equivalent_offers"]})
        return p
    except d04.Refusal as exc:
        return proof._out("UNKNOWN", reason=str(exc))
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError, AttributeError):
        return proof._out("UNKNOWN", reason="UNREPRESENTABLE_D04_CONDITIONAL_CONTEXT")
