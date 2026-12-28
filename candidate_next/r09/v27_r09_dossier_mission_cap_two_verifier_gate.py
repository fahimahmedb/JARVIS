"""Dossier verifier gate enforcing the two-mission controller cap."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Iterable

MISSION_CAP = 2
REQUIRED_MISSION_KEYS = ("mission_id", "role", "objective")
SCHEMA_OK = "DOSSIER_SCHEMA_OK"


def validate_schema(dossier: Any) -> list[str]:
    """Return schema errors without evaluating the mission cap."""
    if not isinstance(dossier, dict):
        return ["dossier must be a JSON object"]
    missions = dossier.get("missions")
    if not isinstance(missions, list):
        return ["dossier.missions must be a list"]

    errors: list[str] = []
    for index, mission in enumerate(missions):
        prefix = f"missions[{index}]"
        if not isinstance(mission, dict):
            errors.append(f"{prefix} must be an object")
            continue
        for key in REQUIRED_MISSION_KEYS:
            if key not in mission or mission[key] in (None, ""):
                errors.append(f"{prefix}.{key} is required")
    return errors


def validate_mission_cap(missions: Iterable[Any]) -> list[str]:
    """Return an error when the mission count exceeds the controller cap."""
    count = len(list(missions))
    if count <= MISSION_CAP:
        return []
    return [
        f"mission cap exceeded: two-mission controller cap allows at most "
        f"{MISSION_CAP} missions (got {count})"
    ]


def verify_dossier(dossier: Any) -> tuple[bool, list[str]]:
    """Validate schema first, then apply the cap; return (ok, errors)."""
    schema_errors = validate_schema(dossier)
    if schema_errors:
        return False, schema_errors
    cap_errors = validate_mission_cap(dossier["missions"])
    return (not cap_errors), cap_errors


def _load_dossier(path: str) -> Any:
    text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    return json.loads(text)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print("usage: verifier <dossier.json | ->", file=sys.stderr)
        return 2
    try:
        dossier = _load_dossier(args[0])
    except (OSError, json.JSONDecodeError) as exc:
        print(f"schema error: unable to load dossier: {exc}", file=sys.stderr)
        return 1

    ok, errors = verify_dossier(dossier)
    if not ok:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    print(SCHEMA_OK)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
