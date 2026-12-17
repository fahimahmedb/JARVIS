import unittest

from dev.m04.scoped_document_attempt import check, check_v2, run_document_attempt_v2, SCHEMA, SCHEMA_V2, context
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


class InstanceBinding(AttemptBinding):
    def setUp(self):
        super().setUp()
        self.v1 = self.report
        self.v1ctx = self.ctx
        self.ctx = dict(**self.v1ctx, store_instance_id="1"*64, lease_instance_id="2"*64)
        self.body.update(schema=SCHEMA_V2, store_instance_id=self.ctx["store_instance_id"],
                         lease_instance_id=self.ctx["lease_instance_id"])
        self.pin = digest(canonical(self.body).encode())
        self.report = dict(self.body, receipt_sha256=self.pin)

    def test_equal_legacy_fields_do_not_cross_contexts(self):
        for changed in ({"store_instance_id":"3"*64}, {"lease_instance_id":"4"*64},
                        {"store_instance_id":"5"*64, "lease_instance_id":"6"*64}):
            with self.subTest(changed=changed), self.assertRaises(Refusal):
                check(self.report, **{**self.ctx, **changed}, expected_receipt_sha256=self.pin)

    def test_incomplete_instance_context_refused(self):
        for changed in ({"store_instance_id":None}, {"lease_instance_id":None},
                        {"store_instance_id":7}, {"lease_instance_id":"z"*64}):
            with self.subTest(changed=changed), self.assertRaises(Refusal):
                check(self.report, **{**self.ctx, **changed}, expected_receipt_sha256=self.pin)

    def test_no_downgrade(self):
        with self.assertRaises(Refusal):
            check(self.v1, **self.ctx, expected_receipt_sha256=self.v1["receipt_sha256"])
        with self.assertRaises(Refusal):
            check(self.report, **self.v1ctx, expected_receipt_sha256=self.pin)

    def test_spurious_v1_context_fields_rejected(self):
        report = dict(self.report, schema=SCHEMA)
        payload = {k: v for k,v in report.items() if k != "receipt_sha256"}
        report["receipt_sha256"] = digest(canonical(payload).encode())
        with self.assertRaises(Refusal):
            check(report, **self.v1ctx, expected_receipt_sha256=report["receipt_sha256"])

    def test_strict_entry_requires_both_instance_values(self):
        self.assertTrue(check_v2(self.report, **self.ctx, expected_receipt_sha256=self.pin))
        with self.assertRaises(Refusal):
            check_v2(self.v1, **self.v1ctx, store_instance_id=None, lease_instance_id=None,
                     expected_receipt_sha256=self.v1["receipt_sha256"])
        with self.assertRaises(Refusal):
            run_document_attempt_v2(None, None, None, **self.v1ctx,
                                    store_instance_id=None, lease_instance_id=None)
