"""Tests wiring M04 gate to real release_inventory module."""
import hashlib, pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m01"))

from v27_m04_m06_manifest_digest_release_inventory_gate import (
    GateError, REASON_MISSING_DIGEST, REASON_MISMATCH,
    REASON_INVALID_FORMAT, REASON_INVALID_INVENTORY,
    gate_accept, bound_inventory_hash, BOUND_SCHEMA,
)
from release_inventory import build_inventory, canonical, digest as sha256_hex

VALID = "a" * 64
OTHER = "b" * 64
_CONTENT = b"hello\n"
_SHA = hashlib.sha256(_CONTENT).hexdigest()


def _make_inventory():
    return build_inventory({
        "source_version": "1.0",
        "files": [{"path": "pkg/a.txt", "sha256": _SHA, "size": len(_CONTENT),
                   "containment": "package-contained", "content": _CONTENT}],
    })


class TestNominal(unittest.TestCase):
    def test_real_inventory_accepted(self):
        inv = _make_inventory()
        result = gate_accept(inv, VALID)
        self.assertEqual(result["gate_status"], "ACCEPTED")
        self.assertEqual(result["m06_recette_manifest_digest"], VALID)

    def test_stable_hash_reproducibility(self):
        inv = _make_inventory()
        r1 = gate_accept(inv, VALID)
        r2 = gate_accept(inv, VALID)
        self.assertEqual(r1["bound_inventory_hash"], r2["bound_inventory_hash"])

    def test_bound_hash_covers_digest(self):
        inv = _make_inventory()
        r = gate_accept(inv, VALID)
        self.assertNotEqual(r["bound_inventory_hash"], inv["inventory_sha256"])
        expected = sha256_hex(canonical({
            "schema": BOUND_SCHEMA,
            "inventory_sha256": inv["inventory_sha256"],
            "m06_recette_manifest_digest": VALID,
        }).encode("utf-8"))
        self.assertEqual(r["bound_inventory_hash"], expected)
        self.assertNotEqual(bound_inventory_hash(inv["inventory_sha256"], VALID),
                            bound_inventory_hash(inv["inventory_sha256"], OTHER))

    def test_existing_matching_digest_ok(self):
        inv = _make_inventory()
        inv2 = dict(inv); inv2["m06_recette_manifest_digest"] = VALID
        result = gate_accept(inv2, VALID.upper())
        self.assertEqual(result["gate_status"], "ACCEPTED")


class TestNegative(unittest.TestCase):
    def test_missing_digest_rejected(self):
        with self.assertRaises(GateError) as ctx:
            gate_accept(_make_inventory(), None)
        self.assertEqual(ctx.exception.reason, REASON_MISSING_DIGEST)

    def test_empty_digest_rejected(self):
        with self.assertRaises(GateError) as ctx:
            gate_accept(_make_inventory(), "")
        self.assertEqual(ctx.exception.reason, REASON_MISSING_DIGEST)

    def test_mismatch_fails_closed(self):
        inv = _make_inventory()
        inv["m06_recette_manifest_digest"] = VALID
        with self.assertRaises(GateError) as ctx:
            gate_accept(inv, OTHER)
        self.assertEqual(ctx.exception.reason, REASON_MISMATCH)
        self.assertNotIn("gate_status", inv)

    def test_invalid_inventory_rejected(self):
        with self.assertRaises(GateError) as ctx:
            gate_accept({"schema": "x"}, VALID)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_INVENTORY)

    def test_tampered_inventory_hash_rejected(self):
        inv = _make_inventory()
        inv["inventory_sha256"] = "f" * 64
        with self.assertRaises(GateError) as ctx:
            gate_accept(inv, VALID)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_INVENTORY)

    def test_short_digest_rejected(self):
        with self.assertRaises(GateError) as ctx:
            gate_accept(_make_inventory(), "abc")
        self.assertEqual(ctx.exception.reason, REASON_INVALID_FORMAT)

    def test_non_string_digest_rejected(self):
        with self.assertRaises(GateError) as ctx:
            gate_accept(_make_inventory(), 123)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_FORMAT)

    def test_non_hex_digest_rejected(self):
        with self.assertRaises(GateError) as ctx:
            gate_accept(_make_inventory(), "z" * 64)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_FORMAT)


class TestBoundary(unittest.TestCase):
    def test_uppercase_lowered(self):
        r = gate_accept(_make_inventory(), VALID.upper())
        self.assertEqual(r["m06_recette_manifest_digest"], VALID)

    def test_whitespace_stripped(self):
        r = gate_accept(_make_inventory(), f"  {VALID}  ")
        self.assertEqual(r["m06_recette_manifest_digest"], VALID)

    def test_whitespace_only_digest_rejected(self):
        with self.assertRaises(GateError) as ctx:
            gate_accept(_make_inventory(), "   ")
        self.assertEqual(ctx.exception.reason, REASON_MISSING_DIGEST)


if __name__ == "__main__":
    unittest.main()
