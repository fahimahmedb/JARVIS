import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m02_m03_intermodule_qualification_receipt_gate import (
    DecisionReceipt, QualificationReceipt, ReceiptGateError,
    MISSING_M02_RECEIPT, MISSING_M03_PROOF, STALE_EPOCH, WRONG_MODULE,
    M02_NOT_QUALIFIED, M03_NOT_QUALIFIED, REVISION_MISMATCH,
    PROOF_MISMATCH, INVALID_INPUT, decide_m03_integration,
)


def m02(**overrides):
    data = dict(receipt_id="m02-r1", module="M02", revision="m02-rev", epoch="e1", qualified=True)
    data.update(overrides)
    return QualificationReceipt(**data)


def proof(**overrides):
    data = dict(module="M03", revision="m03-rev", epoch="e1", qualified=True,
                proof_id="m03-proof-1", integrates_m02_receipt_id="m02-r1")
    data.update(overrides)
    return data


class NominalTests(unittest.TestCase):
    def test_qualified_handoff_emits_one_decision_referencing_both_revisions(self):
        d = decide_m03_integration(m02(), proof(), expected_epoch="e1",
                                   expected_m03_revision="m03-rev")
        self.assertIsInstance(d, DecisionReceipt)
        self.assertEqual(d.status, "QUALIFIED")
        self.assertEqual(d.modules, ("M02", "M03"))
        self.assertEqual((d.m02_receipt_id, d.m02_revision), ("m02-r1", "m02-rev"))
        self.assertEqual(d.m03_revision, "m03-rev")
        self.assertEqual(d.m03_proof_id, "m03-proof-1")
        self.assertEqual(d.epoch, "e1")
        self.assertEqual(d.receipt_id, "M03-INT:e1:m02-r1:m03-proof-1:m03-rev")

    def test_mapping_receipts_are_supported_and_deterministic(self):
        m = {"receipt_id": "m02-r1", "module": "M02", "revision": "m02-rev",
             "epoch": "e1", "qualified": True}
        p = proof(m02_receipt_id="m02-r1")
        a = decide_m03_integration(m, p, expected_epoch="e1")
        b = decide_m03_integration(m, p, expected_epoch="e1")
        self.assertEqual(a, b)

    def test_validation_returns_identity_and_epoch_fields(self):
        from v27_m02_m03_intermodule_qualification_receipt_gate import validate_m02_receipt
        self.assertEqual(validate_m02_receipt(m02(), "e1", "m02-rev"),
                         {"receipt_id": "m02-r1", "revision": "m02-rev", "epoch": "e1"})


class BoundaryTests(unittest.TestCase):
    def test_revision_constraints_accept_exact_boundary(self):
        d = decide_m03_integration(m02(), proof(), expected_epoch="e1",
                                   expected_m03_revision="m03-rev")
        self.assertEqual(d.receipt_id, "M03-INT:e1:m02-r1:m03-proof-1:m03-rev")

    def test_missing_expected_epoch_is_invalid_input(self):
        for value in (None, "", "   "):
            with self.subTest(value=value), self.assertRaises(ReceiptGateError) as ctx:
                decide_m03_integration(m02(), proof(), expected_epoch=value)
            self.assertEqual(ctx.exception.code, INVALID_INPUT)

    def test_rejected_m02_revision(self):
        with self.assertRaises(ReceiptGateError) as ctx:
            decide_m03_integration(m02(), proof(), expected_epoch="e1", expected_m03_revision="other")
        self.assertEqual(ctx.exception.code, REVISION_MISMATCH)


class NegativeTests(unittest.TestCase):
    def assertCode(self, code, m, p, **kwargs):
        with self.assertRaises(ReceiptGateError) as ctx:
            decide_m03_integration(m, p, expected_epoch=kwargs.pop("epoch", "e1"), **kwargs)
        self.assertEqual(ctx.exception.code, code)

    def test_missing_m02_receipt(self):
        self.assertCode(MISSING_M02_RECEIPT, None, proof())

    def test_m02_without_m03_integration_proof(self):
        self.assertCode(MISSING_M03_PROOF, m02(), None)
        self.assertCode(MISSING_M03_PROOF, m02(), {"module": "M03", "qualified": True,
                                                   "revision": "m03-rev", "epoch": "e1",
                                                   "proof_id": "p1"})

    def test_stale_or_cross_epoch_m02_receipt(self):
        self.assertCode(STALE_EPOCH, m02(epoch="old"), proof(epoch="old"))
        self.assertCode(STALE_EPOCH, m02(epoch="old"), proof())

    def test_wrong_modules(self):
        self.assertCode(WRONG_MODULE, m02(module="M03"), proof())
        self.assertCode(WRONG_MODULE, m02(), proof(module="M02"))

    def test_unqualified_receipts_and_proof_mismatch(self):
        self.assertCode(M02_NOT_QUALIFIED, m02(qualified=False), proof())
        self.assertCode(M03_NOT_QUALIFIED, m02(), proof(qualified=False))
        self.assertCode(PROOF_MISMATCH, m02(), proof(integrates_m02_receipt_id="other"))

    def test_missing_required_fields(self):
        self.assertCode(INVALID_INPUT, m02(receipt_id=""), proof())
        self.assertCode(STALE_EPOCH, m02(), proof(epoch="e2"))
        self.assertCode(INVALID_INPUT, m02(), proof(proof_id=""))


if __name__ == "__main__":
    unittest.main()
