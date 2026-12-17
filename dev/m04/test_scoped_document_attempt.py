import unittest

from dev.m04.scoped_document_attempt import check, SCHEMA, context
from jarvis.core import Refusal, canonical, digest


class AttemptBinding(unittest.TestCase):
    def setUp(self):
        self.ctx=dict(task_id="a"*64,generation=1,ticket_sha256="b"*64)
        self.body=dict(schema=SCHEMA,kind="ACTUAL_HERMES_SYNTHETIC_DOCUMENT_MOCK_PROVIDER",**self.ctx,
                      source_sha256="c"*64,verified_answer_sha256="d"*64,observed=3,line=3)
        self.pin=digest(canonical(self.body).encode())
        self.report=dict(self.body,receipt_sha256=self.pin)

    def test_exact_context(self):
        self.assertTrue(check(self.report,**self.ctx,expected_receipt_sha256=self.pin))

    def test_other_ticket_generation_or_task_refused(self):
        for changed in ({"task_id":"f"*64},{"generation":2},{"ticket_sha256":"9"*64},{"generation":True}):
            with self.assertRaises(Refusal):
                check(self.report,**{**self.ctx,**changed},expected_receipt_sha256=self.pin)

    def test_modified_result_even_self_resealed_refused_against_expected_pin(self):
        body=dict(self.body,observed=8)
        altered=dict(body,receipt_sha256=digest(canonical(body).encode()))
        with self.assertRaises(Refusal):
            check(altered,**self.ctx,expected_receipt_sha256=self.pin)
