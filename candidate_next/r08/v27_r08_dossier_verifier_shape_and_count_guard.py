"""R08 dossier verifier enforcing mission count and required shape.

Drop-in guard exposing controller contract: main(argv)->int, run(path)->dict.
"""
import json, sys
from pathlib import Path

MIN_MISSIONS = 1
MAX_MISSIONS = 2
TITLE_MIN = 6
TITLE_MAX = 140


def verify_dossier(dossier):
    """Return list of diagnostic strings; empty list means valid."""
    errors = []
    if not isinstance(dossier, dict):
        return [f"dossier must be a dict, got {type(dossier).__name__}"]
    missions = dossier.get("missions")
    if missions is None or not isinstance(missions, list):
        return ["field 'missions' is missing or not a list"]
    if len(missions) < MIN_MISSIONS:
        errors.append(f"field 'missions' must contain at least {MIN_MISSIONS} mission")
    if len(missions) > MAX_MISSIONS:
        errors.append(f"field 'missions' contains {len(missions)} entries; maximum allowed is {MAX_MISSIONS}")
    for i, m in enumerate(missions):
        p = f"missions[{i}]"
        if not isinstance(m, dict):
            errors.append(f"{p} must be a dict, got {type(m).__name__}")
            continue
        for field in ("target_functions", "source_refs", "integration_targets"):
            v = m.get(field)
            if v is None or not isinstance(v, list) or len(v) == 0:
                errors.append(f"{p}.{field} must be a non-empty list")
        title = m.get("title")
        if not isinstance(title, str) or len(title) < TITLE_MIN or len(title) > TITLE_MAX:
            errors.append(f"{p}.title must be a string of length {TITLE_MIN}..{TITLE_MAX}")
        deps = m.get("deps")
        if deps is not None and not isinstance(deps, list):
            errors.append(f"{p}.deps must be a list")
    return errors


def run(dossier_path):
    """Structured verification result matching controller contract."""
    p = Path(dossier_path)
    if not p.exists():
        return {"valid": False, "errors": [f"file not found: {dossier_path}"], "diagnostics": []}
    try:
        data = json.loads(p.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        return {"valid": False, "errors": [f"cannot load: {exc}"], "diagnostics": []}
    errors = verify_dossier(data)
    return {"valid": len(errors) == 0, "errors": errors, "diagnostics": errors}


def main(argv):
    """CLI entry: python3 module.py <dossier.json>. Returns 0 valid, 1 invalid, 2 usage."""
    if len(argv) < 2:
        print("usage: module.py <dossier.json>", file=sys.stderr)
        return 2
    result = run(argv[1])
    for d in result["diagnostics"]:
        print(f"FAIL: {d}", file=sys.stderr)
    return 0 if result["valid"] else 1


verify_file = run
