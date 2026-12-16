import ast, base64, gzip, hashlib, json
from pathlib import Path

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def git_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()

text = Path(__file__).with_name("m03-t11-evidence.json.gz.b64").read_text()
compressed = base64.b64decode(text)
assert git_blob(text.encode()) == "c7c90dc8dec4714935b9e89415fb5898eabd59eb"
assert sha256(text.encode()) == "546fe7ceee83f6e07e8ca1fee87ad7921391e6f2f6e3492ed7934777776ea281"
assert sha256(compressed) == "674dbb53ae35704a6d7caab57e9795dbf89476035c26a9b4a84dd2f72361a462"
original = json.loads(gzip.decompress(compressed))["witness.py"]
assert git_blob(original.encode()) == "a24728c419e7070f6c0207279f939b0cf73715b6"
otree = ast.parse(original)
snode = next(n for n in otree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "SOURCE" for t in n.targets))
source = ast.literal_eval(snode.value)
assert git_blob(source.encode()) == "41a1fb9d1ff1b0a319763213aed83fd7343ce853"
stree = ast.parse(source)
cnode = next(n for n in otree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "CATEGORIES" for t in n.targets))
categories = ast.literal_eval(cnode.value)
wanted = {"require", "label", "frontier"}
funcs = [n for n in stree.body if isinstance(n, ast.FunctionDef) and n.name in wanted]
assert {n.name for n in funcs} == wanted
person = next(n for n in otree.body if isinstance(n, ast.FunctionDef) and n.name == "person_seconds")
module = ast.Module(body=funcs + [person], type_ignores=[])
ast.fix_missing_locations(module)
ns = {"CATEGORIES": categories}
exec(compile(module, "pinned-t11-metric-functions.py", "exec"), ns)

def intervals(alias_split):
    out = {name: [] for name in categories}
    for i, name in enumerate(sorted(categories)):
        actor = "OWNER" if not alias_split or i < 3 else "owner"
        out[name].append((actor, 0, 120))
    return out

canonical = ns["person_seconds"](intervals(False), 1500)
alias_split = ns["person_seconds"](intervals(True), 1500)
assert canonical == 120 and alias_split == 240
true_frontier = ns["frontier"]({"D": (10, -100, -120, 0), "A": (10, -100, -120, 0)})
observed_frontier = ns["frontier"]({"D": (10, -100, -120, 0), "A": (10, -100, -alias_split, 0)})
assert true_frontier == ["A", "D"] and observed_frontier == ["D"]
print("SOURCE_ARCHIVE_GIT_BLOB=" + git_blob(text.encode()))
print("ORIGINAL_WITNESS_GIT_BLOB=" + git_blob(original.encode()))
print("FRONTIER_SOURCE_GIT_BLOB=" + git_blob(source.encode()))
print("PERSON_SECONDS_CANONICAL_ACTOR=" + str(canonical))
print("PERSON_SECONDS_ALIAS_SPLIT=" + str(alias_split))
print("TRUE_FRONTIER=" + repr(true_frontier))
print("OBSERVED_FRONTIER_WITH_ALIAS_SPLIT=" + repr(observed_frontier))
print("FINDING_ALIAS_IDENTITY_IS_NOT_CANONICALIZED")
print("RESULT=PASS_SCOPE_M06_T11_HUMAN_TIME_ACTOR_ALIAS_COUNTEREXAMPLE")
print("LIMIT=SYNTHETIC_SOURCE_SLICE_ONLY_NO_REAL_ACTOR_IDENTITY_OR_HUMAN_TIME")
