import hashlib, importlib.util, json, sys, types
from pathlib import Path
ROOT = Path(__file__).resolve().parent
EXPECTED_SHA256 = {
    "registry.py": "0c4a43375329ef0d6dcb4702376846e314fcd4a8189e668807ada4e2d9b824fc",
    "arg_validation.py": "e3b7d42c69927fb93dad3025298be28ebb317f87ee0ea79fa3ff7f04e9ae3293",
}
SOURCE_BLOBS = {
    "registry.py": "cdb33762d9fdf370ddba65d7f7445e7403ab9d7f",
    "arg_validation.py": "d1084f91c1c7c5f24e129d0b8a407d164aa27288",
}
for name, expected in EXPECTED_SHA256.items():
    data = (ROOT / name).read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    assert actual == expected, (name, expected, actual)

# Minimal import-only shims for dependencies outside the two pinned Hermes modules.
tools_pkg = types.ModuleType("tools")
tools_pkg.__path__ = []
sys.modules["tools"] = tools_pkg
context = types.ModuleType("tools.context")
context.hosted_tool_refusal = lambda *a, **k: None
context.run_async = lambda *a, **k: None
sys.modules["tools.context"] = context
constants = types.ModuleType("hermes_constants")
constants.hermes_home_key = lambda *a, **k: ""
constants.normalize_scope = lambda scope: scope
sys.modules["hermes_constants"] = constants

def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

registry_module = load_module("tools.registry", ROOT / "registry.py")
validation = load_module("tools.arg_validation", ROOT / "arg_validation.py")
registry = registry_module.registry
ToolEntry = registry_module.ToolEntry

def make_handler(module_name, payload=None):
    mod = types.ModuleType(module_name)
    mod.calls = []
    mod.json = json
    result = payload if payload is not None else {"status": "ok"}
    exec("def handler(args):\n    calls.append(args)\n    return json.dumps(" + repr(result) + ")", mod.__dict__)
    sys.modules[module_name] = mod
    return mod.handler, mod.calls

def dispatch_entry(e, args, handler=None):
    if handler is not None and handler is not e.handler:
        raise AssertionError("dispatch fixture handler mismatch")
    registry._tools[e.name] = e
    try:
        return registry.dispatch(e.name, args)
    finally:
        registry._tools.pop(e.name, None)

def make_entry(name, toolset, schema, handler, *, dynamic=None, compat=(), self_checked=()):
    return ToolEntry(
        name=name, toolset=toolset, schema=schema, handler=handler,
        check_fn=None, requires_env=[], is_async=False, description="", emoji="",
        dynamic_schema_overrides=dynamic,
        compat_args=frozenset(compat), self_checked_args=frozenset(self_checked),
    )

passed = []
def check(name, condition):
    assert condition, name
    passed.append(name)

# 1. Built-in: required arguments are refused before handler invocation.
h, calls = make_handler("tools.r07_builtin_missing")
e = make_entry("read_probe", "file", {"parameters": {"type": "object",
    "properties": {"path": {"type": "string"}, "mode": {"type": "string", "enum": ["read", "write"]}},
    "required": ["path", "mode"]}}, h)
check("registry_builtin_identity", registry.is_builtin(e))
out = json.loads(dispatch_entry(e, {"path": "/tmp/x"}, h))
check("builtin_missing_required_refused_before_handler", not calls and "NOT invoked" in out["error"] and "mode (one of: read, write)" in out["error"])

# 2. Built-in: unknown arguments reach the handler unchanged and are warned afterward.
h, calls = make_handler("tools.r07_builtin_unknown")
e = make_entry("read_probe", "file", {"parameters": {"type": "object",
    "properties": {"path": {"type": "string"}}, "required": ["path"]}}, h)
call = {"path": "/tmp/x", "typo": "kept"}
out = json.loads(dispatch_entry(e, call, h))
check("builtin_unknown_forwarded_unchanged_and_flagged", len(calls) == 1 and calls[0] is call and "typo" in out["_warning"])

# 3. Compatibility and self-checked fields remain delegated to their handlers.
h, calls = make_handler("tools.r07_builtin_compat")
e = make_entry("legacy_probe", "file", {"parameters": {"type": "object",
    "properties": {"path": {"type": "string"}}, "required": ["path"]}}, h, compat=("legacy_shape",))
out = json.loads(dispatch_entry(e, {"legacy_shape": True}, h))
check("builtin_compat_shape_reaches_handler", len(calls) == 1 and out["status"] == "ok" and "_warning" not in out)

h, calls = make_handler("tools.r07_builtin_self_checked")
e = make_entry("memory_probe", "memory", {"parameters": {"type": "object",
    "properties": {"target": {"type": "string"}, "operations": {"type": "array"}},
    "required": ["target", "operations"]}}, h, self_checked=("target", "operations"))
out = json.loads(dispatch_entry(e, {}, h))
check("builtin_self_checked_fields_reach_handler", len(calls) == 1 and out["status"] == "ok")

# 4. Third-party schema closure controls unknown-key refusal; open schemas are not over-rejected.
h, calls = make_handler("tools.r07_mcp_closed")
e = make_entry("mcp_probe", "mcp-probe", {"parameters": {"type": "object",
    "properties": {"a": {"type": "string"}}, "required": ["a"], "additionalProperties": False}}, h)
check("registry_mcp_toolset_is_not_builtin", not registry.is_builtin(e))
out = json.loads(dispatch_entry(e, {"a": "x", "extra": 1}, h))
check("third_party_closed_schema_refuses_unknown_before_handler", not calls and "extra" in out["error"] and "NOT invoked" in out["error"])

h, calls = make_handler("tools.r07_mcp_wrapped")
e = make_entry("mcp_probe", "mcp-probe", {"parameters": {"type": "object",
    "properties": {"a": {"type": "string"}}, "additionalProperties": False}}, h)
out = json.loads(dispatch_entry(e, {"arguments": {"a": "x"}}, h))
check("wrapped_arguments_refused_with_guidance", not calls and "pass each one at the top level" in out["error"])

h, calls = make_handler("tools.r07_mcp_open")
e = make_entry("mcp_open", "mcp-probe", {"parameters": {"type": "object",
    "properties": {"a": {"type": "string"}}, "required": ["a"]}}, h)
out = json.loads(dispatch_entry(e, {"a": "x", "extra": 1}, h))
check("third_party_open_schema_not_over_rejected", len(calls) == 1 and out == {"status": "ok"})

# 5. Dynamic served properties and union-shaped schemas retain their source-defined behavior.
h, calls = make_handler("tools.r07_mcp_dynamic")
def dynamic_schema():
    return {"parameters": {"properties": {"a": {"type": "string"}, "b": {"type": "string"}}}}
e = make_entry("mcp_dynamic", "mcp-probe", {"parameters": {"type": "object",
    "properties": {"a": {"type": "string"}}, "additionalProperties": False}}, h, dynamic=dynamic_schema)
out = json.loads(dispatch_entry(e, {"a": "x", "b": "y"}, h))
check("third_party_dynamic_served_property_accepted", len(calls) == 1 and out == {"status": "ok"})

h, calls = make_handler("tools.r07_builtin_union")
e = make_entry("union_probe", "file", {"parameters": {"type": "object",
    "properties": {"a": {"type": "string"}}, "required": ["a"], "additionalProperties": False,
    "anyOf": [{"required": ["a"]}, {"required": ["b"]}]}}, h)
out = json.loads(dispatch_entry(e, {"extra": 1}, h))
check("builtin_union_schema_skips_unsound_flat_check", len(calls) == 1 and out == {"status": "ok"})

# 6. Challenge: if a dynamic schema provider raises, the pinned helper skips generic refusal.
h, calls = make_handler("tools.r07_mcp_override_error")
def broken_override():
    raise RuntimeError("synthetic unavailable")
e = make_entry("mcp_closed", "mcp-probe", {"parameters": {"type": "object",
    "properties": {"a": {"type": "string"}}, "additionalProperties": False}}, h, dynamic=broken_override)
out = json.loads(dispatch_entry(e, {"a": "x", "extra": 1}, h))
check("finding_dynamic_override_exception_skips_generic_refusal", len(calls) == 1 and out == {"status": "ok"})

# 7. The hosted refusal gate blocks dispatch before the handler.
h, calls = make_handler("tools.r07_hosted_block")
e = make_entry("hosted_block_probe", "file", {"parameters": {"type": "object", "properties": {"a": {"type": "string"}}}}, h)
registry._tools[e.name] = e
original_refusal = registry_module.hosted_tool_refusal
registry_module.hosted_tool_refusal = lambda name: "synthetic hosted refusal"
try:
    out = json.loads(registry.dispatch(e.name, {"a": "x"}))
finally:
    registry_module.hosted_tool_refusal = original_refusal
    registry._tools.pop(e.name, None)
check("hosted_refusal_gate_blocks_before_handler", not calls and "synthetic hosted refusal" in out["error"])

# 8. Handler exceptions are returned as errors, not false successes.
# 8. Handler exceptions are returned as errors, not false successes.
fail_calls = []
def failing_handler(args):
    fail_calls.append(args)
    raise RuntimeError("synthetic failure")
storage = types.ModuleType("storage_user_copy")
storage.error_type_name = lambda exc: type(exc).__name__
results_mod = types.ModuleType("tools.results")
results_mod._sanitize_tool_error = lambda message: message
sys.modules["storage_user_copy"] = storage
sys.modules["tools.results"] = results_mod
e = make_entry("handler_failure_probe", "mcp-probe", {"parameters": {"type": "object", "properties": {"a": {"type": "string"}}}}, failing_handler)
registry._tools[e.name] = e
try:
    out = json.loads(registry.dispatch(e.name, {"a": "x"}))
finally:
    registry._tools.pop(e.name, None)
check("handler_exception_returns_error_not_success", len(fail_calls) == 1 and "Tool execution failed: RuntimeError: synthetic failure" in out["error"] and "status" not in out)


print(json.dumps({
    "status": "PASS",
    "tests": len(passed),
    "results": passed,
    "runtime": sys.version.split()[0],
    "source_blobs": SOURCE_BLOBS,
    "local_source_sha256": EXPECTED_SHA256,
    "imports": "exact pinned registry.py and arg_validation.py text; import-only hermes_constants/tools.context shims",
    "scope": "ToolRegistry.dispatch with exact pinned registry/validator modules and in-memory ToolEntry fixtures; tools.calls/device_dispatch/full Hermes package, live discovery, plugin, model, network and project not executed",
    "call_site": "tools/calls.py:353-354 -> registry.dispatch; registry.py:1023-1036 -> check_tool_args/handler/flag_unknown_args",
    "challenge": "dynamic_schema_overrides exception bypasses generic refusal; observed behavior, not a safety pass", 
}, ensure_ascii=False, indent=2))