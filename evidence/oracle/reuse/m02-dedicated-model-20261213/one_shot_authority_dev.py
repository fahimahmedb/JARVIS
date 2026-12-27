"""M02 DEV: one-shot admission primitive, NOT an Oracle launcher or permission policy.
Only the isolated self-test below is executable; no model, network or system changes.
"""
import hashlib
import os
import pathlib
import stat
import subprocess
import sys
import tempfile

CLAIM = 'consumed'


def claim_once(directory):
    """Controller-only; directory and every ancestor must be trusted by deployment.
    Existing claim, including a partial/crashed claim, is never automatically cleared.
    A successful claim is not permission to execute C2: all existing gates still apply.
    """
    if os.geteuid() != 0:
        raise PermissionError('CONTROLLER_IDENTITY_REQUIRED')
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        s = os.fstat(fd)
        if s.st_uid != 0 or stat.S_IMODE(s.st_mode) != 0o700:
            raise PermissionError('UNTRUSTED_CLAIM_DIRECTORY')
        try:
            claim = os.open(CLAIM, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                            0o600, dir_fd=fd)
        except FileExistsError:
            return False
        with os.fdopen(claim, 'wb') as out:
            out.write(b'CONSUMED\n')
            out.flush()
            os.fsync(out.fileno())
        os.fsync(fd)
        return True
    finally:
        os.close(fd)


def selftest():
    assert sys.platform.startswith('linux') and os.geteuid() == 0
    with tempfile.TemporaryDirectory(prefix='m02-one-shot-') as name:
        root = pathlib.Path(name)
        a, b = root / 'race', root / 'crash'
        a.mkdir(mode=0o700)
        b.mkdir(mode=0o700)
        # Two real processes contend for one claim. No C2 or fake success marker.
        start_r, start_w = os.pipe()
        children = []
        for _ in range(2):
            pid = os.fork()
            if pid == 0:
                os.close(start_w)
                assert os.read(start_r, 1) == b'x'
                os._exit(0 if claim_once(a) else 17)
            children.append(pid)
        os.close(start_r)
        os.write(start_w, b'xx')
        os.close(start_w)
        exits = sorted(os.waitstatus_to_exitcode(os.waitpid(p, 0)[1]) for p in children)
        assert exits == [0, 17] and (a / CLAIM).read_bytes() == b'CONSUMED\n'
        print('PASS_ATOMIC_ONE_SHOT_REAL_PROCESSES', exits, children, flush=True)
        # A controller crash after claim but before work must not permit retry.
        pid = os.fork()
        if pid == 0:
            assert claim_once(b)
            os._exit(73)
        assert os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == 73
        assert not claim_once(b)
        print('PASS_CRASH_CONSUMES_AUTHORITY_NO_AUTORETRY', pid, flush=True)
        probe = """import os,sys,pathlib
p=pathlib.Path(sys.argv[1]); assert os.geteuid()==65534
ops=(lambda:(p/'consumed').read_bytes(),lambda:(p/'consumed').unlink(),lambda:(p/'other').touch())
for op in ops:
 try: op()
 except PermissionError: pass
 else: raise AssertionError('unprivileged mutation/access admitted')
print('PASS_UNPRIVILEGED_READ_DELETE_CREATE_REFUSED')
"""
        result = subprocess.run(['/usr/bin/setpriv','--reuid=65534','--regid=65534',
                                 '--clear-groups','--no-new-privs',sys.executable,'-I','-B',
                                 '-c',probe,str(a)],capture_output=True,text=True,timeout=10)
        assert result.returncode == 0, (result.returncode, result.stderr)
        print(result.stdout.strip(), flush=True)
        assert not claim_once(a)
        # The same root authority CAN reset the fixture. Therefore this is not
        # an exclusion boundary until legacy callers really lack that authority.
        (a / CLAIM).unlink()
        assert claim_once(a)
        print('OBSERVED_SHARED_ROOT_CAN_RESET_FIXTURE', flush=True)
        assert all(not pathlib.Path(f'/proc/{p}').exists() for p in children+[pid])
    assert not root.exists()
    print('PASS_OWN_SCRATCH_REMOVED', flush=True)
    print('PASS_SCOPE_LOCAL_AUTHORITY_PRIMITIVE_ONLY', flush=True)


if __name__ == '__main__':
    print('PID',os.getpid(),'PYTHON',sys.version.split()[0],flush=True)
    selftest()
