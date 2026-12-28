"""M01 release inventory -> M06 review receipt digest readback gate."""
import re
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

_HEX64_RE = re.compile(r"\A[0-9a-fA-F]{64}\Z")


def extract_inventory_digest(inventory: dict) -> str | None:
    if not isinstance(inventory, dict):
        return None
    evidence = inventory.get("evidence")
    if not isinstance(evidence, dict):
        return None
    digest = evidence.get("fixture_sha256")
    if not isinstance(digest, str) or not _HEX64_RE.match(digest):
        return None
    return digest


def gate_readback(inventory: dict, m06_module) -> dict:
    """Pass M01 inventory digest into M06 read_review_identity gate."""
    digest = extract_inventory_digest(inventory)
    if digest is None:
        return {
            "positive": False,
            "reason": "INVENTORY_DIGEST_MISSING",
            "expected_sha256": None,
            "review_sha256": None,
            "acceptance_state": None,
        }
    if m06_module is None:
        return {
            "positive": False,
            "reason": "M06_OWNER_NOT_AVAILABLE",
            "expected_sha256": digest,
            "review_sha256": None,
            "acceptance_state": None,
        }
    receipt_data = m06_module.build_local_receipt()
    receipt = receipt_data["receipt"]
    handoff = receipt_data["handoff"]
    result = m06_module.read_review_identity(receipt, handoff, digest)
    result["acceptance_state"] = "ACCEPTED" if result.get("positive") else None
    return result


def run_journey(inventory: dict, m06_module) -> dict:
    """End-to-end: M01 digest release -> M06 receipt digest readback."""
    if not isinstance(inventory, dict) or inventory.get("status") != "CONSUMED_LOCAL":
        return {"positive": False, "reason": "INVALID_INVENTORY_STATUS", "acceptance_state": None}
    return gate_readback(inventory, m06_module)
