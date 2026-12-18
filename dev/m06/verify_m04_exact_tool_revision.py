"""M06 independent read-only-to-source check of JARVIS PR #143; live Git only in fictitious temp dirs."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

PINS={
    "candidate": {
        "jarvis/__init__.py": "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
        "jarvis/__main__.py": "2e24af83ac209bdfbdd5d7f806b087bcc80f272b",
        "jarvis/core.py": "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
        "jarvis/daemon.py": "e96c5e6f9fbbaab1dc9305a830b77d3122fa0169",
        "jarvis/memory.py": "c4bb2798191bc3086782a1ad2d61f7ef3c0dba1c",
        "jarvis/model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
        "jarvis/pilot.py": "9f36c0d420620c9ff4ff3a883047d98063b44ff0",
        "jarvis/supervisor.py": "d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea",
        "jarvis/tools.py": "df04757143ef2495dd77b4d068cde96eeba5c126",
        "tests/test_tools.py": "19917dd12a95fe97aa03826eef3004d979f0d784"
    },
    "baseline": {
        "jarvis/__init__.py": "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
        "jarvis/__main__.py": "2e24af83ac209bdfbdd5d7f806b087bcc80f272b",
        "jarvis/core.py": "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
        "jarvis/daemon.py": "e96c5e6f9fbbaab1dc9305a830b77d3122fa0169",
        "jarvis/memory.py": "74fe8113f3512d58450d3342d33ed8cdaebd8d56",
        "jarvis/model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
        "jarvis/pilot.py": "9f36c0d420620c9ff4ff3a883047d98063b44ff0",
        "jarvis/supervisor.py": "d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea",
        "jarvis/tools.py": "a70f72172a78d96e9d5f4e64d5d3599b2d87f2f7",
        "tests/test_tools.py": "19917dd12a95fe97aa03826eef3004d979f0d784"
    }
}

def oid(blob):
    return hashlib.sha1(f"blob {len(blob)}\0".encode()+blob).hexdigest()

def measure(root, arm):
    root = root.resolve(strict=True)
    for name,expected in PINS[arm].items():
        path=(root/name).resolve(strict=True)
        assert path.is_relative_to(root) and oid(path.read_bytes())==expected, name
    for name in tuple(sys.modules):
        if name=="jarvis" or name.startswith("jarvis."):
            del sys.modules[name]
    sys.path.insert(0,str(root))
    try:
        info=importlib.util.spec_from_file_location("m06_housekeeping_fixture",root/"tests/test_tools.py")
        fixture=importlib.util.module_from_spec(info)
        info.loader.exec_module(fixture)
        f=fixture.ToolTests()
        f.setUp()
        try:
            return work(f,arm)
        finally:
            f.tearDown()
    finally:
        sys.path.pop(0)

def work(f,arm):
    from jarvis.core import Refusal
    repo=f.root/"repos"/f.a
    git=lambda *a:f.git(repo,*a)
    initial=f.head()
    git("commit","--allow-empty","-qm","independent no-content revision")
    current=f.head()
    tree=lambda sha: git("rev-parse",sha+"^{tree}")
    assert initial!=current and tree(initial)==tree(current)
    paths=("jarvis.json","valid.py","invalid.py")
    subjects={p:git("rev-parse",current+":"+p) for p in paths}

    # Prepare a genuinely different source tree but put HEAD back before testing.
    (repo/"invalid.py").write_bytes(b"def another_fixture_error[\n")
    sha=hashlib.sha256((repo/"invalid.py").read_bytes()).hexdigest()
    manifest=json.loads((repo/"jarvis.json").read_bytes())
    for item in manifest["tasks"]:
        if item["name"]=="invalid.py":
            item["expected"]=item["source_sha"]=sha
    (repo/"jarvis.json").write_text(json.dumps(manifest),encoding="utf-8")
    git("add","jarvis.json","invalid.py")
    git("commit","-qm","fictitious concurrent revision")
    successor=f.head()
    assert tree(successor)!=tree(current)
    assert git("rev-parse",successor+":invalid.py")!=subjects["invalid.py"]
    git("update-ref","refs/heads/main",current,successor)

    trials=[]
    direct=subprocess.run
    before=hashlib.sha256(f.w.db.read_bytes()).hexdigest()
    def observe(tool,requested,case):
        reads=[]; ls_tree=[]; metadata=0; updates=0
        def see(argv,*args,**kwargs):
            nonlocal metadata,updates
            result=direct(argv,*args,**kwargs)
            if not (argv and argv[0]=="git" and any(v.startswith("--git-dir=") for v in argv)):
                return result
            prefix=next(n for n,v in enumerate(argv) if v.startswith("--git-dir="))
            call=argv[prefix+1:]
            if call[:2]==["cat-file","blob"]:
                assert len(call)==3
                reads.append(call[2])
                if case=="HEAD_MOVED_AFTER_FIRST_BODY" and len(reads)==1:
                    assert call[2]==subjects["jarvis.json"]
                    direct(["git","update-ref","refs/heads/main",successor,current],cwd=repo,check=True)
                    updates+=1
            else:
                assert call[0] in ("rev-parse","ls-tree") or call[:2]==["cat-file","-s"], call
                if call[0]=="ls-tree":
                    ls_tree.append(call[2])
                metadata+=1
            return result
        try:
            with patch("subprocess.run",see):
                r=f.call(tool,{"name":"valid.py","commit":requested})
        except Refusal as exc:
            decision=str(exc)
        else:
            assert r["commit"]==requested and r["source_blob"]==subjects["valid.py"]
            if tool=="python.syntax": assert r["syntax"]=="VALID"
            decision="RESULT"
        expected_n,expected_decision={"STALE_IDENTICAL_TREE":(0 if arm=="candidate" else 3,"SOURCE_SCOPE_OR_HEAD_MISMATCH"),
             "CURRENT":(3,"RESULT"),"HEAD_MOVED_AFTER_FIRST_BODY":(3,"CANONICAL_HEAD_DRIFT")}[case]
        assert (len(reads),decision)==(expected_n,expected_decision),(tool,case,reads,decision)
        assert reads in ([],list(subjects.values()))
        assert ls_tree==[current]*expected_n
        assert updates==int(case=="HEAD_MOVED_AFTER_FIRST_BODY")
        trials.append({"tool":tool,"case":case,"decision":decision,"content":len(reads),
                       "metadata":metadata,"all_objects_from_initial_checked_head":True,"real_ref_update":updates})

    for tool in ("git.source","python.syntax"):
        observe(tool,initial,"STALE_IDENTICAL_TREE")
        observe(tool,current,"CURRENT")
        if arm=="candidate":
            observe(tool,current,"HEAD_MOVED_AFTER_FIRST_BODY")
            assert f.head()==successor
            git("update-ref","refs/heads/main",current,successor)
    assert hashlib.sha256(f.w.db.read_bytes()).hexdigest()==before
    return {"arm":arm,"same_tree_distinct_commit":True,"race_successor_different_tree":True,
            "sqlite_unchanged":True,"git":git("--version"),"python":sys.version.split()[0],"cases":trials}

def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--baseline",type=Path,required=True)
    cli.add_argument("--candidate",type=Path,required=True)
    args=cli.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="m06-git-config-") as home, patch.dict(os.environ,
             {"HOME":home,"GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null","GIT_CONFIG_SYSTEM":"/dev/null",
              "GIT_TERMINAL_PROMPT":"0"},clear=True):
        os.environ["PATH"]="/usr/bin:/bin"
        arms=[measure(args.baseline,"baseline"),measure(args.candidate,"candidate")]
    print(json.dumps({"schema":"JARVIS-M06-EXACT-TOOL-REVISION-REVIEW/1",
         "source_pins_validated":sum(len(x) for x in PINS.values()),"results":arms},sort_keys=True))

if __name__=="__main__":
    main()
