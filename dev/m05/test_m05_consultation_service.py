"""Composed DEV test only: use one M03 fixture, no HTTP, device, model or dispatch."""
from contextlib import contextmanager
from html.parser import HTMLParser
import json
import sys
import unittest
from unittest.mock import patch

from jarvis import dashboard, document_bundle_fixture as bundle, m04_mission, m06_review
from jarvis.core import Refusal, canonical, digest
import test_document_bundle_fixture as cases


def setUpModule():
    cases.setUpModule()


class Readable(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.contents = []
        self.tags = []
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)

    def handle_data(self, text):
        self.contents.append(text)


@contextmanager
def consultation(queries=None):
    """Reuse the pinned test controller. No renewal, second claim or finish."""
    f = cases.BundleTests("runTest")
    f.setUp()
    try:
        f.init()
        if queries is not None:
            rows = [dict(r, queries=queries if r["path"] == cases.C else r["queries"]) for r in f.rows]
            f.authorization = f.make_auth(rows=rows)
        a = f.authorization
        gate = bundle.prepare_profiled_fixture_document_bundle(
            f.store, f.memory, task_id=f.ident, expected_owner=cases.OWNER, resolve=f.resolve,
            profile_bytes=canonical(m04_mission.PROFILE).encode())
        gate.assert_ready()
        bound = gate.bind(f.lease())
        event, = f.events()
        original = f.store.status()
        fence = event["profiled_fence_sha256"]
        # A deterministic ID for this isolated test only; never use as a durable identity.
        attempt = digest(b"synthetic-M05-in-process-attempt:" + a.request)

        def observe():
            bound.assert_current()
            row, = f.events()
            task, = f.store.status()["tasks"]
            auth = f.resolve("alpha", f.ident)
            assert task["id"] == row["id"] and task["status"] == "LEASED"
            return dict(project=task["project"], task_id=task["id"], generation=task["generation"],
                        owner=task["owner"], objective_version=json.loads(auth.envelope)["objective_version"],
                        request_digest=digest(auth.request), profiled_fence_sha256=row["profiled_fence_sha256"],
                        attempt_id=attempt)

        expected = observe()
        with patch.object(f.store, "claim", side_effect=AssertionError("second claim")), \
                patch.object(f.store, "finish", side_effect=AssertionError("unexpected finish")), \
                patch.object(f.store, "renew", side_effect=AssertionError("unexpected renewal")), \
                patch.object(f.memory, "read_document", wraps=f.memory.read_document) as reader:
            packet = m04_mission.consume_profiled(bound, a, project="alpha", task_id=f.ident,
                                                   expected_profiled_fence=fence, reader=reader)
            handoff, wires = m04_mission.review_inputs(packet)
            review = m06_review.review(handoff=handoff, wires=wires, sources=dict(cases.SOURCES),
                                       current=lambda: dict(observe(), active=True, stop=False),
                                       expected=expected)
            anchor = digest(canonical({k: v for k, v in review.items() if k != "review_sha256"}).encode())
            assert observe() == expected and anchor == review["review_sha256"]
            assert original == f.store.status()

            def select(path):
                selection = dict(project="alpha", task_id=f.ident, commit=f.env["commit"], path=path,
                                 profiled_fence_sha256=fence)
                selected = m04_mission.select_current_projection(
                    packet, bound, a, selection=selection, expected_profiled_fence=fence)
                return dict(selected=selected, selection=selection, handoff=handoff, review=review,
                            expected_review_sha256=anchor, expected_profiled_fence=fence, bound=bound)

            yield f, select
            f.assertEqual(reader.call_count, handoff["observed_read_count"])
            f.assertEqual(f.events(), [event])
            f.assertEqual(f.store.status()["receipts"], [])
            f.assertEqual(f.store.claim.call_count + f.store.finish.call_count + f.store.renew.call_count, 0)
    finally:
        f.tearDown()


class ComposedConsultation(unittest.TestCase):
    def test_equal_source_bytes_do_not_merge_cards_or_citations(self):
        with consultation() as (f, select):
            before = f.store.status()
            a, b = select(cases.A), select(cases.B)
            for args, shown, hidden in ((a, cases.A, cases.B), (b, cases.B, cases.A)):
                body = dashboard.render_consultation(**args)
                page = Readable(body)
                text = "".join(page.contents)
                self.assertIn(shown, text)
                self.assertNotIn(hidden, text)
                self.assertNotIn(cases.C, text)
                self.assertNotIn("gamma unique proof", text)
                self.assertIn("alpha shared proof", text)
                self.assertIn("1 ligne correspondante", text)
                self.assertIn("0 ligne correspondante", text)
                self.assertIn("Mission non clôturée", text)
                self.assertIn(args["expected_review_sha256"], text)
                for entry in args["review"]["paths"]:
                    self.assertEqual(entry["citation_sha256"] in text, entry["path"] == shown)
                self.assertFalse({"script", "iframe", "a", "img", "form", "button"} & set(page.tags))
                print("ONE_PATH", shown, digest(body.encode()), flush=True)
            substituted = dict(a["selected"], projection=b["selected"]["projection"])
            with self.assertRaises(Refusal):
                dashboard.render_consultation(**dict(a, selected=substituted))
            with self.assertRaises(Refusal):
                dashboard.render_consultation(**dict(a, expected_review_sha256="0"*64))
            self.assertEqual(before, f.store.status())

    def test_distinct_zero_and_no_request(self):
        for queries, expected, excluded in (([], "Aucune recherche demandée", "0 ligne correspondante"),
                                           (["introuvable"], "0 ligne correspondante", "Aucune recherche demandée")):
            with self.subTest(queries=queries), consultation(queries) as (f, select):
                before = f.store.status()
                args = select(cases.C)
                body = dashboard.render_consultation(**args)
                self.assertIn(expected, body)
                self.assertNotIn(excluded, body)
                self.assertNotIn("Citation SHA-256", body)
                self.assertNotIn("gamma unique proof", body)
                self.assertEqual(before, f.store.status())
                print("BRIEF", args["selected"]["status"], digest(body.encode()), flush=True)

    def test_revoked_after_selection_never_returns_previous_page(self):
        with consultation() as (f, select):
            args = select(cases.C)
            self.assertIn("gamma unique proof", dashboard.render_consultation(**args))
            original = f.authorization
            f.authorization = f.make_auth(objective_version=2)
            with self.assertRaisesRegex(Refusal, "^CONSULTATION_UNAVAILABLE$"):
                dashboard.render_consultation(**args)
            f.authorization = original
            with self.assertRaises(Refusal):
                dashboard.render_consultation(**args)

    def test_stop_after_formatting_discards_page_without_replay(self):
        with consultation() as (f, select):
            args = select(cases.A)
            render = dashboard._consultation_page

            def stop_before_return(*inputs):
                html = render(*inputs)
                f.store.stop("alpha")
                return html

            with patch.object(dashboard, "_consultation_page", side_effect=stop_before_return) as call:
                with self.assertRaisesRegex(Refusal, "^CONSULTATION_UNAVAILABLE$"):
                    dashboard.render_consultation(**args)
                self.assertEqual(call.call_count, 1)
            row, = f.store.status()["tasks"]
            self.assertEqual((row["status"], row["reason"]), ("BLOCK", "STOP_EFFECT_OUTCOME_UNKNOWN"))
            with self.assertRaises(Refusal):
                dashboard.render_consultation(**args)


def example():
    """Emit the synthetic C page only; no server or persistence."""
    setUpModule()
    with consultation() as (_, select):
        return dashboard.render_consultation(**select(cases.C))


if __name__ == "__main__":
    if sys.argv[1:] == ["--example"]:
        sys.stdout.buffer.write(example().encode("utf-8"))
    else:
        unittest.main()
