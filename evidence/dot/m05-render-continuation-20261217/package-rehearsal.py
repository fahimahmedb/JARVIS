"""
R3 source reconciliation rehearsal, evidence only.
Read pinned files, inspect an archive member list, compute byte identities and
compile source into memory. No executing writers, test runners or renderer,
no artifacts emitted, no changes to privileges, quotas or protected locations.
Usage: python3 -ISB package-rehearsal.py writer.py builder.py overlay.patch
                                     PIN_TRANSITION.json proof.tar.gz.b64
"""
import ast
import base64
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tarfile

NAMES=("writer","builder","overlay","transition","archive")
if "DATA" not in globals():
    assert len(sys.argv)==6
    DATA={key:Path(path).read_bytes().decode("utf-8")
          for key,path in zip(NAMES,sys.argv[1:],strict=True)}
assert set(DATA)==set(NAMES)
def blob(content):
    b=content.encode("utf-8")
    return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()
def sha(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()
def ins(source,name):
    return {"git":blob(source),"sha256":sha(source),"bytes":len(source.encode("utf-8"))}

SOURCE_PINS={
    "writer":"4d7f4fbf94e70cdee617ae8bd19c45c852b845a3",
    "builder":"aefe4821baa340620edb6049d60aef9b656832ce",
    "overlay":"59778c3d3cb49ac29ff8e44cc5d911c836a53ea0",
    "transition":"c17d21c70c4f0d8bcc43e723f642825c3f4241da",
    "archive":"e16178729e544076e2c2e190e1b207705a449c2a"
}
for k in NAMES:assert blob(DATA[k])==SOURCE_PINS[k], "source pin: "+k
p=json.loads(DATA["transition"])
assert p["prepared_overlay"]==SOURCE_PINS["overlay"]
assert p["pending_existing_artifacts"]["writer"]==SOURCE_PINS["writer"]
assert p["pending_existing_artifacts"]["builder"]==SOURCE_PINS["builder"]
oldw=DATA["writer"]
oldb=DATA["builder"]
newov=DATA["overlay"]
def top(source,name):
    matches=[n.value for n in ast.parse(source).body
              if isinstance(n,ast.Assign) and len(n.targets)==1
              and isinstance(n.targets[0],ast.Name) and n.targets[0].id==name]
    assert len(matches)==1,name
    return ast.literal_eval(matches[0])
f=top(oldw,"FIXTURES")
fp=top(oldw,"FIXTURE_PINS")
stage=top(oldw,"RUNNER")
assert f.keys()==fp.keys()
assert all(blob(v)==fp[k] for k,v in f.items())
ovname="m05-native-consultation-source-overlay.patch"
prepname="m05_prepare_source_only.py"
prep= f[prepname]
oldov=f[ovname]
assert top(prep,"OVERLAY_BLOB")==blob(oldov)==p["previous_overlay"]
assert blob(prep)==p["pending_existing_artifacts"]["preparer_embedded"]
slice_name="m05_source_slice.py"
assert top(prep,"SLICE_BLOB")==fp[slice_name]
assert top(f[slice_name],"COMMIT")=="750c82d8c6ea29fe0d431cd71d4baef86692eb64"
build_prefix='(root/"fixture/runner.py").write_text('
def match_line(s,prefix):
    lines=[line for line in s.split("\n") if line.startswith(prefix)]
    assert len(lines)==1,prefix
    return lines[0]
def read_build(s):
    l=match_line(s,build_prefix)
    assert l.endswith(")")
    v=json.loads(l[len(build_prefix):-1])
    assert type(v) is str
    return v
old_build=read_build(oldb)
for k in ("FIXTURES","FIXTURE_PINS","RUNNER"):
    l=match_line(oldw,k+" = ")
    assert json.dumps(top(oldw,k),ensure_ascii=False,separators=(",",":"))==l[len(k)+3:]
assert build_prefix+json.dumps(old_build,ensure_ascii=False,separators=(",",":"))+")"==match_line(oldb,build_prefix)
assert re.fullmatch(r"[a-f0-9]{40}",p["unchanged_core"])
def parts(raw):
    sections=re.split(r"^diff --git ",raw,flags=re.M)[1:]
    assert len(sections)==9 and raw.startswith("diff --git ")
    out={}
    for s in sections:
        head=s.split("\n",1)[0].split(" ")
        assert len(head)==2 and head[0].startswith("a/") and head[1].startswith("b/")
        k=head[0][2:]
        assert head[1][2:]==k and k not in out
        out[k]=s
    return out
def newfile(section):
    lines=section.split("\n")
    assert lines[1]=="new file mode 100644"
    match=re.fullmatch(r"index 0{40}\.\.([a-f0-9]{40})",lines[2])
    assert match and lines[3]=="--- /dev/null"
    assert re.fullmatch(r"@@ -0,0 \+1,([0-9]+) @@",lines[5])
    assert lines.pop()==""
    final_lf=(lines[-1]!=r"\ No newline at end of file")
    if not final_lf:lines.pop()
    additions=lines[6:]
    assert len(additions)==int(lines[5].split(",")[-1].split()[0])
    assert all(l.startswith("+") for l in additions)
    content="\n".join(l[1:] for l in additions)+("\n" if final_lf else "")
    assert blob(content)==match.group(1)
    return content
oldparts,newparts=parts(oldov),parts(newov)
assert tuple(oldparts)==tuple(newparts)
desktop="apps/desktop/src/app/shell/"
expected_changes={desktop+r["file"]:(r["old"],r["next"]) for r in p["source_postimages"]}
assert len(expected_changes)==3
actual_changes={k for k in oldparts if oldparts[k]!=newparts[k]}
assert actual_changes==expected_changes.keys()
portable={}
for k,s in newparts.items():
    if "\nnew file mode " not in s:continue
    a,b=newfile(oldparts[k]),newfile(s)
    portable[k]={"old":ins(a,k),"next":ins(b,k)}
assert len(portable)==5
for k,pair in expected_changes.items():assert (portable[k]["old"]["git"],portable[k]["next"]["git"])==pair
assert portable[desktop+"m05-consultation-core.ts"]["next"]["git"]==p["unchanged_core"]
assert portable[desktop+"m05-consultation-projection.fixture.json"]["next"]["git"]==p["unchanged_fixture"]
assert not newfile(newparts[desktop+"m05-consultation-projection.fixture.json"]).endswith("\n")
delta=sum(x["next"]["bytes"]-x["old"]["bytes"] for x in portable.values())
assert delta==p["expected_source_delta_bytes"]==1239
old_inventory=81679949
expected_inventory=p["expected_inventory_from_prior_calculation"]
new_inventory=old_inventory+delta
assert expected_inventory=={"files":6754,"bytes":new_inventory,"observed":False}
def one(s,a,b):
    assert s.count(a)==1 and b not in s,(a[:50],b[:50])
    new=s.replace(a,b)
    assert new.count(b)==1 and new.replace(b,a)==s
    return new
def versions(s):
    for a,b in expected_changes.values():s=one(s,a,b)
    return s
newprep=versions(prep)
newprep=one(newprep,blob(oldov),blob(newov))
newprep=one(newprep,f"actual!=(6754,{old_inventory})",f"actual!=(6754,{new_inventory})")
assert top(newprep,"OVERLAY_BLOB")==blob(newov)
next_f={**f,prepname:newprep,ovname:newov}
next_fp={**fp,prepname:blob(newprep),ovname:blob(newov)}
assert all(blob(v)==next_fp[k] for k,v in next_f.items())
next_stage=one(stage,f"room({old_inventory}+16*1024*1024)",f"room({new_inventory}+16*1024*1024)")
next_build=versions(old_build)
nextb=one(oldb,match_line(oldb,build_prefix),
          build_prefix+json.dumps(next_build,ensure_ascii=False,separators=(",",":"))+")")
assert read_build(nextb)==next_build
nextw=oldw
for k,v in (("FIXTURE_PINS",next_fp),("FIXTURES",next_f),("RUNNER",next_stage)):
    line=match_line(oldw,k+" = ")
    new_line=k+" = "+json.dumps(v,ensure_ascii=False,separators=(",",":"))
    nextw=one(nextw,line,new_line)
terminal_header=" for rel,expected in "
line=match_line(oldw,terminal_header)
nextw=one(nextw,line,versions(line))
assert top(nextw,"FIXTURE_PINS")==next_fp
assert top(nextw,"FIXTURES")==next_f
assert top(nextw,"RUNNER")==next_stage
def terminal_map(src):
    l=match_line(src,terminal_header)
    assert l.endswith(".items():")
    return json.loads(l[len(terminal_header):-len(".items():")])
def final_map(preparer):return {key:pair[1] for key,pair in top(preparer,"PINS").items()}
oldmap,newmap=final_map(prep),final_map(newprep)
assert len(oldmap)==len(newmap)==16
assert oldmap==terminal_map(oldw)==top(old_build,"pins")
assert newmap==terminal_map(nextw)==top(next_build,"pins")
assert {k for k in oldmap if oldmap[k]!=newmap[k]}==expected_changes.keys()
for k,x in portable.items():
    assert newmap[k]==x["next"]["git"]
def lines_changed(a,b):
    return [i for i,(l,r) in enumerate(zip(a.split("\n"),b.split("\n"),strict=True),1) if l!=r]
assert lines_changed(oldw,nextw)==[165,166,167,298]
assert lines_changed(oldb,nextb)==[303]
assert top(oldw,"STAGE_BODY_EXPECTED")==top(nextw,"STAGE_BODY_EXPECTED")
assert top(oldb,"STAGE_BODY_EXPECTED")==top(nextb,"STAGE_BODY_EXPECTED")
for k in ("INGRESS_CAP","ROOT_FLOOR","MEM_FLOOR_KIB","TMPFS_CAP"):
    def constants(src,key):
        return [ast.dump(n.value,include_attributes=False) for n in ast.parse(src).body
                if isinstance(n,ast.Assign) and len(n.targets)==1
                and isinstance(n.targets[0],ast.Name) and n.targets[0].id==key]
    assert constants(oldw,k) and constants(oldw,k)==constants(nextw,k)
    assert constants(oldb,k) and constants(oldb,k)==constants(nextb,k)
old_titles=top(old_build,"DOM_TITLES")
view_test= newfile(newparts[desktop+"m05-consultation-view.test.tsx"])
test_titles=re.findall(r"^  it\('([^']+)',",view_test,re.M)
assert len(test_titles)==11 and len(set(test_titles))==11
assert set(test_titles)==old_titles==top(next_build,"DOM_TITLES")
assert not re.search(r"\.skip\(|\.todo\(|\.only\(",view_test)
compiled={
  "original_writer":oldw,"original_builder":oldb,"candidate_writer":nextw,
  "candidate_builder":nextb,"candidate_preparer":newprep,"candidate_stage_runner":next_stage,
  "candidate_build_runner":next_build,"unchanged_source_slice":f[slice_name],
  "unchanged_archive_budget":f["m05_archive_budget.py"]
}
for name,source in compiled.items():compile(source,name,"exec",dont_inherit=True,optimize=0)

encoded=DATA["archive"].encode()
gz=base64.b64decode(b"".join(encoded.split()),validate=True)
with gzip.GzipFile(fileobj=io.BytesIO(gz),mode="rb") as file:
    tar_bytes=file.read(4*1024*1024+1)
assert len(tar_bytes)<=4*1024*1024
with tarfile.open(fileobj=io.BytesIO(tar_bytes),mode="r:") as tar:
    entries=tar.getmembers()
    assert len(entries)==16 and all(m.isreg() for m in entries)
    names=[m.name for m in entries]
    assert len(set(names))==len(names)
    assert not any(n=="index.html" or n.startswith(("assets/","dist/")) or n.endswith((".js",".css")) for n in names)
    manifest=json.load(tar.extractfile("renderer-manifest.json"))
    received=tar.extractfile("hermes-build.json").read()
    assert len(received)==302
    native_build_receipt_sha256=hashlib.sha256(received).hexdigest()
    receipt_keys=sorted(json.loads(received))
    index_keys=sorted(manifest) if type(manifest) is dict else []
    assert type(manifest) in (dict,list)
    if type(manifest) is list:assert len(manifest)==1218
    elif type(manifest.get("files")) is list:assert len(manifest["files"])==1218

print(json.dumps({
  "scope":"calculated source handoff only; no staging, build, renderer or native authority",
  "python":sys.version.split()[0],
  "original":{k:ins(DATA[k],k) for k in NAMES},
  "source_parts":{"unchanged_sections":6,"replaced_sections":3,"files_new_in_overlay":portable},
  "calculated_candidate":{k:ins(v,k) for k,v in compiled.items() if k.startswith("candidate")},
  "maps":{"stage_preparer_terminal_and_builder":len(newmap),"changed":list(sorted(expected_changes)),
          "writer_lines":lines_changed(oldw,nextw),"builder_lines":lines_changed(oldb,nextb)},
  "inventory":{"files":6754,"prior_calculated_bytes":old_inventory,"next_calculated_bytes":new_inventory,
               "delta":delta,"observed":False},
  "compiled_syntax_only":sorted(compiled),
  "native_test_titles_checked":len(test_titles),
  "native_test_run":False,
  "historical_archive":{"entries":names,"bytes_gzip":len(gz),"gzip_sha256":hashlib.sha256(gz).hexdigest(),
                        "receipt_sha256":native_build_receipt_sha256,"receipt_keys":receipt_keys,
                        "manifest_keys":index_keys,"renderer_payload_present":False}
},indent=2))
