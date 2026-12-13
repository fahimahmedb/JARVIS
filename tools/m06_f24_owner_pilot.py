#!/usr/bin/env python3
"""OWNER pilot F24: synthetic-only, offline, no Hermes installation required.
Uses exact pinned source excerpts + the existing roundtrip DEV implementation.
No model, external service, project data, or persistent state is admitted.
"""
import argparse
import contextlib
import hashlib
import importlib.util
import logging
import os
from pathlib import Path
import sys
import tempfile
import types

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "m06_f24_pilot_assets"
PINS = {
    "m06_f24_snapshot_dev.py": "2abb73366e635973ffb1c1a8f2db3ee214bf614f",
    "m06_f24_strict_patch.py": "09daa7cea2a75582d4ac30d497c02db098cafeef",
    "m06_f24_roundtrip_dev.py": "938303e1a90751f4d6693e598bf98e5ae3784063",
    "m06_f24_pilot_assets/backup_subset.py": "583897c1313acb71565bc80703c18e51175ae9cb",
    "m06_f24_pilot_assets/atomic_subset.py": "33dea1cffbb5fbe34ccea63f73876c76640c7eae",
    "m06_f24_pilot_assets/restore_subset.py": "97cf8c190ee5aeb9df3c5dc05a600c17d7e642c3",
    "m06_f24_pilot_assets/m06_f24_restore_guard_excerpt.py": "6aff5c5c9e218343adba200855aec8c9d4533025",
}
SCENARIOS = {
    "nominal": ("nominal",),
    "recuperation": ("failed_capture_recover_previous",),
    "corruption": ("tampered_transfer",),
    "all": ("nominal", "failed_capture_recover_previous", "tampered_transfer"),
}


def verified_bytes():
    data = {}
    for name, expected in PINS.items():
        path = ROOT / name
        if path.is_symlink() or path.resolve() != path.absolute():
            raise ValueError(f"fichier non canonique: {name}")
        raw = path.read_bytes()
        actual = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        if actual != expected:
            raise ValueError(f"empreinte non conforme: {name}")
        data[name] = raw
    return data


def load(name, filename, data):
    # Execute only the bytes verified above; do not import a shadow module.
    module = types.ModuleType(name)
    module.__file__ = str(ROOT / filename)
    sys.modules[name] = module
    exec(compile(data[filename], module.__file__, "exec"), module.__dict__)
    return module


def run(data, scenarios):
    cap = load("m06_f24_snapshot_dev", "m06_f24_snapshot_dev.py", data)
    patch = load("m06_f24_strict_patch", "m06_f24_strict_patch.py", data)
    guard = load("m06_f24_restore_dev", "m06_f24_pilot_assets/m06_f24_restore_guard_excerpt.py", data)
    roundtrip = load("m06_f24_roundtrip_dev", "m06_f24_roundtrip_dev.py", data)
    candidate = patch.patch_text(data["m06_f24_pilot_assets/backup_subset.py"].decode()).encode()
    if hashlib.sha256(candidate).hexdigest() != "52df7a28d51bbbcd077fac095dccb456485890c005731aafe9cd4e074f2acd6a":
        raise ValueError("candidat extrait non conforme")
    scope = cap.make_scope(candidate, data["m06_f24_pilot_assets/atomic_subset.py"])
    # Same explicit test doubles as the canonical non-DB witness. No DB/auth/real home.
    @contextlib.contextmanager
    def maintenance(_homes):
        yield
    gateway = types.ModuleType("gateway")
    ownership = types.ModuleType("gateway.runtime_ownership")
    ownership.exclusive_maintenance = maintenance
    sys.modules["gateway"] = gateway
    sys.modules["gateway.runtime_ownership"] = ownership
    env = dict(guard.__dict__, Optional=__import__("typing").Optional,
               _quick_snapshot_root=scope["_quick_snapshot_root"],
               _is_trusted_root_auth_alias=lambda *_: False,
               _restore_destination_epoch=cap.outside_scope,
               _safe_restore_db=cap.outside_scope, _restore_auth_json=cap.outside_scope,
               drop_other_access=lambda p: p.chmod(0o600))
    cap.load_selected(data["m06_f24_pilot_assets/restore_subset.py"],
                      {"_snapshot_epochs_restorable", "quick_snapshot_dir",
                       "_restore_quick_snapshot_exclusive", "_restore_snapshot_entry"},
                      env, "restore_subset.py")
    return roundtrip.run_roundtrip(scope, env["_restore_quick_snapshot_exclusive"], scenarios)


def main():
    parser = argparse.ArgumentParser(description="Pilote F24 OWNER : projets fictifs A/B, restauration en quarantaine.")
    parser.add_argument("--scenario", choices=tuple(SCENARIOS), default="all")
    args = parser.parse_args()
    if not __debug__ or sys.version_info < (3, 11) or os.name != "posix":
        print("PILOT_REFUSED: Python 3.11+ POSIX sans optimisation requis", file=sys.stderr)
        return 2
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    try:
        data = verified_bytes()
        # macOS temp paths may use a symlink (/var -> /private/var).
        tempfile.tempdir = str(Path(tempfile.gettempdir()).resolve())
        print("PILOTE OWNER F24 | donnees synthetiques | hors production", flush=True)
        print(f"INTEGRITE_BUNDLE={len(data)}/{len(PINS)}", flush=True)
        count = run(data, SCENARIOS[args.scenario])
        if count != len(SCENARIOS[args.scenario]):
            raise ValueError("resultat incomplet")
        print(f"PILOT_OWNER_PASS={count}/{count} | aucun projet reel, aucun service, aucun modele", flush=True)
        return 0
    except (OSError, ValueError, RuntimeError, AssertionError) as exc:
        print(f"PILOT_REFUSED: {exc}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
