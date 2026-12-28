import sys, pathlib, unittest, inspect, json
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m02_m04_grounding_provenance_conflict_quarantine import (
    RetrievalHit, SourceStatus, ConflictAction, ProvenanceConflictQuarantine,
    GroundedResponse, handle_grounding_query, integrate_with_chat)


def _hit(doc_id="d1", text="result", uri="s://a", rev="r1", auth=True):
    return RetrievalHit(doc_id=doc_id, text=text, source_uri=uri, revision=rev, authorized=auth)

def _raw(doc_id="d1", text="result", uri="s://a", rev="r1", auth=True):
    return {"doc_id": doc_id, "text": text, "source_uri": uri, "revision": rev, "authorized": auth}


class TestSignatureContract(unittest.TestCase):
    def test_positional_question_first(self):
        params = list(inspect.signature(handle_grounding_query).parameters.keys())
        self.assertEqual(params[0], "question")
        self.assertEqual(params[1], "m02_retrieval_results")

    def test_return_is_json_serialisable(self):
        res = handle_grounding_query("q", [_raw()], current_revisions={"d1": "r1"})
        json.dumps(res)
        self.assertIn("answer", res)
        self.assertIn("citations", res)
        self.assertIn("conflicts", res)
        self.assertIn("all_quarantined", res)


class TestNonRegression(unittest.TestCase):
    """Verify core behaviors remain stable across refactors."""
    def test_current_hit_still_cites(self):
        r = ProvenanceConflictQuarantine(current_revisions={"d1": "r1"}).render("q", [_hit()])
        self.assertEqual(len(r.citations), 1)
        self.assertFalse(r.all_quarantined)

    def test_stale_still_quarantined(self):
        r = ProvenanceConflictQuarantine(current_revisions={"d1": "rX"}).render("q", [_hit(rev="r1")])
        self.assertTrue(r.all_quarantined)
        self.assertEqual(len(r.citations), 0)

    def test_unauthorized_still_blocked(self):
        r = ProvenanceConflictQuarantine().render("q", [_hit(auth=False)])
        self.assertEqual(len(r.citations), 0)
        self.assertTrue(r.all_quarantined)

    def test_dedup_still_works(self):
        q = ProvenanceConflictQuarantine(current_revisions={"d1": "r1"})
        r = q.render("q", [_hit(), _hit()])
        self.assertEqual(len(r.citations), 1)

    def test_provenance_hash_format(self):
        h = _hit().provenance_hash
        self.assertEqual(len(h), 16)
        self.assertTrue(all(c in "0123456789abcdef" for c in h))


class TestConflictsIncludeSourceUri(unittest.TestCase):
    """QuarantineRecord carries source_uri; serialized conflicts must include it."""
    def test_stale_conflict_has_source_uri(self):
        res = handle_grounding_query("q", [_raw(rev="old")], current_revisions={"d1": "new"})
        self.assertEqual(len(res["conflicts"]), 1)
        self.assertIn("source_uri", res["conflicts"][0])
        self.assertEqual(res["conflicts"][0]["source_uri"], "s://a")

    def test_unauthorized_conflict_has_source_uri(self):
        res = handle_grounding_query("q", [_raw(auth=False, uri="s://x")])
        self.assertEqual(res["conflicts"][0]["source_uri"], "s://x")

    def test_missing_provenance_conflict_has_source_uri(self):
        res = handle_grounding_query("q", [{"doc_id": "", "text": "t", "source_uri": "s://y", "revision": "r"}])
        self.assertEqual(res["conflicts"][0]["source_uri"], "s://y")


class TestNonListInputSafe(unittest.TestCase):
    """handle_grounding_query must not crash on non-list m02_retrieval_results."""
    def test_none_input(self):
        res = handle_grounding_query("q", None)
        self.assertEqual(res["citations"], [])
        self.assertFalse(res["all_quarantined"])

    def test_string_input(self):
        res = handle_grounding_query("q", "not a list")
        self.assertEqual(res["citations"], [])
        self.assertFalse(res["all_quarantined"])

    def test_int_input(self):
        res = handle_grounding_query("q", 42)
        self.assertEqual(res["citations"], [])

    def test_dict_input(self):
        res = handle_grounding_query("q", {"doc_id": "x"})
        self.assertEqual(res["citations"], [])

    def test_list_with_non_dict_items(self):
        res = handle_grounding_query("q", ["str_item", 99, None])
        self.assertEqual(res["citations"], [])
        self.assertTrue(res["all_quarantined"])


class TestIntegrationBridge(unittest.TestCase):
    def test_stale_conflict_no_stale_citation(self):
        res = handle_grounding_query("q", [_raw(rev="old")], current_revisions={"d1": "new"})
        self.assertEqual(len(res["citations"]), 0)
        self.assertTrue(res["all_quarantined"])

    def test_20_paraphrases_preserve_provenance(self):
        for i in range(20):
            res = handle_grounding_query(
                f"q_{i}", [_raw(doc_id=f"d{i}", rev=f"r{i}", uri=f"s://{i}")],
                current_revisions={f"d{i}": f"r{i}"})
            self.assertEqual(res["citations"][0]["revision"], f"r{i}")
            self.assertEqual(res["citations"][0]["source_uri"], f"s://{i}")
            self.assertEqual(len(res["conflicts"]), 0)

    def test_integrate_with_chat_adapter(self):
        ctx = {"session": "abc"}
        res = integrate_with_chat(ctx, "hello", [_raw()], {"d1": "r1"})
        self.assertIn("answer", res)
        self.assertEqual(len(res["citations"]), 1)
        self.assertFalse(res["all_quarantined"])

    def test_integrate_with_chat_stale(self):
        res = integrate_with_chat({}, "q", [_raw(rev="old")], {"d1": "new"})
        self.assertTrue(res["all_quarantined"])
        self.assertEqual(res["citations"], [])


if __name__ == "__main__":
    unittest.main()
