import os as real_os
import stat
from types import SimpleNamespace

class Refusal(Exception):
    pass

class PathFixture:
    def __init__(self, mode):
        self.mode = stat.S_IFREG | mode
    def is_file(self):
        return True
    def is_symlink(self):
        return False
    def stat(self):
        return SimpleNamespace(st_uid=0, st_mode=self.mode)

class PwdFixture:
    @staticmethod
    def getpwnam(name):
        return SimpleNamespace(pw_uid=1000 if name == "ubuntu" else 1001)

class OSFixture:
    X_OK = real_os.X_OK
    @staticmethod
    def getuid():
        return 1000
    @staticmethod
    def geteuid():
        return 1000
    @staticmethod
    def access(path, mode):
        return True

pwd = PwdFixture()
os = OSFixture()
LIVE_GH = None

def _trusted_live_gh():
    # Exact _trusted_live_gh control flow; filesystem/account collaborators are synthetic.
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
    if (info.st_uid != 0 or stat.S_IMODE(info.st_mode) & 0o022
            or info.st_mode & (stat.S_ISUID | stat.S_ISGID)):
        raise Refusal("GH_EXECUTABLE_NOT_TRUSTED")
    return gh

CASES = {
    "0755 normal": (0o755, "ACCEPT"),
    "01755 sticky only": (0o1755, "ACCEPT"),
    "04755 setuid": (0o4755, "GH_EXECUTABLE_NOT_TRUSTED"),
    "02755 setgid": (0o2755, "GH_EXECUTABLE_NOT_TRUSTED"),
    "06755 setuid+setgid": (0o6755, "GH_EXECUTABLE_NOT_TRUSTED"),
    "0775 group writable": (0o775, "GH_EXECUTABLE_NOT_TRUSTED"),
}
passed = 0
for label, (mode, expected) in CASES.items():
    LIVE_GH = PathFixture(mode)
    try:
        _trusted_live_gh()
        actual = "ACCEPT"
    except Refusal as exc:
        actual = exc.args[0]
    ok = actual == expected
    print(f"{label}: {actual}; expected={expected}; {'PASS' if ok else 'FAIL'}")
    passed += int(ok)
print(f"RESULT={passed}/{len(CASES)} PASS")
raise SystemExit(0 if passed == len(CASES) else 1)
