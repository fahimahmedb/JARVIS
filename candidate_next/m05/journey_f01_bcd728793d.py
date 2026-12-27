"""F01 product journey: M01 release inventory -> M05 finish proof adapter."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'm01'))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from release_inventory import build_inventory, inventory_hash, InventoryError
from v27_m05_finish_proofs import make_proof, Refusal


def journey_f01(manifest: dict, *, ref: str = "PRODUCT:F01", summary: str = "inventory verified") -> dict:
    """Execute the full F01 journey: build inventory, then seal a finish proof.

    Step 1 (M01): build_inventory(manifest) -> inventory with inventory_sha256
    Step 2 (M05): make_proof(ref, summary, receipt_sha256=inventory_sha256) -> TargetedProof

    Raises InventoryError if the manifest is invalid (no partial proof is emitted).
    Raises Refusal if the proof construction fails (inventory hash discarded).
    """
    inventory = build_inventory(manifest)
    inv_hash = inventory['inventory_sha256']
    if not inv_hash or len(inv_hash) != 64:
        raise InventoryError("STALE_HASH", "inventory hash is malformed, refusing proof")
    proof = make_proof(ref=ref, summary=summary, receipt_sha256=inv_hash, evidence_path=f"evidence/{ref.replace(':','_' )}.json")
    return {"inventory_sha256": inv_hash, "proof": proof.as_dict(), "step1_ok": True, "step2_ok": True}


def build_valid_manifest() -> dict:
    return {
        "source_version": "2ad3069bc06c",
        "files": [{"path": "lib/core.py", "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", "size": 0, "containment": "package-contained"}]
    }
