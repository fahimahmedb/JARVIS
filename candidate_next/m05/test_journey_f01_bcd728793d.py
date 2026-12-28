import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from journey_f01_bcd728793d import journey_f01, build_valid_manifest
from release_inventory import InventoryError
from v27_m05_finish_proofs import Refusal


class TestJourneyF01Nominal(unittest.TestCase):
    def test_full_journey_success(self):
        result = journey_f01(build_valid_manifest())
        self.assertTrue(result["step1_ok"])
        self.assertTrue(result["step2_ok"])
        self.assertEqual(len(result["inventory_sha256"]), 64)
        self.assertEqual(result["proof"]["receipt_sha256"], result["inventory_sha256"])

    def test_traceable_evidence_both_steps(self):
        result = journey_f01(build_valid_manifest())
        self.assertIn("schema", result["proof"])
        self.assertEqual(result["proof"]["ref"], "PRODUCT:F01")
        self.assertTrue(result["proof"]["evidence_path"].startswith("evidence/"))


class TestJourneyF01Negative(unittest.TestCase):
    def test_empty_files_list_produces_valid_empty_inventory(self):
        manifest = {"source_version": "v1", "files": []}
        result = journey_f01(manifest)
        self.assertTrue(result["step1_ok"])
        self.assertEqual(len(result["inventory_sha256"]), 64)

    def test_malformed_digest_refuses(self):
        manifest = {"source_version": "v1", "files": [{"path": "a/b.py", "sha256": "x" * 64, "size": 0, "containment": "external-ref"}]}
        with self.assertRaises(InventoryError) as ctx:
            journey_f01(manifest)
        self.assertIn("INCONSISTENT_DIGEST", str(ctx.exception))

    def test_no_path_raises_inventory_error(self):
        manifest = {"source_version": "v1", "files": [{"sha256": "a" * 64, "size": 1, "containment": "external-ref"}]}
        with self.assertRaises(InventoryError):
            journey_f01(manifest)

    def test_traversal_raises_inventory_error(self):
        manifest = {"source_version": "v1", "files": [{"path": "../etc/passwd", "sha256": "b" * 64, "size": 5, "containment": "external-ref"}]}
        with self.assertRaises(InventoryError):
            journey_f01(manifest)

    def test_empty_source_version_refuses(self):
        manifest = {"source_version": "", "files": []}
        with self.assertRaises(InventoryError):
            journey_f01(manifest)

    def test_non_mapping_manifest_refuses(self):
        with self.assertRaises(InventoryError):
            journey_f01("not a dict")

    def test_invalid_ref_raises_refusal(self):
        manifest = build_valid_manifest()
        with self.assertRaises(Refusal):
            journey_f01(manifest, ref="INVALID:REF")

    def test_qualification_claim_in_summary_refuses(self):
        manifest = build_valid_manifest()
        with self.assertRaises(Refusal):
            journey_f01(manifest, summary="product qualification granted")

    def test_duplicate_path_refuses(self):
        manifest = {"source_version": "v1", "files": [
            {"path": "dup/x.py", "sha256": "a" * 64, "size": 1, "containment": "external-ref"},
            {"path": "dup/x.py", "sha256": "b" * 64, "size": 2, "containment": "external-ref"},
        ]}
        with self.assertRaises(InventoryError):
            journey_f01(manifest)


if __name__ == "__main__":
    unittest.main()
