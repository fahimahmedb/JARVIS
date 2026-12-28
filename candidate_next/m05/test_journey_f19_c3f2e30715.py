import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from journey_f19_c3f2e30715 import run_journey, brief_to_snapshot, claim_digest
from v27_grounded_brief_judgment_budget import Refusal as BriefRefusal
from v27_executive_synthesis_view import project, Refusal as ViewRefusal, CRITERIA, KIND_VERIFIED

NOW = 1_700_000_000.0
NOW_ISO = "2023-11-14T22:13:20Z"


def _make_brief(sha="a" * 64, observed=NOW_ISO, basis="EXPLICIT", topic=None):
    crit = topic if (topic and topic in CRITERIA) else CRITERIA[0]
    return {
        "digest": "b" * 64,
        "claims": [
            {"topic": crit, "basis": basis, "statement": "Latency < 50ms", "observed_at": observed,
             "citation": {"source": "perf.log", "path": "perf.log", "line": 1, "receipt_sha256": sha}},
        ],
    }


class TestNominal(unittest.TestCase):
    def test_verified_claim_appears_in_facts(self):
        brief = _make_brief()
        result = run_journey(brief, "snap-1", NOW, 3600)
        view = result["view"]
        self.assertEqual(len(view["facts"]), 1)
        self.assertIn("Latency < 50ms", view["facts"][0]["text"])
        self.assertEqual(view["facts"][0]["source_sha"], "a" * 64)
        self.assertGreaterEqual(result["token_cost"], 1)

    def test_unknown_when_no_sha(self):
        brief = _make_brief(sha="")
        result = run_journey(brief, "snap-2", NOW, 3600)
        view = result["view"]
        self.assertEqual(len(view["facts"]), 0)
        total = len(view["pending"]) + len(view["unknowns"]) + len(view["candidates"])
        self.assertEqual(total, 1)

    def test_unknown_when_stale(self):
        brief = _make_brief(observed="1970-01-01T00:00:00Z")
        result = run_journey(brief, "snap-3", NOW, 3600)
        view = result["view"]
        self.assertEqual(len(view["facts"]), 0)
        self.assertEqual(len(view["unknowns"]), 1)
        self.assertIn("ATTENTION", " ".join(view.get("warnings", [])))


class TestBoundary(unittest.TestCase):
    def test_empty_claims_list(self):
        brief = {"digest": "c" * 64, "claims": []}
        result = run_journey(brief, "snap-4", NOW, 3600)
        self.assertEqual(result["view"]["facts"], [])
        self.assertEqual(result["token_cost"], 0)

    def test_freshness_boundary_exactly_at_limit(self):
        observed = "2023-11-14T21:13:20Z"
        brief = _make_brief(observed=observed)
        result = run_journey(brief, "snap-5", NOW, 3600)
        self.assertEqual(len(result["view"]["facts"]), 1)


class TestNegative(unittest.TestCase):
    def test_malformed_brief_refused(self):
        with self.assertRaises(BriefRefusal):
            brief_to_snapshot("not a dict", "x")

    def test_none_snapshot_raises(self):
        with self.assertRaises(ViewRefusal):
            project(None, NOW)

    def test_empty_string_snapshot_raises(self):
        with self.assertRaises((BriefRefusal, ViewRefusal)):
            run_journey("", "x", NOW, 3600)

    def test_claim_digest_deterministic(self):
        c = {"a": 1, "b": "x"}
        self.assertEqual(claim_digest(c), claim_digest(c))
        self.assertNotEqual(claim_digest(c), claim_digest({"a": 2, "b": "x"}))


if __name__ == "__main__":
    unittest.main()
