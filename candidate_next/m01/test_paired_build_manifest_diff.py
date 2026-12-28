"""Tests for paired_build_manifest_diff."""
import unittest
from paired_build_manifest_diff import (
    Artifact, DivergenceType, diff_manifests, DiffResult,
)


def _mk(path, sha="aaa", ver="1.0", abi="aarch64", lic="MIT", ts="2024-01-01", arch="arm64"):
    return Artifact(path=path, sha256=sha, version=ver, abi=abi,
                    license=lic, timestamp=ts, arch=arch)


class TestPathOrdering(unittest.TestCase):
    def test_sorted_output(self):
        a = [_mk("b/lib.so"), _mk("a/lib.so")]
        b = [_mk("b/lib.so"), _mk("a/lib.so")]
        r = diff_manifests(a, b)
        paths = [d.path for d in r.divergences]
        self.assertEqual(paths, sorted(paths))


class TestRepeatedPaths(unittest.TestCase):
    def test_dedup_by_norm(self):
        a = [_mk("lib/x.so", sha="111"), _mk("lib\\x.so", sha="222")]
        b = [_mk("lib/x.so", sha="111")]
        r = diff_manifests(a, b)
        # first-wins: keeps sha="111", matches b, zero divergences
        self.assertEqual(len(r.divergences), 0)


class TestTimestampShift(unittest.TestCase):
    def test_metadata_only(self):
        a = [_mk("lib.so", sha="same", ts="2024-01-01")]
        b = [_mk("lib.so", sha="same", ts="2024-01-02")]
        r = diff_manifests(a, b)
        self.assertEqual(len(r.metadata_only), 1)
        self.assertEqual(r.metadata_only[0].kind, DivergenceType.TIMESTAMP_SHIFT)
        self.assertIsNone(r.first_critical_seq)


class TestArchMismatch(unittest.TestCase):
    def test_critical(self):
        a = [_mk("x.bin", sha="same", arch="arm64")]
        b = [_mk("x.bin", sha="same", arch="armhf")]
        r = diff_manifests(a, b)
        self.assertIn(DivergenceType.ARCH_MISMATCH, [d.kind for d in r.critical])


class TestMissingLicense(unittest.TestCase):
    def test_license_evidence_lost(self):
        a = [_mk("x.bin", sha="same", lic="Apache-2.0")]
        b = [_mk("x.bin", sha="same", lic=None)]
        r = diff_manifests(a, b)
        kinds = [d.kind for d in r.critical]
        self.assertIn(DivergenceType.LICENSE_MISSING, kinds)


class TestBinaryDiff(unittest.TestCase):
    def test_nonidentical(self):
        a = [_mk("x.bin", sha="aaa")]
        b = [_mk("x.bin", sha="bbb")]
        r = diff_manifests(a, b)
        self.assertIn(DivergenceType.BINARY_DIFF, [d.kind for d in r.critical])
        self.assertIsNotNone(r.first_critical_seq)


class TestUnknownRestoration(unittest.TestCase):
    def test_unknown_flag(self):
        a = [_mk("x.bin", sha="same", lic="UNKNOWN")]
        b = [_mk("x.bin", sha="same", lic="UNKNOWN")]
        r = diff_manifests(a, b)
        kinds = [d.kind for d in r.critical]
        self.assertIn(DivergenceType.UNKNOWN_RESTORATION, kinds)


class TestDependencyVersion(unittest.TestCase):
    def test_dep_change(self):
        a = [_mk("dep.so", sha="same", ver="1.0")]
        b = [_mk("dep.so", sha="same", ver="2.0")]
        r = diff_manifests(a, b)
        kinds = [d.kind for d in r.critical]
        self.assertIn(DivergenceType.DEPENDENCY_VERSION, kinds)


if __name__ == "__main__":
    unittest.main()
