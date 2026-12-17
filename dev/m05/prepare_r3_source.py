"""M05 · Reconcile the current R3 source proposal, in memory only.

Documentary preflight: validate pinned sources and diffs, inventory arithmetic,
the three expected maps and native test gates. Compile Python syntax only.
No writer, builder, installer, native test, renderer or host is executed.
Usage: python3 -ISB prepare_r3_source.py writer builder overlay status_only
                                      combined_native_tests refresh review_block
"""
import ast
import hashlib
import json
from pathlib import Path
import re
import sys

NAMES=("writer","builder","overlay","proposal","native_proposal","refresh","blocked")
if not __debug__:
    sys.exit("Run this composition without -O")
if "DATA" not in globals():
    assert len(sys.argv)==len(NAMES)+1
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
    "native_proposal":"90caf223a89f304e859404744a14f9ead415cbbe",
    "refresh":"b007afca1fc19eff5fd39432de5dd0b5b436736e",
    "blocked":"c8f4726601338dd93a19ae10e0ed767a6bc84e34"
}
SOURCE_SHA256={
  "writer": "223bdad74c596aa2b995b6ac4cf951141c8bcdec3d4d1da5b8a3133ed0c95e3b",
  "builder": "6a55da88c04470f4de377cd314fd3c3e8880ab5a95341403ce5826227a2df106",
  "overlay": "60a1e5b127a5ea461946bd933060868a1225e2b1cec7993b5a00cdae245518c1",
  "proposal": "f4e98ff0979b9add7f36a19db1ef82a03b55b704650a3f20722425f19bc8fdfe",
  "native_proposal": "0c573821cd735dc7ed9f6912f320e04e9cd1760cb19c139fdc9af7c75ea9ecdb",
  "refresh": "57bf676771adbd01128b45270fdca00c4bf2a3148fa5a7af2fb820b36b805551",
  "blocked": "7eda59231fbdb8c90cff02d2980da6a1a509266279a134a9df7f19380a7991f4"
}
for k in NAMES:
    assert blob(DATA[k])==SOURCE_PINS[k] and sha(DATA[k])==SOURCE_SHA256[k], "source pin: "+k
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
applied=[]
def stages(kind):
    raw=DATA[kind]
    assert raw.startswith("diff --git ")
    seen=set()
    for section in re.split(r"^diff --git ",raw,flags=re.M)[1:]:
        head=section.split("\n",1)[0].split(" ")
        assert len(head)==2 and head[0].startswith("a/") and head[1].startswith("b/")
        path=head[0][2:]
        assert head[1][2:]==path and path not in seen and path in nextparts
        seen.add(path)
        yield path,section
def transition(path,section):
    original=newfile(selected_parts[path])
    before=newfile(nextparts[path])
    after=apply_one(before,section,path)
    assert before!=after
    changes[path]=(original,after)
    nextparts[path]=added_section(path,after)
    assert newfile(nextparts[path])==after
    applied.append((path,blob(before),blob(after)))
test_path=desktop+"m05-consultation-view.test.tsx"
for kind in ("proposal","refresh","blocked","native_proposal"):
    for path,section in stages(kind):
        if kind=="refresh" and path==test_path:
            # Its title/assertion change is already included in the superset.
            assert blob(apply_one(newfile(selected_parts[path]),section,path))=="45ded22c7ba976ec5c71baa2beb79953a78dc144"
            continue
        transition(path,section)
assert set(changes)=={desktop+n for n in ("m05-consultation-core.ts","m05-consultation-summary.ts",
                                         "m05-consultation-view.tsx","m05-consultation-view.test.tsx")}
assert sum(nextparts[k]==selected_parts[k] for k in nextparts)==5
assert {k[len(desktop):]:blob(v[1]) for k,v in changes.items()}=={
    "m05-consultation-core.ts":"054b9f76a44b96111cc266dd086c8147d6adfd72",
    "m05-consultation-summary.ts":"762346a31754d5ec3eea62209a8bb2a4055f6cdb",
    "m05-consultation-view.tsx":"b68b7748c5675ab4ab2acecb3cb18251a8be4f3f",
    "m05-consultation-view.test.tsx":"3ca9eae9b88788ac90a3fad9425aa790b433978a"
}
next_overlay="".join("diff --git "+section for section in nextparts.values())
assert parts(next_overlay)==nextparts
newov=next_overlay
oldparts,newparts=parts(oldov),parts(newov)
assert tuple(oldparts)==tuple(newparts)
actual_changes={k for k in oldparts if oldparts[k]!=newparts[k]}
assert actual_changes==set(changes)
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
old_title="preserves disclosure preference only for a continuous successful read of the same proof"
new_title="uses a fresh raw-detail gesture after re-reading identical bytes"
next_build=one(versions(old_build),old_title,new_title)
assert not new_title in old_build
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
assert old_title in old_titles and new_title not in old_titles
assert set(test_titles)==(old_titles-{old_title})|{new_title}==top(next_build,"DOM_TITLES")
assert not re.search(r"\.skip\(|\.todo\(|\.only\(",view_test)
def report_gate_checks(source, titles):
    """Run only the isolated, restricted pure predicate on synthetic reports."""
    tree=ast.parse(source)
    chosen=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="dom_report_ok"]
    assert len(chosen)==1 and not chosen[0].decorator_list
    fn=chosen[0]
    assert {n.attr for n in ast.walk(fn) if isinstance(n,ast.Attribute)}=={"get"}
    assert not any(isinstance(n,(ast.Import,ast.ImportFrom,ast.With,ast.Delete,ast.Global,ast.Nonlocal))
                   for n in ast.walk(fn))
    allowed={t.__name__:t for t in (dict,list,int,str,type,isinstance,len,all)}
    scope={"__builtins__":allowed,"DOM_TITLES":set(titles)}
    snippet=ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[]))
    exec(compile(snippet,"isolated_native_report_predicate","exec"),scope)
    accept=scope["dom_report_ok"]
    test_file="synthetic/native-r3.test.tsx"
    def base():
        return dict(success=True,numTotalTests=len(titles),numPassedTests=len(titles),
                    numFailedTests=0,numPendingTests=0,numTodoTests=0,
                    testResults=[dict(name=test_file,status="passed",
                        assertionResults=[dict(status="passed",title=t) for t in sorted(titles)])])
    assert accept(base(),test_file)
    mutations={
     "historical_open_preference":lambda r:r["testResults"][0]["assertionResults"][
        sorted(titles).index(new_title)].update(title=old_title),
     "one_test_skipped":lambda r:r.update(numPendingTests=1,numPassedTests=len(titles)-1),
     "half_bank":lambda r:r.update(numTotalTests=6,numPassedTests=6),
     "duplicate_title":lambda r:r["testResults"][0]["assertionResults"][1].update(
        title=r["testResults"][0]["assertionResults"][0]["title"]),
     "wrong_file":lambda r:r["testResults"][0].update(name="other-fixture"),
     "false_success":lambda r:r.update(success=False),
     "fake_boolean_count":lambda r:r.update(numFailedTests=False),
     "pending_case_in_pass_claim":lambda r:r["testResults"][0]["assertionResults"][0].update(status="pending")
    }
    for name,change in mutations.items():
        item=base()
        change(item)
        assert not accept(item,test_file),name
    return {"scope":"predicate only, all inputs synthetic, not a native PASS",
            "expected_accepted":1,"refused":list(mutations)}


predicate_checks=report_gate_checks(next_build,set(test_titles))

compiled={
  "original_writer":oldw,"original_builder":oldb,"candidate_writer":nextw,
  "candidate_builder":nextb,"candidate_preparer":newprep,"candidate_stage_runner":next_stage,
  "candidate_build_runner":next_build,"unchanged_source_slice":f[slice_name],
  "unchanged_archive_budget":f["m05_archive_budget.py"]
}
for name,source in compiled.items():compile(source,name,"exec",dont_inherit=True,optimize=0)


print(json.dumps({
  "scope":"calculated reviewed R3 source package only; no permissions, build or native run",
  "python":sys.version.split()[0],
  "original":{k:ins(DATA[k],k) for k in NAMES},
  "source_parts":{"unchanged_since_R3_sections":5,"replaced_since_R3_sections":4,
                  "ordered_patch_transitions":applied,
                  "nextOverlay":ins(next_overlay,"next_overlay"),
                  "selected_postimages":{k:ins(n,k) for k,(o,n) in sorted(changes.items())}},
  "calculated_candidate":{k:ins(v,k) for k,v in compiled.items() if k.startswith("candidate")},
  "maps":{"stage_preparer_terminal_and_builder":len(newmap),"changed_since_historical":list(sorted(expected_changes)),
          "writer_lines":lines_changed(oldw,nextw),"builder_lines":lines_changed(oldb,nextb)},
  "inventory":{"files":6754,"prior_selected_calculated_bytes":81681188,"next_calculated_bytes":new_inventory,
               "delta_since_selected":extra_bytes,"observed":False},
  "compiled_syntax_only":sorted(compiled),
  "native_test_titles_checked":len(test_titles),
  "native_test_title_replacement":{"before":old_title,"after":new_title},
  "native_test_total_unchanged":True,
  "native_report_gate_synthetic":predicate_checks,
  "native_test_run":False
},indent=2))
