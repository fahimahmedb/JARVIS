"""Validate only the new maintained test against an explicit registry double.
Not native registry, tool validation, native execution or independent review.
"""
import ast, hashlib, os, pathlib, sys, tempfile, types, unittest
from contextlib import contextmanager
from types import SimpleNamespace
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
"prior_witness.py":"ef775322f5e39fb38d3be4e8e4c375b959392e3a"}
def blob(data): return hashlib.sha1(("blob "+str(len(data))+"\0").encode()+data).hexdigest()
print("PYTHON",sys.version.split()[0],os.uname().sysname,"RUNNER",blob(pathlib.Path(__file__).read_bytes()),flush=True)
assert pathlib.Path(os.environ["TMPDIR"]).resolve()==TMP.resolve()
assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY"))
for p,h in PINS.items():
    d=(ROOT/p).read_bytes()
    assert blob(d)==h,(p,blob(d),h)
    print("PIN",p,h,flush=True)
sys.path[:0]=[str(ROOT),str(ROOT/"tests")]
counts={"local_git":0,"blocked":0}
def gate(event,args):
    if event=="subprocess.Popen":
        exe,argv,cwd,env=args
        if (os.fsdecode(exe)=="git" and env and env.get("GIT_CONFIG_GLOBAL")=="/dev/null"
            and cwd is not None and pathlib.Path(cwd).resolve().is_relative_to(TMP.resolve())
            and argv[:9]==["git","-c","protocol.allow=never","-c","core.hooksPath=/dev/null","-c","user.name=Fixture","-c","user.email=fixture@local.invalid"]
            and len(argv)>9 and argv[9] in {"init","add","commit","rev-parse","ls-tree","cat-file","status"}):
            counts["local_git"]+=1
            return
        counts["blocked"]+=1
        raise RuntimeError("LOCAL_ONLY")
    if event.startswith("socket.") or event in ("os.system","os.exec"):
        counts["blocked"]+=1
        raise RuntimeError("LOCAL_ONLY")
sys.addaudithook(gate)
# Extract only the existing double's two classes, never its original test body.
tree=ast.parse((ROOT/"prior_witness.py").read_text())
classes=[n for n in tree.body if isinstance(n,ast.ClassDef) and n.name in {"RegistryDouble","NativeDouble"}]
assert [n.name for n in classes]==["RegistryDouble","NativeDouble"]
exec(compile(ast.Module(body=classes,type_ignores=[]),"prior_double_only","exec"))
# Explicit test-only shims for schema retrieval and handler dispatch, NOT Hermes.
def definitions(self,names):
    return [{"type":"function","function":self.get_entry(n).schema}
            for n in sorted(names) if self.get_entry(n) is not None]
def dispatch(self,name,args):
    return self.get_entry(name).handler(args)
RegistryDouble.get_definitions=definitions
RegistryDouble.dispatch=dispatch
native=NativeDouble()
fake=types.ModuleType("tools"); fake.registry=native
sys.modules["tools"]=fake
os.environ["M04_NATIVE_REGISTRY_TEST"]="1"
from test_m04_hermes_bridge import NativeDocumentTests
method="test_native_find_many_schema_dispatch_cache_and_cleanup"
result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([NativeDocumentTests(method)]))
assert result.testsRun==1 and result.wasSuccessful() and not result.skipped
assert not native.registry.entries and counts["blocked"]==0
print("RESULT=PASS_SYNTHETIC_NEW_MAINTAINED_TEST_DRY_RUN",counts,flush=True)
print("NATIVE_EXECUTION=NON_EXECUTED",flush=True)
