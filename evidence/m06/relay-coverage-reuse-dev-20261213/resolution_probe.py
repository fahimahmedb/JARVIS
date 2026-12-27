"""F29 DEV: native on-disk resolution vs independently pinned package.
Exact native AST excerpts from three pinned sources; synthetic roots and quarantine
callback, parser fallback for simple fixture, no real runtime/model or admission.
"""
import ast, hashlib, json, logging, os, re, shutil, sys, tempfile, types
from contextlib import suppress
from pathlib import Path, PurePath
from typing import Any, Optional
PINS={"skill_utils.py":"8b8ef9fe2513bf5a45c59bfcf71c5b0e1f02d71f",
      "skills_tool.py":"1c065f7faa73f27da69441fa7042ad67104f571f",
      "skills_tool_plugin.py":"90393497adc11f4462f458858380436c8ae42f68"}
def blob(b):
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
trees={}
for name,pin in PINS.items():
    raw=Path(__file__).with_name(name).read_bytes()
    assert blob(raw)==pin,name
    trees[name]=ast.parse(raw.decode())
print("SOURCE_PINS",len(trees),"PROBE_BLOB",blob(Path(__file__).read_bytes()),"PYTHON",sys.version.split()[0],flush=True)
def exact(module,source,names,assigns=()):
    tree=trees[source]
    nodes=[]
    found=set()
    for n in tree.body:
        if isinstance(n,ast.FunctionDef) and n.name in names:
            nodes.append(n);found.add(n.name)
        elif isinstance(n,ast.Assign):
            ids={k.id for target in n.targets for k in ast.walk(target) if isinstance(k,ast.Name)}
            if ids.intersection(assigns):
                nodes.append(n);found.update(ids.intersection(assigns))
    assert found==set(names)|set(assigns),(source,found)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),source,"exec"),module.__dict__)
for package in ("agent","tools"):
    pkg=types.ModuleType(package);pkg.__path__=[];sys.modules[package]=pkg
def mod(name):
    m=types.ModuleType(name)
    m.__dict__.update(os=os,re=re,sys=sys,hashlib=hashlib,json=json,logging=logging,
                      logger=logging.getLogger(name),Path=Path,PurePath=PurePath,
                      Optional=Optional,Any=Any,suppress=suppress)
    sys.modules[name]=m
    setattr(sys.modules[name.split(".")[0]],name.split(".")[1],m)
    return m
u=mod("agent.skill_utils")
u._yaml_load_fn=None
exact(u,"skill_utils.py",["is_skill_support_path","_is_ancestor_or_same",
      "_is_dir_redirect","iter_skill_index_files","provably_same_skill","skill_candidate_rank",
      "pick_skill_candidate","yaml_load","parse_frontmatter","get_skill_search_roots"],
      ["DIST_SWAP_DIR","EXCLUDED_SKILL_DIRS","SKILL_SUPPORT_DIRS",
       "TIER_PROJECT","TIER_LOCAL","TIER_CREATE_DIR","TIER_EXTERNAL","AMBIGUOUS_SKILL_PREFIX"])
# Force exact native simple-frontmatter fallback; no YAML package or host config.
yaml=types.ModuleType("hermes_yaml")
def no_yaml(_): raise ValueError("fixture parser fallback")
yaml.safe_load=no_yaml;sys.modules["hermes_yaml"]=yaml
p=mod("tools.skills_tool_plugin")
exact(p,"skills_tool_plugin.py",["_json","_fail","_read_skill_text","_safe_frontmatter"])
s=mod("tools.skills_tool")
s._safe_frontmatter=p._safe_frontmatter;s._fail=p._fail;s._parse_frontmatter=u.parse_frontmatter
s._is_skill_support_path=u.is_skill_support_path
s.sort_skills=lambda x:x;s.find_all_skills=lambda:[]
exact(s,"skills_tool.py",["_is_package_owned_markdown","_collect_skill_candidates",
      "_owning_search_dir","_owned_relative","locate_skill"])
base_md=b"---\nname: fixture\ndescription: fixture\n---\nBaseline method A.\n"
base_ref=b"Baseline support A.\n"
bad_ref=b"Baseline support B.\n"
assert len(base_ref)==len(bad_ref)
manifest={"SKILL.md":blob(base_md),"references/guide.md":blob(base_ref)}
def make(path,md=base_md,ref=base_ref):
    (path/"references").mkdir(parents=True)
    (path/"SKILL.md").write_bytes(md)
    (path/"references"/"guide.md").write_bytes(ref)
def pinned(selected,expected):
    # Independent fixture oracle; never a source of authority. Quiescent root only.
    if selected is None or selected!=expected or selected.resolve()!=expected:
        return False
    observed={}
    for path in selected.rglob("*"):
        if path.is_symlink():return False
        if path.is_file():observed[path.relative_to(selected).as_posix()]=blob(path.read_bytes())
        elif not path.is_dir():return False
    return observed==manifest
with tempfile.TemporaryDirectory(prefix="m06-f29-resolver-fixture-") as tmp:
    root=Path(tmp).resolve()
    local=root/"local";project=root/"project";project.mkdir()
    expected=local/"deep"/"fixture";make(expected)
    u.get_project_skills_dirs=lambda:[project]
    u.get_skill_create_dir=lambda:None
    u.get_external_skills_dirs=lambda:[]
    u.is_quarantined_project_skill=lambda _:False  # benign synthetic project only
    def resolve():
        return s.locate_skill("fixture",None,u.get_skill_search_roots(local))
    err,selected,md=resolve()
    assert err is None and pinned(selected,expected)
    print("PASS_NOMINAL_EXACT_SELECTED_PACKAGE",flush=True)
    shadow=project/"fixture";make(shadow,base_md.replace(b"method A",b"method B"))
    err,selected,md=resolve()
    assert err is None and selected==shadow and not pinned(selected,expected)
    print("OBSERVED_NATIVE_PROJECT_PRECEDENCE_PIN_REFUSED",flush=True)
    shutil.rmtree(shadow)
    shallow=local/"fixture";make(shallow,ref=bad_ref)
    err,selected,md=resolve()
    assert err is None and selected==shallow and blob(md.read_bytes())==manifest["SKILL.md"]
    assert blob((selected/"references"/"guide.md").read_bytes())!=manifest["references/guide.md"]
    assert not pinned(selected,expected)
    print("OBSERVED_NATIVE_IDENTICAL_MAIN_DIFFERENT_SUPPORT_PIN_REFUSED",flush=True)
    (shallow/"SKILL.md").write_bytes(base_md.replace(b"method A",b"method C"))
    err,selected,md=resolve()
    assert err is not None and selected is None and md is None and "Ambiguous" in err
    print("PASS_NATIVE_SAME_TIER_DIFFERENT_MAIN_AMBIGUITY",flush=True)
    shutil.rmtree(shallow)
    err,selected,md=resolve()
    assert err is None and pinned(selected,expected)
    (expected/"references"/"guide.md").write_bytes(bad_ref)
    err,selected,md=resolve()
    assert err is None and selected==expected and not pinned(selected,expected)
    print("PASS_SELECTED_SUPPORT_SAME_SIZE_DRIFT_REFUSED",flush=True)
    (expected/"references"/"guide.md").write_bytes(base_ref)
    (expected/"references"/"extra.md").write_bytes(b"fixture extra")
    err,selected,md=resolve()
    assert err is None and not pinned(selected,expected)
    print("PASS_EXTRA_SUPPORT_FILE_REFUSED",flush=True)
    (expected/"references"/"extra.md").unlink()
    err,selected,md=resolve()
    assert err is None and pinned(selected,expected)
    print("PASS_EXACT_PIN_RECOVERED",flush=True)
assert not Path(tmp).exists()
print("PASS_SCOPE_M06_F29_NATIVE_RESOLUTION_AND_PACKAGE_PIN_DEV_ONLY",flush=True)
