"""M05 DEV: accept and seal the exact successful renderer output in private tmpfs.
No build, network, model, service or persistent installation.
Reuses native outputIntact verdict, independently recomputes its tree hash and
binds the receipt to the accepted build terminal. Never trusts a child marker alone.
"""
import os, pathlib, stat, hashlib, json, shutil, subprocess
P=pathlib.Path
S=P("/dev/shm/jarvis-m05-build-p67n69_e/m05-build-20261214-p67n69_e")
SOURCE="d45c3949b9a82eb16874ce0d334c06dc779b94a5d99c6e15f5b70aa8a72aeda4"
OUTPUT="7c0eca779497916ed7a0aa099cb8a8349abbfdf1c6abdd218b40671ade56dcc9"
RECEIPT="36dafffd61b2477137f4425aee8d727887f44e414784be7e1295b4e2f1f5f092"
LOG="28ffccc5bf32fa2d690ca6661a7a6b229fa2f2dc9968a4dc17e2e9260f73cdc2"
CAP=1879048192
FLOOR=24156209421
assert os.geteuid()==0
os.umask(0o077)
def require(cond,msg):
    if not cond: raise RuntimeError(msg)
def read(p,limit,uid=None):
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        require(stat.S_ISREG(st.st_mode) and st.st_size<=limit and (uid is None or st.st_uid==uid),"BLOCK_READ_TYPE")
        b=f.read(limit+1)
        require(len(b)==st.st_size,"BLOCK_READ_SIZE")
        return b
def sha(b): return hashlib.sha256(b).hexdigest()
def quiet():
    p=subprocess.run(["/usr/bin/ps","-u","994","-o","pid="],capture_output=True,text=True,timeout=5)
    require(p.returncode in (0,1) and not p.stdout.strip() and not p.stderr.strip(),"BLOCK_UID_ACTIVE")
    u=subprocess.check_output(["/usr/bin/systemctl","list-units","--type=service","--state=active,activating,deactivating","--plain","--no-legend","jarvis*.service","--no-pager"],text=True,timeout=5)
    require(not u.strip(),"BLOCK_UNIT_ACTIVE")
def resources(extra=0):
    t=os.statvfs("/dev/shm");r=os.statvfs("/")
    used=(t.f_blocks-t.f_bfree)*t.f_frsize
    mem=int(next(x.split()[1] for x in P("/proc/meminfo").read_text().splitlines() if x.startswith("MemAvailable:")))
    require(used+extra<=CAP and t.f_bavail*t.f_frsize>=extra and r.f_bavail*r.f_frsize>=FLOOR and mem>=4500000,"BLOCK_RESOURCE_RESERVE")
    return (used,t.f_bavail*t.f_frsize,r.f_bavail*r.f_frsize,mem)
def owner_dir(p,uid,gid,mode):
    st=p.lstat()
    require(p.resolve()==p and stat.S_ISDIR(st.st_mode) and (st.st_uid,st.st_gid,stat.S_IMODE(st.st_mode))==(uid,gid,mode),"BLOCK_PRIVATE_DIR")
owner_dir(S.parent,0,0,0o700);owner_dir(S,994,987,0o700)
require(S.parent.parent==P("/dev/shm"),"BLOCK_SCRATCH")
quiet();before=resources()
stage=json.loads(read(S.parent/"stage.accepted.json",4096,0))
require(stage["sourceHash"]==SOURCE and P("/proc/sys/kernel/random/boot_id").read_text().strip().replace("-","")==stage["boot"],"BLOCK_STAGE_ID")
for phase in ("deps","build"):
    require(read(S.parent/(S.name+"."+phase+".accepted"),128,0)==(phase+"\n"+SOURCE+"\n").encode(),"BLOCK_PHASE_ACCEPTANCE")
require(read(S/"BUILD_PASS",128,994)==b"PASS_M05_NATIVE_RENDERER_BUILD\n","BLOCK_BUILD_MARKER")
require(read(S/"sourceHash.txt",66,994)==(SOURCE+"\n").encode(),"BLOCK_SOURCE_HASH")
log=read(S/"jarvis-m05-build-86v0qio4.log",4*1024*1024)
require(sha(log)==LOG,"BLOCK_BUILD_LOG_ID")
lines=log.decode().splitlines()
for line in ("SOURCE_HASH_BEFORE "+SOURCE,"RECEIPT_SHA256 "+RECEIPT,"PASS_NATIVE_OUTPUT_INTACT","PASS_M05_NATIVE_RENDERER_BUILD"):
    require(lines.count(line)==1,"BLOCK_NATIVE_BUILD_PROOF")
out=S/"src/apps/desktop/dist-webapp"
require(out.resolve()==out and stat.S_ISDIR(out.lstat().st_mode),"BLOCK_OUTPUT_ROOT")
raw=read(out/"hermes-build.json",65536)
require(sha(raw)==RECEIPT,"BLOCK_RECEIPT_ID")
receipt=json.loads(raw)
require(receipt["schema"]==1 and receipt["product"]=="webapp" and receipt["arch"]=="arm64" and receipt["platform"]=="linux" and receipt["node"]=="26.12.1" and receipt["inputs"]["sourceHash"]==SOURCE and receipt["outputHash"]==OUTPUT,"BLOCK_RECEIPT_SCHEMA")
require((out/"index.html").is_file() and not os.path.lexists(out/".hermes-stale"),"BLOCK_STALE_OR_INDEX")
def tree(root):
    h=hashlib.sha256();manifest=[];total=0
    def visit(p,rel,hashed):
        nonlocal total
        require(rel.isascii() and "\\" not in rel,"BLOCK_PATH_ENCODING")
        st=p.lstat()
        name=p.name
        enabled=hashed and not(name in (".DS_Store",".localized","Thumbs.db","Desktop.ini") or name.startswith("._") or rel in ("hermes-build.json",".hermes-product",".hermes-stale"))
        if stat.S_ISDIR(st.st_mode):
            if enabled:h.update(rel.encode()+b"\0directory\0")
            for child in sorted(p.iterdir(),key=lambda x:x.name):visit(child,rel+"/"+child.name,enabled)
        elif stat.S_ISREG(st.st_mode):
            b=read(p,64*1024*1024)
            total+=len(b)
            require(total<=100*1024*1024,"BLOCK_ARTIFACT_TOTAL")
            manifest.append({"path":rel,"bytes":len(b),"sha256":sha(b)})
            if enabled:
                h.update(rel.encode()+b"\0")
                h.update(b"file" if "node_modules" in rel.split("/") or rel.startswith("native/") else b)
                h.update(b"\0")
        else: raise RuntimeError("BLOCK_NONREGULAR_TREE")
    for p in sorted(root.iterdir(),key=lambda x:x.name):visit(p,p.name,True)
    return h.hexdigest(),manifest,total
digest,entries,total=tree(out)
require(digest==OUTPUT and len(entries)==1225 and total==52797839,"BLOCK_NATIVE_OUTPUT_TREE")
print("PASS_INDEPENDENT_OUTPUT_HASH",digest,"FILES",len(entries),"BYTES",total,flush=True)
sealed=S.parent/"m05-renderer-7c0eca779497"
require(not os.path.lexists(sealed) and not os.path.lexists(S/"ARTIFACT_PASS"),"BLOCK_PREEXISTING_SEAL")
resources(96*1024*1024)
created=False;accepted=False
try:
    sealed.mkdir(mode=0o700);created=True
    dst=sealed/"dist-webapp";dst.mkdir(mode=0o700)
    proof=sealed/"proof";proof.mkdir(mode=0o700)
    for x in entries:
        a=out/x["path"];b=dst/x["path"]
        b.parent.mkdir(parents=True,exist_ok=True)
        data=read(a,64*1024*1024)
        require(len(data)==x["bytes"] and sha(data)==x["sha256"],"BLOCK_COPY_DRIFT")
        with b.open("xb") as f:f.write(data)
    for a in sorted(out.rglob("*")):
        if stat.S_ISDIR(a.lstat().st_mode):(dst/a.relative_to(out)).mkdir(parents=True,exist_ok=True)
    again,copy_entries,copy_total=tree(dst)
    require(again==OUTPUT and copy_entries==entries and copy_total==total,"BLOCK_SEALED_TREE")
    manifest=(json.dumps(entries,sort_keys=True,separators=(",",":"))+"\n").encode()
    (proof/"renderer-manifest.json").write_bytes(manifest)
    seal={"sourceHash":SOURCE,"outputHash":OUTPUT,"receiptSha256":RECEIPT,"manifestSha256":sha(manifest),"files":len(entries),"bytes":total,"build_log_sha256":LOG,"scope":"DEV_NATIVE_RENDERER_ONLY"}
    sealraw=(json.dumps(seal,sort_keys=True,separators=(",",":"))+"\n").encode()
    (proof/"seal.json").write_bytes(sealraw)
    for a in sealed.rglob("*"):
        st=a.lstat()
        require(stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode),"BLOCK_SEAL_TYPE")
        os.chown(a,0,987,follow_symlinks=False);a.chmod(0o550 if stat.S_ISDIR(st.st_mode) else 0o440)
    os.chown(sealed,0,987);sealed.chmod(0o550)
    require(tree(dst)==(digest,entries,total),"BLOCK_AFTER_SEAL")
    quiet();after=resources()
    fd=os.open(S/"ARTIFACT_PASS",os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o440)
    with os.fdopen(fd,"wb") as f:
        os.fchown(f.fileno(),0,987);os.fchmod(f.fileno(),0o440);f.write(b"PASS_M05_NATIVE_RENDERER_ARTIFACT\n")
    accepted=True
    print("PASS_M05_NATIVE_RENDERER_ARTIFACT",str(sealed),json.dumps(seal,sort_keys=True),"SEAL_SHA256",sha(sealraw),"RESOURCE_BEFORE",before,"RESOURCE_AFTER",after,flush=True)
finally:
    if created and not accepted:
        # Only the new private copy; never erase the accepted build scratch.
        require(not os.path.lexists(S/"ARTIFACT_PASS"),"BLOCK_SEAL_CLEANUP_MARKER")
        shutil.rmtree(sealed)
        print("PASS_OWN_FAILED_SEAL_CLEANUP",flush=True)
