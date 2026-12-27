"""M03 conditional DEV witness: monotonic ancestry without global procfs/stat.
No native patch, admission, host mutation or authority; synthetic local test only.
"""
import hashlib
import math
import os
import pathlib
import select
import subprocess
import sys
import tempfile
from unittest.mock import patch

import psutil

LOCAL_PINS = {
    '__init__.py': '880e1a9ddfc1a95b9388ee4d6c1b06c9d53dd6f1',
    '_pslinux.py': 'dc305b59559e9b97f96eacf2a2002d2b02e3fe41',
}


def worker_birth(proc):
    # Linux expression of Hermes process_identity.worker_birth at the pinned release.
    return float(proc._proc.create_time(monotonic=True))


def checked_birth(proc):
    if proc.is_running() is not True or proc.status() == psutil.STATUS_ZOMBIE:
        raise psutil.NoSuchProcess(proc.pid)
    birth = worker_birth(proc)
    if not math.isfinite(birth) or birth < 0:
        raise psutil.NoSuchProcess(proc.pid)
    return birth


def ancestor_pids(proc, limit, *, stop_at=None):
    """Candidate Linux helper only. A prefix is not proof of a missing target.

    Callers must still prove the Popen handle, worker identity, and membership
    (or direct equality). Non-Linux production code is not part of this witness.
    """
    if not psutil.LINUX or type(limit) is not int or not 0 <= limit <= 3:
        raise ValueError('unsupported witness scope')
    chain = []
    seen = {proc.pid}
    checked_birth(proc)
    if stop_at == proc.pid:
        return chain
    for _ in range(limit):
        child_birth = checked_birth(proc)
        ppid = proc.ppid()
        if type(ppid) is not int or ppid < 0 or ppid in seen:
            raise psutil.NoSuchProcess(proc.pid)
        if ppid == 0:
            break
        try:
            parent = psutil.Process(ppid)
        except psutil.NoSuchProcess:
            break
        parent_birth = checked_birth(parent)
        if parent_birth > child_birth:
            raise psutil.NoSuchProcess(ppid)
        # Recheck both identities and the edge; the start-tick precision and
        # time-of-check boundary still apply. Do not trust a reported chain.
        if (checked_birth(parent) != parent_birth or
                checked_birth(proc) != child_birth or proc.ppid() != ppid):
            raise psutil.NoSuchProcess(proc.pid)
        chain.append(ppid)
        if ppid == stop_at:
            break
        seen.add(ppid)
        proc = parent
    return chain


class AuthorityRefusal(Exception):
    pass


def verify_candidate(process, hello):
    """Local adaptation of the native verifier excerpt, not native integration."""
    if not isinstance(process, subprocess.Popen) or process.poll() is not None:
        raise AuthorityRefusal('worker_not_live')
    if (not isinstance(hello, dict) or hello.get('type') != 'hello' or type(hello.get('pid')) is not int
            or type(hello.get('birth')) not in (int, float) or not isinstance(hello.get('ancestors'), list)
            or any(type(p) is not int for p in hello['ancestors'])):
        raise AuthorityRefusal('invalid_worker_frame')
    pid = hello['pid']
    if pid <= 0 or pid == os.getpid():
        raise AuthorityRefusal('permission_denied')
    try:
        handle = psutil.Process(process.pid)
        if handle.ppid() != os.getpid() or handle.status() == psutil.STATUS_ZOMBIE:
            raise AuthorityRefusal('permission_denied')
        worker = psutil.Process(pid)
        birth = worker_birth(worker)
        if birth != hello['birth'] or not worker.is_running() or worker.status() == psutil.STATUS_ZOMBIE:
            raise AuthorityRefusal('permission_denied')
        chain = ancestor_pids(worker, 3, stop_at=process.pid)
    except psutil.Error as exc:
        raise AuthorityRefusal('worker_not_live') from exc
    if pid != process.pid and process.pid not in chain:
        raise AuthorityRefusal('permission_denied')
    return pid, birth


def frame(pid):
    proc = psutil.Process(pid)
    return {'type': 'hello', 'pid': pid, 'birth': worker_birth(proc),
            'ancestors': ancestor_pids(proc, 3)}


def refused(fn, exc):
    try:
        fn()
    except exc:
        return
    raise AssertionError('unexpected acceptance')


def real_process_witness():
    leaf = 'import sys; sys.stdin.read()'
    launcher = ('import subprocess,sys; p=subprocess.Popen([sys.executable,"-I","-B","-c",'
                + repr(leaf) + '],stdin=subprocess.PIPE); print(p.pid,flush=True); '
                'sys.stdin.read(); p.stdin.close(); raise SystemExit(p.wait())')
    procs = []
    previous = psutil.PROCFS_PATH
    try:
        direct = subprocess.Popen([sys.executable, '-I', '-B', '-c', leaf], stdin=subprocess.PIPE)
        procs.append(direct)
        handle = subprocess.Popen([sys.executable, '-I', '-B', '-c', launcher],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        procs.append(handle)
        assert select.select([handle.stdout], [], [], 5)[0]
        grandchild = int(handle.stdout.readline())
        pids = {direct.pid, handle.pid, grandchild}
        for pid in tuple(pids):
            pids.update(p.pid for p in psutil.Process(pid).parents())
        with tempfile.TemporaryDirectory(prefix='m03-ancestry-dev-') as name:
            root = pathlib.Path(name)
            for pid in pids:
                (root / str(pid)).mkdir()
                (root / str(pid) / 'stat').write_bytes(
                    (pathlib.Path('/proc') / str(pid) / 'stat').read_bytes())
            assert not (root / 'stat').exists()
            try:
                psutil.PROCFS_PATH = name
                refused(lambda: psutil.Process(grandchild).parents(), FileNotFoundError)
                print('PASS_NATIVE_BASELINE_MISSING_GLOBAL_STAT_REFUSED')
                f_direct = frame(direct.pid)
                assert verify_candidate(direct, f_direct) == (direct.pid, f_direct['birth'])
                print('PASS_DIRECT_REAL_CHILD')
                f_grand = frame(grandchild)
                assert f_grand['ancestors'][0] == handle.pid
                assert verify_candidate(handle, f_grand) == (grandchild, f_grand['birth'])
                print('PASS_REAL_LAUNCHER_DESCENDANT')
                refused(lambda: verify_candidate(handle, dict(f_direct, ancestors=[handle.pid])), AuthorityRefusal)
                print('PASS_FORGED_REPORTED_CHAIN_REFUSED')
                refused(lambda: verify_candidate(handle, dict(f_grand, birth=f_grand['birth'] + 1)), AuthorityRefusal)
                print('PASS_WRONG_BIRTH_REFUSED')
                refused(lambda: verify_candidate(handle, dict(f_grand, ancestors=['bad'])), AuthorityRefusal)
                print('PASS_BAD_FRAME_REFUSED')
            finally:
                psutil.PROCFS_PATH = previous
        assert not root.exists()
    finally:
        psutil.PROCFS_PATH = previous
        for proc in reversed(procs):
            if proc.stdin:
                proc.stdin.close()
            proc.wait(timeout=5)
            assert proc.returncode == 0
            if proc.stdout:
                proc.stdout.close()
    print('PASS_REAL_CHILDREN_REAPED_AND_SCRATCH_CLEANED')


class FakeProc:
    def __init__(self, pid, birth, parents, *, live=True, zombie=False):
        self.pid = pid
        self.birth = birth
        self.parents = iter(parents)
        self.live = live
        self.zombie = zombie
        self._proc = self

    def create_time(self, monotonic=False):
        assert monotonic is True
        return self.birth

    def is_running(self):
        return self.live

    def status(self):
        return psutil.STATUS_ZOMBIE if self.zombie else psutil.STATUS_RUNNING

    def ppid(self):
        return next(self.parents)


def adverse_witness():
    def run(child, parent, target=10, limit=1):
        def factory(pid):
            if parent is None or pid != parent.pid:
                raise psutil.NoSuchProcess(pid)
            return parent
        with patch.object(psutil, 'Process', side_effect=factory):
            return ancestor_pids(child, limit, stop_at=target)

    assert run(FakeProc(20, 5, [10, 10]), FakeProc(10, 4, [])) == [10]
    print('PASS_FIXTURE_NOMINAL_EDGE')
    refused(lambda: run(FakeProc(20, 5, [10]), FakeProc(10, 6, [])), psutil.NoSuchProcess)
    print('PASS_RECYCLED_PARENT_NEWER_REFUSED')
    refused(lambda: run(FakeProc(20, 5, [10, 11]), FakeProc(10, 4, [])), psutil.NoSuchProcess)
    print('PASS_REPARENT_RACE_REFUSED')
    refused(lambda: run(FakeProc(20, 5, [10]), FakeProc(10, 4, [], live=False)), psutil.NoSuchProcess)
    print('PASS_PARENT_IDENTITY_LOST_REFUSED')
    refused(lambda: run(FakeProc(20, 5, [10]), FakeProc(10, 4, [], zombie=True)), psutil.NoSuchProcess)
    print('PASS_ZOMBIE_REFUSED')
    refused(lambda: run(FakeProc(20, 5, [20]), None), psutil.NoSuchProcess)
    print('PASS_CYCLE_REFUSED')
    assert 10 not in run(FakeProc(20, 5, [10]), None)
    print('PASS_MISSING_TARGET_NOT_PROVEN')
    assert 10 not in run(FakeProc(20, 5, []), None, limit=0)
    print('PASS_LIMIT_ZERO_NOT_PROVEN')


def main():
    print('PID', os.getpid(), 'PYTHON', sys.version.split()[0], 'PSUTIL', psutil.__version__, flush=True)
    assert psutil.__version__ == '7.2.2' and psutil.LINUX
    root = pathlib.Path(psutil.__file__).parent
    for name, sha in LOCAL_PINS.items():
        data = (root / name).read_bytes()
        assert hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest() == sha
    print('PASS_LOCAL_PACKAGE_PINS_2/2; installed __init__ differs from upstream full blob')
    real_process_witness()
    adverse_witness()
    print('PASS_SCOPE_M03_CONDITIONAL_ANCESTRY_DEV_ONLY; no native patch, runtime admission or ARM')


if __name__ == '__main__':
    main()
