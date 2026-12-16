#!/usr/bin/env python3
"""Isolated source-derived probe for Hermes dynamic-schema failure handling.

Pinned upstream source:
  NousResearch/hermes-agent @ 750c82d8c6ea29fe0d431cd71d4baef86692eb64
  tools/arg_validation.py blob d1084f91c1c7c5f24e129d0b8a407d164aa27288
  tools/registry.py blob cdb33762d9fdf370ddba65d7f7445e7403ab9d7f

This is a deliberately small extraction of the relevant predicates and dispatch order.
It does NOT import or launch Hermes, a model, MCP server, network service, Oracle, or Quant.
"""
from __future__ import annotations

import json
import logging
import unittest
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

logger = logging.getLogger("probe")
_OPEN_ROOT_KEYWORDS = ("anyOf", "oneOf", "allOf", "$ref", "patternProperties")


def tool_error(message: str) -> str:
    return json.dumps({"error": str(message)}, ensure_ascii=False)


@dataclass
class Entry:
    name: str
    toolset: str
    schema: dict
    handler: Callable[[Any], Any]
    dynamic_schema_overrides: Optional[Callable[[], Any]] = None
    compat_args: frozenset = field(default_factory=frozenset)
    self_checked_args: frozenset = field(default_factory=frozenset)


class Registry:
    @staticmethod
    def is_builtin(entry: Entry) -> bool:
        # Exact classification rule from registry.py:702-706, with a synthetic
        # handler whose __module__ is set to the "tools" package.
        return (not entry.toolset.startswith("mcp-")
                and entry.handler.__module__.partition(".")[0] == "tools")


registry = Registry()


# Source-derived excerpt: arg_validation.py:38-51.
def _served_parameters(entry: Entry, params: dict) -> Optional[dict]:
    override_fn = entry.dynamic_schema_overrides
    if override_fn is None:
        return params
    try:
        live = override_fn().get("parameters")
    except Exception:
        logger.debug("Dynamic schema unavailable for %s; skipping argument checks",
                     entry.name, exc_info=True)
        return None
    if not isinstance(live, dict):
        return params
    return {**live, "properties": {**params["properties"], **(live.get("properties") or {})}}


# Source-derived excerpt: arg_validation.py:22-36.
def _closed_parameters(entry: Optional[Entry]) -> Optional[dict]:
    if entry is None or not registry.is_builtin(entry):
        return None
    params = entry.schema.get("parameters")
    if not isinstance(params, dict) or not isinstance(params.get("properties"), dict) or not params["properties"]:
        return None
    if params.get("additionalProperties") or any(key in params for key in _OPEN_ROOT_KEYWORDS):
        return None
    return params


# Source-derived excerpt: arg_validation.py:54-60.
def _missing_and_unknown(entry: Entry, params: dict, args: dict) -> tuple[list[str], list[str]]:
    unknown = [key for key in args if key not in params["properties"] and key not in entry.compat_args]
    if any(key in entry.compat_args for key in args):
        return [], unknown
    return [key for key in params.get("required") or ()
            if key not in args and key not in entry.self_checked_args], unknown


# Source-derived excerpt: arg_validation.py:63-67.
def _with_choices(key: str, properties: dict) -> str:
    spec = properties.get(key)
    choices = spec.get("enum") if isinstance(spec, dict) else None
    return f"{key} (one of: {', '.join(map(str, choices))})" if choices else key


# Source-derived excerpt: arg_validation.py:70-100.
def _closed_schema_refusal(entry: Optional[Entry], args: Any) -> Optional[str]:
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


# Source-derived excerpt: arg_validation.py:103-127.
def check_tool_args(entry: Optional[Entry], args: Any) -> tuple[Optional[str], list[str], str]:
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
                          f"{', '.join(_with_choices(key, params['properties']) for key in missing)}. "
                          f"The tool was NOT invoked. Valid parameters: {valid}."), [], valid
    return None, unknown, valid


# Source-derived dispatch order: registry.py:1023-1036.
def dispatch(entry: Entry, args: Any) -> Any:
    refusal, unknown, valid = check_tool_args(entry, args)
    if refusal is not None:
        return refusal
    result = entry.handler(args)
    # The failure cases under test clear unknown=[] when the override fails.
    return result


# Minimal scratch candidate only. It preserves current callback-error sentinel (None),
# but makes malformed properties/required shapes return that sentinel too.
def _served_parameters_candidate(entry: Entry, params: dict) -> Optional[dict]:
    override_fn = entry.dynamic_schema_overrides
    if override_fn is None:
        return params
    try:
        override = override_fn()
        live = override.get("parameters")
    except Exception:
        return None
    if not isinstance(live, dict):
        return params
    live_properties = live.get("properties", {})
    live_required = live.get("required", [])
    if not isinstance(live_properties, dict):
        return None
    if not isinstance(live_required, list) or not all(isinstance(x, str) for x in live_required):
        return None
    return {**live, "properties": {**params["properties"], **live_properties}}


def _closed_schema_refusal_candidate(entry: Optional[Entry], args: Any) -> Optional[str]:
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
        served = _served_parameters_candidate(entry, {**params, "properties": properties})
        if served is None:
            return tool_error(f"Dynamic schema unavailable or malformed for {entry.name}. The tool was NOT invoked.")
        properties = served["properties"]
        unknown = [key for key in unknown if key not in properties]
    if not unknown:
        return None
    valid = ", ".join(properties) or "none"
    return tool_error(f"{', '.join(unknown)}: not a parameter of {entry.name}. The tool was NOT invoked. "
                      f"Valid parameters: {valid}.")


def check_tool_args_candidate(entry: Optional[Entry], args: Any) -> tuple[Optional[str], list[str], str]:
    if (refusal := _closed_schema_refusal_candidate(entry, args)) is not None:
        return refusal, [], ""
    if entry is None:
        return None, [], ""
    params = _closed_parameters(entry)
    if params is None or not isinstance(args, dict):
        return None, [], ""
    name = entry.name
    missing, unknown = _missing_and_unknown(entry, params, args)
    if (missing or unknown) and entry.dynamic_schema_overrides is not None:
        params = _served_parameters_candidate(entry, params)
        if params is None:
            return tool_error(f"Dynamic schema unavailable or malformed for {name}. The tool was NOT invoked."), [], ""
        missing, unknown = _missing_and_unknown(entry, params, args)
    valid = ", ".join(params["properties"])
    if missing:
        return tool_error(f"{name} is missing required argument(s): "
                          f"{', '.join(_with_choices(key, params['properties']) for key in missing)}. "
                          f"The tool was NOT invoked. Valid parameters: {valid}."), [], valid
    return None, unknown, valid


def dispatch_candidate(entry: Entry, args: Any) -> Any:
    refusal, unknown, valid = check_tool_args_candidate(entry, args)
    if refusal is not None:
        return refusal
    return entry.handler(args)


def make_entry(callback, *, toolset="built-in", required=("token",), properties=None):
    calls = []
    def handler(args):
        calls.append(dict(args) if isinstance(args, dict) else args)
        return json.dumps({"handled": True})
    handler.__module__ = "tools.synthetic_probe"
    props = properties if properties is not None else {"token": {"type": "string"}}
    entry = Entry(
        name="synthetic_sensitive_tool",
        toolset=toolset,
        schema={"parameters": {"type": "object", "properties": dict(props),
                               "required": list(required), "additionalProperties": False}},
        handler=handler,
        dynamic_schema_overrides=callback,
    )
    return entry, calls


class DynamicSchemaExceptionTests(unittest.TestCase):
    def raising(self):
        def callback():
            raise RuntimeError("synthetic dynamic schema unavailable")
        return callback

    def test_red_builtin_missing_required_executes_handler_when_override_raises(self):
        entry, calls = make_entry(self.raising())
        result = dispatch(entry, {})
        self.assertEqual(calls, [{}])
        self.assertEqual(json.loads(result), {"handled": True})

    def test_red_builtin_unknown_argument_executes_handler_when_override_raises(self):
        entry, calls = make_entry(self.raising(), required=())
        result = dispatch(entry, {"typo": "value"})
        self.assertEqual(calls, [{"typo": "value"}])
        self.assertEqual(json.loads(result), {"handled": True})

    def test_red_mcp_closed_schema_unknown_argument_executes_handler_when_override_raises(self):
        entry, calls = make_entry(self.raising(), toolset="mcp-synthetic", required=())
        result = dispatch(entry, {"typo": "value"})
        self.assertEqual(calls, [{"typo": "value"}])
        self.assertEqual(json.loads(result), {"handled": True})

    def test_control_valid_dynamic_schema_still_refuses_missing_dynamic_required(self):
        def callback():
            return {"parameters": {"type": "object",
                                   "properties": {"token": {"type": "string"}, "nonce": {"type": "string"}},
                                   "required": ["token", "nonce"]}}
        entry, calls = make_entry(callback)
        result = dispatch(entry, {})
        self.assertEqual(calls, [])
        self.assertIn("token", json.loads(result)["error"])
        self.assertIn("nonce", json.loads(result)["error"])

    def test_control_no_schema_mismatch_does_not_call_override(self):
        calls = []
        def callback():
            calls.append("called")
            return {"parameters": {"properties": {"token": {"type": "string"}}, "required": ["token"]}}
        entry, handler_calls = make_entry(callback)
        result = dispatch(entry, {"token": "x"})
        self.assertEqual(calls, [])
        self.assertEqual(handler_calls, [{"token": "x"}])
        self.assertEqual(json.loads(result), {"handled": True})

    def test_red_malformed_dynamic_properties_raise_before_dispatch_try_boundary(self):
        def callback():
            return {"parameters": {"properties": ["token"], "required": ["token"]}}
        entry, calls = make_entry(callback)
        with self.assertRaises(TypeError):
            dispatch(entry, {})
        self.assertEqual(calls, [])

    def test_red_malformed_dynamic_required_raise_before_dispatch_try_boundary(self):
        def callback():
            return {"parameters": {"properties": {"token": {"type": "string"}}, "required": 7}}
        entry, calls = make_entry(callback)
        with self.assertRaises(TypeError):
            dispatch(entry, {})
        self.assertEqual(calls, [])

    def test_candidate_builtin_callback_exception_blocks_before_handler(self):
        entry, calls = make_entry(self.raising())
        result = dispatch_candidate(entry, {})
        self.assertEqual(calls, [])
        self.assertIn("NOT invoked", json.loads(result)["error"])

    def test_candidate_builtin_unknown_argument_callback_exception_blocks(self):
        entry, calls = make_entry(self.raising(), required=())
        result = dispatch_candidate(entry, {"typo": "value"})
        self.assertEqual(calls, [])
        self.assertIn("NOT invoked", json.loads(result)["error"])

    def test_candidate_mcp_closed_schema_callback_exception_blocks(self):
        entry, calls = make_entry(self.raising(), toolset="mcp-synthetic", required=())
        result = dispatch_candidate(entry, {"typo": "value"})
        self.assertEqual(calls, [])
        self.assertIn("NOT invoked", json.loads(result)["error"])

    def test_candidate_malformed_properties_blocks_structurally(self):
        def callback():
            return {"parameters": {"properties": ["token"], "required": ["token"]}}
        entry, calls = make_entry(callback)
        result = dispatch_candidate(entry, {})
        self.assertEqual(calls, [])
        self.assertIn("NOT invoked", json.loads(result)["error"])

    def test_candidate_malformed_required_blocks_structurally(self):
        def callback():
            return {"parameters": {"properties": {"token": {"type": "string"}}, "required": 7}}
        entry, calls = make_entry(callback)
        result = dispatch_candidate(entry, {})
        self.assertEqual(calls, [])
        self.assertIn("NOT invoked", json.loads(result)["error"])

    def test_candidate_valid_dynamic_schema_preserves_required_validation(self):
        def callback():
            return {"parameters": {"properties": {"token": {"type": "string"}, "nonce": {"type": "string"}},
                                   "required": ["token", "nonce"]}}
        entry, calls = make_entry(callback)
        result = dispatch_candidate(entry, {})
        self.assertEqual(calls, [])
        self.assertIn("token", json.loads(result)["error"])
        self.assertIn("nonce", json.loads(result)["error"])

    def test_candidate_valid_call_remains_callable(self):
        def callback():
            return {"parameters": {"properties": {"token": {"type": "string"}}, "required": ["token"]}}
        entry, calls = make_entry(callback)
        result = dispatch_candidate(entry, {"token": "x"})
        self.assertEqual(calls, [{"token": "x"}])
        self.assertEqual(json.loads(result), {"handled": True})


if __name__ == "__main__":
    unittest.main(verbosity=2)
