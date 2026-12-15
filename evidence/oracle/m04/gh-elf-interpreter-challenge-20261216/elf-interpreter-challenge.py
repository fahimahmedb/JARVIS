import os, stat, struct, subprocess, tempfile, sys
from pathlib import Path
SRC = "d264b858568b4c0dbaf33493d14448618c43ab6b"

def trusted_current(exe):  # faithful compact copy of PR93 path/shebang checks
    try:
        if not exe.is_absolute(): return None
        uids={0,os.getuid()}; cur=Path("/"); root=cur.stat()
        if not stat.S_ISDIR(root.st_mode) or root.st_uid not in uids or root.st_mode & (stat.S_IWGRP|stat.S_IWOTH): return None
        todo=list(exe.parts[1:]); links=0
        while todo:
            part=todo.pop(0)
            if part in ("", "."): continue
            if part=="..": cur=cur.parent; continue
            p=cur/part; s=p.lstat()
            if stat.S_ISLNK(s.st_mode):
                if s.st_uid not in uids: return None
                links+=1
                if links>40: return None
                t=Path(os.readlink(p))
                if t.is_absolute(): cur=Path("/"); todo=list(t.parts[1:])+todo
                else: todo=list(t.parts)+todo
                continue
            if todo:
                w=s.st_mode & (stat.S_IWGRP|stat.S_IWOTH); sticky=s.st_mode & stat.S_ISVTX
                if not stat.S_ISDIR(s.st_mode) or s.st_uid not in uids or (w and not sticky): return None
                cur=p; continue
            if not stat.S_ISREG(s.st_mode) or not os.access(p,os.X_OK) or s.st_uid not in uids or s.st_mode & (stat.S_IWGRP|stat.S_IWOTH|stat.S_ISUID|stat.S_ISGID): return None
            if p.open("rb").read(2)==b"#!": return None
            return p
        return None
    except (OSError,RuntimeError): return None

def elf_interp(p):
    b=p.read_bytes()
    if b[:6]!=b"\x7fELF\x02\x01": raise ValueError("requires ELF64 little-endian")
    off=struct.unpack_from("<Q",b,32)[0]; size=struct.unpack_from("<H",b,54)[0]; n=struct.unpack_from("<H",b,56)[0]
    found=[]
    if n>4096 or size<56 or off+size*n>len(b): raise ValueError("bad phdr table")
    for i in range(n):
        h=off+i*size
        if struct.unpack_from("<I",b,h)[0]==3:
            po=struct.unpack_from("<Q",b,h+8)[0]; sz=struct.unpack_from("<Q",b,h+32)[0]
            if not 2<=sz<=4096 or po+sz>len(b): raise ValueError("bad PT_INTERP span")
            raw=b[po:po+sz]; end=raw.find(b"\0")
            if end<1 or any(raw[end:]): raise ValueError("bad PT_INTERP string")
            path=os.fsdecode(raw[:end])
            if not Path(path).is_absolute(): raise ValueError("relative PT_INTERP")
            found.append(path)
    if len(found)>1: raise ValueError("multiple PT_INTERP")
    return found[0] if found else None

def proposed(exe,seen=None,depth=0):
    seen=set() if seen is None else set(seen)
    if depth>4: return None
    p=trusted_current(exe)
    if p is None or str(p) in seen: return None
    seen.add(str(p))
    try:
        interp=elf_interp(p)
        if interp and proposed(Path(interp),seen,depth+1) is None: return None
    except (OSError,ValueError,struct.error): return None
    return p

def patch_interp(binary,interp):
    b=bytearray(binary.read_bytes()); off=struct.unpack_from("<Q",b,32)[0]; size=struct.unpack_from("<H",b,54)[0]; n=struct.unpack_from("<H",b,56)[0]
    for i in range(n):
        h=off+i*size
        if struct.unpack_from("<I",b,h)[0]==3:
            po=struct.unpack_from("<Q",b,h+8)[0]; sz=struct.unpack_from("<Q",b,h+32)[0]; raw=os.fsencode(interp)+b"\0"
            assert len(raw)<=sz
            b[po:po+sz]=raw+b"\0"*(sz-len(raw)); binary.write_bytes(b); return sz
    raise AssertionError("PT_INTERP missing")

def main():
    assert os.getuid()==0 and Path("/tmp").stat().st_mode & stat.S_ISVTX
    print(f"ENV=CPython {sys.version.split()[0]} UID=0 SOURCE_BLOB={SRC}")
    assert trusted_current(Path("/usr/bin/true"))==Path("/usr/bin/true") and proposed(Path("/usr/bin/true"))==Path("/usr/bin/true")
    print("GREEN_CONTROL_NORMAL_DYNAMIC_ELF=ACCEPT")
    with tempfile.TemporaryDirectory() as d:
        s=Path(d)/"script"; s.write_text("#!/bin/sh\nexit 0\n"); s.chmod(0o700)
        assert trusted_current(s) is None and proposed(s) is None
    print("GREEN_CONTROL_SHEBANG=REFUSE")
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/"gh"; f.write_bytes(Path("/usr/bin/true").read_bytes()); f.chmod(0o755); os.chown(f,65534,65534)
        assert proposed(f) is None
    print("GREEN_CONTROL_FOREIGN_EXECUTABLE=REFUSE")
    pid=os.getpid(); loader=Path(f"/tmp/jld-{pid}"); capture=Path(f"/tmp/jcap-{pid}")
    template=Path(__file__).with_name("elf-interpreter-loader.S.in")
    with tempfile.TemporaryDirectory(prefix="m04-elf-") as d:
        target=Path(d)/"gh"; asm=Path(d)/"loader.S"
        try:
            asm.write_text(template.read_text().replace("__CAPTURE__",str(capture)))
            subprocess.run(["cc","-nostdlib","-static","-fno-pie","-no-pie","-Wl,-e,_start","-o",str(loader),str(asm)],check=True)
            os.chown(loader,65534,65534); loader.chmod(0o755)
            target.write_bytes(Path("/usr/bin/true").read_bytes()); target.chmod(0o700)
            slot=patch_interp(target,loader); assert elf_interp(target)==str(loader)
            assert loader.stat().st_uid==65534 and target.stat().st_uid==0
            red=trusted_current(target); assert red==target
            print(f"RED_CURRENT_GUARD=ACCEPT target_uid=0 target_mode=0700 PT_INTERP_uid=65534 path={loader} slot={slot}")
            run=subprocess.run([str(red)],env={"GH_TOKEN":"SYNTHETIC-ONLY-M04-ELF-INTERPRETER"},stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=5)
            assert run.returncode==0 and capture.read_text()=="SYNTHETIC-ONLY-M04-ELF-INTERPRETER"
            print("RED_KERNEL_EXEC=EXIT_0")
            print("RED_FOREIGN_PT_INTERP_RECEIVED_SYNTHETIC_GH_TOKEN=YES")
            assert proposed(target) is None
            print("GREEN_PROPOSED_GUARD_FOREIGN_PT_INTERP=REFUSE")
            print("RESULT=RED_REPRODUCED_PROPOSED_GUARD_GREEN")
        finally: capture.unlink(missing_ok=True); loader.unlink(missing_ok=True)
if __name__=="__main__": main()
