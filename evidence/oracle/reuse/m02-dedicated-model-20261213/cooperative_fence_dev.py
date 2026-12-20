"""M02 review-only cooperative start fence. No host changes or C2 execution.
Not a security boundary against a privileged caller. Self-test uses fixtures.
"""
import os
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

UNIT = 'jarvis-m02-c2-exclusive.service'
ACTIVE = {'active', 'activating'}
LEGACY = '''_ps=subprocess.run(["ps","-u","994","-o","pid="],capture_output=True,text=True)
if _ps.returncode not in (0,1) or _ps.stdout.strip():raise RuntimeError("DEDICATED_USER_ALREADY_ACTIVE")
if subprocess.check_output(["systemctl","list-units","--all","--state=active,activating,deactivating","--no-legend","jarvis-*.service"],text=True).strip():raise RuntimeError("EXISTING_JARVIS_UNIT")'''


def require(ok, label):
    if not ok:
        raise RuntimeError(label)


def validate_snapshot(*, show, units, own_pid, own_cgroup, uid994_empty,
                      foreign_python, leftover_paths):
    """Only a controller observation; never consume model/request inputs."""
    require(type(own_pid) is int and own_pid > 0, 'BAD_SELF_PID')
    require(isinstance(own_cgroup, str) and own_cgroup.startswith('/')
            and own_cgroup.endswith('/' + UNIT), 'BAD_SELF_CGROUP')
    require(show.get('Id') == UNIT and show.get('MainPID') == str(own_pid)
            and show.get('ControlGroup') == own_cgroup
            and show.get('ActiveState') in ACTIVE, 'FENCE_NOT_OWNED')
    require(re.fullmatch(r'[0-9a-f]{32}', show.get('InvocationID', '')) is not None
            and show['InvocationID'] != '0' * 32, 'FENCE_INVOCATION_UNKNOWN')
    require(units == [UNIT], 'OTHER_OR_MISSING_JARVIS_UNIT')
    require(uid994_empty is True, 'DEDICATED_UID_NOT_QUIESCENT')
    require(foreign_python == [], 'FOREIGN_ROOT_PYTHON_OR_UNKNOWN')
    require(leftover_paths == [], 'UNRECONCILED_STAGING')
    return show['InvocationID']


def root_python_pids(proc_root='/proc', own_pid=None):
    """Conservative census for the inspected Python launchers only.
    An unrelated root Python also blocks. Ambiguous reads fail closed.
    The census is not atomic and does not prove arbitrary root exclusion.
    """
    own_pid = os.getpid() if own_pid is None else own_pid
    root = Path(proc_root)
    found = []
    for p in root.iterdir():
        if not p.name.isdecimal() or int(p.name) == own_pid:
            continue
        try:
            fields = dict(line.split(':', 1) for line in
                          (p / 'status').read_text().splitlines() if ':' in line)
        except FileNotFoundError:
            if p.exists():
                raise RuntimeError('PROC_STATUS_UNCERTAIN')
            continue
        uids = fields.get('Uid', '').split()
        require(len(uids) == 4 and all(x.isdecimal() for x in uids), 'PROC_UID_UNKNOWN')
        if uids[1] != '0' or fields.get('State', '').strip().startswith(('Z', 'X')):
            continue
        if fields.get('Kthread', '').strip() == '1':
            continue
        try:
            exe = os.readlink(p / 'exe')
        except FileNotFoundError:
            if p.exists():
                raise RuntimeError('PROC_EXE_UNCERTAIN')
            continue
        name = Path(exe.removesuffix(' (deleted)')).name
        if re.fullmatch(r'(?:python|pypy)(?:\d+(?:\.\d+)*)?', name):
            found.append(int(p.name))
    return sorted(found)


def selftest():
    # Exact legacy lines 2–4 (five checked Git blobs). No legacy code after the guard.
    code = compile(LEGACY, '<legacy-prefix>', 'exec')
    def legacy(units):
        adapter = SimpleNamespace(run=lambda *a, **k: SimpleNamespace(returncode=1, stdout=''),
                                  check_output=lambda *a, **k: units)
        exec(code, {'subprocess': adapter})
    legacy('')  # the old path can pass before the fixed service becomes visible
    try:
        legacy(UNIT + ' loaded active running\n')
    except RuntimeError as exc:
        require(str(exc) == 'EXISTING_JARVIS_UNIT', 'LEGACY_WRONG_REFUSAL')
    else:
        raise AssertionError('legacy accepted visible fence')
    print('PASS_LEGACY_PREFIX_REFUSES_VISIBLE_FIXED_UNIT')
    cg = '/system.slice/' + UNIT
    show = dict(Id=UNIT, MainPID='71', ControlGroup=cg, ActiveState='active',
                InvocationID='1' * 32)
    base = dict(show=show, units=[UNIT], own_pid=71, own_cgroup=cg,
                uid994_empty=True, foreign_python=[], leftover_paths=[])
    require(validate_snapshot(**base) == '1' * 32, 'NOMINAL')
    cases = [
        (dict(show=dict(show, MainPID='72')), 'FENCE_NOT_OWNED'),
        (dict(show=dict(show, ActiveState='inactive')), 'FENCE_NOT_OWNED'),
        (dict(show=dict(show, InvocationID='0' * 32)), 'FENCE_INVOCATION_UNKNOWN'),
        (dict(own_cgroup='/system.slice/other.service'), 'BAD_SELF_CGROUP'),
        (dict(units=[]), 'OTHER_OR_MISSING_JARVIS_UNIT'),
        (dict(units=[UNIT, 'jarvis-m03-admission.service']), 'OTHER_OR_MISSING_JARVIS_UNIT'),
        (dict(uid994_empty=False), 'DEDICATED_UID_NOT_QUIESCENT'),
        (dict(foreign_python=[72]), 'FOREIGN_ROOT_PYTHON_OR_UNKNOWN'),
        (dict(foreign_python=None), 'FOREIGN_ROOT_PYTHON_OR_UNKNOWN'),
        (dict(leftover_paths=['m02-input-old']), 'UNRECONCILED_STAGING'),
    ]
    for delta, label in cases:
        try:
            validate_snapshot(**(base | delta))
        except RuntimeError as exc:
            require(str(exc) == label, 'WRONG_REFUSAL')
        else:
            raise AssertionError(label)
    print('PASS_SNAPSHOT_NOMINAL_AND_REFUSALS', len(cases))
    # A genuine local root Python process remains detectable while waiting.
    require(os.geteuid() == 0 and sys.platform.startswith('linux'), 'LOCAL_TEST_SCOPE')
    child = subprocess.Popen([sys.executable, '-I', '-B', '-c',
                              'import sys; print("READY",flush=True); sys.stdin.read()'],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        require(child.stdout.readline().strip() == 'READY', 'CHILD_NOT_READY')
        require(child.pid in root_python_pids(), 'LIVE_PREPARER_NOT_DETECTED')
        print('PASS_REAL_LOCAL_PREEXISTING_PYTHON_DETECTED', child.pid)
    finally:
        child.stdin.close()
        child.wait(timeout=5)
        child.stdout.close()
    require(child.returncode == 0 and not Path(f'/proc/{child.pid}').exists(), 'CHILD_NOT_REAPED')
    print('PASS_OWN_CHILD_REAPED')
    print('PASS_SCOPE_COOPERATIVE_FENCE_PREDICATES_AND_LOCAL_CENSUS_ONLY')


if __name__ == '__main__':
    print('PID', os.getpid(), 'PYTHON', sys.version.split()[0], flush=True)
    selftest()
