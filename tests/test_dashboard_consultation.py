"""M05 offline rendering. Real producer and parser; explicit M03/M06 doubles.

These unit tests do not attest a Store lease, citations or an iPhone. The
composed acceptance run must exercise the actual M03 and M06 modules.
"""
import copy
import hashlib
from html.parser import HTMLParser
import sys
import types
import unittest
from unittest.mock import patch

from jarvis import dashboard
from jarvis.core import Refusal, canonical, digest
from jarvis.hermes_document import document_result, _checked_projection
from jarvis.memory import DocumentGrant, pinned_document_from_bytes


class BoundDouble:
    """No adapter_inputs or claim. The second check can withdraw the read."""
    def __init__(self, description):
        self.description = description
        self.checks = 0
        self.deny_at = None

    def assert_current(self):
        self.checks += 1
        if self.checks == self.deny_at:
            raise Refusal("private fixture detail")

    def describe(self):
        return self.description


def pin(value):
    return digest(canonical(value).encode())


def check_review_double(receipt, *, handoff, expected_sha256):
    body = dict(receipt)
    return (body.pop("review_sha256") == pin(body) == expected_sha256
            and body["profiled_handoff_sha256"] == pin(handoff))


class Page(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.tags = []
        self.text = []
        self.feed(body)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)

    def handle_data(self, data):
        self.text.append(data)


def inputs(queries=("alpha", "ABSENT"), text="alpha preuve locale\n"):
    path = "docs/a.txt"
    data = text.encode("utf-8")
    oid = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    grant = DocumentGrant("alpha", "8" * 40, ((path, oid),))
    spec = types.SimpleNamespace(path=path, queries=queries, blob_oid=oid, sha256=digest(data))
    scope = dict(objective_version=2, envelope_sha256="e"*64, fence_sha256="f"*64,
                 profiled_fence_sha256="a"*64)
    subject = dict(project="alpha", task_id="b"*64)
    selection = dict(**subject, commit=grant.commit, path=path, profiled_fence_sha256="a"*64)
    handoff = dict(**subject, **scope, commit=grant.commit, request_digest="2"*64)
    bound = BoundDouble(dict(**scope, sources=(spec,)))
    raw = None
    status = "NOT_REQUESTED"
    item = dict(path=path, blob=oid, source_sha256=spec.sha256, raw_wire_sha256=None,
                wire_sha256=None, citation_sha256=None, review_status="NOT_REQUESTED")
    if queries:
        args = dict(commit=grant.commit, path=path, find_many=list(queries))
        row = document_result(grant, args,
                              lambda g, p: pinned_document_from_bytes(g, p, oid, data),
                              lambda: True)
        raw = _checked_projection(grant, args, row)
        hits = any(s["matching_lines"] for s in row["searches"])
        item.update(raw_wire_sha256=digest(raw.encode()), wire_sha256=pin(row),
                    review_status="BOUND_TEXT_ONLY" if hits else "NO_LITERAL_MATCH",
                    citation_sha256="d"*64 if hits else None)
        status = "ONE_LOCAL_FIXTURE_PROJECTION"
    selected = dict(path=path, projection=raw, status=status, profiled_fence_sha256="a"*64,
                    authority_granted=False, task_finish="NOT_EXECUTED")
    review = dict(**subject, **scope, subject_commit=grant.commit, status="DEV_TEXT_REVIEWED",
                  schema="D04-M06-SERVICE-REVIEW/1",
                  authority_granted=False, claim="UNKNOWN", task_finish="NOT_EXECUTED", request_digest="2"*64,
                  profiled_handoff_sha256=pin(handoff), paths=[item])
    expected = pin(review)
    review["review_sha256"] = expected
    return dict(selected=selected, selection=selection, handoff=handoff, review=review, bound=bound,
                expected_review_sha256=expected, expected_profiled_fence="a"*64)


class DashboardConsultationTests(unittest.TestCase):
    def setUp(self):
        doubles = {
            "jarvis.document_bundle_fixture": types.SimpleNamespace(Bound=BoundDouble),
            "jarvis.m06_review": types.SimpleNamespace(check_review=check_review_double),
        }
        patcher = patch.dict(sys.modules, doubles)
        patcher.start()
        self.addCleanup(patcher.stop)

    def fail_closed(self, values):
        with self.assertRaisesRegex(Refusal, "^CONSULTATION_UNAVAILABLE$"):
            dashboard.render_consultation(**values)

    def test_feature_available(self):
        self.assertTrue(callable(getattr(dashboard, "render_consultation", None)))

    def test_selected_excerpt_and_zero_are_readable_but_never_task_success(self):
        v = inputs()
        before = copy.deepcopy({k: a for k, a in v.items() if k != "bound"})
        body = dashboard.render_consultation(**v)
        page = Page(body)
        self.assertEqual(v["bound"].checks, 2)
        self.assertEqual(before, {k: a for k, a in v.items() if k != "bound"})
        for value in ("docs/a.txt", "alpha preuve locale", "1 ligne correspondante",
                      "0 ligne correspondante", "Mission non clôturée", "Relecture M06",
                      v["expected_review_sha256"], v["expected_profiled_fence"]):
            self.assertIn(value, "".join(page.text))
        self.assertNotIn("DONE_VERIFIED", body)
        self.assertFalse({"form", "button", "a", "script", "iframe", "img"} & set(page.tags))
        self.assertIn("default-src 'none'", body)
        self.assertEqual(page.tags.count("details"), 1)

    def test_absence_of_search_is_not_a_zero_or_a_citation(self):
        no_search = dashboard.render_consultation(**inputs(()))
        self.assertIn("Aucune recherche demandée", no_search)
        self.assertNotIn("0 ligne", no_search)
        self.assertNotIn("Citation SHA-256", no_search)
        zero = dashboard.render_consultation(**inputs(("introuvable",)))
        self.assertIn("0 ligne correspondante", zero)
        self.assertIn("Aucune ligne trouvée", zero)
        self.assertNotIn("Citation SHA-256", zero)
        self.assertNotIn("alpha preuve locale", zero)

    def test_untrusted_text_stays_text_and_hidden_direction_is_visible(self):
        body = dashboard.render_consultation(**inputs(("<exemple>",),
                    "<exemple> texte synthétique & accents \u202e\n"))
        self.assertNotIn("exemple", Page(body).tags)
        self.assertIn("&lt;exemple&gt; texte synthétique &amp; accents [U+202E]", body)
        self.assertNotIn("\u202e", body)

    def test_visible_limits_and_omissions(self):
        body = dashboard.render_consultation(**inputs(("alpha",),
                    "alpha ancien\nalpha second\nalpha troisième\nalpha " + "x"*300))
        self.assertNotIn("alpha ancien", body)
        self.assertIn("4 lignes correspondantes", body)
        self.assertIn("Autres lignes non montrées : 1", body)
        self.assertIn("extrait tronqué", body)

    def test_changed_selection_context_or_proof_is_refused(self):
        for obj, field, value in (
            ("selection", "task_id", "0"*64), ("selection", "project", "beta"),
            ("selection", "path", "evidence/b.txt"), ("selection", "commit", "7"*40),
            ("selection", "profiled_fence_sha256", "9"*64), ("selection", "extra", "ignored?"),
            ("handoff", "objective_version", 3), ("selected", "path", "brief.txt"),
            ("selected", "authority_granted", True), ("selected", "task_finish", "DONE"),
            ("selected", "status", "NOT_REQUESTED"), ("selected", "review", {}),
            ("review", "claim", "SUCCESS"), ("review", "review_sha256", "0"*64),
        ):
            with self.subTest(obj=obj, field=field):
                values = inputs()
                values[obj][field] = value
                self.fail_closed(values)

    def test_exact_bytes_and_no_archive_replay(self):
        for key in ("expected_review_sha256", "expected_profiled_fence"):
            v = inputs()
            v[key] = "0"*64
            self.fail_closed(v)
        v = inputs()
        v["selected"]["projection"] += "\n"
        self.fail_closed(v)
        v = inputs(())
        v["selected"]["projection"] = inputs()["selected"]["projection"]
        self.fail_closed(v)
        v = inputs()
        v["bound"].description["profiled_fence_sha256"] = "0"*64
        self.fail_closed(v)
        v = inputs()
        v["bound"].description["sources"][0].queries = ("autre",)
        self.fail_closed(v)

    def test_stop_before_or_during_render_discloses_no_cached_first_page(self):
        dashboard.render_consultation(**inputs())
        for check in (1, 2):
            v = inputs()
            v["bound"].deny_at = check
            self.fail_closed(v)
            self.assertEqual(v["bound"].checks, check)

    def test_no_render_without_current_bound_or_verifier(self):
        v = inputs()
        v["bound"] = None
        self.fail_closed(v)
        for name in ("jarvis.document_bundle_fixture", "jarvis.m06_review"):
            with patch.dict(sys.modules, {name: None}):
                self.fail_closed(inputs())


if __name__ == "__main__":
    unittest.main()
