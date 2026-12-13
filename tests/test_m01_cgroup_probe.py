import tempfile
import unittest
from pathlib import Path

from tools import m01_cgroup_probe as probe


def mount(root, point):
    return f"28 19 0:27 {root} {point} ro - cgroup2 cgroup rw"


class CgroupProbeTests(unittest.TestCase):
    def test_root_mapping(self):
        self.assertEqual(probe.resolve("0::/job\n", mount("/", "/sys/fs/cgroup")),
                         ("/job", Path("/sys/fs/cgroup/job")))

    def test_subtree_and_escaped_mount(self):
        info = mount("/", "/sys/fs/cgroup") + "\n" + mount("/job", "/private\\040cg")
        self.assertEqual(probe.resolve("0::/job/child", info),
                         ("/job/child", Path("/private cg/child")))

    def test_namespaced_root(self):
        self.assertEqual(probe.resolve("0::/", mount("/", "/sys/fs/cgroup")),
                         ("/", Path("/sys/fs/cgroup")))

    def test_unmapped_membership(self):
        with self.assertRaises(ValueError):
            probe.resolve("0::/other", mount("/job", "/sys/fs/cgroup"))

    def test_ambiguous_mount(self):
        info = mount("/", "/first") + "\n" + mount("/", "/second")
        with self.assertRaises(ValueError):
            probe.resolve("0::/job", info)

    def test_invalid_membership(self):
        for value in ("1:cpu:/job", "0::relative", "0::/job/../other", "0::/a\n0::/b"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                probe.membership(value)

    def test_missing_peak_is_not_zero_or_current(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "memory.current").write_text("123\n")
            values, unavailable = probe.values(root)
            self.assertEqual(values["memory.current"], "123")
            self.assertIsNone(values["memory.peak"])
            self.assertEqual(unavailable["memory.peak"], "FileNotFoundError")
            self.assertEqual((root / "memory.current").read_text(), "123\n")
            self.assertEqual(list(root.iterdir()), [root / "memory.current"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
