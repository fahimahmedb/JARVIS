import json
import os
import unittest

from dev.m04.derived_receipt_agent import counters_from_receipt
from dev.m04.l06_review_answer import read_bounded
from jarvis.core import Refusal, canonical


class HistoricalInput(unittest.TestCase):
    def test_refuses_unrelated_or_plain_source_bytes(self):
        for raw in (b"secret original",b'{"counts":{"paths":7,"references":18}}'):
            with self.assertRaises(Refusal):
                counters_from_receipt(raw)

    @unittest.skipUnless(os.environ.get("M04_L06_RECEIPT"),"requires actual redacted M03 report")
    def test_display_restricts_fields_and_rejects_modified_input(self):
        raw=read_bounded(os.environ["M04_L06_RECEIPT"])
        r=counters_from_receipt(raw)
        self.assertEqual((r["documents"],r["references"]),(7,18))
        self.assertEqual(r["rubrique_source"],"Comptages du reçu")
        self.assertFalse(any(x in canonical(r) for x in ("sha256","commit","JARVIS","https","chemin")))
        with self.assertRaises(Refusal):
            counters_from_receipt(raw+b" ")
