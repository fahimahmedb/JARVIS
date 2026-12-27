import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from owner_20261227_c_cgroup_memory_counter_delta import memory_event_delta

EVENTS = "low {low}\nhigh {high}\nmax {max}\noom {oom}\noom_kill {oom_kill}\n"


def snap(low=0, high=0, max=0, oom=0, oom_kill=0, start=100, end=200,
         events=None, **overrides):
    text = events if events is not None else EVENTS.format(
        low=low, high=high, max=max, oom=oom, oom_kill=oom_kill)
    value = {
        "schema": "m01-cgroup-snapshot-v1",
        "pid": 42,
        "unit": "jarvis-m02-model-test.service",
        "invocation_id": "a" * 32,
        "membership": "/system.slice/jarvis-m02-model-test.service",
        "directory": "/sys/fs/cgroup/system.slice/jarvis-m02-model-test.service",
        "device": 31,
        "inode": 9001,
        "start_monotonic_ns": start,
        "end_monotonic_ns": end,
        "start_wall_ns": start + 1000,
        "end_wall_ns": end + 1000,
        "scope": "named_model_unit_full_workload_coverage_not_verified",
        "peak_semantics": "kernel_lifetime_peak_no_reset_not_per_process",
        "values": {"memory.events": text},
        "unavailable": {},
    }
    value.update(overrides)
    return value


class MemoryEventDeltaTests(unittest.TestCase):
    def test_positive_delta_exact(self):
        result = memory_event_delta(
            snap(low=1, high=2, max=3, oom=4, oom_kill=5, start=10, end=20),
            snap(low=2, high=2, max=3, oom=4, oom_kill=6, start=20, end=30))
        self.assertEqual(result, {
            "low": 1, "high": 0, "max": 0, "oom": 0, "oom_kill": 1,
            "scope": "same_invocation_event_delta_not_task_peak",
        })

    def test_all_zero_delta_and_boundary_touching(self):
        result = memory_event_delta(snap(end=50), snap(start=50, end=60))
        self.assertEqual(result, {
            "low": 0, "high": 0, "max": 0, "oom": 0, "oom_kill": 0,
            "scope": "same_invocation_event_delta_not_task_peak",
        })

    def test_rejects_overlap(self):
        with self.assertRaises(ValueError):
            memory_event_delta(snap(end=51), snap(start=50, end=60))

    def test_rejects_identity_mismatches(self):
        for field, value in (("unit", "other.service"),
                             ("invocation_id", "b" * 32),
                             ("membership", "/other"),
                             ("directory", "/other"),
                             ("device", 32), ("inode", 9002)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                memory_event_delta(snap(), snap(**{field: value}))

    def test_rejects_decreased_counter(self):
        with self.assertRaises(ValueError):
            memory_event_delta(snap(oom=2), snap(oom=1))

    def test_rejects_duplicate_malformed_and_missing_key(self):
        for text in ("low 1\nlow 2\n", "low -1\n", "low x\n", "low 1 extra\n",
                     "low 1\nhigh 2\n"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                memory_event_delta(snap(events=text), snap(events="low 9\nhigh 9\nmax 0\noom 0\noom_kill 0\n"))

    def test_rejects_unavailable_and_missing_field(self):
        with self.assertRaises(ValueError):
            memory_event_delta(snap(unavailable={"memory.events": "OSError"}), snap())
        with self.assertRaises(ValueError):
            memory_event_delta(snap(values={}), snap())


if __name__ == "__main__":
    unittest.main()
