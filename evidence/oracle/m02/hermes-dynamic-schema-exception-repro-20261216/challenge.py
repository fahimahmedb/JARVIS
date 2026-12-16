#!/usr/bin/env python3
"""Offline source-derived regression for Hermes dynamic-schema exception handling."""
from __future__ import annotations
import sys, types, hashlib, json, logging, platform, textwrap
from types import SimpleNamespace

PINNED_COMMIT = "750c82d8c6ea29fe0d431cd71d4baef86692eb64"
ARG_VALIDATION_BLOB = "d1084f91c1c7c5f24e129d0b8a407d164aa27288"
REGISTRY_BLOB = "cdb33762d9fdf370ddba65d7f7445e7403ab9d7f"
SOURCE = '"""Argument-name checks for the tools Hermes ships.\n\nA call that omits a required argument is refused before the handler runs, naming the\nfield; a call that carries a name the schema does not declare still reaches the handler\nuntouched, and its result says which names were not parameters. Third-party schemas\n(MCP servers, plugins) and open or union-shaped schemas are not judged here: their\n``properties`` list is not a promise about what the handler accepts. The exception is a\nthird-party schema that closes the object itself (``additionalProperties: false``): that IS\nthe promise, so an undeclared name there is refused before the call.\n"""\n\nfrom __future__ import annotations\n\nimport json\nimport logging\nfrom typing import Any, Callable, Optional\n\nfrom tools.registry import ToolEntry, registry, tool_error\n\nlogger = logging.getLogger(__name__)\n\n# Root keywords under which ``properties``/``required`` no longer enumerate the argument set.\n_OPEN_ROOT_KEYWORDS = ("anyOf", "oneOf", "allOf", "$ref", "patternProperties")\n\n\ndef _closed_parameters(entry: Optional[ToolEntry]) -> Optional[dict]:\n    """The registered parameters when they enumerate a built-in tool\\'s arguments, else None."""\n    if entry is None or not registry.is_builtin(entry):\n        return None\n    params = entry.schema.get("parameters")\n    if not isinstance(params, dict) or not isinstance(params.get("properties"), dict) or not params["properties"]:\n        return None\n    if params.get("additionalProperties") or any(key in params for key in _OPEN_ROOT_KEYWORDS):\n        return None\n    return params\n\n\ndef _served_parameters(entry: ToolEntry, params: dict) -> Optional[dict]:\n    """*params* as the model was served them: the dynamic override decides ``required``, and\n    a name declared by either side counts as a parameter. None when the override fails."""\n    override_fn = entry.dynamic_schema_overrides\n    if override_fn is None:\n        return params\n    try:\n        live = override_fn().get("parameters")\n    except Exception:\n        logger.debug("Dynamic schema unavailable for %s; skipping argument checks", entry.name, exc_info=True)\n        return None\n    if not isinstance(live, dict):\n        return params\n    return {**live, "properties": {**params["properties"], **(live.get("properties") or {})}}\n\n\ndef _missing_and_unknown(entry: ToolEntry, params: dict, args: dict) -> tuple[list[str], list[str]]:\n    unknown = [key for key in args if key not in params["properties"] and key not in entry.compat_args]\n    # A compat argument marks a call shape the schema does not describe; the handler owns it.\n    if any(key in entry.compat_args for key in args):\n        return [], unknown\n    return [key for key in params.get("required") or ()\n            if key not in args and key not in entry.self_checked_args], unknown\n\n\ndef _with_choices(key: str, properties: dict) -> str:\n    """*key*, followed by its allowed values when the schema enumerates them."""\n    spec = properties.get(key)\n    choices = spec.get("enum") if isinstance(spec, dict) else None\n    return f"{key} (one of: {\\', \\'.join(map(str, choices))})" if choices else key\n\n\ndef _closed_schema_refusal(entry: Optional[ToolEntry], args: Any) -> Optional[str]:\n    """Refusal for names a third-party schema that closes the object (``additionalProperties:\n    false``) does not declare. zod/pydantic-backed MCP servers advertise that form yet strip\n    unknown keys at parse time, so a wrapped or misspelled call came back as a default success\n    and the model kept the shape all session (port of RooCodeInc/Roomote#2695). Built-in tools\n    keep the warn-and-run contract below; the one that closes its schema checks keys itself."""\n    if entry is None or not isinstance(args, dict) or registry.is_builtin(entry):\n        return None\n    params = entry.schema.get("parameters")\n    if not isinstance(params, dict):\n        return None\n    # An omitted ``properties`` declares no arguments; a non-dict one is malformed and left alone.\n    properties = params.get("properties", {})\n    if (not isinstance(properties, dict) or params.get("additionalProperties") is not False\n            or any(key in params for key in _OPEN_ROOT_KEYWORDS)):\n        return None\n    unknown = [key for key in args if key not in properties]\n    if unknown and entry.dynamic_schema_overrides is not None:\n        # A name the served (dynamic) schema adds was offered to the model: never refuse it.\n        served = _served_parameters(entry, {**params, "properties": properties})\n        if served is None:\n            return None\n        properties = served["properties"]\n        unknown = [key for key in unknown if key not in properties]\n    if not unknown:\n        return None\n    valid = ", ".join(properties) or "none"\n    unwrap = (" Do not wrap the arguments in an \\"arguments\\" field (that shape is only for tool_call);"\n              " pass each one at the top level." if "arguments" in unknown else "")\n    return tool_error(f"{\\', \\'.join(unknown)}: not a parameter of {entry.name}. The tool was NOT invoked. "\n                      f"Valid parameters: {valid}.{unwrap}")\n\n\ndef check_tool_args(entry: Optional[ToolEntry], args: Any) -> tuple[Optional[str], list[str], str]:\n    """``(refusal, unknown, valid)`` for one call: *refusal* is the error result to return\n    instead of running the handler, *unknown* the argument names the schema does not declare,\n    *valid* the declared ones."""\n    if (refusal := _closed_schema_refusal(entry, args)) is not None:\n        return refusal, [], ""\n    if entry is None:\n        return None, [], ""\n    params = _closed_parameters(entry)\n    if params is None or not isinstance(args, dict):\n        return None, [], ""\n    name = entry.name\n    missing, unknown = _missing_and_unknown(entry, params, args)\n    # The registered schema settles the common case; only a finding pays for the dynamic one.\n    if (missing or unknown) and entry.dynamic_schema_overrides is not None:\n        params = _served_parameters(entry, params)\n        if params is None:\n            return None, [], ""\n        missing, unknown = _missing_and_unknown(entry, params, args)\n    valid = ", ".join(params["properties"])\n    if missing:\n        return tool_error(f"{name} is missing required argument(s): "\n                          f"{\\', \\'.join(_with_choices(key, params[\\'properties\\']) for key in missing)}. "\n                          f"The tool was NOT invoked. Valid parameters: {valid}."), [], valid\n    return None, unknown, valid\n\n\ndef flag_unknown_args(result: Any, name: str, unknown: list[str], valid: str) -> Any:\n    """Name *unknown* in the ``_warning`` of a JSON-object result; any other result is\n    returned unchanged."""\n    if not unknown or not isinstance(result, str):\n        return result\n    try:\n        payload = json.loads(result)\n    except ValueError:\n        return result\n    if not isinstance(payload, dict):\n        return result\n    warning = (f"{\\', \\'.join(unknown)}: not a parameter of {name} and was probably ignored. "\n               f"Valid parameters: {valid}.")\n    previous = payload.get("_warning")\n    if previous and (not isinstance(previous, str) or warning in previous):\n        # A structured warning is the tool\\'s own; a repeat is an inline executor that\n        # dispatches through the registry and is checked twice.\n        return result\n    payload["_warning"] = f"{previous}\\\\n{warning}" if previous else warning\n    return json.dumps(payload, ensure_ascii=False)\n\n\ndef call_with_arg_checks(entry: Optional[ToolEntry], args: Any, call: Callable[[Any], Any]) -> Any:\n    """Run ``call(args)`` unless argument validation refuses the call; *args* is passed as received."""\n    refusal, unknown, valid = check_tool_args(entry, args)\n    if refusal is not None:\n        return refusal\n    result = call(args)\n    return flag_unknown_args(result, entry.name, unknown, valid) if (unknown and entry is not None) else result\n'
DISPATCH_SOURCE = '    def dispatch(\n        self, name: str, args: dict, *, scope: Optional[str] = None, **kwargs) -> str | dict:\n        """Execute a tool handler by name: async handlers bridged via ``run_async()``,\n        results normalized, every exception returned as ``{"error": ...}``."""\n        if refusal := hosted_tool_refusal(name):  # deny-by-default in a hosted scope, before any handler\n            return tool_error(refusal)\n        entry = self.get_entry(name, scope=scope)\n        if not entry:\n            return tool_error(f"Unknown tool: {name}")\n        from tools.arg_validation import check_tool_args, flag_unknown_args\n        refusal, unknown, valid = check_tool_args(entry, args)\n        if refusal is not None:\n            return refusal\n        try:\n            # Plugin contract (plugins/AGENTS.md): optional context kwargs (task_id, session_id, user_task,\n            # parent_agent, ...) are signature-inspected like hook payloads, so a narrow ``handle(args)``\n            # plugin handler is not broken by every field the dispatcher injects (#68318).\n            kwargs = _kwargs_accepted_by(entry.handler, kwargs)\n            if entry.is_async:\n                result = run_async(entry.handler(args, **kwargs))\n            else:\n                result = entry.handler(args, **kwargs)\n            return flag_unknown_args(self._normalize_handler_result(name, result), name, unknown, valid)\n        except Exception as e:\n            # exc_info already renders the exception, so keep the message copy bounded.\n            logger.exception("Tool %s dispatch error: %s", name, _bound_error_text(str(e)))\n            # Sanitize so framing tokens/CDATA/fences in exception text aren\\'t structural noise.\n            from storage_user_copy import error_type_name\n            raw = f"Tool execution failed: {error_type_name(e)}: {e}"\n            try:\n                from tools.results import _sanitize_tool_error\n                sanitized = _sanitize_tool_error(raw)\n            except Exception:\n                sanitized = raw  # defensive: never let the sanitizer block error propagation\n            return tool_error(sanitized)\n'

class ToolEntry: pass
class RegistryStub:
    def is_builtin(self, entry):
        # Exact pinned registry.py rule: not mcp-* and handler module root is tools.
        return (not entry.toolset.startswith("mcp-")
                and entry.handler.__module__.partition(".")[0] == "tools")

def tool_error(msg, **kwargs):
    return "TOOL_ERROR:" + msg

registry_mod = types.ModuleType("tools.registry")
registry_mod.ToolEntry = ToolEntry
registry_mod.registry = RegistryStub()
registry_mod.tool_error = tool_error
tools_mod = types.ModuleType("tools")
tools_mod.__path__ = []
sys.modules["tools"] = tools_mod
sys.modules["tools.registry"] = registry_mod

validator_ns = {}
exec(compile(SOURCE, "tools/arg_validation.py@" + PINNED_COMMIT, "exec"), validator_ns)
arg_validation_mod = types.ModuleType("tools.arg_validation")
arg_validation_mod.check_tool_args = validator_ns["check_tool_args"]
arg_validation_mod.flag_unknown_args = validator_ns["flag_unknown_args"]
sys.modules["tools.arg_validation"] = arg_validation_mod

def hosted_tool_refusal(name):
    return None
def _kwargs_accepted_by(handler, kwargs):
    return kwargs
def run_async(awaitable):
    return awaitable
class NullLogger:
    def exception(self, *args, **kwargs):
        pass
logger = NullLogger()
def _bound_error_text(s):
    return s

dispatch_globals = {
    "hosted_tool_refusal": hosted_tool_refusal,
    "tool_error": tool_error,
    "_kwargs_accepted_by": _kwargs_accepted_by,
    "run_async": run_async,
    "logger": logger,
    "_bound_error_text": _bound_error_text,
}
exec(compile("from __future__ import annotations\\n" + textwrap.dedent(DISPATCH_SOURCE),
             "tools/registry.py@" + PINNED_COMMIT + "::ToolRegistry.dispatch", "exec"), dispatch_globals)
dispatch = dispatch_globals["dispatch"]

source_blob = hashlib.sha1(b"blob " + str(len(SOURCE.encode())).encode() + b"\\0" + SOURCE.encode()).hexdigest()
assert source_blob == ARG_VALIDATION_BLOB, (source_blob, ARG_VALIDATION_BLOB)

mcp_calls, builtin_calls = [], []
def mcp_handler(args, **kwargs):
    mcp_calls.append(dict(args))
    return json.dumps({"ok": True})
mcp_handler.__module__ = "tools.mcp_probe"

def builtin_handler(args, **kwargs):
    builtin_calls.append(dict(args))
    return json.dumps({"ok": True})
builtin_handler.__module__ = "tools.delegate_task_tool"

def make_entry(toolset, handler, dynamic, required="declared"):
    return SimpleNamespace(
        name="probe", toolset=toolset, handler=handler, is_async=False,
        schema={"parameters": {"type": "object",
            "properties": {required: {"type": "string"}},
            "required": [required], "additionalProperties": False}},
        dynamic_schema_overrides=dynamic,
        compat_args=frozenset(), self_checked_args=frozenset()
    )

class RegistryInstance:
    def __init__(self, entry):
        self.entry = entry
    def get_entry(self, name, scope=None):
        return self.entry if name == self.entry.name else None
    def _normalize_handler_result(self, name, result):
        return result

def raises():
    raise RuntimeError("dynamic schema unavailable")
def mcp_good_override():
    return {"parameters": {"type": "object",
        "properties": {"declared": {"type": "string"}, "dynamic": {"type": "string"}},
        "required": ["declared"], "additionalProperties": False}}
def static_fallback_override():
    return {"parameters": None}

tests = []
def run_case(name, expected_status, expected_calls, entry, args, call_list):
    call_list.clear()
    result = dispatch(RegistryInstance(entry), "probe", args)
    actual_status = "REFUSED" if isinstance(result, str) and result.startswith("TOOL_ERROR:") else "CALLED"
    actual_calls = len(call_list)
    ok = actual_status == expected_status and actual_calls == expected_calls
    tests.append((name, ok, actual_status, actual_calls))
    assert ok, (name, expected_status, expected_calls, actual_status, actual_calls)

# 1. Non-built-in closed schema without override refuses an unknown name.
run_case("mcp_static_closed_schema_refuses_unknown", "REFUSED", 0,
         make_entry("mcp-probe", mcp_handler, None),
         {"declared":"x","unexpected":"y"}, mcp_calls)

# 2. Positive control: valid dynamic schema explicitly adds the supplied name.
run_case("mcp_dynamic_schema_positive_control", "CALLED", 1,
         make_entry("mcp-probe", mcp_handler, mcp_good_override),
         {"declared":"x","dynamic":"y"}, mcp_calls)

# 3. Raising callback suppresses the non-built-in closed-schema refusal.
run_case("mcp_raising_override_fails_open", "CALLED", 1,
         make_entry("mcp-probe", mcp_handler, raises),
         {"declared":"x","unexpected":"y"}, mcp_calls)

# 4. Callback returning None raises at .get() and has the same fail-open result.
run_case("mcp_none_override_fails_open", "CALLED", 1,
         make_entry("mcp-probe", mcp_handler, lambda: None),
         {"declared":"x","unexpected":"y"}, mcp_calls)

# 5. Well-formed outer override with parameters=None uses the static closed schema.
run_case("mcp_non_dict_parameters_uses_static_schema", "REFUSED", 0,
         make_entry("mcp-probe", mcp_handler, static_fallback_override),
         {"declared":"x","unexpected":"y"}, mcp_calls)

# 6. Built-in static required-argument gate refuses a missing field.
run_case("builtin_static_required_gate_refuses_missing", "REFUSED", 0,
         make_entry("delegation", builtin_handler, None, required="required_field"),
         {"other":"x"}, builtin_calls)

# 7. Built-in dynamic callback failure bypasses that missing-required gate.
run_case("builtin_raising_override_fails_open", "CALLED", 1,
         make_entry("delegation", builtin_handler, raises, required="required_field"),
         {"other":"x"}, builtin_calls)

print("ENV=" + platform.python_version() + " " + platform.platform())
print("PINNED_COMMIT=" + PINNED_COMMIT)
print("ARG_VALIDATION_GIT_BLOB_SHA1=" + source_blob)
print("REGISTRY_SOURCE_BLOB=" + REGISTRY_BLOB)
for name, ok, status, calls in tests:
    print(f"CASE={name} verdict={'PASS' if ok else 'FAIL'} status={status} handler_calls={calls}")
print(f"ASSERTIONS={len(tests)*2}/{len(tests)*2} PASS")
print("MCP_DYNAMIC_OVERRIDE_EXCEPTION=FAIL_OPEN_REPRODUCED")
print("BUILTIN_DYNAMIC_OVERRIDE_MISSING_REQUIRED=FAIL_OPEN_REPRODUCED")
print("C2=STOP_NON_EXECUTED")
print("MODEL_RUNTIME_PROVIDER_ORACLE=NOT_EXERCISED")
