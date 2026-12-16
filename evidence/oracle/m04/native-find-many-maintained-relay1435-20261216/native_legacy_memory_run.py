"""Corrected synthetic-only audit for five GitMemory-dependent methods; preserve initial failed arm.
Reuse R07's exact 9 source pins and explicit utils.env leaf import shim.
No full Hermes checkout, AIAgent, model, real project, credential or admission.
"""
import hashlib, os, pathlib, re, sys, tempfile, unittest
ROOT=pathlib.Path(__file__).resolve().parent
TMP=ROOT/"tmp"
PINS={
"jarvis/__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
"jarvis/core.py":"c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
"jarvis/model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
"jarvis/memory.py":"74fe8113f3512d58450d3342d33ed8cdaebd8d56",
"jarvis/github_document.py":"2f217d42895268b0c5db85541fe0c1342349d387",
"jarvis/hermes_document.py":"c23e7d688a330862a7617a2e52765e6b1a83c19a",
"tests/test_m04_github_reader.py":"2ef949d8ada1b226f8c357cbaad5feada4faac18",
"tests/test_m04_hermes_bridge.py":"f7c0269fa9a60b1cf4d49c3882363d418921be2f",
"tools/registry.py":"cdb33762d9fdf370ddba65d7f7445e7403ab9d7f",
"tools/arg_validation.py":"d1084f91c1c7c5f24e129d0b8a407d164aa27288",
"tools/__init__.py":"db946d0e2bc62d468804968c074f844b5fa0cbb3",
"agent/daemon_pool.py":"81fb2e38a38fb81900aba0b6a1fb0b220ef2477e",
"hermes_constants.py":"6440f9a8d3b7b474a4adb17c48a1272b184ee1ac",
"hermes_scope.py":"caa32072c026e7e796c3b261ab3a150416821be0",
"tools/context.py":"c2dc13f0a12946b2cdfcc0045548dfb14aafdba4",
"utils/env.py":"5a595dc4f467c67532b225d336df34bfd91ab7af",
"terminal_backends/hosted_scope.py":"96d299f7828a08fb5baaa719e72203a8f0fa85d9"}
def blob(data): return hashlib.sha1(("blob "+str(len(data))+"\0").encode()+data).hexdigest()
def verify_pins():
    for p,h in PINS.items():
        d=(ROOT/p).read_bytes()
        assert blob(d)==h,(p,blob(d),h)
print("PYTHON",sys.version.split()[0],os.uname().sysname,"RUNNER",blob(pathlib.Path(__file__).read_bytes()),flush=True)
assert pathlib.Path(os.environ["TMPDIR"]).resolve()==TMP.resolve()
assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY"))
verify_pins()
print("PRE_PINS",len(PINS),flush=True)
sys.path[:0]=[str(ROOT),str(ROOT/"tests")]
counts={"local_git":0,"memory_git":0,"blocked":0}
def memory_read(exe,argv,cwd,env):
    # Only the existing GitMemory read-only argv for our own synthetic .git.
    # No host repo, no network, no broader executable or mutation.
    if (os.fsdecode(exe)!="git" or cwd is not None or not env
        or env!={"PATH":os.defpath,"LANG":"C","LC_ALL":"C",
                "GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null",
                "GIT_NO_REPLACE_OBJECTS":"1","GIT_TERMINAL_PROMPT":"0",
                "GIT_NO_LAZY_FETCH":"1"}
        or argv[:6]!=["git","--no-replace-objects","-c","protocol.allow=never",
                     "-c","core.hooksPath=/dev/null"]
        or len(argv)<8 or not argv[6].startswith("--git-dir=")):
        return False
    gitdir=pathlib.Path(argv[6].split("=",1)[1])
    if (gitdir.name!=".git" or gitdir.parent.name!="synthetic"
        or gitdir.resolve()!=gitdir or not gitdir.is_relative_to(TMP.resolve())
        or not gitdir.is_dir()):
        return False
    tail=argv[7:]
    if tail==["rev-parse","--verify","refs/heads/main^{commit}"]:
        return True
    if (len(tail)==5 and tail[:2]==["ls-tree","-z"] and re.fullmatch("[0-9a-f]{40}",tail[2])
        and tail[3:]==["--","docs/project/etat.md"]):
        return True
    return (len(tail)==3 and tail[0]=="cat-file" and tail[1] in {"-s","blob"}
            and re.fullmatch("[0-9a-f]{40}",tail[2]) is not None)

def gate(event,args):
    if event=="subprocess.Popen":
        exe,argv,cwd,env=args
        if (os.fsdecode(exe)=="git" and env and env.get("GIT_CONFIG_GLOBAL")=="/dev/null"
            and cwd is not None and pathlib.Path(cwd).resolve().is_relative_to(TMP.resolve())
            and argv[:9]==["git","-c","protocol.allow=never","-c","core.hooksPath=/dev/null","-c","user.name=Fixture","-c","user.email=fixture@local.invalid"]
            and len(argv)>9 and argv[9] in {"init","add","commit","rev-parse","ls-tree","cat-file","status"}):
            counts["local_git"]+=1
            return
        if memory_read(exe,argv,cwd,env):
            counts["memory_git"]+=1
            return
        counts["blocked"]+=1
        raise RuntimeError("LOCAL_ONLY")
    if event.startswith("socket.") or event in ("os.system","os.exec"):
        counts["blocked"]+=1
        raise RuntimeError("LOCAL_ONLY")
sys.addaudithook(gate)
# Exact previously used R07 leaf import shim: no fake registry or dispatch.
import utils
from utils.env import env_var_enabled
utils.env_var_enabled=env_var_enabled
from tools import registry as native
from tools import arg_validation
from tools.context import hosted_tool_refusal
from jarvis.hermes_document import TOOL_NAME
assert pathlib.Path(native.__file__).resolve()==ROOT/"tools/registry.py"
assert pathlib.Path(arg_validation.__file__).resolve()==ROOT/"tools/arg_validation.py"
assert hosted_tool_refusal(TOOL_NAME) is None
assert native.registry.get_entry(TOOL_NAME) is None
os.environ["M04_NATIVE_REGISTRY_TEST"]="1"
from test_m04_hermes_bridge import NativeDocumentTests
# Five affected methods only; four unaffected prior methods are reused.
names=["test_native_dispatch_exact_pages_and_cleanup","test_targeted_cross_page_and_guard",
       "test_stop_before_and_during_read","test_refusal_no_secret_and_head_drift",
       "test_targeted_refuses_forged_document"]
assert all(n in unittest.defaultTestLoader.getTestCaseNames(NativeDocumentTests) for n in names)
# Counterexample to a broad read rule: no real/sibling repo or mutation permitted.
env={"PATH":os.defpath,"LANG":"C","LC_ALL":"C","GIT_CONFIG_NOSYSTEM":"1",
     "GIT_CONFIG_GLOBAL":"/dev/null","GIT_NO_REPLACE_OBJECTS":"1","GIT_TERMINAL_PROMPT":"0","GIT_NO_LAZY_FETCH":"1"}
prefix=["git","--no-replace-objects","-c","protocol.allow=never","-c","core.hooksPath=/dev/null"]
assert not memory_read("git",prefix+["--git-dir=/tmp/outside/.git","rev-parse","--verify","refs/heads/main^{commit}"],None,env)
assert not memory_read("git",prefix+["--git-dir="+str(TMP/"synthetic"/".git"),"config","user.name","other"],None,env)
print("AUDIT_PREDICATE_NEGATIVE_CONTROLS=2/2",flush=True)
passed=0
for name in names:
    before=counts["memory_git"]
    result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([NativeDocumentTests(name)]))
    delta=counts["memory_git"]-before
    print("METHOD",name,"MEMORY_READS",delta,"BLOCKED",counts["blocked"],flush=True)
    assert result.testsRun==1 and result.wasSuccessful() and not result.skipped and delta>0
    assert native.registry.get_entry(TOOL_NAME) is None
    passed+=1
verify_pins()
print("POST_PINS",len(PINS),flush=True)
assert passed==5 and counts["blocked"]==0
print("RESULT=PASS_SCOPE_M04_NATIVE_REGISTRY_LEAF_FIVE_AFFECTED_METHODS",counts,flush=True)
print("FULL_HERMES_RUNTIME=NON_EXECUTED",flush=True)
