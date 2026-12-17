"""M02 DEV: choose what one additional content read could clarify, using Astra.

Inputs are a previously verified synthetic D04 export and separately offered
literal reads with measured-or-declared work units. No acquisition, scheduler,
money, real authority, or automatic re-execution. One optional observation
uses only exact bytes already supplied by the controller.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
from functools import lru_cache
from itertools import product
from pathlib import Path
import re
import sys

from tools import m02_d04_next_observation as d04

ASTRA_BLOB = "37b5a6e3e5b631ede7cb9b7160a07f8571165e9e"
ASTRA_SHA256 = "09b4bb2596808f8283adf5deb515f451dca027350915cd631dbd44ae51749ad2"
INFORMATION_BLOB = "1427f314f6e9a252d89c5e34ab61c243d893ce49"
INFORMATION_SHA256 = "ae172620163a03c34a8b0e979a9b34300d387cff8d3da4668c4f57ebd0e9cc31"
OFFER_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
CONTROL_FIELDS = {"scope", "basis", "running", "work_budget", "verification_reserve", "offers"}


def _base(status, **extra):
    return dict(status=status, scope="synthetic_d04_advice", execution_authorized=False,
                authority_granted=False, task_finish="NOT_EXECUTED", semantic_claim="UNKNOWN",
                **extra)


def _require(test, reason):
    d04.need(test, reason)


def _bounded(value, lower, upper):
    return type(value) is int and lower <= value <= upper


def _pinned_functions(raw, sha256, blob, names, environment):
    """Reuse the selected, immutable, pure Astra functions, no top-level call."""
    _require(type(raw) is bytes and 0 < len(raw) <= 32768
             and hashlib.sha256(raw).hexdigest() == sha256
             and hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() == blob,
             "ASTRA_SOURCE_PIN_MISMATCH")
    source = ast.parse(raw)
    nodes = [node for node in source.body if isinstance(node, ast.FunctionDef) and node.name in names]
    _require(len(nodes) == len(names) and {n.name for n in nodes} == names, "ASTRA_DECLARATION_MISSING")
    session = dict(environment)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<pinned Astra functions>", "exec"), session)
    return session


def _astra_frontier(raw):
    return _pinned_functions(raw, ASTRA_SHA256, ASTRA_BLOB, {"require", "label", "frontier"}, {})["frontier"]


def _controls(value, source, paths, findings):
    _require(type(value) is dict and value.keys() == CONTROL_FIELDS
             and value["scope"] == "synthetic_d04" and value["basis"] == source
             and value["running"] is True, "D04_SCOPE_OR_CONTROL_BASIS_UNKNOWN")
    budget, reserve, items = (value[x] for x in ("work_budget", "verification_reserve", "offers"))
    _require(_bounded(budget, 0, 1000000) and _bounded(reserve, 0, budget)
             and type(items) is list and len(items) <= 32, "D04_WORK_BUDGET_UNKNOWN")
    offers = {}
    for item in items:
        _require(type(item) is dict and item.keys() == {"id", "path", "literals", "work"},
                 "UNREPRESENTABLE_OFFER")
        key, path, literals, work = (item[x] for x in ("id", "path", "literals", "work"))
        _require(d04.matches(OFFER_ID, key) and key not in offers and d04.safe_path(path)
                 and path in paths and _bounded(work, 1, 1000000)
                 and type(literals) is list and 1 <= len(literals) <= 4
                 and all(d04.query_valid(q) and q in findings for q in literals)
                 and len(set(literals)) == len(literals), "UNREPRESENTABLE_OFFER")
        offers[key] = dict(path=path, literals=sorted(literals), work=work)
    return budget, reserve, offers


def _counter_bounds(row):
    """A missing group either increases the lower bound or lowers the upper bound."""
    low, high, threshold = (row[k] for k in
                            ("matching_contents_min", "matching_contents_max", "threshold"))
    return low + 1 >= threshold, high - 1 < threshold


def _screen(offers, room, identity, all_results, observations):
    candidates, skipped = {}, {}
    for key, offer in sorted(offers.items()):
        group = identity[offer["path"]]
        covered = []
        lower = upper = 0
        for query in offer["literals"]:
            if all_results[query]["literal_verdict"] != "UNKNOWN" or group in observations[query]:
                continue
            yes, no = _counter_bounds(all_results[query])
            lower += int(yes and no)
            upper += int(yes or no)
            covered.append(query)
        if not covered:
            skipped[key] = "NO_NEW_LITERAL_INFORMATION"
        elif offer["work"] > room:
            skipped[key] = "OUTSIDE_WORK_BUDGET"
        else:
            candidates[key] = dict(offer_id=key, path=offer["path"], cost_work_units=offer["work"],
                                   source_blob=group[0], source_sha256=group[1],
                                   narrowed_queries=covered, closure_min=lower, closure_max=upper)
    return candidates, skipped


def _rank(offers, room, identity, results, observations, astra_source):
    """Rank the currently useful admitted observations, without known repeats."""
    frontier = _astra_frontier(astra_source)
    candidates, skipped = _screen(offers, room, identity, results, observations)
    # Objectives are non-fungible. More literals checked cannot dominate a
    # different unresolved question just because it has smaller cardinality.
    queries = sorted({q for c in candidates.values() for q in c["narrowed_queries"]})
    _require(len(queries) <= 31, "ASTRA_QUERY_DIMENSIONS_LIMIT")
    levels = {}
    for query in queries:
        yes, no = _counter_bounds(results[query])
        levels[query] = 3 if yes and no else 2 if yes or no else 1
    vectors = {key: tuple(levels[q] if q in cand["narrowed_queries"] else 0 for q in queries)
               + (-cand["cost_work_units"],) for key, cand in candidates.items()}
    keys = frontier(vectors) if candidates else []
    # Preserve rival methods and cost/coverage tradeoffs. Canonicalization
    # binds identity and ordering, not a preference among the winners.
    options = [candidates[key] for key in keys]
    skipped.update({key: "DOMINATED" for key in candidates if key not in keys})
    return options, skipped


def advise(report, *, expected_report_sha256, controls, astra_source):
    """Compare admitted *fixture offers*, never infer an offer from archive content."""
    if type(controls) is dict and controls.get("running") is False:
        return _base("STOP")
    try:
        brief, findings, identity = d04._open_capture(report, expected_report_sha256)
        budget, reserve, offers = _controls(controls, expected_report_sha256, identity, findings)
        results = {q: d04._next(*f, identity, brief["minimum_distinct_contents"])
                   for q, f in findings.items()}
        observations = {q: {identity[path] for path in set(got) | absent}
                        for q, (_, got, absent, _) in findings.items()}
        options, skipped = _rank(offers, budget - reserve, identity, results, observations, astra_source)
        content = _base("D04_ASTRA_FRONTIER_ONLY" if options else "PARK_NO_USEFUL_OFFER",
                        report_sha256=expected_report_sha256, astra_blob=ASTRA_BLOB,
                        project=brief["project"], source_commit=brief["commit"],
                        objective_version=brief["objective_version"],
                        declared_work_budget=budget, reserved_for_verification=reserve,
                        options=options, skipped=skipped)
        stamp = hashlib.sha256(d04.canonical((content, offers))).hexdigest()
        return dict(content, advice_sha256=stamp)
    except d04.Refusal as exc:
        return _base("UNKNOWN", reason=str(exc))
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        return _base("UNKNOWN", reason="UNREPRESENTABLE_D04_INFORMATION_PLAN")


def observe_supplied(report, *, expected_report_sha256, controls, astra_source,
                     expected_advice_sha256, selected_offer, fixture_bytes):
    """Measure one chosen offered bundle on exact pre-supplied fixture bytes."""
    plan = advise(report, expected_report_sha256=expected_report_sha256,
                  controls=controls, astra_source=astra_source)
    if plan["status"] != "D04_ASTRA_FRONTIER_ONLY":
        return plan
    if not d04.matches(d04.HEX64, expected_advice_sha256) or expected_advice_sha256 != plan["advice_sha256"]:
        return _base("UNKNOWN", reason="D04_ADVICE_CHANGED")
    if not d04.matches(OFFER_ID, selected_offer):
        return _base("UNKNOWN", reason="OFFER_NOT_IN_FRONTIER")
    offer = next((x for x in plan["options"] if x["offer_id"] == selected_offer), None)
    if offer is None:
        return _base("UNKNOWN", reason="OFFER_NOT_IN_FRONTIER")
    if (type(fixture_bytes) is not bytes or len(fixture_bytes) > 1024 * 1024
            or hashlib.sha256(fixture_bytes).hexdigest() != offer["source_sha256"]):
        return _base("UNKNOWN", reason="SUPPLIED_BYTES_MISMATCH")
    from jarvis.core import Refusal as FixtureRefusal
    from jarvis.memory import DocumentGrant, document_matches, pinned_document_from_bytes

    try:
        location, blob = offer["path"], offer["source_blob"]
        grant = DocumentGrant(plan["project"], plan["source_commit"], ((location, blob),))
        doc = pinned_document_from_bytes(grant, location, blob, fixture_bytes)
        brief, findings, identity = d04._open_capture(report, expected_report_sha256)
        minimum = brief["minimum_distinct_contents"]
        updated = []
        for q in offer["narrowed_queries"]:
            before = d04._next(*findings[q], identity, minimum)
            count = document_matches(doc, q, 1)["matching_lines"]
            low = before["matching_contents_min"] + int(count > 0)
            high = before["matching_contents_max"] - int(count == 0)
            verdict = "MET" if low >= minimum else "BELOW" if high < minimum else "UNKNOWN"
            updated.append(dict(query=q, literal_lines=count,
                                previous_min=before["matching_contents_min"],
                                previous_max=before["matching_contents_max"],
                                new_min=low, new_max=high, threshold=minimum, literal_verdict=verdict))
    except (FixtureRefusal, ValueError):
        return _base("UNKNOWN", reason="ADDITIONAL_OBSERVATION_UNAVAILABLE")
    return _base("D04_LOCAL_BUNDLE_OBSERVATION", advice_sha256=expected_advice_sha256,
                 source_commit=plan["source_commit"], offer_id=selected_offer, path=location,
                 blob=blob, source_sha256=doc.sha256, literal_results=updated,
                 observed_content_inputs=1, review="NOT_REVIEWED_ADDENDUM")


def _policy_tree(node, actions):
    """Project public conditional choices, without making or executing one."""
    replies = ("PARK", "BELOW", "MET")
    return dict(
        possible_verdicts=[replies[i] for kind, i in node["optima"] if kind == "direct"],
        possible_reads=[dict(source_blob=actions[i][0][0], source_sha256=actions[i][0][1],
                             work_units=actions[i][1], equivalent_offers=actions[i][2],
                             outcomes={"MATCH" if outcome else "ABSENT": _policy_tree(child, actions)
                                       for outcome, child in continuation})
                        for i, _, continuation in node["branches"]])


def _certify_facts(brief, identity, offers, initial, observed, *, query, report_pin,
                   budget, reserve, astra_information):
    """Run the pinned Astra policy on the verified current finite worlds."""
    if initial["literal_verdict"] != "UNKNOWN":
        return _base("D04_LITERAL_ALREADY_DECIDED", literal_verdict=initial["literal_verdict"],
                     report_sha256=report_pin, query=query, work_budget_used=0)
    # Include genuinely unresolved contents even if none is offered: not
    # being able to inspect a group does not remove its possible match.
    unknown = sorted(set(identity.values()) - observed)
    _require(1 <= len(unknown) <= 3, "ASTRA_FINITE_WORLD_BOUND")
    room = budget - reserve
    actions = []
    for obj in unknown:
        options = sorted((item["work"], name, item["path"]) for name, item in offers.items()
                         if identity[item["path"]] == obj and query in item["literals"]
                         and item["work"] <= room)
        if options:
            fee = options[0][0]
            actions.append((obj, fee, [dict(offer_id=key, path=path)
                                       for amount, key, path in options if amount == fee]))
    source = _pinned_functions(astra_information, INFORMATION_SHA256, INFORMATION_BLOB,
                               {"advise"}, {"lru_cache": lru_cache})["advise"]
    worlds = list(product((0, 1), repeat=len(unknown)))
    lower = initial["matching_contents_min"]
    threshold = initial["threshold"]
    met = [lower + sum(bits) >= threshold for bits in worlds]
    reward = budget + 1
    # A wrong decision must be worse than abstention, regardless of cost.
    # A correct conclusion wins over abstention for every in-budget route.
    # This integer encoding is lexicographic priority, not an economic
    # utility estimate or a conversion between cognition and money.
    utility = ((0,) * len(worlds),
               tuple(-reward if pass_ else reward for pass_ in met),
               tuple(reward if pass_ else -reward for pass_ in met))
    coordinates = {obj: i for i, obj in enumerate(unknown)}
    signals = tuple((tuple(bits[coordinates[obj]] for bits in worlds), work)
                    for obj, work, _ in actions)
    result = source(utility, signals, budget, reserve, confirmed=True, current=True,
                    running=True, objective="maximin", depth=2)
    _require(result["status"] == "DEV_ADVICE" and result["execution_authorized"] is False,
             "ASTRA_CONDITIONAL_VALUE_UNKNOWN")
    shared = dict(report_sha256=report_pin, query=query,
                  source_commit=brief["commit"], objective_version=brief["objective_version"],
                  astra_information_blob=INFORMATION_BLOB, bounds_before=[lower, lower + len(unknown)],
                  work_budget=budget, verification_reserve=reserve, worlds=len(worlds))
    if result["guarantee"] <= 0:
        return _base("D04_NO_GUARANTEE_IN_TWO_READS", **shared)
    fee = reward - result["guarantee"]
    _require(1 <= fee <= room, "ASTRA_BUDGET_CONTRADICTION")
    return _base("D04_ADAPTIVE_CERTIFICATE_ONLY", worst_case_work_units=fee,
                 choices=_policy_tree(result, actions), **shared)


def certify_literal(report, *, expected_report_sha256, controls, query, astra_information):
    """Can one named literal be settled with at most two available observations?

    No assumed probabilities. Cost only breaks ties between policies that can
    always decide. Each unresolved exact content is one unknown bit. This is
    an offline conditional proof, never a request to perform either step.
    """
    if type(controls) is dict and controls.get("running") is False:
        return _base("STOP")
    try:
        brief, findings, identity = d04._open_capture(report, expected_report_sha256)
        budget, reserve, offers = _controls(controls, expected_report_sha256, identity, findings)
        _require(d04.query_valid(query) and query in findings, "QUERY_NOT_IN_REVIEWED_REPORT")
        f = findings[query]
        initial = d04._next(*f, identity, brief["minimum_distinct_contents"])
        _, got, absent, _ = f
        observed = {identity[p] for p in set(got) | absent}
        return _certify_facts(brief, identity, offers, initial, observed, query=query,
                              report_pin=expected_report_sha256, budget=budget, reserve=reserve,
                              astra_information=astra_information)
    except d04.Refusal as exc:
        return _base("UNKNOWN", reason=str(exc))
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        return _base("UNKNOWN", reason="UNREPRESENTABLE_D04_ADAPTIVE_PLAN")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--offers", type=Path, required=True, help="explicit offline fixture controls")
    parser.add_argument("--astra-strategy", type=Path, help="pinned local Astra frontier source")
    parser.add_argument("--astra-information", type=Path, help="pinned local Astra strategy for two observations")
    parser.add_argument("--certify-query", help="prove a full decision for this one literal, if possible")
    args = parser.parse_args()
    if args.certify_query is None:
        if args.astra_strategy is None or args.astra_information is not None:
            parser.error("use --astra-strategy for next-read advice")
    elif args.astra_information is None or args.astra_strategy is not None:
        parser.error("use --astra-information with --certify-query")
    from jarvis.core import Refusal as ReadRefusal, read_fixture
    try:
        controls = read_fixture(args.offers.parent, args.offers.name)
        _require(len(controls) <= 16384, "CONTROLS_TOO_LARGE")
        controls = json.loads(controls.decode(), object_pairs_hook=d04._unique,
                              parse_constant=d04._nonfinite)
        if type(controls) is dict and controls.get("running") is False:
            result = _base("STOP")
        else:
            report = sys.stdin.buffer.read(d04.MAX_BYTES + 1)
            if args.certify_query is None:
                astra = read_fixture(args.astra_strategy.parent, args.astra_strategy.name)
                result = advise(report, expected_report_sha256=args.expected_sha256,
                                controls=controls, astra_source=astra)
            else:
                astra = read_fixture(args.astra_information.parent, args.astra_information.name)
                result = certify_literal(report, expected_report_sha256=args.expected_sha256,
                                         controls=controls, query=args.certify_query,
                                         astra_information=astra)
    except d04.Refusal as exc:
        result = _base("UNKNOWN", reason=str(exc))
    except (ValueError, OSError, ReadRefusal, TypeError, RecursionError):
        result = _base("UNKNOWN", reason="D04_LOCAL_INPUT_UNAVAILABLE")
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] in ("D04_ASTRA_FRONTIER_ONLY", "PARK_NO_USEFUL_OFFER",
                                     "D04_LITERAL_ALREADY_DECIDED", "D04_NO_GUARANTEE_IN_TWO_READS",
                                     "D04_ADAPTIVE_CERTIFICATE_ONLY") else 2


if __name__ == "__main__":
    sys.exit(main())
