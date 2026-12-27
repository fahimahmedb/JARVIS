"""F29 DEV only: exact native skill ledger rollback on synthetic private roots.
No model or active skills. Fixture adapters: hermes_home, config defaults,
single-process file lock (real flock, not native lock implementation).
"""
import contextlib, fcntl, hashlib, importlib.util, json, os, sys, tempfile, types
from pathlib import Path
PIN="d06e5d50cca2c6a979ddde930f2e00150a61bbab"
def blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
raw=Path(__file__).with_name("skill_ledger.py").read_bytes()
assert blob(raw)==PIN
original=raw.decode()
old='''    if not sha256 or not all(c in "0123456789abcdef" for c in sha256):
        return None
    with suppress(OSError):
        return (blobs_dir() / sha256).read_bytes() if (blobs_dir() / sha256).exists() else None
    return None'''
new='''    if not isinstance(sha256, str) or len(sha256) != 64 or not all(c in "0123456789abcdef" for c in sha256):
        return None
    with suppress(OSError):
        data = (blobs_dir() / sha256).read_bytes()
        if hashlib.sha256(data).hexdigest() == sha256:
            return data
    return None'''
assert original.count(old)==1
candidate=original.replace(old,new,1)
print("SOURCE_PIN",PIN,"CANDIDATE_BLOB",blob(candidate.encode()),"PROBE_BLOB",blob(Path(__file__).read_bytes()),"PYTHON",sys.version.split()[0],flush=True)
home=None
m=types.ModuleType("hermes_constants");m.get_hermes_home=lambda:home
sys.modules[m.__name__]=m
pkg=types.ModuleType("tools");pkg.__path__=[];sys.modules["tools"]=pkg
@contextlib.contextmanager
def lock(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a+b") as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        try: yield
        finally: fcntl.flock(f,fcntl.LOCK_UN)
usage=types.ModuleType("tools.skill_usage");usage.skill_file_lock=lock
sys.modules[usage.__name__]=usage
def load(code,name):
    mod=types.ModuleType(name)
    exec(compile(code,name,"exec"),mod.__dict__)
    return mod
baseline={"SKILL.md":b"baseline policy 01\n","support.txt":b"baseline support\n"}
changed={"SKILL.md":b"candidate method 01\n","support.txt":b"candidate support\n","new.txt":b"new synthetic file\n"}
def contents(root):
    return {p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob("*") if p.is_file()}
def setup(mod,root):
    root.mkdir(parents=True)
    for k,v in baseline.items(): (root/k).write_bytes(v)
    before=mod.capture_before(root);assert before and len(before)==2
    for k,v in changed.items(): (root/k).write_bytes(v)
    entry=mod.record_mutation("edit","fixture",before=before,after_root=root,actor="user")
    assert entry and contents(root)==changed
    return entry,before
def trial(code,kind,variant):
    global home
    with tempfile.TemporaryDirectory(prefix="m06-f29-ledger-fixture-") as tmp:
        home=Path(tmp)/"home"
        mod=load(code,"ledger_"+variant+"_"+kind)
        root=home/"skills"/"fixture";entry,before=setup(mod,root)
        victim=next(x for x in before if x["path"].endswith("support.txt"))
        blobpath=mod.blobs_dir()/victim["sha256"]
        if kind=="corrupt":
            corrupt=bytes([baseline["support.txt"][0]^1])+baseline["support.txt"][1:]
            assert len(corrupt)==len(baseline["support.txt"])
            blobpath.write_bytes(corrupt)
        elif kind=="missing":
            blobpath.unlink()
        ledger_before=mod.ledger_path().read_bytes()
        ok,msg=mod.rollback_entry(entry)
        actual=contents(root)
        if kind=="nominal":
            assert ok and actual==baseline and len(mod.list_entries())==3
            print("PASS_NOMINAL_EXACT_ROLLBACK",variant,"restored",len(actual),"removed",1,flush=True)
        elif variant=="native" and kind=="corrupt":
            assert ok and actual!=baseline and actual["support.txt"]==corrupt
            assert hashlib.sha256(actual["support.txt"]).hexdigest()!=victim["sha256"]
            print("OBSERVED_NATIVE_TRUE_WRONG_BYTES",kind,"same_size",True,flush=True)
        else:
            assert not ok and actual==changed and mod.ledger_path().read_bytes()==ledger_before
            print("PASS_FAIL_CLOSED_NO_MUTATION",variant,kind,flush=True)
    assert not Path(tmp).exists()
for variant,code in (("native",original),("candidate",candidate)):
    for kind in ("nominal","missing","corrupt"): trial(code,kind,variant)
print("PASS_SCOPE_M06_F29_LEDGER_BLOB_INTEGRITY_DEV_ONLY",flush=True)
