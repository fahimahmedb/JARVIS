"""Tests for M02-M04 revision-pinned citation replay."""
import pathlib
import sys
import unittest
from typing import Callable

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m02_m04_revision_pinned_citation_replay import (  # noqa: E402
    Citation,
    M02GroundedAnswer,
    Rejection,
    SourceRevision,
    chat_py_render_hook,
    compute_revision,
    m02_ground_answer,
    render_citation,
    replay_pinned_citations,
    validate_m02_output,
)


def _fresh_provider(content: str) -> Callable[[str], str]:
    return lambda sid: content


class TestValidateM02Output(unittest.TestCase):
    def test_rejects_missing_binding(self):
        answer = M02GroundedAnswer("t", Citation("c", None))
        rej = validate_m02_output(answer)
        self.assertIsInstance(rej, Rejection)
        self.assertEqual(rej.reason, "citation_lacks_revision_binding")

    def test_rejects_empty_digest(self):
        rev = SourceRevision("", "s")
        rej = validate_m02_output(M02GroundedAnswer("t", Citation("c", rev)))
        self.assertIsNotNone(rej)
        self.assertEqual(rej.reason, "citation_revision_digest_absent")

    def test_accepts_bound_citation(self):
        answer = m02_ground_answer("t", "s", "body", "claim")
        self.assertIsNone(validate_m02_output(answer))


class TestRenderCitation(unittest.TestCase):
    def test_renders_on_match(self):
        answer = m02_ground_answer("t", "s", "body", "claim")
        result = render_citation(answer.citation, _fresh_provider("body"))
        self.assertTrue(result.rendered)
        self.assertIn("claim", result.output)
        self.assertEqual(result.abstention_reason, "")

    def test_abstains_revision_mismatch(self):
        answer = m02_ground_answer("t", "s", "old", "claim")
        result = render_citation(answer.citation, _fresh_provider("new"))
        self.assertFalse(result.rendered)
        self.assertEqual(result.output, "")
        self.assertEqual(result.abstention_reason, "revision_mismatch")

    def test_abstains_source_drift(self):
        rev = compute_revision("a", "x")
        result = render_citation(Citation("c", rev), lambda sid: "y")
        self.assertFalse(result.rendered)
        self.assertEqual(result.abstention_reason, "revision_mismatch")

    def test_abstains_no_binding(self):
        result = render_citation(Citation("c", None), _fresh_provider("x"))
        self.assertFalse(result.rendered)
        self.assertEqual(result.output, "")
        self.assertEqual(result.abstention_reason, "no_revision_binding")

    def test_abstains_empty_digest(self):
        rev = SourceRevision("", "s")
        result = render_citation(Citation("c", rev), _fresh_provider("x"))
        self.assertFalse(result.rendered)
        self.assertEqual(result.abstention_reason, "revision_digest_absent")


class TestChatPyRenderHook(unittest.TestCase):
    def test_nominal_renders_no_rejection(self):
        answer = m02_ground_answer("answer", "src", "doc", "c")
        out = chat_py_render_hook(answer, _fresh_provider("doc"))
        self.assertTrue(out.m04.rendered)
        self.assertIsNone(out.rejection)
        self.assertEqual(out.boundary_outcome, "")

    def test_rejects_before_output_no_binding(self):
        answer = M02GroundedAnswer("t", Citation("c", None))
        out = chat_py_render_hook(answer, _fresh_provider("x"))
        self.assertFalse(out.m04.rendered)
        self.assertEqual(out.m04.output, "")
        self.assertIsNotNone(out.rejection)
        self.assertEqual(out.rejection.reason, "citation_lacks_revision_binding")
        self.assertEqual(out.boundary_outcome, "citation_lacks_revision_binding")

    def test_stale_gives_abstention_not_rejection(self):
        answer = m02_ground_answer("t", "s", "v1", "c")
        out = chat_py_render_hook(answer, _fresh_provider("v2"))
        self.assertFalse(out.m04.rendered)
        self.assertEqual(out.m04.output, "")
        self.assertEqual(out.m04.abstention_reason, "revision_mismatch")
        self.assertIsNone(out.rejection)
        self.assertEqual(out.boundary_outcome, "revision_mismatch")


class TestReplay(unittest.TestCase):
    def test_replay_detects_drift(self):
        answer = m02_ground_answer("t", "s", "orig", "c")
        fresh = replay_pinned_citations([answer], _fresh_provider("orig"))
        self.assertTrue(fresh[0].m04.rendered)
        stale = replay_pinned_citations([answer], _fresh_provider("drifted"))
        self.assertFalse(stale[0].m04.rendered)
        self.assertEqual(stale[0].m04.abstention_reason, "revision_mismatch")
        self.assertIsNone(stale[0].rejection)

    def test_zero_stale_citations_rendered(self):
        answers = [
            m02_ground_answer("t1", "s1", "fresh", "c1"),
            m02_ground_answer("t2", "s2", "old", "c2"),
            M02GroundedAnswer("t3", Citation("c3", None)),
        ]
        contents = {"s1": "fresh", "s2": "changed", "s3": "x"}
        outcomes = replay_pinned_citations(answers, lambda sid: contents[sid])
        rendered = [o for o in outcomes if o.m04.rendered]
        self.assertEqual(len(rendered), 1)
        self.assertEqual(outcomes[1].m04.abstention_reason, "revision_mismatch")
        self.assertIsNotNone(outcomes[2].rejection)

    def test_empty_replay(self):
        self.assertEqual(replay_pinned_citations([], _fresh_provider("x")), [])


class TestComputeRevision(unittest.TestCase):
    def test_deterministic(self):
        self.assertEqual(compute_revision("s", "abc"), compute_revision("s", "abc"))

    def test_different_content_different_digest(self):
        self.assertNotEqual(
            compute_revision("s", "a").content_digest,
            compute_revision("s", "b").content_digest,
        )

    def test_different_source_id_preserved(self):
        self.assertEqual(compute_revision("x", "a").source_id, "x")


if __name__ == "__main__":
    unittest.main()
