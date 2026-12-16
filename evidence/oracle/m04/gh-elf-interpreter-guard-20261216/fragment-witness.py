import tempfile
import subprocess
import os
import stat
import struct
import sys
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


def patch_interp(binary, interpreter):
    raw=bytearray(binary.read_bytes())
    if raw[4] != 2 or raw[5] != 1:
        raise ValueError("requires ELF64 little-endian")
    phoff=struct.unpack_from("<Q",raw,32)[0]
    phentsize,phnum=struct.unpack_from("<HH",raw,54)
    for i in range(phnum):
        h=phoff+i*phentsize
        if struct.unpack_from("<I",raw,h)[0]==3:
            po=struct.unpack_from("<Q",raw,h+8)[0]
            size=struct.unpack_from("<Q",raw,h+32)[0]
            value=os.fsencode(str(interpreter))+b"\0"
            if len(value)>size: raise ValueError("path too long")
            raw[po:po+size]=value+b"\0"*(size-len(value))
            binary.write_bytes(raw)
            return
    raise ValueError("PT_INTERP absent")

normal=Path("/usr/bin/true")
assert _trusted_executable(normal)==normal
print("PASS_NORMAL_DYNAMIC_ELF64_LE")
with tempfile.TemporaryDirectory(prefix="m04-elf-link-") as d:
    link=Path(d)/"gh-link"; link.symlink_to(normal)
    assert _trusted_executable(link)==normal.resolve()
    print("PASS_TRUSTED_SYMLINK_CANONICALIZED")
with tempfile.TemporaryDirectory(prefix="m04-elf-foreign-") as d:
    binary=Path(d)/"gh"
    fd,name=tempfile.mkstemp(prefix="m04i",dir="/tmp"); os.close(fd)
    loader=Path(name)
    try:
        binary.write_bytes(normal.read_bytes()); binary.chmod(0o700)
        loader.write_bytes(normal.read_bytes()); loader.chmod(0o755); os.chown(loader,65534,65534)
        patch_interp(binary,loader)
        assert _trusted_executable(binary) is None
        print("PASS_FOREIGN_PT_INTERP_REFUSED")
    finally: loader.unlink(missing_ok=True)
with tempfile.TemporaryDirectory(prefix="m04-elf-cycle-") as d:
    binary=Path("/tmp")/f"m04c{os.getpid()}"
    try:
        binary.write_bytes(normal.read_bytes()); binary.chmod(0o700)
        patch_interp(binary,binary)
        assert _trusted_executable(binary) is None
        print("PASS_PT_INTERP_CYCLE_REFUSED")
    finally: binary.unlink(missing_ok=True)
with tempfile.TemporaryDirectory(prefix="m04-elf-static-") as d:
    asm=Path(d)/"static.S"; binary=Path(d)/"static-gh"
    asm.write_text(".global _start\n.text\n_start:\n  mov $60, %rax\n  xor %rdi, %rdi\n  syscall\n")
    subprocess.run(["cc","-nostdlib","-static","-fno-pie","-no-pie","-Wl,-e,_start","-o",str(binary),str(asm)],check=True)
    binary.chmod(0o700)
    assert _trusted_executable(binary)==binary
    print("PASS_STATIC_ELF64_LE_WITHOUT_PT_INTERP")
with tempfile.TemporaryDirectory(prefix="m04-elf-malformed-") as d:
    bad=Path(d)/"bad"; bad.write_bytes(b"\x7fELF\x02\x01" ); bad.chmod(0o700)
    assert _trusted_executable(bad) is None
    print("PASS_TRUNCATED_ELF_REFUSED")
with tempfile.TemporaryDirectory(prefix="m04-elf-shebang-") as d:
    script=Path(d)/"script"; script.write_text("#!/bin/sh\nexit 0\n"); script.chmod(0o700)
    assert _trusted_executable(script) is None
    print("PASS_SHEBANG_REFUSED")
print("RESULT=7/7 PASS; Linux ELF64 LE helper fragment; no Popen/network/credential")
