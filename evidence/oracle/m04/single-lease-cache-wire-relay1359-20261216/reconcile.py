import ast, hashlib, difflib, json
from pathlib import Path
root = Path(__file__).resolve().parent
path = root / "jarvis/m04_controller.py"
raw = path.read_bytes()
before = raw.decode("utf-8")
old = "\"\"\"Consume only a real M03 LeaseScope claim bound to this DocumentGrant.\n\n    The trusted caller obtains claim = supervisor.claim_document_scope(grant)\n    and retains the lease for its existing renew/finish lifecycle. This adapter\n    verifies the exact LeaseScope type, Store, project, task, owner and generation\n    before opening the native M04 reader. The lease is never a model/tool argument.\n    \"\"\""
new = "\"\"\"Consume an already-claimed M03 LeaseScope pair bound to this grant.\n\n    `claim` is the exact `(lease, scope.is_running)` pair derived from the\n    existing M03 execution lease, e.g. via\n    `Store.scope_for_lease(lease, expected_project=grant.project)`.\n    Do not acquire a second lease here: this adapter never calls `Store.claim`,\n    `renew` or `finish`; the trusted caller retains the same lease for its\n    existing lifecycle. The lease is never a model/tool argument.\n    \"\"\""
assert before.count(old) == 1
after = before.replace(old, new)
def normal(src):
    node = ast.parse(src)
    target = next(n for n in node.body if isinstance(n, ast.FunctionDef) and n.name == "guarded_native_document_controller_from_claim")
    assert isinstance(target.body[0], ast.Expr) and isinstance(target.body[0].value, ast.Constant)
    target.body[0].value.value = "<docstring>"
    return ast.dump(node, include_attributes=False)
assert normal(before) == normal(after)
assert "cache_verified_documents=True" in after
compile(after, str(path), "exec")
def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
assert git_blob(raw) == "b0c5134c6f6ba021173e894953e874b3056a29ab"
out = after.encode("utf-8")
(root / "m04_controller.corrected.py").write_bytes(out)
(root / "controller-docstring.patch").write_text("".join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True), fromfile="a/jarvis/m04_controller.py", tofile="b/jarvis/m04_controller.py")), encoding="utf-8")
print("AST_EXCEPT_TARGET_DOCSTRING_IDENTICAL=PASS")
print("CACHE_FLAG_PRESERVED=PASS")
print("COMPILE=PASS")
print("CORRECTED_BLOB=" + git_blob(out))
