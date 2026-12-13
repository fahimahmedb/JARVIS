"""M06 F24 DEV: non-DB restoration guard + pinned native synthetic witness.
No production invocation, no model, no network. Quiescent, fresh quarantine only.
The caller supplies an independently authorized inventory of SHA256 digests.
"""
import argparse
import ast
import contextlib
import hashlib
import json
import logging
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import sys
import tempfile
import types

PINS = {
    "backup.py": "9a811b99d1112bf755cf1d6f16703408d71fe499",
    "backup_restore.py": "a11030d132351ca817f0abb7f8ca14f493e0da94",
}
logger = logging.getLogger("m06.restore")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def relpath(value):
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("relative path required")
    p = PurePosixPath(value)
    if p.is_absolute() or str(p) != value or any(x in (".", "..") for x in p.parts):
        raise ValueError("noncanonical path")
    if not p.parts or p.parts[0] == "state-snapshots" or p.name == "manifest.json":
        raise ValueError("reserved path")
    if p.name.lower() in ("auth.json", ".env") or p.suffix.lower() in (".db", ".sqlite", ".sqlite3"):
        raise ValueError("unsupported secret/DB scope")
    return p


def regular(path):
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
        raise ValueError("nonregular or linked file")


def unique_object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate manifest key")
        result[key] = value
    return result


def snapshot_inventory(snapshot):
    out = {}
    for p in snapshot.rglob("*"):
        if p.is_symlink():
            raise ValueError("symlink in snapshot")
        if p.is_dir():
            continue
        regular(p)
        out[p.relative_to(snapshot).as_posix()] = digest(p)
    return out


def restore_guarded(home, snapshot_id, expected_sha256, native_restore):
    """False means never promote. Post-copy failure may leave dirty quarantine.
    This is not a sandbox or an atomic transaction; callers must enforce
    quiescence, isolation, trusted inventory and fresh destination externally.
    """
    try:
        if not isinstance(expected_sha256, dict) or not expected_sha256:
            raise ValueError("independent inventory required")
        for name, value in expected_sha256.items():
            relpath(name)
            if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
                raise ValueError("invalid digest")
        if not isinstance(snapshot_id, str) or not re.fullmatch("[A-Za-z0-9_-]+", snapshot_id):
            raise ValueError("invalid snapshot id")
        home = Path(home)
        if not home.is_dir() or home.resolve() != home.absolute():
            raise ValueError("quarantine must be canonical directory")
        root = home / "state-snapshots"
        snapshot = root / snapshot_id
        if set(home.iterdir()) != {root} or root.is_symlink() or not root.is_dir():
            raise ValueError("quarantine not fresh")
        if set(root.iterdir()) != {snapshot} or snapshot.is_symlink() or not snapshot.is_dir():
            raise ValueError("snapshot not isolated")
        manifest = snapshot / "manifest.json"
        regular(manifest)
        meta = json.loads(manifest.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)
        if not isinstance(meta, dict) or not isinstance(meta.get("files"), dict):
            raise ValueError("invalid manifest")
        if set(meta["files"]) != set(expected_sha256):
            raise ValueError("manifest differs from authorized inventory")
        before = snapshot_inventory(snapshot)
        if set(before) != set(expected_sha256) | {"manifest.json"}:
            raise ValueError("physical inventory mismatch")
        if any(before[k] != v for k, v in expected_sha256.items()):
            raise ValueError("source digest mismatch")
    except (OSError, ValueError, TypeError, RuntimeError) as exc:
        logger.info("REFUSED_PREFLIGHT %s", exc)
        return False

    try:
        if not native_restore(snapshot_id, home):
            return False
        for name, value in expected_sha256.items():
            p = home / name
            if p.resolve() != p.absolute():
                return False
            regular(p)
            if digest(p) != value:
                return False
        if snapshot_inventory(snapshot) != before:
            return False
        return True
    except (OSError, ValueError, RuntimeError) as exc:
        logger.info("REFUSED_POSTCOPY %s", exc)
        return False


