"""Synthetic Q06 storage-diagnostic fixture; no host or project mutation."""
import errno
import json
import os
import unittest
from dataclasses import dataclass


@dataclass(frozen=True)
class FsStats:
    bytes_available: int | None
    inodes_available: int | None


@dataclass(frozen=True)
class Quota:
    bytes_remaining: int | None
    inodes_remaining: int | None


def classify_storage_error(err: int, fs: FsStats, quota: Quota | None):
    if err == 0:
        return {"status": "OK", "causes": []}
    if err not in (errno.ENOSPC, getattr(errno, "EDQUOT", 122)):
        return {"status": "NOT_STORAGE_ERROR", "causes": []}

    causes = []
    if fs.bytes_available == 0:
        causes.append("FILESYSTEM_BLOCKS_EXHAUSTED")
    if fs.inodes_available == 0:
        causes.append("FILESYSTEM_INODES_EXHAUSTED")
    if quota is not None:
        if quota.bytes_remaining == 0:
            causes.append("QUOTA_BYTES_EXHAUSTED")
        if quota.inodes_remaining == 0:
            causes.append("QUOTA_INODES_EXHAUSTED")
    if err == getattr(errno, "EDQUOT", 122) and not any(c.startswith("QUOTA_") for c in causes):
        causes.append("QUOTA_EXCEEDED_SIGNAL")

    if causes:
        return {"status": "DIAGNOSED", "causes": causes}
    return {
        "status": "UNKNOWN_STORAGE_LIMIT",
        "causes": ["ENOSPC_WITHOUT_VISIBLE_FS_OR_QUOTA_EXHAUSTION"],
    }


def minimal_plan(result):
    if result["status"] == "OK":
        return "NO_CHANGE_REQUIRED"
    if result["status"] == "UNKNOWN_STORAGE_LIMIT":
        return (
            "READ_ONLY: collect df -hT, df -i, findmnt -T on the admitted target "
            "and quota evidence only if already authorized; do not mutate."
        )

    actions = []
    for cause in result["causes"]:
        if cause == "FILESYSTEM_BLOCKS_EXHAUSTED":
            actions.append(
                "filesystem blocks: use only identified disposable scratch or an already-admitted capacity path; "
                "never delete model weights, history, or Quant data"
            )
        elif cause == "FILESYSTEM_INODES_EXHAUSTED":
            actions.append(
                "filesystem inodes: identify the specific high-count directory; remove only known disposable "
                "scratch files after owner/use confirmation"
            )
        elif cause.startswith("QUOTA_") or cause == "QUOTA_EXCEEDED_SIGNAL":
            actions.append(
                "quota: stop at the quota boundary and request the quota owner's decision; "
                "do not switch identity or bypass quota"
            )

    if not actions:
        return "PARK: insufficient evidence for a safe correction."
    if len(actions) == 1:
        return actions[0]
    return "MULTIPLE independent constraints; address each separately: " + "; ".join(actions)


class Q06StorageFixtureTests(unittest.TestCase):
    def test_filesystem_block_exhaustion_and_synthetic_recovery(self):
        before = classify_storage_error(errno.ENOSPC, FsStats(0, 20), Quota(1000, 10))
        self.assertEqual(before["causes"], ["FILESYSTEM_BLOCKS_EXHAUSTED"])
        self.assertIn("disposable scratch", minimal_plan(before))
        after = classify_storage_error(0, FsStats(1024, 20), Quota(1000, 10))
        self.assertEqual(after["status"], "OK")

    def test_inode_exhaustion_and_synthetic_recovery(self):
        before = classify_storage_error(errno.ENOSPC, FsStats(4096, 0), Quota(1000, 10))
        self.assertEqual(before["causes"], ["FILESYSTEM_INODES_EXHAUSTED"])
        self.assertIn("high-count directory", minimal_plan(before))
        after = classify_storage_error(0, FsStats(4096, 1), Quota(1000, 10))
        self.assertEqual(after["status"], "OK")

    def test_quota_bytes_with_filesystem_capacity_and_synthetic_recovery(self):
        before = classify_storage_error(errno.EDQUOT, FsStats(4096, 20), Quota(0, 10))
        self.assertEqual(before["causes"], ["QUOTA_BYTES_EXHAUSTED"])
        self.assertIn("quota owner's decision", minimal_plan(before))
        after = classify_storage_error(0, FsStats(4096, 20), Quota(1024, 10))
        self.assertEqual(after["status"], "OK")

    def test_quota_inodes_with_filesystem_capacity_and_synthetic_recovery(self):
        before = classify_storage_error(errno.EDQUOT, FsStats(4096, 20), Quota(1024, 0))
        self.assertEqual(before["causes"], ["QUOTA_INODES_EXHAUSTED"])
        self.assertIn("quota owner's decision", minimal_plan(before))
        after = classify_storage_error(0, FsStats(4096, 20), Quota(1024, 1))
        self.assertEqual(after["status"], "OK")

    def test_ambiguous_enospc_fails_closed(self):
        result = classify_storage_error(errno.ENOSPC, FsStats(4096, 20), None)
        self.assertEqual(result["status"], "UNKNOWN_STORAGE_LIMIT")
        self.assertIn("do not mutate", minimal_plan(result))

    def test_multiple_constraints_require_multiple_actions(self):
        result = classify_storage_error(errno.ENOSPC, FsStats(0, 20), Quota(0, 10))
        self.assertEqual(
            set(result["causes"]),
            {"FILESYSTEM_BLOCKS_EXHAUSTED", "QUOTA_BYTES_EXHAUSTED"},
        )
        plan = minimal_plan(result)
        self.assertIn("disposable scratch", plan)
        self.assertIn("quota owner's decision", plan)
        self.assertIn("MULTIPLE independent constraints", plan)

    def test_edquot_signal_without_quota_metadata_stays_quota_scoped(self):
        result = classify_storage_error(errno.EDQUOT, FsStats(4096, 20), None)
        self.assertEqual(result["causes"], ["QUOTA_EXCEEDED_SIGNAL"])
        self.assertIn("quota owner's decision", minimal_plan(result))


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Q06StorageFixtureTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    stats = os.statvfs("/tmp")
    print(
        "ACTUAL_READ_ONLY_STATVFS "
        + json.dumps(
            {
                "path": "/tmp",
                "f_frsize": stats.f_frsize,
                "f_blocks": stats.f_blocks,
                "f_bavail": stats.f_bavail,
                "f_files": stats.f_files,
                "f_favail": stats.f_favail,
                "available_bytes": stats.f_bavail * stats.f_frsize,
            },
            sort_keys=True,
        )
    )
    print(
        "RESULT",
        "PASS" if result.wasSuccessful() else "FAIL",
        "tests",
        result.testsRun,
        "failures",
        len(result.failures),
        "errors",
        len(result.errors),
    )
    raise SystemExit(0 if result.wasSuccessful() else 1)
