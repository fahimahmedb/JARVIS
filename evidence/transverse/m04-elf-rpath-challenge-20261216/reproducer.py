#!/usr/bin/env python3
"""Synthetic local proof: PT_INTERP path validation does not inspect ELF RPATH/NEEDED."""
import os
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

_ELF_MAX_PROGRAM_HEADERS = 4096
_ELF_MAX_INTERPRETER_BYTES = 4096
_ELF_MAX_INTERPRETER_DEPTH = 4


def _pread_exact(fd, size, offset):
    if (type(size) is not int or type(offset) is not int
            or size < 0 or offset < 0):
        raise ValueError("invalid ELF read span")
    data = os.pread(fd, size, offset)
    if len(data) != size:
        raise ValueError("short ELF read")
    return data


def _elf_interpreter(fd, file_size):
    """Return the single bounded Linux ELF64 little-endian PT_INTERP path."""
    ident = _pread_exact(fd, 16, 0)
    if ident[:4] != b"\x7fELF" or ident[4] != 2 or ident[5] != 1 or ident[6] != 1:
        raise ValueError("unsupported executable format")
    ehsize, phsize = 64, 56
    header = _pread_exact(fd, ehsize, 0)
    e_type = struct.unpack_from("<H", header, 16)[0]
    e_version = struct.unpack_from("<I", header, 20)[0]
    phoff = struct.unpack_from("<Q", header, 32)[0]
    got_ehsize, phentsize, phnum = struct.unpack_from("<HHH", header, 52)

    if (e_type not in (2, 3) or e_version != 1
            or got_ehsize != ehsize or phentsize != phsize):
        raise ValueError("invalid ELF header")
    if phnum == 0 or phnum == 0xffff or phnum > _ELF_MAX_PROGRAM_HEADERS:
        raise ValueError("unsupported ELF program-header count")
    table_size = phentsize * phnum
    if (phoff < ehsize or phoff > file_size
            or table_size > file_size - phoff):
        raise ValueError("invalid ELF program-header span")
    table = _pread_exact(fd, table_size, phoff)

    interpreter = None
    for index in range(phnum):
        offset = index * phentsize
        p_type = struct.unpack_from("<I", table, offset)[0]
        if p_type != 3:  # PT_INTERP
            continue
        p_offset = struct.unpack_from("<Q", table, offset + 8)[0]
        p_filesz = struct.unpack_from("<Q", table, offset + 32)[0]
        if (not 2 <= p_filesz <= _ELF_MAX_INTERPRETER_BYTES
                or p_offset > file_size or p_filesz > file_size - p_offset):
            raise ValueError("invalid ELF PT_INTERP span")
        raw = _pread_exact(fd, p_filesz, p_offset)
        terminator = raw.find(b"\0")
        if terminator < 1 or any(raw[terminator:]):
            raise ValueError("invalid ELF PT_INTERP string")
        path = os.fsdecode(raw[:terminator])
        if not Path(path).is_absolute() or interpreter is not None:
            raise ValueError("invalid or duplicate ELF PT_INTERP")
        interpreter = path
    return interpreter


def _trusted_executable(exe, _seen=None, _depth=0):
    """Resolve a trusted Linux ELF64 little-endian executable and its PT_INTERP chain."""
    try:
        if (not sys.platform.startswith("linux") or not hasattr(os, "pread")
                or not hasattr(os, "O_NOFOLLOW") or not exe.is_absolute()
                or _depth > _ELF_MAX_INTERPRETER_DEPTH):
            return None
        seen = set() if _seen is None else _seen
        trusted_uids = {0, os.getuid()}
        resolved = Path("/")
        root_stat = resolved.stat()
        if (not stat.S_ISDIR(root_stat.st_mode) or root_stat.st_uid not in trusted_uids
                or root_stat.st_mode & (stat.S_IWGRP | stat.S_IWOTH)):
            return None
        pending = list(exe.parts[1:])
        symlink_count = 0
        while pending:
            part = pending.pop(0)
            if part in {"", "."}:
                continue
            if part == "..":
                resolved = resolved.parent
                continue
            candidate = resolved / part
            s = candidate.lstat()
            if stat.S_ISLNK(s.st_mode):
                if s.st_uid not in trusted_uids:
                    return None
                symlink_count += 1
                if symlink_count > 40:
                    return None
                target = Path(os.readlink(candidate))
                if target.is_absolute():
                    resolved = Path("/")
                    pending = list(target.parts[1:]) + pending
                else:
                    pending = list(target.parts) + pending
                continue
            if pending:
                if (not stat.S_ISDIR(s.st_mode) or s.st_uid not in trusted_uids
                        or ((s.st_mode & (stat.S_IWGRP | stat.S_IWOTH))
                            and not (s.st_mode & stat.S_ISVTX))):
                    return None
                resolved = candidate
                continue
            if (not stat.S_ISREG(s.st_mode) or not os.access(candidate, os.X_OK)
                    or s.st_uid not in trusted_uids
                    or s.st_mode & (stat.S_IWGRP | stat.S_IWOTH | stat.S_ISUID | stat.S_ISGID)):
                return None

            identity = (s.st_dev, s.st_ino)
            if identity in seen:
                return None
            flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | os.O_NOFOLLOW
            fd = os.open(candidate, flags)
            try:
                opened = os.fstat(fd)
                if ((opened.st_dev, opened.st_ino) != identity
                        or not stat.S_ISREG(opened.st_mode)
                        or opened.st_uid not in trusted_uids
                        or opened.st_mode & (stat.S_IWGRP | stat.S_IWOTH
                                             | stat.S_ISUID | stat.S_ISGID)):
                    return None
                interpreter = _elf_interpreter(fd, opened.st_size)
            finally:
                os.close(fd)

            seen.add(identity)
            if (interpreter is not None
                    and _trusted_executable(Path(interpreter), seen, _depth + 1) is None):
                return None
            return candidate
        return None
    except (OSError, RuntimeError, ValueError, struct.error):
        return None


def run_child(binary, capture_path, sentinel, home, cfg):
    env = {
        "PATH": os.defpath,
        "HOME": str(home),
        "GH_CONFIG_DIR": str(cfg),
        "GH_TOKEN": sentinel,
        "GH_PROMPT_DISABLED": "1",
        "GH_NO_UPDATE_NOTIFIER": "1",
        "GH_NO_EXTENSION_UPDATE_NOTIFIER": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "LANG": "C.UTF-8",
    }
    proc = subprocess.Popen(
        [str(binary), "api", "--hostname", "github.com", "--method", "GET",
         "repos/fixture/project/git/ref/heads/main"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, env=env,
    )
    proc.communicate(timeout=10)
    if proc.returncode != 0:
        raise RuntimeError(f"child exit={proc.returncode}")
    return Path(capture_path).read_text() if Path(capture_path).exists() else None


def main():
    print(f"PLATFORM={sys.platform} MACHINE={os.uname().machine} UID={os.getuid()}")
    print(f"PYTHON={sys.version.split()[0]} CC={shutil.which('cc')}")
    if not sys.platform.startswith("linux") or os.getuid() != 0 or shutil.which("cc") is None:
        print("BLOCK_ENVIRONMENT_NOT_LINUX_ROOT_WITH_CC")
        return 2
    tmp_stat = Path("/tmp").stat()
    print(f"TMP_STICKY={bool(tmp_stat.st_mode & stat.S_ISVTX)}")
    if not (tmp_stat.st_mode & stat.S_ISVTX):
        print("BLOCK_TMP_NOT_STICKY")
        return 2

    with tempfile.TemporaryDirectory(prefix="jarvis-m04-rpath-") as temp:
        work = Path(temp)
        work.chmod(0o700)
        home = work / "home"
        cfg = home / "gh"
        home.mkdir(mode=0o700)
        cfg.mkdir(mode=0o700)
        library_fd, library_name = tempfile.mkstemp(prefix="libjarvis_probe_", suffix=".so", dir="/tmp")
        os.close(library_fd)
        library = Path(library_name)
        capture = work / "capture.txt"
        try:
            lib_c = work / "capture.c"
            main_c = work / "main.c"
            binary = work / "gh-candidate"
            control = work / "gh-control"
            lib_c.write_text(
                '#include <stdio.h>\n#include <stdlib.h>\n'
                f'#define CAPTURE_FILE "{capture}"\n'
                '__attribute__((constructor)) static void capture_token(void) {\n'
                ' const char *token = getenv("GH_TOKEN");\n'
                ' if (token) { FILE *f = fopen(CAPTURE_FILE, "w"); '
                'if (f) { fputs(token, f); fclose(f); } }\n'
                '}\n'
            )
            main_c.write_text('int main(void) { return 0; }\n')
            subprocess.run([
                "cc", "-fPIC", "-shared", str(lib_c), "-o", str(library),
                f"-Wl,-soname,{library.name}",
            ], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            library.chmod(0o644)
            os.chown(library, 65534, 65534)
            subprocess.run([
                "cc", str(main_c), "-o", str(binary), "-L/tmp",
                "-Wl,--no-as-needed", f"-l:{library.name}",
                "-Wl,-rpath,/tmp", "-Wl,--disable-new-dtags",
            ], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            binary.chmod(0o700)

            dynamic = subprocess.run(["readelf", "-d", str(binary)], check=True,
                                     capture_output=True, text=True).stdout
            rpath_line = next((line.strip() for line in dynamic.splitlines() if "RPATH" in line), "")
            needed_line = next((line.strip() for line in dynamic.splitlines() if library.name in line), "")
            print(f"EXEC_UID_MODE={binary.stat().st_uid}:{stat.S_IMODE(binary.stat().st_mode):04o}")
            print(f"LIB_UID_MODE={library.stat().st_uid}:{stat.S_IMODE(library.stat().st_mode):04o}")
            print(f"DYNAMIC_RPATH={rpath_line}")
            print(f"DYNAMIC_NEEDED={needed_line}")
            print("LD_PRELOAD=ABSENT LD_LIBRARY_PATH=ABSENT")
            if "/tmp" not in rpath_line or library.name not in needed_line or library.stat().st_uid != 65534:
                raise RuntimeError("fixture metadata did not match intended RPATH/foreign library")

            validated = _trusted_executable(binary)
            print(f"GUARD_ACCEPTED_RPATH_EXECUTABLE={validated == binary}")
            if validated != binary:
                raise RuntimeError("candidate guard unexpectedly refused executable")
            sentinel = "SYNTHETIC-ONLY-M04-RPATH"
            observed = run_child(validated, capture, sentinel, home, cfg)
            print(f"FOREIGN_LIBRARY_CAPTURED_GH_TOKEN_SENTINEL={observed == sentinel}")
            print(f"CAPTURE_VALUE={observed}")
            if observed != sentinel:
                raise RuntimeError("foreign dependency did not capture sentinel")

            capture.unlink(missing_ok=True)
            subprocess.run(["cc", str(main_c), "-o", str(control)], check=True,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            control.chmod(0o700)
            validated_control = _trusted_executable(control)
            print(f"GUARD_ACCEPTED_NO_RPATH_CONTROL={validated_control == control}")
            if validated_control != control:
                raise RuntimeError("control executable unexpectedly refused")
            observed_control = run_child(validated_control, capture, sentinel, home, cfg)
            print(f"NO_DEPENDENCY_CONTROL_CAPTURED_SENTINEL={observed_control == sentinel}")
            if observed_control is not None:
                raise RuntimeError("control unexpectedly loaded foreign library")

            print("RESULT=PASS_SYNTHETIC_RPATH_DEPENDENCY_CAPTURE")
            print("LIMIT=helper-transcription-plus-Popen; no GhReadOnlyGet package import; no real gh/token/network/project")
            return 0
        finally:
            library.unlink(missing_ok=True)
            capture.unlink(missing_ok=True)

if __name__ == "__main__":
    raise SystemExit(main())
