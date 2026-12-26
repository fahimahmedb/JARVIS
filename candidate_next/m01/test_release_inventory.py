"""Tests for the F26 candidate release-inventory builder (M01).

Five nominal/negative dimensions plus the R07/M06 handoff:

* D1 nominal   -- deterministic build, stable ordering, exact output hash.
* D2 nominal   -- external-ref explicitly separate from package-contained,
                  path normalization.
* D3 negative  -- duplicate path rejected (DUPLICATE_PATH).
* D4 negative  -- missing path rejected (MISSING_PATH); invalid/traversal path
                  rejected (INVALID_PATH).
* D5 negative  -- inconsistent digest rejected (INCONSISTENT_DIGEST).
* handoff      -- R07/M06 consumers, PENDING ack, missing consumer evidence and
                  no false GO.

DEV_CANDIDATE_ONLY: these are local fixture tests, not product/native/iPhone
qualification.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_REPO_ROOT = _HERE.parents[1]
for _p in (str(_HERE), str(_REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import release_inventory as ri  # noqa: E402


def _sha(data: bytes) -> str:
    return ri.digest(data)


_A = b"alpha\nbeta\n"   # 11 bytes
_B = b"one\n"           # 4 bytes


def _valid_manifest():
    return {
        "source_version": "1.2.3",
        "files": [
            {"path": "pkg/b.txt", "sha256": _sha(_B), "size": len(_B), "containment": "package-contained"},
            {"path": "ext/lib.tgz", "sha256": _sha(_A), "size": len(_A), "containment": "external-ref"},
            {"path": "pkg/a.txt", "sha256": _sha(_A), "size": len(_A), "containment": "package-contained"},
        ],
    }


class ReleaseInventoryTests(unittest.TestCase):
    # ---- D1 nominal: deterministic build, stable ordering, exact hash ----
    def test_D1_nominal_deterministic_build_stable_order_exact_hash(self):
        inv = ri.build_inventory(_valid_manifest())
        # stable ordering by normalized relative path
        self.assertEqual([f["path"] for f in inv["files"]], ["ext/lib.tgz", "pkg/a.txt", "pkg/b.txt"])
        self.assertEqual(inv["source_version"], "1.2.3")
        self.assertEqual(inv["counts"], {"total": 3, "package_contained": 2, "external_refs": 1})
        self.assertEqual(inv["total_bytes"], len(_A) + len(_A) + len(_B))
        # each artifact binds source + hash + version
        for rec in inv["files"]:
            self.assertRegex(rec["sha256"], r"^[0-9a-f]{64}$")
            self.assertEqual(rec["source_version"], "1.2.3")
            self.assertIn(rec["containment"], ri.CONTAINMENT_VALUES)
        # exact output hash: reproducible, self-consistent, and pinned (known vector)
        self.assertEqual(inv["inventory_sha256"], ri.inventory_hash(inv))
        self.assertEqual(inv["inventory_sha256"], "80e466a613a077fe50a7b42c00f3d4dfc659b04a15e7427d680129e4d8c64bd5")
        # determinism: an independent rebuild matches exactly
        self.assertEqual(ri.build_inventory(_valid_manifest()), inv)
        # order-independence: shuffling input entries yields the same exact hash
        shuffled = _valid_manifest()
        shuffled["files"] = [shuffled["files"][2], shuffled["files"][0], shuffled["files"][1]]
        self.assertEqual(ri.build_inventory(shuffled)["inventory_sha256"], inv["inventory_sha256"])

    def test_D1_hash_changes_when_artifact_changes(self):
        inv = ri.build_inventory(_valid_manifest())
        changed = _valid_manifest()
        changed["files"][0]["sha256"] = _sha(b"different\n")
        changed["files"][0]["size"] = len(b"different\n")
        self.assertNotEqual(ri.build_inventory(changed)["inventory_sha256"], inv["inventory_sha256"])

    def test_D1_canonical_and_digest_match_jarvis_core(self):
        # REUSE check: hash semantics are byte-identical to jarvis.core.
        import jarvis.core as core  # noqa: WPS433
        sample = {"b": 1, "a": [1, 2], "c": "x"}
        self.assertEqual(ri.canonical(sample), core.canonical(sample))
        self.assertEqual(ri.digest(_A), core.digest(_A))
        self.assertEqual(ri.digest(ri.canonical(sample).encode("utf-8")),
                         core.digest(core.canonical(sample).encode("utf-8")))

    # ---- D2 nominal: external-ref explicitly separate from package-contained ----
    def test_D2_nominal_external_ref_separate_from_package_contained(self):
        inv = ri.build_inventory(_valid_manifest())
        package = inv["package_contained"]
        external = inv["external_refs"]
        # explicit separation, disjoint, and covering every file exactly once
        self.assertEqual([f["path"] for f in external], ["ext/lib.tgz"])
        self.assertEqual([f["path"] for f in package], ["pkg/a.txt", "pkg/b.txt"])
        self.assertTrue(all(f["containment"] == ri.CONTAINMENT_EXTERNAL for f in external))
        self.assertTrue(all(f["containment"] == ri.CONTAINMENT_PACKAGE for f in package))
        self.assertEqual(len(package) + len(external), len(inv["files"]))
        self.assertEqual({f["path"] for f in package} & {f["path"] for f in external}, set())

    def test_D2_path_normalization_relative_and_aliases(self):
        inv = ri.build_inventory({
            "source_version": "v1",
            "files": [
                {"path": "./pkg//a.txt", "sha256": _sha(_A), "size": len(_A), "external_ref": False},
                {"path": "ext\\lib.tgz", "sha256": _sha(_A), "size": len(_A), "external_ref": True},
            ],
        })
        self.assertEqual([f["path"] for f in inv["files"]], ["ext/lib.tgz", "pkg/a.txt"])
        self.assertEqual([f["containment"] for f in inv["files"]],
                         [ri.CONTAINMENT_EXTERNAL, ri.CONTAINMENT_PACKAGE])

    # ---- D3 negative: duplicate path ----
    def test_D3_negative_duplicate_path_rejected(self):
        entry = {"path": "pkg/a.txt", "sha256": _sha(_A), "size": len(_A), "containment": "package-contained"}
        with self.assertRaises(ri.InventoryError) as ctx:
            ri.build_inventory({"source_version": "v1", "files": [entry, dict(entry)]})
        self.assertEqual(ctx.exception.reason, ri.REASON_DUPLICATE_PATH)
        # an equivalent path that normalizes to the same value is also a duplicate
        other = dict(entry, path="./pkg/a.txt")
        with self.assertRaises(ri.InventoryError) as ctx2:
            ri.build_inventory({"source_version": "v1", "files": [entry, other]})
        self.assertEqual(ctx2.exception.reason, ri.REASON_DUPLICATE_PATH)

    # ---- D4 negative: missing path (and invalid/traversal path) ----
    def test_D4_negative_missing_path_rejected(self):
        base = {"sha256": _sha(_A), "size": len(_A), "containment": "package-contained"}
        for bad in (None, "", "   "):
            with self.assertRaises(ri.InventoryError) as ctx:
                ri.build_inventory({"source_version": "v1", "files": [dict(base, path=bad)]})
            self.assertEqual(ctx.exception.reason, ri.REASON_MISSING_PATH)

    def test_D4_negative_invalid_absolute_and_traversal_path_rejected(self):
        base = {"sha256": _sha(_A), "size": len(_A), "containment": "package-contained"}
        for bad in ("/etc/passwd", "C:/win", "../outside.txt", "pkg/../../esc.txt"):
            with self.assertRaises(ri.InventoryError) as ctx:
                ri.build_inventory({"source_version": "v1", "files": [dict(base, path=bad)]})
            self.assertEqual(ctx.exception.reason, ri.REASON_INVALID_PATH)

    # ---- D5 negative: inconsistent digest ----
    def test_D5_negative_inconsistent_digest_rejected(self):
        good = {"path": "pkg/a.txt", "sha256": _sha(_A), "size": len(_A), "containment": "package-contained"}
        # (a) malformed digest (not sha256 hex)
        with self.assertRaises(ri.InventoryError) as ctx:
            ri.build_inventory({"source_version": "v1", "files": [dict(good, sha256="deadbeef")]})
        self.assertEqual(ctx.exception.reason, ri.REASON_INCONSISTENT_DIGEST)
        # (b) same path declared again with a conflicting digest
        conflict = dict(good, sha256=_sha(_B), size=len(_B))
        with self.assertRaises(ri.InventoryError) as ctx2:
            ri.build_inventory({"source_version": "v1", "files": [good, conflict]})
        self.assertEqual(ctx2.exception.reason, ri.REASON_INCONSISTENT_DIGEST)
        # (c) inline content that does not match the declared digest
        with self.assertRaises(ri.InventoryError) as ctx3:
            ri.build_inventory({"source_version": "v1", "files": [dict(good, content=_B)]})
        self.assertEqual(ctx3.exception.reason, ri.REASON_INCONSISTENT_DIGEST)

    def test_D5_negative_structural_entry_rejected(self):
        good = {"path": "pkg/a.txt", "sha256": _sha(_A), "size": len(_A), "containment": "package-contained"}
        # invalid size
        for bad_size in (-1, "11", None, True):
            with self.assertRaises(ri.InventoryError) as ctx:
                ri.build_inventory({"source_version": "v1", "files": [dict(good, size=bad_size)]})
            self.assertEqual(ctx.exception.reason, ri.REASON_INVALID_ENTRY)
        # missing containment marker / bad containment
        for patch in ({"containment": None}, {"kind": "somewhere"}, {}):
            entry = {k: v for k, v in good.items() if k != "containment"}
            entry.update(patch)
            with self.assertRaises(ri.InventoryError) as ctx:
                ri.build_inventory({"source_version": "v1", "files": [entry]})
            self.assertEqual(ctx.exception.reason, ri.REASON_INVALID_ENTRY)
        # missing source_version
        with self.assertRaises(ri.InventoryError) as ctx:
            ri.build_inventory({"files": [good]})
        self.assertEqual(ctx.exception.reason, ri.REASON_INVALID_ENTRY)

    # ---- handoff: R07/M06, PENDING ack, missing consumer evidence, no false GO ----
    def test_handoff_r07_m06_pending_no_false_go(self):
        inv = ri.build_inventory(_valid_manifest())
        handoff = ri.build_handoff(inv, base_sha="f133dc777404acd6ca827fddc4e7d1a28b7bf9ef")
        self.assertEqual(handoff["consumers"], ["R07", "M06"])
        self.assertEqual(handoff["consumer_ack"], "PENDING")
        # carries the exact inventory identity and source refs
        self.assertEqual(handoff["inventory_sha256"], inv["inventory_sha256"])
        self.assertEqual(handoff["source_version"], inv["source_version"])
        self.assertEqual(handoff["source_refs"], ["PRODUCT:F25", "PRODUCT:F26", "INT:INT03"])
        # missing consumer evidence is reported honestly and NO false GO
        self.assertFalse(handoff["go"])
        self.assertFalse(handoff["qualified"])
        self.assertFalse(handoff["product_qualified"])
        self.assertIn("R07", handoff["missing_consumer_evidence"])
        self.assertIn("M06", handoff["missing_consumer_evidence"])
        # local dependency proofs (B12/B29/B31) are absent -> reported, no GO
        for dep in ("B12-R07-ASSEMBLY", "B29-M01-ROLLBACK-CANDIDATE", "B31-R07-CONSUMER-ADAPTER"):
            self.assertEqual(handoff["dependencies"][dep], "MISSING")
            self.assertIn(dep, handoff["missing_consumer_evidence"])

    def test_handoff_no_go_even_if_dependencies_materialized(self):
        # Even with every dependency proof materialized, an un-acknowledged
        # consumer still means no GO (distinct from B31 consumer ACK).
        inv = ri.build_inventory(_valid_manifest())
        deps = {d: "MATERIALIZED" for d in ri.DEPENDENCY_PROOFS}
        handoff = ri.build_handoff(inv, dependency_status=deps,
                                   consumer_evidence={"R07": "MATERIALIZED", "M06": "MATERIALIZED"})
        self.assertFalse(handoff["go"])
        self.assertEqual(handoff["consumer_ack"], "PENDING")
        self.assertEqual(handoff["missing_consumer_evidence"], [])

    # ---- caller scratch is the only filesystem touchpoint ----
    def test_emit_scratch_writes_only_caller_scratch(self):
        inv = ri.build_inventory(_valid_manifest())
        with tempfile.TemporaryDirectory(prefix="relinv-scratch-") as tmp:
            scratch = Path(tmp) / "inventory.json"
            written_sha = ri.emit_scratch(inv, scratch)
            data = scratch.read_bytes()
            self.assertEqual(_sha(data), written_sha)
            self.assertEqual(data.decode("utf-8"), ri.canonical(ri.inventory_payload(inv)))
            # nothing else was created in the caller scratch dir
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["inventory.json"])


if __name__ == "__main__":
    unittest.main()
