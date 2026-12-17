"""M05 DEV · Reviewed comparison while a real Git/SQLite fixture lease is active."""
from contextlib import contextmanager
from copy import deepcopy
from html.parser import HTMLParser
import json
import sys
import unittest
from unittest.mock import patch

from jarvis.core import Refusal, digest, canonical
from jarvis.m04_mission import review_inputs
from jarvis.m06_review import review
import test_m04_profiled_service as fixtures
import render_brief as view


A, B, C = fixtures.cases.A, fixtures.cases.B, fixtures.cases.C
COMPARE = {A: ["proof", "alpha", "gamma", "delta"],
           B: ["proof", "alpha"], C: ["proof", "gamma", "delta"]}


def setUpModule():
    fixtures.setUpModule()


@contextmanager
def subject(queries=COMPARE):
    with fixtures.subject(queries) as (f, bound, auth, event):
        # Deterministic identity for reproducing this synthetic page only.
        ident = digest(b"synthetic-M05-comparison:" + auth.request)

        def state():
            bound.assert_current()
            row, = f.events()
            env = json.loads(f.resolve("alpha", f.ident).envelope)
            return dict(project=row["project"], task_id=row["id"], owner=row["owner"],
                        generation=row["generation"], objective_version=env["objective_version"],
                        request_digest=env["request_digest"], attempt_id=ident,
                        profiled_fence_sha256=row["profiled_fence_sha256"])

        expected = state()
        packet = fixtures.read(f, bound, auth, event)
        handoff, wires = review_inputs(packet)
        with patch.object(f.memory, "read_document", side_effect=AssertionError("extra read")) as reader:
            receipt = review(handoff=handoff, wires=wires, sources=dict(fixtures.cases.SOURCES),
                             current=lambda: dict(state(), active=True, stop=False), expected=expected)
            anchor = digest(canonical({k: v for k, v in receipt.items() if k != "review_sha256"}).encode())
            f.assertEqual(expected, state())
            f.assertEqual(anchor, receipt["review_sha256"])
            yield f, dict(packet=packet, review=receipt, bound=bound,
                          expected_profiled_fence=event["profiled_fence_sha256"],
                          expected_review_sha256=anchor, expected_attempt_id=ident, minimum_contents=2)
            reader.assert_not_called()


class Cards(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.cards = []
        self.inside = False
        self.tags = []
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if tag == "article":
            self.inside = True
            self.cards.append([])

    def handle_data(self, data):
        if self.inside:
            self.cards[-1].append(data)

    def handle_endtag(self, tag):
        if tag == "article":
            self.inside = False


class Comparison(unittest.TestCase):
    def test_exact_results_without_leaking_paths_or_excerpts(self):
        with subject() as (f, args):
            before = f.store.status()
            html = view.render_brief(**args)
            cards = Cards(html)
            self.assertEqual(len(cards.cards), 4)
            self.assertEqual([tokens[:3] for tokens in cards.cards], [
                ["Seuil atteint", '"proof"', "2 sur 2"],
                ["À compléter", '"alpha"', "1 à 2 sur 2"],
                ["Sous le seuil", '"gamma"', "1 sur 2"],
                ["Sous le seuil", '"delta"', "0 sur 2"]])
            for private in (A, B, C, "alpha shared proof", "gamma unique proof", "supervisor-worker"):
                self.assertNotIn(private, html)
            self.assertIn("3 fichiers correspondants", html)
            self.assertIn("2 fichiers correspondants", html)
            self.assertIn("1 contenu non vérifié", html)
            self.assertIn("Aucune occurrence exacte", html)
            self.assertFalse({"script", "iframe", "a", "img", "form", "button"} & set(cards.tags))
            self.assertEqual(before, f.store.status())

    def test_no_queries_do_not_mean_zero(self):
        with subject({A: [], B: [], C: []}) as (_, args):
            html = view.render_brief(**args)
            self.assertIn("Aucune recherche demandée", html)
            self.assertEqual(Cards(html).cards, [])
            self.assertNotIn("Sous le seuil", html)

    def test_stale_attempt_wrong_threshold_replaced_review_and_swapped_sources(self):
        with subject() as (_, args):
            for key in ("expected_attempt_id", "expected_profiled_fence", "expected_review_sha256"):
                with self.subTest(key=key), self.assertRaisesRegex(Refusal, "^COMPARISON_UNAVAILABLE$"):
                    view.render_brief(**dict(args, **{key: "0" * 64}))
            for value in (True, 0, 4):
                with self.subTest(value=value), self.assertRaises(Refusal):
                    view.render_brief(**dict(args, minimum_contents=value))
            altered = deepcopy(args["review"])
            altered["paths"][0]["citation_sha256"] = None
            with self.assertRaises(Refusal):
                view.render_brief(**dict(args, review=altered))
            altered = deepcopy(args["packet"])
            altered["wires"][A] = altered["wires"][B]
            with self.assertRaises(Refusal):
                view.render_brief(**dict(args, packet=altered))

    def test_exact_text_not_markup_or_direction_override(self):
        with subject({A: ["<script> & \u202e"], B: [], C: []}) as (_, args):
            html = view.render_brief(**args)
            self.assertIn("&lt;script&gt; &amp; \\u202e", html)
            self.assertNotIn("\u202e", html)
            self.assertNotIn("script", Cards(html).tags)

    def test_stop_committed_after_formatting_refuses_handoff(self):
        observed = []
        with self.assertRaisesRegex(Refusal, "^COMPARISON_UNAVAILABLE$"):
            with subject() as (f, args):
                make = view._page

                def stop(report):
                    html = make(report)
                    f.store.stop("alpha")
                    task, = f.store.status()["tasks"]
                    observed.append((task["status"], task["reason"]))
                    return html

                with patch.object(view, "_page", side_effect=stop):
                    view.render_brief(**args)
        self.assertEqual(observed, [("BLOCK", "STOP_EFFECT_OUTCOME_UNKNOWN")])


def example():
    setUpModule()
    with subject() as (_, args):
        return view.render_brief(**args)


if __name__ == "__main__":
    if sys.argv[1:] == ["--example"]:
        sys.stdout.buffer.write(example().encode("utf-8"))
    else:
        unittest.main()
