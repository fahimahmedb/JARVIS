#!/usr/bin/env python3
"""Synthetic OS-level witness for an unchecked private-HOME parent path.

This does not import JARVIS, run gh, use a token, or touch project files.
It mirrors only the current GhReadOnlyGet root/cfg checks and then tests
whether a foreign UID can replace the stored path before a later Popen.
Requires Linux, root, and UID/GID 65534 (nobody).
"""
import os
import shutil
import stat
import tempfile
from pathlib import Path

NOBODY_UID = 65534
NOBODY_GID = 65534


def current_root_cfg_checks(home: Path) -> bool:
    root = home
    cfg = root / "gh"
    for path in (root, cfg):
        if (not path.is_absolute() or path.is_symlink() or not path.is_dir()
                or path.resolve() != path):
            return False
        info = path.stat()
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            return False
    return not any(cfg.iterdir())


def child_replace(home: Path) -> int:
    try:
        os.setgid(NOBODY_GID)
        os.setuid(NOBODY_UID)
        os.rename(home, str(home) + ".saved")
        home.mkdir(mode=0o700)
        cfg = home / "gh"
        cfg.mkdir(mode=0o700)
        (cfg / "hosts.yml").write_text("attacker-controlled-config\\n", encoding="utf-8")
        os._exit(0)
    except BaseException:
        os._exit(1)


def run_nonsticky_parent() -> None:
    base = Path(tempfile.mkdtemp(prefix="jarvis-parent-race-", dir="/tmp"))
    try:
        base.chmod(0o755)
        parent = base / "shared"
        parent.mkdir()
        parent.chmod(0o777)  # deliberately world-writable, without sticky bit
        home = parent / "private-home"
        home.mkdir(mode=0o700)
        (home / "gh").mkdir(mode=0o700)
        assert current_root_cfg_checks(home), "mirrored constructor checks did not pass"
        stored_gh_config = str(home / "gh")
        pid = os.fork()
        if pid == 0:
            child_replace(home)
        _, status = os.waitpid(pid, 0)
        assert os.waitstatus_to_exitcode(status) == 0, "foreign UID could not replace path"
        assert os.stat(stored_gh_config).st_uid == NOBODY_UID
        assert (Path(stored_gh_config) / "hosts.yml").is_file()
        print("ROOT_CFG_CHECKS_ON_NONSTICKY_PARENT=PASS")
        print("FOREIGN_UID_REPLACED_STORED_GH_CONFIG_PATH=PASS")
    finally:
        shutil.rmtree(base, ignore_errors=True)


def run_sticky_parent_control() -> None:
    tmp_info = os.stat("/tmp")
    assert tmp_info.st_mode & stat.S_ISVTX, "/tmp is not sticky; control unavailable"
    home = Path(tempfile.mkdtemp(prefix="jarvis-sticky-home-", dir="/tmp"))
    try:
        home.chmod(0o700)
        (home / "gh").mkdir(mode=0o700)
        assert current_root_cfg_checks(home), "mirrored constructor checks did not pass"
        pid = os.fork()
        if pid == 0:
            try:
                os.setgid(NOBODY_GID)
                os.setuid(NOBODY_UID)
                os.rename(home, str(home) + ".saved")
                os._exit(1)
            except PermissionError:
                os._exit(0)
            except BaseException:
                os._exit(2)
        _, status = os.waitpid(pid, 0)
        assert os.waitstatus_to_exitcode(status) == 0, "sticky parent did not protect entry"
        assert os.stat(home).st_uid == os.getuid()
        print("STICKY_TMP_PARENT_PROTECTION=PASS")
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(str(home) + ".saved", ignore_errors=True)


if __name__ == "__main__":
    if os.geteuid() != 0:
        raise SystemExit("SKIP: root required for UID transition")
    run_nonsticky_parent()
    run_sticky_parent_control()
