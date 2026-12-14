"""Review-only M05 resource predicates; not a launcher or an atomic quota.
Inputs are observations from the trusted wrapper, never from a client/model.
No host actions, permissions, model, stage, service or network operations.
"""
from dataclasses import dataclass, replace
import os
import unittest

GIB = 1024 ** 3
ROOT_FLOOR = 24_156_209_421
MEM_FLOOR_KIB = 4_500_000
TMPFS_CAP = 7 * GIB // 4
PHASE_LIMIT = {'deps': 3 * GIB, 'build': 4 * GIB, 'test': 4 * GIB}


@dataclass(frozen=True)
class Sample:
    root_free_bytes: int
    tmpfs_total_bytes: int
    tmpfs_used_bytes: int  # entire tmpfs, not apparent size of one directory
    tmpfs_available_bytes: int
    mem_available_kib: int
    mounts_verified: bool  # root FS and expected existing tmpfs distinct
    no_conflict: bool  # actual observation, not an exclusive lock


def current_reasons(s):
    if not isinstance(s, Sample):
        return ('UNKNOWN_SAMPLE',)
    values = (s.root_free_bytes, s.tmpfs_total_bytes, s.tmpfs_used_bytes,
              s.tmpfs_available_bytes, s.mem_available_kib)
    if any(type(x) is not int or x < 0 for x in values):
        return ('UNKNOWN_COUNTER',)
    if (s.tmpfs_total_bytes <= 0 or s.tmpfs_used_bytes > s.tmpfs_total_bytes
            or s.tmpfs_available_bytes > s.tmpfs_total_bytes - s.tmpfs_used_bytes):
        return ('INCONSISTENT_TMPFS_COUNTERS',)
    reasons = []
    if s.mounts_verified is not True:
        reasons.append('UNVERIFIED_MOUNTS')
    if s.no_conflict is not True:
        reasons.append('CONFLICT_OR_UNKNOWN')
    if s.root_free_bytes < ROOT_FLOOR:
        reasons.append('ROOT_RESERVE')
    if s.mem_available_kib < MEM_FLOOR_KIB:
        reasons.append('HOST_MEMORY_RESERVE')
    if s.tmpfs_used_bytes > TMPFS_CAP:
        reasons.append('TMPFS_GLOBAL_CAP')
    return tuple(reasons)


def preflight(phase, s):
    """Budget for remaining possible scratch growth, plus whole child limit.
    Existing allocated tmpfs pages are reflected in fresh MemAvailable.
    Counting possible new pages again even if charged to child is conservative.
    Result is only a sampled admission predicate; no allocation is reserved.
    Root staging outside the child must be bounded separately.
    """
    if type(phase) is not str or phase not in PHASE_LIMIT:
        return ('UNKNOWN_PHASE',)
    reasons = current_reasons(s)
    if reasons:
        return reasons
    growth = TMPFS_CAP - s.tmpfs_used_bytes
    if s.tmpfs_available_bytes < growth:
        reasons += ('INSUFFICIENT_TMPFS_CAPACITY',)
    required = MEM_FLOOR_KIB * 1024 + PHASE_LIMIT[phase] + growth
    if s.mem_available_kib * 1024 < required:
        reasons += ('INSUFFICIENT_CONSERVATIVE_HEADROOM',)
    return reasons


def terminal_reasons(s, *, returncode, stop_reason, phase_marker_verified,
                     unit_quiescent, transient_cleanup_verified):
    """A fresh post-child sample is mandatory even after child exit zero.
    Transient cleanup here means only the unit/root envelope, not removing
    staged inputs still required by the next phase. No artifact promotion.
    """
    reasons = current_reasons(s)
    if type(returncode) is not int or returncode != 0:
        reasons += ('CHILD_NONZERO_OR_UNKNOWN',)
    if type(stop_reason) is not str or stop_reason != '':
        reasons += ('STOP_OR_UNKNOWN',)
    if phase_marker_verified is not True:
        reasons += ('PHASE_MARKER_UNVERIFIED',)
    if unit_quiescent is not True:
        reasons += ('UNIT_QUIESCENCE_UNVERIFIED',)
    if transient_cleanup_verified is not True:
        reasons += ('TRANSIENT_CLEANUP_UNVERIFIED',)
    return reasons


class Tests(unittest.TestCase):
    def setUp(self):
        # Reported read-only Oracle observation from M01 7683044549.
        # These are fixtures, not a current machine reading.
        self.s = Sample(24_300_113_920, 6_252_265_472, 0, 6_252_265_472,
                        11_363_920, True, True)
        self.ok = dict(returncode=0, stop_reason='', phase_marker_verified=True,
                       unit_quiescent=True, transient_cleanup_verified=True)

    def test_nominal_historical_snapshot(self):
        for p in PHASE_LIMIT:
            self.assertEqual(preflight(p, self.s), ())
        self.assertEqual(terminal_reasons(self.s, **self.ok), ())

    def test_root_floor_exact_and_below(self):
        self.assertEqual(current_reasons(replace(self.s, root_free_bytes=ROOT_FLOOR)), ())
        self.assertIn('ROOT_RESERVE', current_reasons(replace(self.s, root_free_bytes=ROOT_FLOOR-1)))

    def test_tmpfs_cap_global(self):
        s = replace(self.s, tmpfs_used_bytes=TMPFS_CAP,
                    tmpfs_available_bytes=self.s.tmpfs_total_bytes-TMPFS_CAP)
        self.assertEqual(current_reasons(s), ())
        s = replace(s, tmpfs_used_bytes=TMPFS_CAP+1, tmpfs_available_bytes=s.tmpfs_available_bytes-1)
        self.assertIn('TMPFS_GLOBAL_CAP', current_reasons(s))

    def test_memory_floor_exact_and_below(self):
        self.assertEqual(current_reasons(replace(self.s, mem_available_kib=MEM_FLOOR_KIB)), ())
        self.assertIn('HOST_MEMORY_RESERVE', current_reasons(replace(self.s, mem_available_kib=MEM_FLOOR_KIB-1)))

    def test_preflight_memory_threshold(self):
        need = MEM_FLOOR_KIB + (PHASE_LIMIT['build']+TMPFS_CAP)//1024
        self.assertEqual(preflight('build', replace(self.s, mem_available_kib=need)), ())
        self.assertIn('INSUFFICIENT_CONSERVATIVE_HEADROOM', preflight('build', replace(self.s, mem_available_kib=need-1)))

    def test_existing_tmpfs_allocation(self):
        used = GIB
        need = MEM_FLOOR_KIB + (PHASE_LIMIT['build']+TMPFS_CAP-used)//1024
        s = replace(self.s, tmpfs_used_bytes=used, tmpfs_available_bytes=self.s.tmpfs_total_bytes-used,
                    mem_available_kib=need)
        self.assertEqual(preflight('build', s), ())
        self.assertIn('INSUFFICIENT_CONSERVATIVE_HEADROOM', preflight('build', replace(s, mem_available_kib=need-1)))

    def test_phase_limits_differ(self):
        need = MEM_FLOOR_KIB + (PHASE_LIMIT['deps']+TMPFS_CAP)//1024
        s = replace(self.s, mem_available_kib=need)
        self.assertEqual(preflight('deps', s), ())
        self.assertIn('INSUFFICIENT_CONSERVATIVE_HEADROOM', preflight('build', s))
        self.assertEqual(preflight('stage', s), ('UNKNOWN_PHASE',))
        self.assertEqual(preflight([], s), ('UNKNOWN_PHASE',))

    def test_insufficient_tmpfs_capacity(self):
        s = replace(self.s, tmpfs_total_bytes=TMPFS_CAP-1, tmpfs_available_bytes=TMPFS_CAP-1)
        self.assertIn('INSUFFICIENT_TMPFS_CAPACITY', preflight('deps', s))

    def test_bad_counter_and_mount_observations(self):
        for value in (None, -1, True, 1.25, '1'):
            self.assertEqual(current_reasons(replace(self.s, root_free_bytes=value)), ('UNKNOWN_COUNTER',))
        self.assertEqual(current_reasons(None), ('UNKNOWN_SAMPLE',))
        self.assertEqual(current_reasons(replace(self.s, tmpfs_available_bytes=self.s.tmpfs_total_bytes+1)), ('INCONSISTENT_TMPFS_COUNTERS',))
        for value in (None, False, 1):
            self.assertIn('UNVERIFIED_MOUNTS', current_reasons(replace(self.s, mounts_verified=value)))
            self.assertIn('CONFLICT_OR_UNKNOWN', current_reasons(replace(self.s, no_conflict=value)))

    def test_terminal_detects_resource_failure_after_success(self):
        s = replace(self.s, root_free_bytes=ROOT_FLOOR-1)
        self.assertIn('ROOT_RESERVE', terminal_reasons(s, **self.ok))
        s = replace(self.s, mem_available_kib=MEM_FLOOR_KIB-1)
        self.assertIn('HOST_MEMORY_RESERVE', terminal_reasons(s, **self.ok))
        s = replace(self.s, tmpfs_used_bytes=TMPFS_CAP+1,
                    tmpfs_available_bytes=self.s.tmpfs_total_bytes-TMPFS_CAP-1)
        self.assertIn('TMPFS_GLOBAL_CAP', terminal_reasons(s, **self.ok))

    def test_terminal_fail_closed_on_lifecycle(self):
        for changes, expected in (
            ({'returncode': 1}, 'CHILD_NONZERO_OR_UNKNOWN'),
            ({'returncode': False}, 'CHILD_NONZERO_OR_UNKNOWN'),
            ({'returncode': None}, 'CHILD_NONZERO_OR_UNKNOWN'),
            ({'stop_reason': 'BLOCK_WALL_CAP'}, 'STOP_OR_UNKNOWN'),
            ({'stop_reason': None}, 'STOP_OR_UNKNOWN'),
            ({'phase_marker_verified': False}, 'PHASE_MARKER_UNVERIFIED'),
            ({'unit_quiescent': None}, 'UNIT_QUIESCENCE_UNVERIFIED'),
            ({'transient_cleanup_verified': False}, 'TRANSIENT_CLEANUP_UNVERIFIED'),
        ):
            self.assertIn(expected, terminal_reasons(self.s, **(self.ok | changes)))


if __name__ == '__main__':
    print('PID', os.getpid(), flush=True)
    unittest.main(verbosity=2)
