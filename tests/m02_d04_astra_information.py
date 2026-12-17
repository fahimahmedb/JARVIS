"""M02 information-choice component, exact pinned Astra source required."""
from copy import deepcopy
import hashlib
import itertools
import json
from pathlib import Path
import sys
import unittest

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from jarvis.core import read_fixture
from tools import m02_d04_information as adviser
from test_m02_d04_next_observation import fixture, wire, h, ref

ASTRA = INFORMATION = None


def example(*, extra=True):
    # Both original artifacts with names a/duplicate have exactly these bytes.
    a = b"alpha gamma seed beta critical\n"
    b = b"beta seed\n"
    report = fixture(b)
    if extra:
        for record in report["brief"]["findings"]:
            for citation in record["references"]:
                if citation["path"] in ("docs/a.txt", "duplicate.txt"):
                    citation.update(blob=hashlib.sha1(b"blob %d\0" % len(a) + a).hexdigest(),
                                    source_sha256=h(a))
        target = report["brief"]["findings"][1]
        for q in ("beta", "critical"):
            outer = deepcopy(target)
            outer["query"] = q
            report["brief"]["findings"].append(outer)
    return wire(report), b


def two_unknown():
    old, _ = example(extra=False)
    report = json.loads(old)
    brief = report["brief"]
    extra = "docs/c.txt"
    brief.update(paths=4, distinct_contents=3)
    report["service"]["path_count"] = 4
    brief["path_reviews"].append(dict(path=extra, status="BOUND_TEXT_ONLY", citation_sha256=h(b"seed")))
    for row in brief["findings"]:
        if row["query"] == "alpha":
            row["not_requested_paths"].append(extra)
            row["upper_bound"] = 3
        elif row["query"] == "seed":
            row["matching_paths"].append(extra)
            row["references"].append(ref(extra, b"seed third content\n", 1))
            row["lower_bound"] = row["upper_bound"] = 3
        else:
            row["absent_paths"].append(extra)
    return wire(report)


def certificate(report, options, query="alpha", *, source=None):
    return adviser.certify_literal(report, expected_report_sha256=h(report), controls=options,
                                   query=query, astra_information=INFORMATION if source is None else source)


def proposal(key, literals, work=1, path="docs/b.txt"):
    return {"id": key, "path": path, "literals": list(literals), "work": work}


def controls(report, offers, *, budget=3, reserve=1):
    return dict(scope="synthetic_d04", basis=h(report), running=True,
                work_budget=budget, verification_reserve=reserve, offers=list(offers))


def decide(report, options, *, source=None):
    return adviser.advise(report, expected_report_sha256=h(report), controls=options,
                          astra_source=ASTRA if source is None else source)


def select(result):
    return [x["offer_id"] for x in result["options"]]


class AstraInformationTests(unittest.TestCase):
    def assert_no_authority(self, answer):
        self.assertIs(answer["execution_authorized"], False)
        self.assertIs(answer["authority_granted"], False)
        self.assertEqual(answer["task_finish"], "NOT_EXECUTED")
        self.assertEqual(answer["semantic_claim"], "UNKNOWN")

    def test_equal_cost_grouped_offer_dominates_repeated_single_searches(self):
        report, _ = example()
        ctl = controls(report, [proposal("a", ["alpha"]), proposal("b", ["beta"]),
                                proposal("both", ["beta", "alpha"])])
        answer = decide(report, ctl)
        self.assert_no_authority(answer)
        self.assertEqual(answer["status"], "D04_ASTRA_FRONTIER_ONLY")
        self.assertEqual(select(answer), ["both"])
        self.assertEqual(answer["options"][0]["narrowed_queries"], ["alpha", "beta"])
        self.assertEqual(answer["options"][0]["closure_min"], 2)

    def test_more_terms_does_not_replace_a_different_unresolved_question(self):
        report, _ = example()
        ctl = controls(report, [proposal("more", ["alpha", "beta"]), proposal("critical", ["critical"])])
        answer = decide(report, ctl)
        self.assertEqual(select(answer), ["critical", "more"])

    def test_cheap_broad_tradeoff_and_verification_reserve(self):
        report, _ = example()
        offers = [proposal("cheap", ["alpha"], 1), proposal("broad", ["alpha", "beta"], 2)]
        both = decide(report, controls(report, offers, budget=3, reserve=1))
        self.assertEqual(select(both), ["broad", "cheap"])
        self.assertEqual(select(decide(report, controls(report, offers, budget=2, reserve=1))), ["cheap"])
        park = decide(report, controls(report, offers, budget=2, reserve=2))
        self.assertEqual(park["status"], "PARK_NO_USEFUL_OFFER")
        self.assertEqual(park["skipped"], {"broad": "OUTSIDE_WORK_BUDGET", "cheap": "OUTSIDE_WORK_BUDGET"})

    def test_existing_distinct_content_proof_beats_a_more_convenient_alias(self):
        report, _ = example()
        ctl = controls(report, [proposal("repeat", ["alpha"], path="duplicate.txt"),
                                proposal("determined", ["gamma", "delta"]),
                                proposal("new", ["alpha"])])
        plan = decide(report, ctl)
        self.assertEqual(select(plan), ["new"])
        self.assertEqual(plan["skipped"], dict(repeat="NO_NEW_LITERAL_INFORMATION",
                                               determined="NO_NEW_LITERAL_INFORMATION"))

    def test_untouched_controls_and_order_independent_receipt(self):
        report, _ = example()
        offers = [proposal("one", ["alpha", "beta"]), proposal("two", ["critical"])]
        ctl = controls(report, offers)
        before = deepcopy(ctl)
        one = decide(report, ctl)
        self.assertEqual(ctl, before)
        permuted = controls(report, [proposal("two", ["critical"]),
                                      proposal("one", ["beta", "alpha"])])
        self.assertEqual(one, decide(report, permuted))
        revised = controls(report, offers, budget=10)
        self.assertNotEqual(one["advice_sha256"], decide(report, revised)["advice_sha256"])

    def test_observation_runs_two_queries_on_one_exact_content_input(self):
        report, content = example()
        ctl = controls(report, [proposal("read", ["alpha", "beta"])])
        plan = decide(report, ctl)
        result = adviser.observe_supplied(report, expected_report_sha256=h(report), controls=ctl,
                                          astra_source=ASTRA, expected_advice_sha256=plan["advice_sha256"],
                                          selected_offer="read", fixture_bytes=content)
        self.assert_no_authority(result)
        self.assertEqual(result["status"], "D04_LOCAL_BUNDLE_OBSERVATION")
        self.assertEqual(result["observed_content_inputs"], 1)
        self.assertEqual(result["review"], "NOT_REVIEWED_ADDENDUM")
        observations = {v["query"]: v for v in result["literal_results"]}
        self.assertEqual((observations["alpha"]["literal_verdict"], observations["alpha"]["literal_lines"]),
                         ("BELOW", 0))
        self.assertEqual((observations["beta"]["literal_verdict"], observations["beta"]["literal_lines"]),
                         ("MET", 1))
        self.assertNotIn("options", result)

    def test_non_dominated_subject_and_complete_basis_rechecked_before_observation(self):
        report, content = example()
        ctl = controls(report, [proposal("read", ["alpha", "beta"]), proposal("cheaper", ["alpha"])])
        plan = decide(report, ctl)
        args = dict(expected_report_sha256=h(report), controls=ctl, astra_source=ASTRA,
                    expected_advice_sha256=plan["advice_sha256"],
                    selected_offer="read", fixture_bytes=content)
        for substitute, why in ((dict(fixture_bytes=content + b"!"), "SUPPLIED_BYTES_MISMATCH"),
                                (dict(expected_advice_sha256="f" * 64), "D04_ADVICE_CHANGED"),
                                (dict(selected_offer="cheaper"), "OFFER_NOT_IN_FRONTIER"),
                                (dict(controls=dict(ctl, verification_reserve=0)), "D04_ADVICE_CHANGED")):
            answer = adviser.observe_supplied(report, **dict(args, **substitute))
            self.assertEqual(answer["reason"], why)
            self.assert_no_authority(answer)

    def test_unknown_cost_or_requested_query_never_becomes_an_offer(self):
        report, _ = example()
        for offer in (proposal("x", ["alpha"], 0), proposal("x", ["alpha"], True),
                      proposal("x", ["alpha"], 1.0), proposal("x", ["unreviewed"]),
                      proposal("x", ["alpha"], path="../x"), proposal("x", ["alpha", "alpha"]),
                      proposal("x", ["alpha"], path="unreviewed.txt")):
            answer = decide(report, controls(report, [offer]))
            self.assertEqual(answer["reason"], "UNREPRESENTABLE_OFFER")
            self.assert_no_authority(answer)
        malformed = controls(report, [], budget=1, reserve=2)
        self.assertEqual(decide(report, malformed)["reason"], "D04_WORK_BUDGET_UNKNOWN")

    def test_source_pins_capture_mismatch_and_stop_fail_closed(self):
        report, _ = example()
        ok = controls(report, [proposal("read", ["alpha"])])
        self.assertEqual(decide(report, ok, source=ASTRA + b"\n")["reason"], "ASTRA_SOURCE_PIN_MISMATCH")
        self.assertEqual(decide(report, dict(ok, basis="5" * 64))["reason"], "D04_SCOPE_OR_CONTROL_BASIS_UNKNOWN")
        paused = adviser.advise(None, expected_report_sha256=None, controls={"running": False}, astra_source=None)
        self.assertEqual(paused["status"], "STOP")
        self.assert_no_authority(paused)

    def test_adaptive_branch_stops_after_first_match_and_only_then_saves_second_read(self):
        report = two_unknown()
        offers = [proposal("x", ["alpha"], 1), proposal("y", ["alpha"], 2, "docs/c.txt")]
        plan = certificate(report, controls(report, offers, budget=4, reserve=1))
        self.assert_no_authority(plan)
        self.assertEqual(plan["status"], "D04_ADAPTIVE_CERTIFICATE_ONLY")
        self.assertEqual((plan["worlds"], plan["worst_case_work_units"]), (4, 3))
        self.assertEqual(plan["bounds_before"], [1, 3])
        self.assertEqual(len(plan["choices"]["possible_reads"]), 2)
        for first in plan["choices"]["possible_reads"]:
            yes = first["outcomes"]["MATCH"]
            no = first["outcomes"]["ABSENT"]
            self.assertEqual(yes["possible_verdicts"], ["MET"])
            self.assertEqual(yes["possible_reads"], [])
            self.assertEqual(no["possible_verdicts"], [])
            second, = no["possible_reads"]
            self.assertNotEqual(second["source_blob"], first["source_blob"])
            self.assertEqual(second["outcomes"]["MATCH"]["possible_verdicts"], ["MET"])
            self.assertEqual(second["outcomes"]["ABSENT"]["possible_verdicts"], ["BELOW"])

    def test_no_guarantee_with_too_little_budget_or_missing_offer(self):
        report = two_unknown()
        offers = [proposal("x", ["alpha"], 1), proposal("y", ["alpha"], 2, "docs/c.txt")]
        for possible, budget, reserve in ((offers, 3, 1), (offers[:1], 10, 0), (offers[1:], 10, 0)):
            plan = certificate(report, controls(report, possible, budget=budget, reserve=reserve))
            self.assertEqual(plan["status"], "D04_NO_GUARANTEE_IN_TWO_READS")
            self.assertNotIn("choices", plan)
            self.assert_no_authority(plan)

    def test_guaranteed_worst_cost_matches_two_distinct_prerequisites(self):
        report = two_unknown()
        for x, y, budget in itertools.product((1, 3), (1, 2), range(1, 7)):
            offers = [proposal("x", ["alpha"], x), proposal("y", ["alpha"], y, "docs/c.txt")]
            plan = certificate(report, controls(report, offers, budget=budget, reserve=1))
            if x + y <= budget - 1:
                self.assertEqual(plan["status"], "D04_ADAPTIVE_CERTIFICATE_ONLY")
                self.assertEqual(plan["worst_case_work_units"], x + y)
            else:
                self.assertEqual(plan["status"], "D04_NO_GUARANTEE_IN_TWO_READS")

    def test_already_clear_does_not_consume_astra_or_propose_an_offer(self):
        report, _ = example()
        ctl = controls(report, [proposal("x", ["alpha"])])
        done = certificate(report, ctl, "gamma", source=b"not loaded")
        self.assertEqual(done["status"], "D04_LITERAL_ALREADY_DECIDED")
        self.assertEqual(done["work_budget_used"], 0)
        self.assertEqual(certificate(report, ctl, source=INFORMATION + b"x")["reason"],
                         "ASTRA_SOURCE_PIN_MISMATCH")
        first = certificate(report, ctl)
        self.assertEqual(first["status"], "D04_ADAPTIVE_CERTIFICATE_ONLY")
        self.assertEqual(first["worst_case_work_units"], 1)
        self.assertEqual(first["choices"]["possible_reads"][0]["outcomes"]["ABSENT"]["possible_verdicts"],
                         ["BELOW"])

    def test_rival_query_tradeoffs_match_independent_set_dominance(self):
        report, _ = example()
        qs = ("alpha", "beta", "critical")
        sets = {str(i): set(qs[j] for j in range(len(qs)) if i & (1 << j)) for i in range(1, 8)}
        for factors in itertools.product((1, 2), repeat=len(qs)):
            costs = {name: 1 + sum(factors[qs.index(q)] for q in qs if q not in subset)
                     for name, subset in sets.items()}
            for budget in (1, 2, 4):
                eligible = [name for name, cost in costs.items() if cost <= budget]
                expected = sorted(i for i in eligible if not any(
                    sets[j] >= sets[i] and costs[j] <= costs[i]
                    and (sets[j] > sets[i] or costs[j] < costs[i]) for j in eligible))
                options = [proposal(k, files, costs[k]) for k, files in sets.items()]
                result = decide(report, controls(report, options, budget=budget, reserve=0))
                self.assertEqual(select(result), expected)


def run(raw, information):
    global ASTRA, INFORMATION
    ASTRA, INFORMATION = raw, information
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(AstraInformationTests)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: m02_d04_astra_information.py /path/to/strategy.py /path/to/information.py")
    strategy, information = map(Path, sys.argv[1:])
    sys.exit(run(read_fixture(strategy.parent, strategy.name),
                 read_fixture(information.parent, information.name)))
