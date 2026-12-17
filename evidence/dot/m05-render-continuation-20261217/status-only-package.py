"""
M05 status-only overlay rehearsal for R3, evidence only.
Read pinned files, inspect an archive member list, compute byte identities and
compile source into memory. No executing writers, test runners or renderer,
no artifacts emitted, no changes to privileges, quotas or protected locations.
Usage: python3 -ISB status-only-package.py writer.py builder.py overlay.patch
             status-only-proposal.patch.txt status-only-native-test.patch.txt
"""
import ast
import hashlib
import json
from pathlib import Path
import re
import sys

NAMES=("writer","builder","overlay","proposal","native_proposal")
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
    "proposal":"262b772a569f93200af7d250679a31d6da953aeb",
    "native_proposal":"ae0b2ae49c59fcd8df3a9dd69e49b01ee0e1b824"
}
for k in NAMES:assert blob(DATA[k])==SOURCE_PINS[k], "source pin: "+k
p={"previous_overlay":"0ec595fab46f95e6205326d84627664e40d3f987",
   "pending_existing_artifacts":{"preparer_embedded":"574174b52b381990187a7c6c4e500ccccd1e4399"},
   "unchanged_fixture":"979100eaf07db4b9183ea510e83e01c0e26cbf1e"}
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

selected_parts=parts(newov)
desktop="apps/desktop/src/app/shell/"

def apply_one(raw,section,path):
    lines=section.split("\n")
    assert lines.pop()==""
    header=re.fullmatch(r"index ([a-f0-9]{40})\.\.([a-f0-9]{40}) 100644",lines[1])
    assert lines[0]==f"a/{path} b/{path}" and header
    assert lines[2]==f"--- a/{path}" and lines[3]==f"+++ b/{path}"
    assert blob(raw)==header.group(1)
    prev=raw.split("\n");assert prev.pop()==""
    out=[];i=4;old_at=0
    while i<len(lines):
        h=re.fullmatch(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: .*)?",lines[i])
        assert h;i+=1
        old_start=int(h[1])-1;old_count=int(h[2] or "1")
        new_start=int(h[3])-1;new_count=int(h[4] or "1")
        assert old_at<=old_start
        out.extend(prev[old_at:old_start]);old_at=old_start
        assert len(out)==new_start
        old_used=new_used=0
        while i<len(lines) and not lines[i].startswith("@@ "):
            col=lines[i][0];line=lines[i][1:];i+=1
            assert col in (" ","+","-")
            if col!="+":assert line==prev[old_at];old_at+=1;old_used+=1
            if col!="-":out.append(line);new_used+=1
        assert (old_used,new_used)==(old_count,new_count)
    out.extend(prev[old_at:])
    after="\n".join(out)+"\n"
    assert blob(after)==header.group(2)
    return after

def added_section(path,raw):
    lines=raw.split("\n");assert lines.pop()==""
    return f"a/{path} b/{path}\nnew file mode 100644\nindex "+("0"*40)+f"..{blob(raw)}\n--- /dev/null\n+++ b/{path}\n@@ -0,0 +1,{len(lines)} @@\n"+"\n".join("+"+l for l in lines)+"\n"

nextparts=dict(selected_parts)
changes={}
# Apply the three additions to the known source files entirely in memory.
one_kind=("proposal","native_proposal")
for kind in one_kind:
    for s in re.split(r"^diff --git ",DATA[kind],flags=re.M)[1:]:
        m=re.fullmatch(r"a/([^ ]+) b/\1",s.split("\n",1)[0])
        assert m
        path=m[1]
        assert path in nextparts and path not in changes
        original=newfile(selected_parts[path])
        now=apply_one(original,s,path)
        assert original!=now
        changes[path]=(original,now)
        nextparts[path]=added_section(path,now)
        assert newfile(nextparts[path])==now
assert set(changes)=={desktop+n for n in ("m05-consultation-core.ts","m05-consultation-view.tsx","m05-consultation-view.test.tsx")}
assert sum(nextparts[k]==selected_parts[k] for k in nextparts)==6
next_overlay="".join("diff --git "+section for section in nextparts.values())
assert parts(next_overlay)==nextparts
newov=next_overlay
oldparts,newparts=parts(oldov),parts(newov)
assert tuple(oldparts)==tuple(newparts)
actual_changes={k for k in oldparts if oldparts[k]!=newparts[k]}
assert actual_changes==set(changes)|{desktop+"m05-consultation-summary.ts"}
expected_changes={k:(blob(newfile(oldparts[k])),blob(newfile(newparts[k]))) for k in actual_changes}
portable={}
for k,s in newparts.items():
    if "\nnew file mode " not in s:continue
    a,b=newfile(oldparts[k]),newfile(s)
    portable[k]={"old":ins(a,k),"next":ins(b,k)}
assert len(portable)==5
for k,pair in expected_changes.items():assert (portable[k]["old"]["git"],portable[k]["next"]["git"])==pair
assert portable[desktop+"m05-consultation-projection.fixture.json"]["next"]["git"]==p["unchanged_fixture"]
assert not newfile(newparts[desktop+"m05-consultation-projection.fixture.json"]).endswith("\n")
extra_bytes=sum(len(n.encode())-len(o.encode()) for o,n in changes.values())
delta=sum(x["next"]["bytes"]-x["old"]["bytes"] for x in portable.values())
assert delta==1239+extra_bytes
old_inventory=81679949
new_inventory=old_inventory+delta
assert new_inventory==81681188+extra_bytes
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


print(json.dumps({
  "scope":"calculated status-only source package; no permissions, build or native run",
  "python":sys.version.split()[0],
  "original":{k:ins(DATA[k],k) for k in NAMES},
  "source_parts":{"unchanged_since_R3_sections":6,"replaced_since_R3_sections":3,
                  "nextOverlay":ins(next_overlay,"next_overlay"),
                  "selected_postimages":{k:ins(n,k) for k,(o,n) in sorted(changes.items())}},
  "calculated_candidate":{k:ins(v,k) for k,v in compiled.items() if k.startswith("candidate")},
  "maps":{"stage_preparer_terminal_and_builder":len(newmap),"changed_since_historical":list(sorted(expected_changes)),
          "writer_lines":lines_changed(oldw,nextw),"builder_lines":lines_changed(oldb,nextb)},
  "inventory":{"files":6754,"prior_selected_calculated_bytes":81681188,"next_calculated_bytes":new_inventory,
               "delta_since_selected":extra_bytes,"observed":False},
  "compiled_syntax_only":sorted(compiled),
  "native_test_titles_checked":len(test_titles),
  "native_test_titles_unchanged":True,
  "native_test_run":False
},indent=2))
