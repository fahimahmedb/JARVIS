from copy import deepcopy
from hashlib import sha256
import json
import unittest

from closed_evidence_gate import InvalidEvidence
from evidence_sufficiency import SCHEMA, UNKNOWN, compare


Q = {"text": "Which excerpt records a pressure valve closing?", "subject": "benchtop",
     "revision": "r3", "kind": "test", "run": "run7", "window": "dawn",
     "property": "position", "value": "CLOSED"}
SCOPE = {k: Q[k] for k in ("subject", "revision", "kind")}
CLAUSE = {k: Q[k] for k in ("run", "window", "property", "value")}


def row(name, excerpt, **overrides):
    return {"id":name, "excerpt":excerpt, **SCOPE,
            "statements":[{**CLAUSE, "mode":"OBSERVED", "quote":excerpt, **overrides}]}


def run(*rows, q=Q):
    raw = json.dumps({"schema":SCHEMA, "cases":[{"id":"unit", "question":q, "sources":rows}]}).encode()
    report = compare(raw, expected_sha256=sha256(raw).hexdigest())
    assert report["authority_granted"] is False and report["advice_released"] is False
    return report["outcomes"][0]


class SufficiencyTest(unittest.TestCase):
    def test_exact_record_survives_more_similar_hypothesis(self):
        a = row("A1", "At dawn in run7 the shutter registered shut.")
        b = row("B2", "For a pressure valve closing, record this excerpt if the test occurs.",
                mode="CONDITIONAL")
        result = run(a, b)
        self.assertEqual((result["lexical"]["reference"], result["sufficient"]["reference"]), ("B2", "A1"))

    def test_only_a_plausible_matching_plan_does_not_count(self):
        result = run(row("A1", "Pressure valve closing is scheduled at dawn.", mode="PLANNED"))
        self.assertEqual(result["sufficient"]["reason"], "NO_SUFFICIENT_OBSERVATION")

    def test_reported_and_conditional_are_not_direct_observations(self):
        for mode in ("REPORTED", "CONDITIONAL"):
            with self.subTest(mode=mode):
                result = run(row("A1", "The pressure valve closing was reported, not measured.", mode=mode))
                self.assertEqual(result["sufficient"]["reference"], UNKNOWN)

    def test_neighboring_observation_does_not_cover_the_claim(self):
        for span in ({"property":"alarm"}, {"run":"run8"}, {"window":"midday"}):
            with self.subTest(span=span):
                self.assertEqual(run(row("A1", "Pressure valve closing reports available.", **span))
                                 ["sufficient"]["reference"], UNKNOWN)

    def test_exact_fact_contradiction_blocks_both_orders(self):
        a = row("A1", "At dawn, run7 indicator showed pressure valve closure.")
        b = row("B2", "At dawn, run7 indicator showed pressure valve open.", value="OPEN")
        for p in ((a,b), (b,a)):
            with self.subTest(first=p[0]["id"]):
                result = run(*p)["sufficient"]
                self.assertEqual((result["reference"],result["reason"]),
                                 (UNKNOWN,"CONTRADICTORY_OBSERVATION"))
                self.assertEqual(result["support"], ["A1"])
                self.assertEqual(result["against"], ["B2"])

    def test_same_document_can_supply_both_observations_without_winner(self):
        a = row("A1", "Valve logged closed.")
        b = row("B2", "Valve logged open.", value="OPEN")
        a["excerpt"] += " " + b["excerpt"]
        a["statements"] += b["statements"]
        self.assertEqual(run(a)["sufficient"]["reason"], "CONTRADICTORY_OBSERVATION")

    def test_opposite_different_run_does_not_conflict(self):
        a = row("A1", "Measured pressure valve closing.")
        b = row("B2", "Measured pressure valve open in run8.", value="OPEN", run="run8")
        self.assertEqual(run(a,b)["sufficient"]["reference"], "A1")

    def test_two_supporters_do_not_establish_a_unique_source(self):
        a = row("A1","First direct indicator showed shut.")
        b = row("B2","Second direct indicator showed shut.")
        self.assertEqual(run(a,b)["sufficient"]["reason"], "NO_UNIQUE_SUPPORTING_SOURCE")

    def test_scope_is_shared_across_methods(self):
        a = row("A1", "Confirmed pressure valve closing.")
        a["revision"] = "r4"
        result = run(a)
        self.assertEqual(result["eligible_sources"], [])
        self.assertEqual((result["lexical"]["reference"], result["sufficient"]["reference"]),
                         (UNKNOWN, UNKNOWN))

    def test_bad_quote_and_repeated_quote_are_refused(self):
        a = row("A1","Pressure valve closed.", quote="not observed here")
        b = row("B2","Pressure valve closed. Pressure valve closed.", quote="Pressure valve closed.")
        for invalid in (a,b):
            with self.subTest(source=invalid["id"]), self.assertRaises(InvalidEvidence):
                run(invalid)

    def test_overlapping_annotations_are_rejected(self):
        a = row("A1","Measured pressure valve closed.")
        a["statements"].append({**a["statements"][0], "quote":"pressure valve"})
        with self.assertRaises(InvalidEvidence):
            run(a)

    def test_duplicate_source_or_reserved_id_refused(self):
        a = row("A1","Valve measured open.")
        with self.assertRaises(InvalidEvidence):
            run(a,deepcopy(a))
        a["id"] = UNKNOWN
        with self.assertRaises(InvalidEvidence):
            run(a)

    def test_wrong_digest_and_duplicate_json_key_refused(self):
        raw = b'{"schema":"X","schema":"Y","cases":[]}'
        for digest in ("0"*64, sha256(raw).hexdigest()):
            with self.subTest(digest=digest), self.assertRaises(InvalidEvidence):
                compare(raw, expected_sha256=digest)


if __name__ == "__main__":
    unittest.main()
