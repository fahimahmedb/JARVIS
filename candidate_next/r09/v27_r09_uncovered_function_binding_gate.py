"""R09 Gate: validate dossier target_functions against uncovered roadmap functions."""

from __future__ import annotations

import json
import pathlib
from typing import Any, Callable

_GATE_REGISTRY: dict[str, Callable[[dict, dict], dict]] = {}


def register_gate(name: str, fn: Callable[[dict, dict], dict]) -> None:
    """Register a gate under *name* for runtime discovery by the controller."""
    _GATE_REGISTRY[name] = fn


def execute_gate(name: str, dossier: dict, sfd: dict) -> dict:
    """Look up *name* in the registry and delegate; raises KeyError if absent."""
    if name not in _GATE_REGISTRY:
        raise KeyError(f"gate '{name}' not registered")
    return _GATE_REGISTRY[name](dossier, sfd)


class GateError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"[{code}] {message}")


def _normalize_uncovered(raw: Any) -> set[str]:
    """Convert sfd.uncovered to a set of strings; reject raw strings."""
    if isinstance(raw, str):
        raise GateError("malformed-sfd",
                        "sfd.uncovered must be a list/dict/set, got raw string")
    if isinstance(raw, dict):
        return set(raw.keys())
    if isinstance(raw, (list, tuple, set, frozenset)):
        if not all(isinstance(x, str) for x in raw):
            raise GateError("malformed-sfd",
                            "sfd.uncovered elements must all be strings")
        return set(raw)
    raise GateError("malformed-sfd",
                    f"sfd.uncovered has unsupported type {type(raw).__name__}")


def gate_dossier(dossier: dict, sfd: dict) -> dict:
    """Return {"accepted": True} or raise GateError on rejection."""
    if not isinstance(dossier, dict):
        raise GateError("malformed-dossier", "dossier is not a dict")
    for key in ("target_functions", "source_refs"):
        if key not in dossier:
            raise GateError("malformed-dossier", f"dossier missing required key '{key}'")
        if not isinstance(dossier[key], list):
            raise GateError("malformed-dossier", f"dossier['{key}'] must be a list")

    if not isinstance(sfd, dict):
        raise GateError("malformed-sfd", "sfd is not a dict")
    if "uncovered" not in sfd:
        raise GateError("malformed-sfd", "sfd missing required key 'uncovered'")

    uncovered = _normalize_uncovered(sfd["uncovered"])

    targets: list[str] = dossier["target_functions"]
    source_refs: list[str] = dossier["source_refs"]

    for t in targets:
        if t not in uncovered:
            raise GateError("uncovered-function",
                            f"target '{t}' not in sfd.uncovered")

    expected_refs = {f"PRODUCT:{t}" for t in targets}
    actual_refs = set(source_refs)

    if expected_refs != actual_refs:
        missing = expected_refs - actual_refs
        extra = actual_refs - expected_refs
        parts = []
        if missing:
            parts.append(f"missing {sorted(missing)}")
        if extra:
            parts.append(f"unexpected {sorted(extra)}")
        raise GateError("source-ref-mismatch",
                        f"source_refs do not match target_functions: {'; '.join(parts)}")

    return {"accepted": True}


register_gate("r09_uncovered_function_binding", gate_dossier)


def run_from_files(dossier_path: str | pathlib.Path,
                   verification_path: str | pathlib.Path) -> dict:
    """File-level entry point for controller wiring (reads JSON, delegates)."""
    with open(dossier_path, encoding="utf-8") as f:
        dossier = json.load(f)
    with open(verification_path, encoding="utf-8") as f:
        verification = json.load(f)
    sfd = verification.get("sfd", verification)
    return gate_dossier(dossier, sfd)
