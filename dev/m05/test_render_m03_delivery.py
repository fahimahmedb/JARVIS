"""Run the M05 UI boundary tests against the published synthetic M03 fixture on stdin."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import runpy
import sys
import unittest


M = runpy.run_path(str(Path(__file__).with_name("render_m03_delivery.py")))
RENDER = M["render"]
FIXTURE = sys.stdin.buffer.read(65_537)
EXPECTED = dict(
    request="D04-synthetic-readback", attempt=1,
    plan_pin="4872af8202d3fc1087c1aaa30dca04946c3be05a3bb7f5efb9ed88b925e362aa",
    delivery_pin="ce5cd449229cfce6b68440746b1ef39cd0d4a3607ee536a1eb0cf14210da60c7",
)


def canonical(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def seal(packet):
    report = packet["report"]
    report.pop("report_sha256", None)
    report["report_sha256"] = hashlib.sha256(canonical(report)).hexdigest()
    packet.pop("delivery_sha256", None)
    packet["delivery_sha256"] = hashlib.sha256(canonical(packet)).hexdigest()
    return packet["delivery_sha256"]


class ReceiptView(unittest.TestCase):
    def assert_no_result(self, raw, **kw):
        with self.assertRaises(ValueError):
            RENDER(raw, **dict(EXPECTED, **kw))

    def test_exact_m03_readback(self):
        html = RENDER(FIXTURE, **EXPECTED)
        self.assertIn("<h1>Remise documentaire relue</h1>", html)
        self.assertIn("Capture historique", html)
        self.assertIn("<dt>Fichiers</dt><dd>7</dd>", html)
        self.assertIn("<dt>Questions</dt><dd>5</dd>", html)
        self.assertIn("pas des conclusions métier", html)
        self.assertIn("STOP actuel ne sont pas établis", html)
        self.assertIn("default-src 'none'", html)
        self.assertEqual(html.count("<summary>"), 1)
        for key in ("commit", "source_receipt_sha256", "handoff_sha256", "literal_review_sha256"):
            self.assertNotIn(json.loads(FIXTURE)["report"][key], html)

    def test_identity_is_not_inferred(self):
        for key,value in (("attempt",2),("attempt",True),("request","D04-neighbor"),("request","<bad>"),
                          ("plan_pin","9"*64),("delivery_pin","2"*64)):
            with self.subTest(key=key,value=value):
                self.assert_no_result(FIXTURE,**{key:value})

    def test_unrecomputed_hash_and_incomplete_input(self):
        edits=(
            FIXTURE.replace(b'"paths":7',b'"paths":8'),
            FIXTURE.replace(b'{"attempt":1',b'{"attempt":1,"attempt":2'),
            b'{}', b'\xff', b'x'*65537,
        )
        for index,raw in enumerate(edits):
            with self.subTest(index=index):
                self.assert_no_result(raw)

    def test_scope_and_shape_refused_even_when_resigned(self):
        mutations=(("status","DELIVERED_LIVE"),("task_finish","COMPLETED"),("authority_granted",True),
                   ("model_used",True),("mission_qualified",True),("mode","REMOTE_MAIN"),
                   ("remote_freshness","CURRENT"),("project","OTHER"),("semantic_claim","GOOD"),
                   ("summary_fr_reviewed",True),("profile_screen_reviewed",True),("independent_authorship","KNOWN"),
                   ("counts",{"paths":7,"distinct_contents":7,"queries":5,"references":7,
                              "displayed_coordinates":7,"bytes":True}),("private_note","DO NOT COPY"))
        for key,value in mutations:
            with self.subTest(key=key):
                packet=json.loads(FIXTURE)
                packet["report"][key]=value
                pin=seal(packet)
                self.assert_no_result(canonical(packet),delivery_pin=pin)

    def test_foreign_envelope_fails_even_with_self_consistent_digest(self):
        for key,value in (("request_id","D04-neighbor"),("attempt",2),("status","DELIVERED_LIVE"),
                          ("schema","other")):
            with self.subTest(key=key):
                packet=json.loads(FIXTURE)
                packet[key]=value
                pin=seal(packet)
                self.assert_no_result(canonical(packet),delivery_pin=pin)


if __name__ == "__main__":
    unittest.main()
