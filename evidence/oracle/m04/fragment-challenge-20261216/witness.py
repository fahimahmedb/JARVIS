#!/usr/bin/env python3
"""M04 fragment-only challenge for private HOME ancestry and OWNER gh mode bits.

Source fragments are pinned in RECEIPT.md. No real gh executable, credential,
network, Popen, Oracle, Quant service, or project was used.
"""
import os
import pathlib
import stat
import tempfile
import threading
import time
from types import SimpleNamespace


class Refusal(Exception):
    pass


def _repo_valid(repo):
    import re
    return (isinstance(repo, str)
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}\Z", repo)
            and repo.split("/")[1] not in {".", ".."})


def _trusted_private_directory_chain(path, owner_uid):
    # Exact helper fragment from github_document.py candidate.
    try:
        if (not isinstance(path, pathlib.Path) or not path.is_absolute()
                or path.resolve(strict=True) != path):
            return False
        current = path
        while True:
            info = current.lstat()
            if (not stat.S_ISDIR(info.st_mode)
                    or info.st_uid not in (0, owner_uid)):
                return False
            mode = stat.S_IMODE(info.st_mode)
            if mode & 0o022:
                if info.st_uid != 0 or not info.st_mode & stat.S_ISVTX:
                    return False
            if current.parent == current:
                return True
            current = current.parent
    except (OSError, RuntimeError):
        return False


class GhReadOnlyGetFragment:
    # Constructor body copied from the candidate's __init__ (no __call__ / Popen).
    def __init__(self, repo, gh, home, token, *, max_calls, wall_seconds,
                 timeout=12.0, is_running=None):
        if (not _repo_valid(repo) or not isinstance(token, str) or not token
                or len(token) > 4096 or any(c.isspace() for c in token)
                or type(timeout) not in (int, float) or not 0 < timeout <= 30
                or type(max_calls) is not int or not 1 <= max_calls <= 128
                or type(wall_seconds) not in (int, float) or not 0 < wall_seconds <= 600
                or (is_running is not None and not callable(is_running))):
            raise Refusal("GH_CONTROLLER_CONFIG_INVALID")
        exe = pathlib.Path(gh)
        root = pathlib.Path(home)
        if not _trusted_private_directory_chain(root, os.getuid()):
            raise Refusal("GH_PRIVATE_HOME_REQUIRED")
        cfg = root / "gh"
        if not exe.is_absolute() or not exe.is_file() or not os.access(exe, os.X_OK):
            raise Refusal("GH_EXECUTABLE_UNAVAILABLE")
        for p in (root, cfg):
            if (not p.is_absolute() or p.is_symlink() or not p.is_dir()
                    or p.resolve() != p):
                raise Refusal("GH_PRIVATE_HOME_REQUIRED")
            s = p.stat()
            if s.st_uid != os.getuid() or stat.S_IMODE(s.st_mode) != 0o700:
                raise Refusal("GH_PRIVATE_HOME_REQUIRED")
        if any(cfg.iterdir()):
            raise Refusal("GH_CONFIG_NOT_EMPTY")
        self._repo, self._gh, self._timeout = repo, str(exe), timeout
        self._is_running = is_running
        self._revoked = threading.Event()
        self._budget_lock = threading.Lock()
        self._remaining = max_calls
        self._wall_deadline = time.monotonic() + wall_seconds
        self._env = {"PATH": os.defpath, "HOME": str(root), "GH_CONFIG_DIR": str(cfg),
                     "GH_TOKEN": token, "GH_PROMPT_DISABLED": "1",
                     "GH_NO_UPDATE_NOTIFIER": "1",
                     "GH_NO_EXTENSION_UPDATE_NOTIFIER": "1",
                     "GIT_TERMINAL_PROMPT": "0", "LANG": "C.UTF-8"}


class FakeExecutable:
    def __init__(self, mode, owner_uid=0, regular=True, symlink=False):
        self._info = SimpleNamespace(
            st_uid=owner_uid,
            st_mode=(stat.S_IFREG if regular else stat.S_IFDIR) | mode)
        self._regular = regular
        self._symlink = symlink

    def is_file(self):
        return self._regular

    def is_symlink(self):
        return self._symlink

    def stat(self):
        return self._info


class FakePwd:
    def __init__(self, owner=1000, model=1001):
        self.users = {"ubuntu": owner, "jarvis-qual": model}

    def getpwnam(self, name):
        if name not in self.users:
            raise KeyError(name)
        return SimpleNamespace(pw_uid=self.users[name])


class FakeOS:
    X_OK = 1

    def __init__(self, uid=1000, euid=1000):
        self.uid, self.euid = uid, euid

    def getuid(self):
        return self.uid

    def geteuid(self):
        return self.euid

    def access(self, path, mode):
        return True


def _trusted_live_gh_fragment(pwd, os_module, live_gh):
    # Exact guard sequence from owner_document.py candidate.
    try:
        owner = pwd.getpwnam("ubuntu").pw_uid
        model = pwd.getpwnam("jarvis-qual").pw_uid
    except KeyError:
        raise Refusal("OWNER_ORACLE_CONTROLLER_REQUIRED") from None
    if (owner == 0 or owner == model or os_module.getuid() != owner
            or os_module.geteuid() != owner):
        raise Refusal("OWNER_ORACLE_CONTROLLER_REQUIRED")
    gh = live_gh
    if not gh.is_file() or gh.is_symlink() or not os_module.access(gh, os_module.X_OK):
        raise Refusal("GH_EXECUTABLE_UNAVAILABLE")
    info = gh.stat()
    if (info.st_uid != 0 or stat.S_IMODE(info.st_mode) & 0o022
            or info.st_mode & (stat.S_ISUID | stat.S_ISGID)):
        raise Refusal("GH_EXECUTABLE_NOT_TRUSTED")
    return gh


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    print("PASS", name)


def test_parent_helper():
    uid = os.getuid()
    with tempfile.TemporaryDirectory(prefix="m04-parent-", dir="/tmp") as tmp:
        base = pathlib.Path(tmp)
        check("parent_private_home_under_real_tmp_sticky", _trusted_private_directory_chain(base, uid))
        unsafe = base / "unsafe"
        unsafe.mkdir()
        unsafe.chmod(0o777)
        child = unsafe / "child"
        child.mkdir(mode=0o700)
        check("parent_world_writable_nonsticky_refused",
              not _trusted_private_directory_chain(child, uid))
        target = base / "target"
        target.mkdir()
        link = base / "link"
        link.symlink_to(target, target_is_directory=True)
        check("parent_symlink_ancestor_refused",
              not _trusted_private_directory_chain(link / "child", uid))
        check("parent_missing_path_refused",
              not _trusted_private_directory_chain(base / "missing", uid))
        check("parent_relative_path_refused",
              not _trusted_private_directory_chain(pathlib.Path("relative"), uid))
        check("parent_wrong_input_type_refused",
              not _trusted_private_directory_chain(str(base), uid))


def test_constructor_integration():
    with tempfile.TemporaryDirectory(prefix="m04-gh-good-", dir="/tmp") as tmp:
        base = pathlib.Path(tmp)
        exe = base / "gh-bin"
        exe.write_text("synthetic; never executed")
        exe.chmod(0o755)
        home = base / "home"
        home.mkdir(mode=0o700)
        (home / "gh").mkdir(mode=0o700)
        obj = GhReadOnlyGetFragment("fahimahmedb/JARVIS", exe, home, "SYNTHETIC-ONLY",
                                    max_calls=1, wall_seconds=1)
        check("constructor_private_tmp_chain_accepted", obj._repo == "fahimahmedb/JARVIS")

    with tempfile.TemporaryDirectory(prefix="m04-gh-bad-parent-", dir="/tmp") as tmp:
        base = pathlib.Path(tmp)
        exe = base / "gh-bin"
        exe.write_text("synthetic; never executed")
        exe.chmod(0o755)
        unsafe = base / "unsafe"
        unsafe.mkdir()
        unsafe.chmod(0o777)
        home = unsafe / "home"
        home.mkdir(mode=0o700)
        (home / "gh").mkdir(mode=0o700)
        try:
            GhReadOnlyGetFragment("fahimahmedb/JARVIS", exe, home, "SYNTHETIC-ONLY",
                                  max_calls=1, wall_seconds=1)
        except Refusal as exc:
            check("constructor_nonsticky_parent_refused", str(exc) == "GH_PRIVATE_HOME_REQUIRED")
        else:
            raise AssertionError("constructor_nonsticky_parent_refused")

    with tempfile.TemporaryDirectory(prefix="m04-gh-bad-mode-", dir="/tmp") as tmp:
        base = pathlib.Path(tmp)
        exe = base / "gh-bin"
        exe.write_text("synthetic; never executed")
        exe.chmod(0o755)
        home = base / "home"
        home.mkdir(mode=0o700)
        (home / "gh").mkdir(mode=0o755)
        try:
            GhReadOnlyGetFragment("fahimahmedb/JARVIS", exe, home, "SYNTHETIC-ONLY",
                                  max_calls=1, wall_seconds=1)
        except Refusal as exc:
            check("constructor_nonprivate_config_refused", str(exc) == "GH_PRIVATE_HOME_REQUIRED")
        else:
            raise AssertionError("constructor_nonprivate_config_refused")

    with tempfile.TemporaryDirectory(prefix="m04-gh-nonempty-", dir="/tmp") as tmp:
        base = pathlib.Path(tmp)
        exe = base / "gh-bin"
        exe.write_text("synthetic; never executed")
        exe.chmod(0o755)
        home = base / "home"
        home.mkdir(mode=0o700)
        cfg = home / "gh"
        cfg.mkdir(mode=0o700)
        (cfg / "config.yml").write_text("synthetic")
        try:
            GhReadOnlyGetFragment("fahimahmedb/JARVIS", exe, home, "SYNTHETIC-ONLY",
                                  max_calls=1, wall_seconds=1)
        except Refusal as exc:
            check("constructor_nonempty_config_refused", str(exc) == "GH_CONFIG_NOT_EMPTY")
        else:
            raise AssertionError("constructor_nonempty_config_refused")


def test_owner_setid_guard():
    cases = [
        ("owner_0755_root_accepted", FakeExecutable(0o755), FakePwd(), FakeOS(), True),
        ("owner_04755_setuid_refused", FakeExecutable(0o4755), FakePwd(), FakeOS(), False),
        ("owner_02755_setgid_refused", FakeExecutable(0o2755), FakePwd(), FakeOS(), False),
        ("owner_06755_both_bits_refused", FakeExecutable(0o6755), FakePwd(), FakeOS(), False),
        ("owner_0775_group_writable_refused", FakeExecutable(0o775), FakePwd(), FakeOS(), False),
        ("owner_nonroot_executable_refused", FakeExecutable(0o755, owner_uid=1000), FakePwd(), FakeOS(), False),
        ("owner_symlink_executable_refused", FakeExecutable(0o755, symlink=True), FakePwd(), FakeOS(), False),
        ("owner_nonregular_executable_refused", FakeExecutable(0o755, regular=False), FakePwd(), FakeOS(), False),
        ("owner_root_caller_refused", FakeExecutable(0o755), FakePwd(owner=0), FakeOS(), False),
        ("owner_model_same_uid_refused", FakeExecutable(0o755), FakePwd(owner=1000, model=1000), FakeOS(), False),
        ("owner_wrong_real_uid_refused", FakeExecutable(0o755), FakePwd(), FakeOS(uid=1002), False),
        ("owner_wrong_effective_uid_refused", FakeExecutable(0o755), FakePwd(), FakeOS(euid=1002), False),
    ]
    for name, executable, fake_pwd, fake_os, expected in cases:
        try:
            _trusted_live_gh_fragment(fake_pwd, fake_os, executable)
            actual = True
        except Refusal:
            actual = False
        check(name, actual is expected)


def main():
    test_parent_helper()
    test_constructor_integration()
    test_owner_setid_guard()
    print("PASS_TOTAL 22/22")


if __name__ == "__main__":
    main()
