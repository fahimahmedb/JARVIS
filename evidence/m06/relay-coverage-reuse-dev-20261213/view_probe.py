"""F29 DEV: native rendered-content and repeat-view cache boundary.
Exact two native modules, synthetic config/approval/provenance adapters.
No shell actually executed; not full skill_view, model or runtime admission.
"""
import contextvars, hashlib, json, os, subprocess, sys, tempfile, types
from pathlib import Path
PINS={"skill_preprocessing.py":"12da1e9bf9d8d660c3f03298e51697de87b04c50",
      "skills_tool_dedup.py":"ee11cf05cd3231d07a3da5b67dbd1b64488eb88d"}
def blob(b):
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
raw={}
for name,pin in PINS.items():
    raw[name]=Path(__file__).with_name(name).read_bytes()
    assert blob(raw[name])==pin
print("SOURCE_PINS",len(raw),"PROBE_BLOB",blob(Path(__file__).read_bytes()),"PYTHON",sys.version.split()[0],flush=True)
for name in ("agent","tools","hermes_cli","approval"):
    m=types.ModuleType(name);m.__path__=[];sys.modules[name]=m
def mod(name,**attrs):
    m=types.ModuleType(name);m.__dict__.update(attrs);sys.modules[name]=m
    setattr(sys.modules[name.split(".")[0]],name.split(".")[1],m)
    return m
def unexpected(*args,**kwargs):raise AssertionError("unexpected external action")
attempts=[]
def deny_feature(name,label):
    attempts.append(name)
    return "FIXTURE_DENIED"
mod("agent.compression_marker",elide=unexpected)
mod("agent.delegation_context",delegated_child_subprocess_env=unexpected)
mod("hermes_cli._subprocess_compat",IS_WINDOWS=False,windows_hide_flags=unexpected)
mod("tools.context",host_feature_refusal=deny_feature)
call=contextvars.ContextVar("fixture_call",default=None)
mod("approval.context",_approval_tool_call_id=call)
prep=mod("agent.skill_preprocessing")
exec(compile(raw["skill_preprocessing.py"],"skill_preprocessing.py","exec"),prep.__dict__)
prep.subprocess=types.SimpleNamespace(run=unexpected,DEVNULL=subprocess.DEVNULL,TimeoutExpired=subprocess.TimeoutExpired)
dedup=mod("tools.skills_tool_dedup")
exec(compile(raw["skills_tool_dedup.py"],"skills_tool_dedup.py","exec"),dedup.__dict__)
with tempfile.TemporaryDirectory(prefix="m06-f29-view-fixture-") as tmp:
    root=Path(tmp).resolve()/"skills";skill=root/"fixture";skill.mkdir(parents=True)
    mod("tools.skills_hub",HubLockFile=lambda:types.SimpleNamespace(path=root/".hub"/"lock.json"))
    mod("tools.skills_tool",_skills_dir=lambda:root)
    base="Method A. Session=${HERMES_SESSION_ID}"
    changed=base.replace("Method A","Method B")
    assert len(base)==len(changed)
    cfg={"inline_shell":False,"template_vars":True}
    def view(text,task,callid,file=None,session="s1"):
        rendered=prep.preprocess_skill_content(text,skill,session,skills_cfg=cfg)
        payload={"name":"fixture","content":rendered}
        result=json.dumps(payload,ensure_ascii=False)
        call.set(callid)
        stub=dedup.dedup_skill_view(task,"fixture",file,payload,result)
        if stub is not None:
            st=json.loads(stub);assert st["status"]=="unchanged" and st["content_returned"] is False
        return stub,result
    assert view(base,"t1","a")[0] is None
    assert view(base,"t1","b")[0] is not None
    print("PASS_NOMINAL_FULL_THEN_IDENTICAL_STUB",flush=True)
    assert view(changed,"t1","c")[0] is None
    assert view(base,"t1","d")[0] is None
    print("PASS_SAME_SIZE_CHANGE_AND_ROLLBACK_FULL_CONTENT",flush=True)
    assert view(base,"t2","e")[0] is None
    assert view(base,"t1","f","references/guide.md")[0] is None
    print("PASS_TASK_AND_LINKED_FILE_SCOPE_SEPARATE",flush=True)
    dedup.reset_skill_view_dedup("t1")
    assert view(base,"t1","g")[0] is None
    assert view(base,"t2","h")[0] is not None
    print("PASS_CONTEXT_RESET_AFFECTS_ONLY_TARGET_TASK",flush=True)
    stub,result=view(changed,"t1","i");assert stub is None
    dedup.release_replaced_skill_view("t1","i","fixture preview only")
    stub,result=view(changed,"t1","j");assert stub is None
    dedup.release_replaced_skill_view("t1","j",result+"\nfixture notice")
    assert view(changed,"t1","k")[0] is not None
    print("PASS_PREVIEW_INVALIDATES_FULL_RESULT_NOTICE_PRESERVES",flush=True)
    first=view(base,"t3","l",session="s1")
    second=view(base,"t3","m",session="s2")
    assert first[0] is None and second[0] is None
    assert first[1]!=second[1] and "Session=s2" in second[1]
    print("PASS_IDENTICAL_RAW_SESSION_RENDER_DIFFERS_FULL_CONTENT",flush=True)
    inline="Inert !"+chr(96)+"fixture_marker"+chr(96)
    assert prep.preprocess_skill_content(inline,skill,skills_cfg=cfg)==inline
    assert prep.preprocess_skill_content(inline,skill,skills_cfg={})==inline
    assert attempts==[]
    print("PASS_BOOLEAN_FALSE_AND_ABSENT_INLINE_SHELL_NO_ATTEMPT",flush=True)
    rendered=prep.preprocess_skill_content(inline,skill,skills_cfg={"inline_shell":"false"})
    assert attempts==["skill_inline_shell"] and "FIXTURE_DENIED" in rendered
    print("OBSERVED_STRING_FALSE_TRUTHY_HOST_GATE_REFUSED_NO_SHELL",flush=True)
assert not Path(tmp).exists()
print("PASS_SCOPE_M06_F29_NATIVE_RENDER_DEDUP_DEV_ONLY",flush=True)
