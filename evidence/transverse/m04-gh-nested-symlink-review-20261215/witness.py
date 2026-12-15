import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path


def trusted_executable(exe):
    """Exact _trusted_executable body from candidate blob 201bf543..."""
    try:
        resolved = exe.resolve(strict=True)
        s = resolved.stat()
        if (not stat.S_ISREG(s.st_mode) or s.st_uid not in {0, os.getuid()}
                or s.st_mode & (stat.S_IWGRP | stat.S_IWOTH | stat.S_ISUID | stat.S_ISGID)):
            return False
        supplied_path = exe.absolute()
        directories = set(supplied_path.parents) | set(resolved.parents)
        for component in directories | {supplied_path}:
            ls = component.lstat()
            if stat.S_ISLNK(ls.st_mode) and ls.st_uid not in {0, os.getuid()}:
                return False
        for directory in directories:
            ds = directory.stat()
            if not stat.S_ISDIR(ds.st_mode) or ds.st_uid not in {0, os.getuid()}:
                return False
            if (ds.st_mode & (stat.S_IWGRP | stat.S_IWOTH)) and not (ds.st_mode & stat.S_ISVTX):
                return False
        return True
    except (OSError, RuntimeError):
        return False


def main():
    if os.geteuid() != 0 or shutil.which("setpriv") is None:
        print("BLOCK_REQUIRES_ROOT_AND_SETPRIV")
        return 2
    tmp = Path(tempfile.gettempdir())
    if not (tmp.stat().st_mode & stat.S_ISVTX):
        print("BLOCK_REQUIRES_STICKY_TMP")
        return 2

    base = Path(tempfile.mkdtemp(prefix="m04-nested-symlink-review-", dir="/root"))
    base.chmod(0o700)
    trusted_dir = base / "trusted"
    trusted_dir.mkdir(mode=0o700)
    foreign = tmp / f"m04-foreign-hop-{os.getpid()}"
    evil = tmp / f"m04-evil-gh-{os.getpid()}"
    outer = trusted_dir / "gh"
    try:
        subprocess.run([
            "setpriv", "--reuid=65534", "--regid=65534", "--clear-groups",
            "sh", "-c",
            'ln -s /usr/bin/true "$1"; printf "%s\\n" "#!/bin/sh" "echo FOREIGN_LINK_TARGET_EXECUTED" > "$2"; chmod 755 "$2"',
            "sh", str(foreign), str(evil),
        ], check=True)
        outer.symlink_to(foreign)

        accepted = trusted_executable(outer)
        resolved_at_check = outer.resolve(strict=True)
        stored_path = str(outer)  # Mirrors GhReadOnlyGet.__init__: self._gh = str(exe).
        print(f"GUARD_ACCEPTS_BEFORE_SWAP={accepted}")
        print(f"RESOLVED_AT_CHECK={resolved_at_check}")
        print(f"OUTER_SYMLINK_UID={outer.lstat().st_uid}")
        print(f"FOREIGN_INTERMEDIATE_SYMLINK_UID={foreign.lstat().st_uid}")
        print(f"STORED_EXECUTABLE_ARGUMENT={stored_path}")
        if not accepted or resolved_at_check != Path("/usr/bin/true"):
            print("UNEXPECTED_BASELINE_RESULT")
            return 1

        subprocess.run([
            "setpriv", "--reuid=65534", "--regid=65534", "--clear-groups",
            "sh", "-c", 'rm "$1"; ln -s "$2" "$1"',
            "sh", str(foreign), str(evil),
        ], check=True)

        resolved_after = outer.resolve(strict=True)
        print(f"RESOLVED_AFTER_FOREIGN_SWAP={resolved_after}")
        print(f"REPLACEMENT_TARGET_UID={resolved_after.stat().st_uid}")
        if resolved_after != evil or resolved_after.stat().st_uid != 65534:
            print("FOREIGN_SWAP_NOT_REPRODUCED")
            return 1

        # Mirrors subprocess.Popen([self._gh, ...]) using the unresolved constructor path.
        spawned = subprocess.run([stored_path], check=True, capture_output=True, text=True)
        print(f"UNRESOLVED_PATH_SPAWN_STDOUT={spawned.stdout.strip()}")
        if spawned.stdout.strip() != "FOREIGN_LINK_TARGET_EXECUTED":
            print("UNTRUSTED_TARGET_NOT_EXECUTED")
            return 1

        # Minimal local correction: retain and execute the resolved path checked above.
        corrected = subprocess.run([str(resolved_at_check)], check=True, capture_output=True, text=True)
        print(f"RESOLVED_PATH_SPAWN_EXIT={corrected.returncode}")
        print("RESOLVED_PATH_REMAINS_PINNED=True")
        print("NETWORK=0 REAL_CREDENTIAL=0 GH_TOKEN=NONE PROJECT_READ=0")
        print("PASS_SCOPE_NESTED_SYMLINK_TOCTOU_REPRODUCED")
        return 0
    finally:
        foreign.unlink(missing_ok=True)
        evil.unlink(missing_ok=True)
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
