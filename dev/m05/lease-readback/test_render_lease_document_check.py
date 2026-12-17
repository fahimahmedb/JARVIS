import copy
from html.parser import HTMLParser
import json
from pathlib import Path
import unittest

from render_lease_document_check import render_document_check

GOOD = {"status": "VERIFIED_DOCUMENT_RESULT_AVAILABLE", "task_id": "TASK-EXPLICIT-FIXTURE",
        "receipt_sha256": "a" * 64, "result": {
        "schema": "JARVIS-M04-LEASE-DOCUMENT-CHECK/1", "status": "LITERAL_FIELDS_RECOMPUTED",
        "documents": 7, "queries": 14, "matched_terms": 7, "distinct_matched_lines": 7, "total_occurrences": 14}}
AUTH = dict(expected_task_id=GOOD["task_id"], expected_receipt=GOOD["receipt_sha256"], authorized=True)

def synthetic(**d):
    e=copy.deepcopy(GOOD)
    e["result"].update(d)
    return e

def html(envelope, **overrides):
    return render_document_check(envelope, **(AUTH|overrides)).decode()

class Nodes(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags=[]
        self.attrs=[]
    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs+=attrs

class TestRender(unittest.TestCase):
    def test_exact_five_counters(self):
        positive=html(GOOD)
        self.assertIn('data-check-profile="verified-dev"',positive)
        self.assertEqual(positive.count("<dt>"), 5)
        self.assertEqual(positive.count("<dd>7</dd>"), 3)
        self.assertEqual(positive.count("<dd>14</dd>"), 2)
        self.assertIn("ne vaut pas analyse métier ni livraison en production",positive)
        self.assertNotIn(GOOD["task_id"],positive)
        self.assertNotIn(GOOD["receipt_sha256"],positive)
    def test_valid_zero_is_distinct_from_non_delivery(self):
        zero=html(synthetic(matched_terms=0,distinct_matched_lines=0,total_occurrences=0))
        self.assertEqual(zero.count("<dd>0</dd>"),3)
        self.assertIn("Aucune occurrence dans le périmètre",zero)
        self.assertNotIn("Contrôle non disponible",zero)
    def test_null_shape_wrong_task_wrong_receipt_are_identical(self):
        for wrong in (None, {}, GOOD["result"], GOOD|{"task_id":"AUTRE"}, GOOD|{"receipt_sha256":"b"*64}):
            self.assertEqual(html(wrong),html(None))
        self.assertEqual(html(GOOD,expected_task_id=None),html(None))
        self.assertEqual(html(GOOD,expected_receipt="A"*64),html(None))
    def test_explicit_stop_no_result_and_revocation_are_identical(self):
        for wrong in ("STOPPED","WITHHELD","NOT_FOUND","NOT_AUTHORIZED","DONE_VERIFIED"):
            self.assertEqual(html(GOOD|{"status":wrong}),html(None))
        self.assertEqual(html(GOOD,authorized=False),html(None))
        self.assertEqual(html(GOOD,authorized=1),html(None))
    def test_history_is_not_a_current_reply(self):
        self.assertEqual(html(GOOD|{"status":"ARCHIVED"}),html(None))
        self.assertEqual(html(GOOD|{"archived":True}),html(None))
    def test_extra_even_harmless_shape_rejected(self):
        for x in ("path","source","recipient","token","sha","request_id"):
            self.assertEqual(html(synthetic(**{x:"DO-NOT-EXPOSE"})),html(None))
    def test_counts_are_exact_integral_and_bounded(self):
        for d in (dict(documents=6), dict(queries=6), dict(queries=57), dict(matched_terms=15),
                  dict(total_occurrences=0), dict(total_occurrences=9,distinct_matched_lines=10),
                  dict(matched_terms=0),dict(distinct_matched_lines=0),dict(queries=True),
                  dict(matched_terms=7.0),dict(queries="14"),dict(total_occurrences=2**100)):
            with self.subTest(d=d):
                self.assertEqual(html(synthetic(**d)),html(None))
    def test_neutral_does_not_render_old_result(self):
        self.assertIn("<dd>7</dd>",html(GOOD))
        self.assertNotIn("<dd>",html(None))
        self.assertNotIn(GOOD["task_id"],html(None))
    def test_html_has_no_active_components_or_network_resources(self):
        p=Nodes()
        p.feed(html(GOOD))
        self.assertNotIn("form",p.tags)
        self.assertNotIn("script",p.tags)
        self.assertNotIn("iframe",p.tags)
        self.assertFalse(any(k.startswith("on") or k in ("href","src") for k,_ in p.attrs))
        self.assertIn("default-src 'none'",html(GOOD))
    def test_wire_shape_from_real_dev_readback_if_provided(self):
        path=Path(__file__).with_name("m03-live-worker-public-readback.synthetic.json")
        if not path.is_file():
            self.skipTest("Independent M03 capture not present")
        e=json.loads(path.read_bytes())
        expected=json.loads(path.with_name("m03-live-worker-readback-expectation.synthetic.json").read_bytes())
        self.assertEqual(expected["scope"],"synthetic-detached-daemon-authorized-route-dev")
        scope=dict(expected_task_id=expected["expected_task_id"], expected_receipt=expected["expected_receipt_sha256"], authorized=True)
        out=render_document_check(e, **scope).decode()
        denied=render_document_check(e|{"receipt_sha256":"b"*64}, **scope).decode()
        self.assertIn('data-check-profile="unavailable"',denied)
        self.assertIn('data-check-profile="verified-dev"',out)
        self.assertNotIn(e["task_id"],out)
        self.assertNotIn(e["receipt_sha256"],out)

    def test_native_m06_verified_zero_and_isolation(self):
        path=Path(__file__).with_name("m06-native-zero-readback.synthetic.json")
        zero=json.loads(path.read_bytes())
        side=json.loads(path.with_name("m06-native-zero-expectation.synthetic.json").read_bytes())
        actual=json.loads(path.with_name("m03-live-worker-public-readback.synthetic.json").read_bytes())
        expected=json.loads(path.with_name("m03-live-worker-readback-expectation.synthetic.json").read_bytes())
        def render(obj,s):
            return render_document_check(obj, expected_task_id=s["expected_task_id"], expected_receipt=s["expected_receipt_sha256"], authorized=True).decode()
        self.assertIn("Aucune occurrence dans le périmètre",render(zero,side))
        self.assertEqual(render(zero,side).count("<dd>0</dd>"),3)
        self.assertNotIn("<dd>0</dd>",render(actual,expected))
        self.assertEqual(render(zero,expected), render(None,side))
        self.assertEqual(render(actual,side), render(None,expected))

if __name__=="__main__":
    unittest.main()
