import os, pwd, stat, sys
from types import SimpleNamespace
from unittest.mock import patch

# Logic copied from jarvis/owner_document.py at pinned blob
# d799b845013d5b5e3c98d4a777f6da9523e5ee24, lines 134-150.
CURRENT_SOURCE = """def _trusted_live_gh():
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
"""

PATCHED_SOURCE = CURRENT_SOURCE.replace(
    "if info.st_uid != 0 or stat.S_IMODE(info.st_mode) & 0o022:",
    "if (info.st_uid != 0 or stat.S_IMODE(info.st_mode) & 0o022\n"
    "            or info.st_mode & (stat.S_ISUID | stat.S_ISGID)):"
)
assert PATCHED_SOURCE != CURRENT_SOURCE

class Refusal(Exception):
    pass

class FakePath:
    def __init__(self, mode):
        self._mode = stat.S_IFREG | mode
    def is_file(self): return True
    def is_symlink(self): return False
    def stat(self): return SimpleNamespace(st_uid=0, st_mode=self._mode)

def invoke(source, mode):
    fake = FakePath(mode)
    ns = {"pwd": pwd, "os": os, "stat": stat, "Refusal": Refusal, "LIVE_GH": fake}
    exec(compile(source, "<pinned-owner-fragment>", "exec"), ns)
    with patch.object(pwd, "getpwnam",
                      side_effect=lambda n: SimpleNamespace(pw_uid=1000 if n == "ubuntu" else 1001)), \
         patch.object(os, "getuid", return_value=1000), \
         patch.object(os, "geteuid", return_value=1000), \
         patch.object(os, "access", return_value=True):
        return ns["_trusted_live_gh"]()

def accepted(source, mode):
    try:
        invoke(source, mode)
        return True
    except Refusal:
        return False

cases = [
    ("normal_0755", 0o755, True),
    ("private_0700", 0o700, True),
    ("group_write_0775", 0o775, False),
    ("other_write_0757", 0o757, False),
    ("setuid_04755", 0o4755, False),
    ("setgid_02755", 0o2755, False),
    ("both_setid_06755", 0o6755, False),
    ("setuid_no_group_exec_04555", 0o4555, False),
    ("setgid_no_group_exec_02555", 0o2555, False),
    ("sticky_only_01755", 0o1755, True),
]
baseline = {name: accepted(CURRENT_SOURCE, mode) for name, mode, _ in cases}
patched = {name: accepted(PATCHED_SOURCE, mode) for name, mode, _ in cases}
expected = {name: want for name, _, want in cases}
assert baseline["setuid_04755"] is True
assert baseline["setgid_02755"] is True
assert all(patched[k] == v for k, v in expected.items()), (patched, expected)
assert all(patched[k] == baseline[k] for k in (
    "normal_0755", "private_0700", "group_write_0775",
    "other_write_0757", "sticky_only_01755"))
print("PYTHON", sys.version.split()[0], "UID", os.getuid())
print("CASES", len(cases), "PATCHED_EXPECTED", sum(patched[k] == v for k, v in expected.items()), "/", len(cases))
print("BASELINE_SETID_ACCEPTS", baseline["setuid_04755"], baseline["setgid_02755"])
print("PATCHED", patched)
print("PASS_TRANSVERSE_SETID_GUARD_REVIEW")
