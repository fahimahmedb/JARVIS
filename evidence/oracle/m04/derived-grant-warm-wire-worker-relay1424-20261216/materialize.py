import pathlib,hashlib,json,re,os
root=pathlib.Path.cwd()
assert root.name=="jarvis-m04-derived1424.mmyyoZbh" and root.stat().st_mode&0o777==0o700
def blob(x): return hashlib.sha1(f"blob {len(x)}\0".encode()+x).hexdigest()
for i in (1,2,3):
    for entry in json.loads((root/f"bundle{i}.json").read_text()):
        p=root/entry["name"]
        assert p.resolve().is_relative_to(root)
        data=entry["content"].encode()
        assert blob(data)==entry["sha"],(entry["name"],blob(data),entry["sha"])
        assert not p.exists()
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(data)
        print("INPUT",entry["name"],entry["sha"],len(data),flush=True)
def apply(patch,target):
    text=(root/patch).read_text()
    sections=re.split(r"(?m)(?=^--- )",text)
    section=[s for s in sections if s.splitlines() and s.splitlines()[0].endswith("/"+target)]
    assert len(section)==1,(patch,target)
    hunks=re.split(r"(?m)^@@ [^\n]*@@[^\n]*\n",section[0])[1:]
    assert hunks
    path=root/target
    data=path.read_text()
    for h in hunks:
        lines=h.splitlines(keepends=True)
        assert all(l[0] in " +-" for l in lines), (patch,target)
        old="".join(l[1:] for l in lines if l[0] in " -")
        new="".join(l[1:] for l in lines if l[0] in " +")
        assert data.count(old)==1,(patch,target,len(old),data.count(old))
        data=data.replace(old,new,1)
    path.write_text(data)
    print("APPLIED",patch,target,len(hunks),blob(path.read_bytes()),flush=True)
apply("p1.patch","jarvis/core.py")
assert blob((root/"jarvis/core.py").read_bytes())=="c6aae2733e9ed87d83a8399b0289ae9362a8f5b2"
apply("p3.patch","jarvis/supervisor.py")
assert blob((root/"jarvis/supervisor.py").read_bytes())=="463a3c73d102f26c35d958deac1e64f4b396d72e"
apply("p4.patch","jarvis/core.py")
assert blob((root/"jarvis/core.py").read_bytes())=="d15f2904097cacf778d1f7acc77739e145cb089e"
assert blob((root/"witness.py").read_bytes())=="2a05bec1d7b2bf49407baaf4704b333735846bb2"
(root/"tmp").mkdir(mode=0o700)
(root/"home").mkdir(mode=0o700)
print("MATERIALIZE_PASS",flush=True)
