import os, pwd, stat, sys
from types import SimpleNamespace
from unittest.mock import patch

CURRENT_SOURCE = '''def _trusted_live_gh():
    # One-shot manual pilot: Oracle OWNER account, never the model UID.
    # This is not a permanent controller service or a privilege grant.
    try:
        owner = pwd.getpwnam("ubuntu").pw_uid
        model = pwd.getpwnam("jarvis-qual").pw_uid
    except KeyError:
        raise Refusal("OWNER_ORACLE_CONTROLLER_REQUIRED") from None
    if owner == 0 or owner == model or os.getuid() != owner or os.geteuid() != owner:
        raise Refusal("OWNER_ORACLE_CONTROLLER_REQUIRED")
    gh = LIVE_GH
    if not gh.is_file() or gh.is_symlink() or not os.access(gh, os.X_OK):
        raise Refusal("GH_EXECUTABLE_UNAVAILABLE")
    info = gh.stat()
    if info.st_uid != 0 or stat.S_IMODE(info.st_mode) & 0o022:
        raise Refusal("GH_EXECUTABLE_NOT_TRUSTED")
    return gh
'''

PATCHED_SOURCE = CURRENT_SOURCE.replace(
    'if info.st_uid != 0 or stat.S_IMODE(info.st_mode) & 0o022:',
    'if (info.st_uid != 0 or stat.S_IMODE(info.st_mode) & 0o022\n'
    '            or info.st_mode & (stat.S_ISUID | stat.S_ISGID)):'
)
assert PATCHED_SOURCE != CURRENT_SOURCE

class Refusal(Exception):
    pass

class FakePath:
    def __init__(self, mode):
        self._mode = stat.S_IFREG | mode
    def is_file(self):
        return True
    def is_symlink(self):
        return False
    def stat(self):
        return SimpleNamespace(st_uid=0, st_mode=self._mode)
    def __repr__(self):
        return '<root-owned synthetic gh>'

def call(source, mode):
    fake = FakePath(mode)
    ns = {'pwd': pwd, 'os': os, 'stat': stat, 'Refusal': Refusal, 'LIVE_GH': fake}
    exec(compile(source, '<exact-owner-guard-fragment>', 'exec'), ns)
    with patch.object(pwd, 'getpwnam', side_effect=lambda name: SimpleNamespace(pw_uid=1000 if name == 'ubuntu' else 1001)), \
         patch.object(os, 'getuid', return_value=1000), \
         patch.object(os, 'geteuid', return_value=1000), \
         patch.object(os, 'access', return_value=True):
        return ns['_trusted_live_gh']()

def expect_accept(source, mode, label):
    assert call(source, mode) is not None
    print('PASS_' + label)

def expect_refuse(source, mode, label):
    try:
        call(source, mode)
    except Refusal as exc:
        assert str(exc) == 'GH_EXECUTABLE_NOT_TRUSTED'
        print('PASS_' + label)
        return
    raise AssertionError(label + ' unexpectedly accepted')

print('PYTHON=' + sys.version.split()[0])
print('REAL_UID=' + str(os.getuid()))
print('SOURCE=owner_document.py blob d799b845013d5b5e3c98d4a777f6da9523e5ee24 lines 134-147')
expect_accept(CURRENT_SOURCE, 0o755, 'CURRENT_NORMAL_EXECUTABLE_ACCEPTED')
expect_accept(CURRENT_SOURCE, 0o4755, 'CURRENT_SETUID_COUNTEREXAMPLE_ACCEPTED')
expect_accept(CURRENT_SOURCE, 0o2755, 'CURRENT_SETGID_COUNTEREXAMPLE_ACCEPTED')
expect_refuse(CURRENT_SOURCE, 0o775, 'CURRENT_GROUP_WRITABLE_REFUSED')
expect_accept(PATCHED_SOURCE, 0o755, 'PATCHED_NORMAL_EXECUTABLE_ACCEPTED')
expect_refuse(PATCHED_SOURCE, 0o4755, 'PATCHED_SETUID_REFUSED')
expect_refuse(PATCHED_SOURCE, 0o2755, 'PATCHED_SETGID_REFUSED')
expect_refuse(PATCHED_SOURCE, 0o775, 'PATCHED_GROUP_WRITABLE_REFUSED')
print('RESULT=PASS_SCOPE_OWNER_LIVE_SETID_GUARD_FRAGMENT')
print('LIMIT=synthetic stat metadata only; no real executable, Popen, credential, host, mount or network')
