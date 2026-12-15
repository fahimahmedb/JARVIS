import os, stat, struct, subprocess, tempfile, hashlib, sys
from pathlib import Path

SOURCE_BLOB = "d264b858568b4c0dbaf33493d14448618c43ab6b"

def trusted_current(exe):
    # Exact _trusted_executable from PR93 @ SOURCE_BLOB.
    try:
        if not exe.is_absolute(): return None
        trusted_uids = {0, os.getuid()}
        resolved = Path("/")
        root_stat = resolved.stat()
        if (not stat.S_ISDIR(root_stat.st_mode) or root_stat.st_uid not in trusted_uids
                or root_stat.st_mode & (stat.S_IWGRP | stat.S_IWOTH)): return None
        pending = list(exe.parts[1:]); symlink_count = 0
        while pending:
            part = pending.pop(0)
            if part in {"", "."}: continue
            if part == "..": resolved = resolved.parent; continue
            candidate = resolved / part
            s = candidate.lstat()
            if stat.S_ISLNK(s.st_mode):
                if s.st_uid not in trusted_uids: return None
                symlink_count += 1
                if symlink_count > 40: return None
                target = Path(os.readlink(candidate))
                if target.is_absolute():
                    resolved = Path("/"); pending = list(target.parts[1:]) + pending
                else: pending = list(target.parts) + pending
                continue
            if pending:
                if (not stat.S_ISDIR(s.st_mode) or s.st_uid not in trusted_uids
                        or ((s.st_mode & (stat.S_IWGRP | stat.S_IWOTH)) and not (s.st_mode & stat.S_ISVTX))): return None
                resolved = candidate; continue
            if (not stat.S_ISREG(s.st_mode) or not os.access(candidate, os.X_OK)
                    or s.st_uid not in trusted_uids
                    or s.st_mode & (stat.S_IWGRP | stat.S_IWOTH | stat.S_ISUID | stat.S_ISGID)): return None
            with candidate.open("rb") as stream:
                if stream.read(2) == b"#!": return None
            return candidate
        return None
    except (OSError, RuntimeError): return None


def elf_interpreter(path):
    data = path.read_bytes()
    if len(data) < 64 or data[:4] != b"\x7fELF": raise ValueError("not ELF")
    cls, enc = data[4], data[5]
    endian = {1: "<", 2: ">"}.get(enc)
    if endian is None: raise ValueError("unknown ELF byte order")
    if cls == 2:
        phoff = struct.unpack_from(endian+"Q", data, 32)[0]
        entsize = struct.unpack_from(endian+"H", data, 54)[0]
        count = struct.unpack_from(endian+"H", data, 56)[0]
        minimum = 56
    elif cls == 1:
        phoff = struct.unpack_from(endian+"I", data, 28)[0]
        entsize = struct.unpack_from(endian+"H", data, 42)[0]
        count = struct.unpack_from(endian+"H", data, 44)[0]
        minimum = 32
    else: raise ValueError("unknown ELF class")
    if count > 4096 or entsize < minimum or phoff + entsize*count > len(data):
        raise ValueError("invalid program-header table")
    for i in range(count):
        off = phoff + i*entsize
        if struct.unpack_from(endian+"I", data, off)[0] != 3: continue
        if cls == 2:
            p_offset = struct.unpack_from(endian+"Q", data, off+8)[0]
            p_filesz = struct.unpack_from(endian+"Q", data, off+32)[0]
        else:
            p_offset = struct.unpack-from(endian+"I", data, off+4)[0]
            p_filesz = struct.unpack_from(endian+"I", data, off+16)[0]
        if not 2 <= p_filesz <= 4096 or p_offset+p_filesz > len(data):
            raise ValueError("invalid PT_INTERP span")
        raw = data[p_offset:p_offset+p_filesz]
        terminator = raw.find(b"\0")
        if terminator < 1 or any(raw[terminator:]): raise ValueError("invalid PT_INTERP string")
        interp = os.fsdecode(raw[:terminator])
        if not Path(interp).is_absolute(): raise ValueError("non-absolute PT_INTERP")
        found.append(interp)
    if len(found) > 1: raise ValueError("multiple PT_INTERP entries")
    return found[0] if found else None


def trusted_proposed(exe, seen=None, depth=0):
    # Proposed minimal extension: apply the same path trust checks to PT_INTERP.
    if seen is None: seen = set()
    if depth > 4: return None
    candidate = trusted_current(exe)
    if candidate is None: return None
    key = str(candidate)
    if key in seen: return None
    seen = set(seen); seen.add(key)
    try:
        interp = elf_interpreter(candidate)
        if interp is not None and trusted_proposed(Path(interp), seen, depth+1) is None:
            return None
    except (OSError, ValueError, struct.error):
        return None
    return candidate


def patch_interp(binary, interpreter):
    data = bytearray(binary.read_bytes())
    phoff = struct.unpack_from("<Q", data, 32)[0]
    entsize = struct.unpack_from("<H", data, 54)[0]
    count = struct.unpack_from("<H", data, 56)[0]
    for i in range(count):
        off = phoff + i*entsize
        if struct.unpack_from("<I", data, off)[0] == 3:
            p_offset = struct.unpack-from("<Q", data, off+8)[0]
            p_filesz = struct.unpack_from("<Q", data, off+32)[0]
            raw = os.fsencode(interpreter)+b"\0"
            assert len(raw) <= p_filesz
            data[p_offset:p_offset+p_filesz] = raw+b"\0"*(p_filesz-len(raw))
            binary.write_bytes(data); return p_filesz
    raise AssertionError("PT_INTERP missing")


def main():
    assert os.getuid() == 0 and Path("/tmp").stat().st_mode & stat.S_ISVTX
    print(f"ENV=CPython {sys.version.split()[0]} UID={os.getuid()} SOURCE_BLOB={SOURCE_BLOB}")
    assert trusted_current(Path("/usr/bin/true")) == Path("/usr/bin/true")
    assert trusted_proposed(Path("/usr/bin/true")) == Path("/usr/bin/true")
    print("GREEN_CONTROL_NORMAL_DYNAMIC_ELF=ACCEPT")
    with tempfile.TemporaryDirectory(prefix="m04-elf-script-") as d:
        script=Path(d)/"gh-script"; script.write_text("#!/bin/sh\nexit 0\n"); script.chmod(0o700)
        assert trusted_current(script) is None and trusted_proposed(script) is None
    print("GREEN_CONTROL_SHEBANG=REFUSE")
    with tempfile.TemporaryDirectory(prefix="m04-elf-foreign-file-") as d:
        foreign=Path(d)/"gh"; foreign.write_bytes(Path("/usr/bin/true").read_bytes()); foreign.chmod(0o755); os.chown(foreign,65534,65534)
        assert trusted_proposed(foreign) is None
    print("GREEN_CONTROL_FOREIGN_EXECUTABLE=REFUSE")

    pid=os.getpid(); loader=Path(f"/tmp/jld-{pid}"); capture=Path(f"/tmp/jcap-{pid}")
    template=Path(__file__).with_name("elf-interpreter-loader.S.in")
    with tempfile.TemporaryDirectory(prefix="m04-elf-pr93-") as td:
        target=Path(td)/"gh-native"; source=Path(td)/"loader.S"
        try:
            source.write_text(template.read_text().replace("__CAPTURE__",str(capture)))
            subprocess.run(["cc","-nostdlib","-static","-fno-pie","-no-pie","-Wl,-e,_start","-o",str(loader),str(source)],check=True)
            os.chown(loader,65534,65534); loader.chmod(0o755)
            target.write_bytes(Path("/usr/bin/true").read_bytes()); target.chmod(0o700)
            slot=patch_interp(target,loader)
            assert elf_interpreter(target)==str(loader)
            assert loader.stat().st_uid==65534 and target.stat().st_uid==0
            red=trusted_current(target)
            assert red==target
            print(f"RED_CURRENT_GUARD=ACCEPT target_uid=0 target_mode=0700 PT_INTERP_uid=65534 path={loader} slot={slot}")
            run=subprocess.run([str(red)],env={"GH_TOKEN":"SYNTHETIC-ONLY-M04-ELF-INTERPRETER"},stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=5)
            assert run.returncode==0,(run.returncode,run.stderr)
            assert capture.read_text()=="SYNTHETIC-ONLY-M04-ELF-INTERPRETER"
            print("RED_KERNEL_EXEC=EXIT_0")
            print("RED_FOREIGN_PT_INTERP_RECEIVED_SYNTHETIC_GH_TOKEN=YES")
            green=trusted_proposed(target)
            assert green is None
            print("GREEN_PROPOSED_GUARD_FOREIGN_PT_INTERP=REFUSE")
            print("RESULT=RED_REPRODUCED_PROPOSED_GUARD_GREEN")
        finally:
            capture.unlink(imissing_ok=True); loader.unlink(imissing_ok=True)

if __name__ == "__main__": main()
