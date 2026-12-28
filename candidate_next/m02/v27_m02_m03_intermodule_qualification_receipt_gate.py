"""M02/M03 inter-module qualification receipt handoff gate (pure, stdlib-first)."""
from dataclasses import dataclass
from typing import Any, Mapping, Optional, Tuple

MISSING_M02_RECEIPT = "MISSING_M02_QUALIFICATION_RECEIPT"
MISSING_M03_PROOF = "MISSING_M03_INTEGRATION_PROOF"
STALE_EPOCH = "STALE_OR_CROSS_EPOCH_RECEIPT"
WRONG_MODULE = "WRONG_MODULE"
M02_NOT_QUALIFIED = "M02_NOT_QUALIFIED"
M03_NOT_QUALIFIED = "M03_NOT_QUALIFIED"
REVISION_MISMATCH = "REVISION_MISMATCH"
PROOF_MISMATCH = "INTEGRATION_PROOF_MISMATCH"
INVALID_INPUT = "INVALID_GATE_INPUT"


class ReceiptGateError(ValueError):
    def __init__(self, code: str, message: str = ""):
        self.code = code
        super().__init__(f"{code}: {message}" if message else code)


@dataclass(frozen=True)
class QualificationReceipt:
    receipt_id: str
    module: str
    revision: str
    epoch: str
    qualified: bool = True


@dataclass(frozen=True)
class DecisionReceipt:
    receipt_id: str
    epoch: str
    status: str
    m02_receipt_id: str
    m02_revision: str
    m03_revision: str
    m03_proof_id: str
    modules: Tuple[str, str]


def _raw(obj: Any, name: str) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(name)
    return getattr(obj, name, None)


def _req(obj: Any, name: str, code: str) -> Any:
    value = _raw(obj, name)
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ReceiptGateError(code, f"missing {name}")
    return value


def _first(obj: Any, names: Tuple[str, ...]) -> Any:
    for name in names:
        value = _raw(obj, name)
        if value is not None and not (isinstance(value, str) and not value.strip()):
            return value
    return None


def _require_epoch(expected_epoch: Any) -> str:
    if expected_epoch is None or (isinstance(expected_epoch, str) and not expected_epoch.strip()):
        raise ReceiptGateError(INVALID_INPUT, "expected epoch is required")
    return expected_epoch


def validate_m02_receipt(receipt: Any, expected_epoch: Any,
                         expected_revision: Optional[str] = None) -> dict:
    epoch = _require_epoch(expected_epoch)
    if receipt is None:
        raise ReceiptGateError(MISSING_M02_RECEIPT)
    if _req(receipt, "module", WRONG_MODULE) != "M02":
        raise ReceiptGateError(WRONG_MODULE, "receipt is not M02")
    if _raw(receipt, "qualified") is not True:
        raise ReceiptGateError(M02_NOT_QUALIFIED)
    if _raw(receipt, "epoch") != epoch:
        raise ReceiptGateError(STALE_EPOCH, "M02 receipt epoch does not match gate epoch")
    revision = _req(receipt, "revision", INVALID_INPUT)
    if expected_revision is not None and revision != expected_revision:
        raise ReceiptGateError(REVISION_MISMATCH, "M02 revision mismatch")
    return {"receipt_id": _req(receipt, "receipt_id", INVALID_INPUT),
            "revision": revision, "epoch": epoch}


def decide_m03_integration(m02_receipt: Any, m03_integration_proof: Any, *,
                           expected_epoch: Any,
                           expected_m03_revision: Optional[str] = None) -> DecisionReceipt:
    epoch = _require_epoch(expected_epoch)
    m02 = validate_m02_receipt(m02_receipt, epoch)
    if m03_integration_proof is None:
        raise ReceiptGateError(MISSING_M03_PROOF)
    if _req(m03_integration_proof, "module", WRONG_MODULE) != "M03":
        raise ReceiptGateError(WRONG_MODULE, "integration proof is not M03")
    if _raw(m03_integration_proof, "qualified") is not True:
        raise ReceiptGateError(M03_NOT_QUALIFIED)
    if _raw(m03_integration_proof, "epoch") != epoch:
        raise ReceiptGateError(STALE_EPOCH, "M03 proof epoch does not match gate epoch")
    m03_revision = _req(m03_integration_proof, "revision", INVALID_INPUT)
    if expected_m03_revision is not None and m03_revision != expected_m03_revision:
        raise ReceiptGateError(REVISION_MISMATCH, "M03 revision mismatch")
    linked_m02_id = _first(m03_integration_proof,
                            ("integrates_m02_receipt_id", "m02_receipt_id"))
    if linked_m02_id is None:
        raise ReceiptGateError(MISSING_M03_PROOF, "proof lacks M02 integration link")
    if linked_m02_id != m02["receipt_id"]:
        raise ReceiptGateError(PROOF_MISMATCH, "proof references a different M02 receipt")
    proof_id = _first(m03_integration_proof, ("proof_id", "receipt_id"))
    if proof_id is None:
        raise ReceiptGateError(INVALID_INPUT, "M03 proof id is required")
    decision_id = f"M03-INT:{epoch}:{m02['receipt_id']}:{proof_id}:{m03_revision}"
    return DecisionReceipt(
        receipt_id=decision_id, epoch=epoch, status="QUALIFIED",
        m02_receipt_id=m02["receipt_id"], m02_revision=m02["revision"],
        m03_revision=m03_revision, m03_proof_id=proof_id, modules=("M02", "M03"),
    )
