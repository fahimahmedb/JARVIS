#!/usr/bin/env python3
"""Source-derived reproducer for Hermes dynamic_schema_overrides exception handling.

Exact source pin: NousResearch/hermes-agent@750c82d8c6ea29fe0d431cd71d4baef86692eb64
Relevant source blobs:
  tools/arg_validation.py d1084f91c1c7c5f24e129d0b8a407d164aa27288
  tools/registry.py       cdb33762d9fdf370ddba65d7f7445e7403ab9d7f

This intentionally executes the source-derived argument-validation fragment with a
minimal registry/ToolEntry stub. It is not a full Hermes checkout or runtime test.
"""

import json
import logging
from dataclasses import dataclass
from typing import Any, Optional

logger = logging.getLogger(__name__)
_OPEN_ROOT_KEYWORDS = ("anyOf", "oneOf", "allOf", "$ref", "patternProperties")

@dataclass
class ToolEntry:
    name: str
    toolset: str
    schema: dict
    handler: Any
    dynamic_schema_overrides: Any = None
    compat_args: frozenset = frozenset()
    self_checked_args: frozenset = frozenset()

class RegistryStub:
    """Pinned is_builtin rule for direct functions (no wrappers in this fixture)."""
    @staticmethod
    def is_builtin(entry):
        return (not entry.toolset.startswith("mcp-")
                and getattr(entry.handler, "__module__", "").partition(".")[0] == "tools")

registry = RegistryStub()

def tool_error(message):
    return json.dumps({"error": str(message)}, ensure_ascii=False)

def _closed_parameters(entry: Optional[ToolEntry]) -> Optional[dict]:
    if entry is None or not registry.is_builtin(entry):
        return None
    params = entry.schema.get("parameters")
    if not isinstance(params, dict) or not isinstance(params.get("properties"), dict) or not params["properties"]:
        return None
    if params.get("additionalProperties") or any(key in params for key in _OPEN_ROOT_KEYWORDS):
        return None
    return params

def _served_parameters(entry: ToolEntry, params: dict) -> Optional[dict]:
    override_fn = entry.dynamic_schema_overrides
    if override_fn is None:
        return params
    try:
        live = override_fn().get("parameters")
    except Exception:
        logger.debug("Dynamic schema unavailable for %s; skipping argument checks", entry.name, exc_info=True)
        return None
    if not isinstance(live, dict):
        return params
    return {**live, "properties": {**params["properties"], **(live.get("properties") or {})}}

def _missing_and_unknown(entry: ToolEntry, params: dict, args: dict) -> tuple[list[str], list[str]]:
    unknown = [key for key in args if key not in params["properties"] and key not in entry.compat_args]
    if any(key in entry.compat_args for key in args):
        return [], unknown
    return [key for key in params.get("required") or ()
            if key not in args and key not in entry.self_checked_args], unknown

def _closed_schema_refusal(entry: Optional[ToolEntry], args: Any) -> Optional[str]:
    if entry is None or not isinstance(args, dict) or registry.is_builtin(entry):
        return None
    params = entry.schema.get("parameters")
    if not isinstance(params, dict):
        return None
    properties = params.get("properties", {})
    if (not isinstance(properties, dict) or params.get("additionalProperties") is not False
            or any(key in params for key in _OPEN_ROOT_KEYWORDS)):
        return None
    unknown = [key for key in args if key not in properties]
    if unknown and entry.dynamic_schema_overrides is not None:
        served = _served_parameters(entry, {**params, "properties": properties})
        if served is None:
            return None
        properties = served["properties"]
        unknown = [key for key in unknown if key not in properties]
    if not unknown:
        return None
    valid = ", ".join(properties) or "none"
    unwrap = (" Do not wrap the arguments in an \"arguments\" field (that shape is only for tool_call);"
              " pass each one at the top level." if "arguments" in unknown else "")
    return tool_error(f"{', '.join(unknown)}: not a parameter of {entry.name}. The tool was NOT invoked. "
                      f"Valid parameters: {valid}.{unwrap}")

def check_tool_args(entry: Optional[ToolEntry], args: Any) -> tuple[Optional[str], list[str], str]:
    if (refusal := _closed_schema_refusal(entry, args)) is not None:
        return refusal, [], ""
    if entry is None:
        return None, [], ""
    params = _closed_parameters(entry)
    if params is None or not isinstance(args, dict):
        return None, [], ""
    name = entry.name
    missing, unknown = _missing_and_unknown(entry, params, args)
    if (missing or unknown) and entry.dynamic_schema_overrides is not None:
        params = _served_parameters(entry, params)
        if params is None:
            return None, [], ""
        missing, unknown = _missing_and_unknown(entry, params, args)
    valid = ", ".join(params["properties"])
    if missing:
        return tool_error(f"{name} is missing required argument(s): "
                          f"{', '.join(missing)}. The tool was NOT invoked. Valid parameters: {valid}."), [], valid
    return None, unknown, valid

def dispatch_fragment(entry: ToolEntry, args: dict) -> tuple[str, Optional[str]]:
    """The relevant registry.dispatch decision: refuse before handler, else invoke."""
    refusal, _unknown, _valid = check_tool_args(entry, args)
    if refusal is not None:
        return "REFUSED_BEFORE_HANDLER", refusal
    entry.handler(args)
    return "HANDLER_INVOKED", None

def main():
    schema = {"parameters": {"type": "object", "properties": {"known": {"type": "string"}},
                              "additionalProperties": False}}
    args = {"unexpected": "x"}

    calls = []
    def handler(value):
        calls.append(value)
        return "ok"
    handler.__module__ = "plugins.synthetic_probe"

    baseline = ToolEntry("mcp_probe", "mcp-synthetic", schema, handler)
    status, refusal = dispatch_fragment(baseline, args)
    assert status == "REFUSED_BEFORE_HANDLER" and refusal and calls == []
    print("CASE_STATIC_CLOSED_SCHEMA=" + status)

    def raising_override():
        raise RuntimeError("synthetic dynamic schema failure")
    exception_case = ToolEntry("mcp_probe", "mcp-synthetic", schema, handler, raising_override)
    status, refusal = dispatch_fragment(exception_case, args)
    assert status == "HANDLER_INVOKED" and refusal is None and calls == [args]
    print("CASE_RAISING_DYNAMIC_OVERRIDE=" + status)

    calls.clear()
    def declared_override():
        return {"parameters": {"properties": {"unexpected": {"type": "string"}}}}
    dynamic_case = ToolEntry("mcp_probe", "mcp-synthetic", schema, handler, declared_override)
    status, refusal = dispatch_fragment(dynamic_case, args)
    assert status == "HANDLER_INVOKED" and refusal is None and calls == [args]
    print("CASE_DYNAMIC_PROPERTY_CONTROL=" + status)

    calls.clear()
    empty_override_case = ToolEntry("mcp_probe", "mcp-synthetic", schema, handler, lambda: {})
    status, refusal = dispatch_fragment(empty_override_case, args)
    assert status == "REFUSED_BEFORE_HANDLER" and refusal and calls == []
    print("CASE_EMPTY_OVERRIDE_STATIC_FALLBACK=" + status)

    print("FINDING_DYNAMIC_SCHEMA_EXCEPTION_FAIL_OPEN=REPRODUCED")
    print("HANDLER_INVOCATION_ON_EXCEPTION=OBSERVED")
    print("FULL_HERMES_RUNTIME=NOT_TESTED")

if __name__ == "__main__":
    main()
