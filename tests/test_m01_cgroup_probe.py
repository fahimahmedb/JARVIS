import tempfile
import unittest
from unittest import mock
from types import SimpleNamespace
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


class ModelUnitObservationTests(unittest.TestCase):
    unit = "jarvis-m02-model-fixture.service"
    group = "/system.slice/" + unit
    invocation = "a" * 32

    def props(self, group=None, invocation=None, state="active"):
        return ("ControlGroup=" + (self.group if group is None else group)
                + "\nInvocationID=" + (self.invocation if invocation is None else invocation)
                + "\nActiveState=" + state + "\n")

    def test_exact_unit_name_only(self):
        with mock.patch.object(probe.subprocess, "check_output") as run:
            for target in ("quant-local-model.service", "jarvis-m02-model-*.service",
                           "../jarvis-m02-model-x.service", "--help", "jarvis-m03-model-x.service"):
                with self.subTest(target=target), self.assertRaises(ValueError):
                    probe.model_unit_properties(target)
            run.assert_not_called()

    def test_systemctl_read_only_query(self):
        with mock.patch.object(probe.subprocess, "check_output",
                               return_value=self.props()) as run:
            self.assertEqual(probe.model_unit_properties(self.unit)["ControlGroup"], self.group)
            args = run.call_args.args[0]
            self.assertEqual(args[:4], ["systemctl", "--system", "--no-pager", "show"])
            self.assertEqual(args[-2:], ["--", self.unit])
            self.assertEqual(run.call_args.kwargs["timeout"], 4)

    def test_invalid_identity_is_not_observed(self):
        bad = (self.props(group="/system.slice/other.service"), self.props(invocation="0"*32),
               self.props(state="inactive"), self.props(invocation=""),
               self.props() + "ControlGroup=/other\n", "ActiveState=active\n")
        for raw in bad:
            with self.subTest(raw=raw), mock.patch.object(probe.subprocess, "check_output",
                                                           return_value=raw):
                with self.assertRaises(ValueError):
                    probe.model_unit_properties(self.unit)

    def observe_fixture(self, changed_invocation=False, changed_inode=False):
        first = {"ControlGroup": self.group, "InvocationID": self.invocation, "ActiveState": "active"}
        last = dict(first, InvocationID="b"*32) if changed_invocation else first
        directory = Path("/sys/fs/cgroup") / self.group.lstrip("/")
        stat = SimpleNamespace(st_dev=32, st_ino=100)
        after = SimpleNamespace(st_dev=32, st_ino=101) if changed_inode else stat
        data = {"memory.stat": "anon 123\nfile 456", "memory.peak": "789"}
        with mock.patch.object(probe, "model_unit_properties", side_effect=[first, last]), \
                mock.patch.object(Path, "read_text", return_value=""), \
                mock.patch.object(probe, "resolve", return_value=(self.group, directory)), \
                mock.patch.object(Path, "stat", side_effect=[stat, after]), \
                mock.patch.object(probe, "values", return_value=(data, {})):
            return probe.observe_model_unit(self.unit)

    def test_observed_unit_preserves_identity_and_memory_composition(self):
        result = self.observe_fixture()
        self.assertEqual(result["invocation_id"], self.invocation)
        self.assertEqual(result["inode"], 100)
        self.assertEqual(result["values"]["memory.stat"], "anon 123\nfile 456")
        self.assertEqual(result["scope"], "named_model_unit_full_workload_coverage_not_verified")

    def test_invocation_change_blocks(self):
        with self.assertRaises(ValueError):
            self.observe_fixture(changed_invocation=True)

    def test_inode_change_blocks(self):
        with self.assertRaises(ValueError):
            self.observe_fixture(changed_inode=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
