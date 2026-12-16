"""M05 offline syntax check. Candidate sources are data; never import or execute them."""
import ast, hashlib, pathlib, sys
ROOT = pathlib.Path(__file__).parent
FILES = {
    "m05-build-native-tmpfs-r3.py": "aefe4821baa340620edb6049d60aef9b656832ce",
    "m05-stage-native-tmpfs.py": "4d7f4fbf94e70cdee617ae8bd19c45c852b845a3",
}
def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
def pin(name, data, expected):
    actual = blob(data)
    if actual != expected:
        raise AssertionError((name, actual, expected))
    print("PIN", name, actual, "bytes", len(data), flush=True)
def named_literal(tree, name):
    hits = [n for n in tree.body if isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)]
    assert len(hits) == 1, (name, len(hits))
    return ast.literal_eval(hits[0].value)
def compile_data(name, source):
    compile(source, name, "exec", dont_inherit=True, optimize=0)
    print("COMPILE_PASS", name, flush=True)
print("PYTHON", sys.version.split()[0])
trees = {}
for name, expected in FILES.items():
    raw = (ROOT / name).read_bytes()
    pin(name, raw, expected)
    trees[name] = ast.parse(raw, filename=name)
    compile_data(name, raw)
writer = trees["m05-stage-native-tmpfs.py"]
fixtures = named_literal(writer, "FIXTURES")
pins = named_literal(writer, "FIXTURE_PINS")
assert type(fixtures) is dict and type(pins) is dict
assert set(fixtures) == set(pins)
assert {name for name in fixtures if name.endswith(".py")} == {
    "m05_source_slice.py", "m05_prepare_source_only.py", "m05_archive_budget.py"}
for name, source in fixtures.items():
    assert type(source) is str
    pin(name, source.encode(), pins[name])
    if name.endswith(".py"):
        compile_data(name, source)
stage_runner = named_literal(writer, "RUNNER")
assert type(stage_runner) is str
print("EMBEDDED", "stage-runner.py", blob(stage_runner.encode()))
compile_data("stage-runner.py", stage_runner)
builder = trees["m05-build-native-tmpfs-r3.py"]
calls = [n for n in ast.walk(builder) if isinstance(n, ast.Call)
         and isinstance(n.func, ast.Attribute) and n.func.attr == "write_text"
         and isinstance(n.func.value, ast.BinOp)
         and isinstance(n.func.value.right, ast.Constant)
         and n.func.value.right.value == "fixture/runner.py"]
assert len(calls) == 1 and len(calls[0].args) == 1
build_runner = ast.literal_eval(calls[0].args[0])
assert type(build_runner) is str
print("EMBEDDED", "build-runner.py", blob(build_runner.encode()))
compile_data("build-runner.py", build_runner)
try:
    compile(build_runner + "\nif :\n", "negative-control", "exec")
except SyntaxError:
    print("NEGATIVE_SYNTAX_CONTROL_PASS", flush=True)
else:
    raise AssertionError("invalid syntax was accepted")
print("RESULT 7/7 Python compilation; 6/6 published pins; 1/1 negative syntax control")
print("NO_CANDIDATE_IMPORT_OR_EXECUTION")
