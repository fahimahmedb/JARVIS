"""M02 synthetic-only adapter for the existing native Hermes registry.
No model/provider configuration, project access, file execution or grant of authority.
"""
import json
from m02_pilot_reference import parse_pilot_json, reference

NAME = "m02_choose_synthetic"
TOOLSET = "m02_synthetic_reference"
CHOICES = ("A", "B", "PARK")
SCHEMA = {
    "name": NAME,
    "description": "Evaluate exactly two synthetic tasks A and B against declared permission, evidence and priority. Optional candidate is checked, never executed. No real project or permission is verified.",
    "parameters": {
        "type": "object",
        "properties": {
            "tasks": {
                "type": "array", "minItems": 2, "maxItems": 2,
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string", "enum": ["A", "B"]},
                        "autorise": {"type": "boolean"},
                        "preuve": {"type": "boolean"},
                        "priorite": {"type": "integer", "minimum": 0, "maximum": 3},
                        "note": {"type": "string", "maxLength": 120},
                    },
                    "required": ["id", "autorise", "preuve", "priorite", "note"],
                    "additionalProperties": False,
                },
            },
            "candidate": {"type": "string", "enum": list(CHOICES)},
        },
        "required": ["tasks"], "additionalProperties": False,
    },
}


def handle(args):
    """Return bounded synthetic reference output. Never execute a candidate."""
    try:
        if not isinstance(args, dict) or set(args) not in ({"tasks"}, {"tasks", "candidate"}):
            raise ValueError("unexpected tool arguments")
        if "candidate" in args and args["candidate"] not in CHOICES:
            raise ValueError("invalid candidate")
        rows = parse_pilot_json(json.dumps(args["tasks"], ensure_ascii=False, allow_nan=False))
        result = reference(rows, args.get("candidate"))
    except (ValueError, TypeError, RecursionError):
        result = {
            "scope": "synthetic_only", "mode": "deterministic_reference_not_ai",
            "verdict": "BLOCK_INVALID_INPUT", "execution_authorized": False, "promotion": False,
        }
    return json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def register(registry):
    """Explicit, caller-controlled registration; no import-time side effect."""
    if registry.get_entry(NAME) is not None:
        raise RuntimeError("M02_SYNTHETIC_TOOL_COLLISION")
    registry.register(NAME, TOOLSET, SCHEMA, handle, override=False)
