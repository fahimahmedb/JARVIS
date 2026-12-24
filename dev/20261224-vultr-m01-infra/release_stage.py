#!/usr/bin/env python3
"""Candidate artifact staging only. No installation, services, network or activation.
Build inputs must be exact source pins supplied by the owning maintainers.
Verification and extraction use the SAME bounded immutable bytes.
"""
from pathlib import Path, PurePosixPath
import hashlib, io, json, os, re, stat, zipfile
MAX_TOTAL=64*1024*1024
MAX_FILES=300
MANIFEST="release-manifest.json"
MARKER=".VERIFIED-NOT-ACTIVATED"
class Block(RuntimeError): pass
def need(test,why):
    if not test: raise Block(why)
def digest(b): return hashlib.sha256(b).hexdigest()
def shaok(s): return type(s) is str and bool(re.fullmatch("[a-f0-9]{64}",s))
def canon(v): return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def parse(b):
    def pairs(xs):
        val={}
        for k,v in xs:
            need(k not in val,"DUPLICATE_JSON");val[k]=v
        return val
    return json.loads(b,object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(Block("NONFINITE")))
def name_ok(n):
    if type(n) is not str or len(n)>300 or n in (MANIFEST,MARKER): return False
    p=PurePosixPath(n)
    return bool(p.parts) and p.parts[0] not in (MANIFEST,MARKER) and len(p.parts)<=10 and not p.is_absolute() and p.as_posix()==n and all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,99}",x) and x not in (".","..") for x in p.parts)
def private_dir(p):
    p=Path(p)
    need(p.is_absolute() and p.resolve(strict=True)==p and p.is_dir() and p.stat().st_uid==os.getuid() and p.stat().st_mode&0o077==0,"PRIVATE_ROOT")
    return p
def read_fd(path,limit=MAX_TOTAL):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno()); need(stat.S_ISREG(st.st_mode) and st.st_size<=limit,"SOURCE_TYPE_SIZE")
        data=f.read(limit+1);need(len(data)<=limit and len(data)==st.st_size,"SOURCE_SIZE_CHANGED")
    return data
def write_new(path,b):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as w:
        w.write(b);w.flush();os.fsync(w.fileno())
def pinned_files(root,pins):
    root=private_dir(root)
    need(type(pins) is dict and 1<=len(pins)<=MAX_FILES and all(name_ok(n) and shaok(v) for n,v in pins.items()),"SOURCE_PINS_REQUIRED")
    out={};total=0
    for name,pin in sorted(pins.items()):
        p=root/name
        need(p.resolve(strict=True)==p,"SOURCE_LINK")
        b=read_fd(p);need(digest(b)==pin,"SOURCE_PIN_MISMATCH")
        total+=len(b);need(total<=MAX_TOTAL,"SOURCE_TOTAL")
        out[name]=b
    return out
def build(root,pins,archive):
    fs=pinned_files(root,pins)
    m={"schema":"jarvis.release.stage.v1","status":"CANDIDATE_NOT_ACTIVATED",
       "files":{n:{"sha256":digest(b),"bytes":len(b)} for n,b in fs.items()}}
    raw=canon(m); data=io.BytesIO()
    with zipfile.ZipFile(data,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted({**fs,MANIFEST:raw}.items()):
            i=zipfile.ZipInfo(n,date_time=(1980,1,1,0,0,0));i.create_system=3;i.external_attr=(stat.S_IFREG|0o600)<<16;i.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(i,b,compresslevel=9)
    b=data.getvalue();need(len(b)<=MAX_TOTAL,"ARCHIVE_TOTAL")
    p=Path(archive);private_dir(p.parent);write_new(p,b)
    return {"package_sha256":digest(b),"manifest_sha256":digest(raw),"files":len(fs),"status":"BUILT_CANDIDATE"}
def verified_bytes(archive,package_sha,manifest_sha):
    need(shaok(package_sha) and shaok(manifest_sha),"INDEPENDENT_PINS_REQUIRED")
    p=Path(archive);private_dir(p.parent)
    b=read_fd(p); need(digest(b)==package_sha,"PACKAGE_PIN_MISMATCH")
    with zipfile.ZipFile(io.BytesIO(b),"r") as z:
        inf=z.infolist();names=[i.filename for i in inf]
        need(2<=len(names)<=MAX_FILES+1 and len(names)==len(set(names)) and MANIFEST in names and all(name_ok(n) or n==MANIFEST for n in names),"ARCHIVE_FILESET")
        need(sum(i.file_size for i in inf)<=MAX_TOTAL and all(stat.S_ISREG(i.external_attr>>16) and stat.S_IMODE(i.external_attr>>16)==0o600 and i.file_size<=MAX_TOTAL and not i.flag_bits&1 for i in inf),"ARCHIVE_MODE_SIZE")
        raw=z.read(MANIFEST);need(digest(raw)==manifest_sha,"MANIFEST_PIN_MISMATCH")
        m=parse(raw);need(type(m) is dict and set(m)=={"schema","status","files"} and m["schema"]=="jarvis.release.stage.v1" and m["status"]=="CANDIDATE_NOT_ACTIVATED" and canon(m)==raw,"MANIFEST_SCHEMA")
        files=m["files"];need(type(files) is dict and set(files)==set(names)-{MANIFEST},"MANIFEST_FILESET")
        # Reject file/directory collisions before creating any output.
        need(all(not any(str(parent) in files for parent in PurePosixPath(n).parents if str(parent)!=".") for n in files),"PATH_COLLISION")
        fs={}
        for n,entry in files.items():
            need(type(entry) is dict and set(entry)=={"sha256","bytes"} and shaok(entry["sha256"]) and type(entry["bytes"]) is int and entry["bytes"]>=0,"MANIFEST_ENTRY")
            data=z.read(n);need(len(data)==entry["bytes"] and digest(data)==entry["sha256"],"MEMBER_PIN_MISMATCH")
            fs[n]=data
    return fs,raw
def verify(archive,package_sha,manifest_sha):
    fs,_=verified_bytes(archive,package_sha,manifest_sha)
    return {"status":"VERIFIED_CANDIDATE_NOT_ACTIVATED","files":len(fs),"bytes":sum(map(len,fs.values())),"package_sha256":package_sha,"manifest_sha256":manifest_sha}
def stage(archive,package_sha,manifest_sha,private_parent,name):
    fs,raw=verified_bytes(archive,package_sha,manifest_sha)
    root=private_dir(private_parent)
    need(name_ok(name) and "/" not in name,"DESTINATION_NAME")
    dest=root/name
    # Reserved fresh name. On interruption an incomplete directory is not an
    # admitted release because the final marker is absent. Never overwrite.
    dest.mkdir(mode=0o700,exist_ok=False)
    for n,b in sorted({**fs,MANIFEST:raw}.items()):
        path=dest/n
        path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        need(path.parent.resolve(strict=True)==path.parent and path.parent.is_relative_to(dest),"DEST_LINK")
        write_new(path,b)
    proof={"status":"STAGED_CANDIDATE_NOT_ACTIVATED","files":len(fs),"manifest_sha256":manifest_sha,"package_sha256":package_sha,"no_activation":True}
    # Sync the complete directory hierarchy first. Marker is written last.
    dirs={dest}
    for n in fs:
        dirs.update(p for p in (dest/n).parents if p.is_relative_to(dest))
    for d in sorted(dirs,key=lambda p:-len(p.parts)):
        fd=os.open(d,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try: os.fsync(fd)
        finally: os.close(fd)
    write_new(dest/MARKER,canon(proof))
    fd=os.open(dest,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try: os.fsync(fd)
    finally: os.close(fd)
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
    try: os.fsync(fd)
    finally: os.close(fd)
    return proof
