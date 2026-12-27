"""Offline tests; only local Python children. No SSH, network or remote STOP."""
import concurrent.futures
import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
import time
import unittest

from restricted_parallel_dev import bounded_capture, two_reports, LIMIT


def cmd(source, *args):
    return [sys.executable, '-I', '-B', '-c', source, *map(str, args)]


def check(rc, out, err):
    if (rc, out, err) != (0, 'ok', ''):
        raise ValueError('FIXTURE_REJECTED')
    return {'comparison_verified': True, 'resume_authorized': False}


class Tests(unittest.TestCase):
    def test_exact_limit_and_eof(self):
        self.assertEqual(bounded_capture(cmd('import sys; sys.stdout.write("x"*8192)')),
                         (0, 'x' * LIMIT, ''))

    def test_stdout_overflow(self):
        with self.assertRaisesRegex(ValueError, 'BLOCK_STREAM_LIMIT'):
            bounded_capture(cmd('import sys; sys.stdout.write("x"*8193)'))

    def test_stderr_overflow(self):
        with self.assertRaisesRegex(ValueError, 'BLOCK_STREAM_LIMIT'):
            bounded_capture(cmd('import sys; sys.stderr.write("x"*8193)'))

    def test_two_full_pipes(self):
        self.assertEqual(bounded_capture(cmd('import os; os.write(2,b"e"*8192); os.write(1,b"o"*8192)')),
                         (0, 'o' * LIMIT, 'e' * LIMIT))

    def test_utf8_failure(self):
        with self.assertRaises(UnicodeDecodeError):
            bounded_capture(cmd('import os; os.write(1,b"\\xff")'))

    def test_local_deadline(self):
        with self.assertRaises((TimeoutError, subprocess.TimeoutExpired)):
            bounded_capture(cmd('import time; time.sleep(2)'), .1)

    def test_exit_without_valid_report(self):
        with self.assertRaisesRegex(ValueError, 'FIXTURE_REJECTED'):
            two_reports([('a', cmd('print("ok",end="")')), ('b', cmd('raise SystemExit(4)'))], check)

    def test_duplicate_target_refused(self):
        with self.assertRaisesRegex(ValueError, 'BLOCK_TWO_DISTINCT_TARGETS_REQUIRED'):
            two_reports([('a', []), ('a', [])], check)

    def test_actual_overlap_no_partial_result(self):
        # Each local child must observe the other's start before either can finish.
        source = '''import pathlib,sys,time
own,peer=map(pathlib.Path,sys.argv[1:]); own.touch(); end=time.monotonic()+3
while not peer.exists():
    if time.monotonic()>end: raise SystemExit(7)
    time.sleep(.005)
print("ok",end="")'''
        with tempfile.TemporaryDirectory() as d:
            a,b = Path(d)/'a', Path(d)/'b'
            result = two_reports([('a',cmd(source,a,b)),('b',cmd(source,b,a))], check, 4)
        self.assertEqual([x['target'] for x in result], ['a','b'])
        self.assertTrue(all(x['comparison_verified'] and not x['resume_authorized'] for x in result))

    def test_one_failure_does_not_retry_other(self):
        with tempfile.TemporaryDirectory() as d:
            marker = Path(d)/'calls'
            source = 'import sys; open(sys.argv[1],"a").write("1\\n"); print("ok",end="")'
            with self.assertRaisesRegex(ValueError, 'FIXTURE_REJECTED'):
                two_reports([('a',cmd('raise SystemExit(4)')),('b',cmd(source,marker))],check)
            self.assertEqual(marker.read_text(), '1\n')


if __name__ == '__main__':
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    # A deliberately simulated I/O wait, not an AMD or product benchmark.
    jobs = [('a',cmd('import time; time.sleep(.25); print("ok",end="")')),
            ('b',cmd('import time; time.sleep(.25); print("ok",end="")'))]
    for mode in ('serial','parallel'):
        t = time.monotonic(); cpu = resource.getrusage(resource.RUSAGE_CHILDREN)
        if mode == 'serial':
            for _,argv in jobs: check(*bounded_capture(argv))
        else: two_reports(jobs,check)
        end = resource.getrusage(resource.RUSAGE_CHILDREN)
        print(f'SIMULATED_WAIT {mode} wall_s={time.monotonic()-t:.6f} child_cpu_s={end.ru_utime+end.ru_stime-cpu.ru_utime-cpu.ru_stime:.6f}',flush=True)
    print('PASS_SCOPE_M03_LOCAL_PARALLEL_CAPTURE_DEV_ONLY',flush=True)
