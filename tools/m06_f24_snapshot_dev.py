#!/usr/bin/env python3
"""M06 F24 DEV: pinned native quick-snapshot functions on synthetic files only.

No Hermes module import, service, network, credentials, database or production
home. Real filesystem operations and native atomic publish/prune; the injected
copy fault is the test stimulus. Not a full Hermes or F24 qualification.
"""
import argparse
import ast
import errno
import faulthandler
import hashlib
import inspect
import json
import logging
import os
import shutil
import stat
import tempfile
import time
from contextlib import contextmanager, suppress
from datetime import datetime, UTC
from pathlib import Path
from typing import Optional

PINS = {
    "backup.py": "9a811b99d1112bf755cf1d6f16703408d71fe499",
    "backup_atomic.py": "7fd5adf25c7b1bc7b33ed098f16e33aff63038a0",
}
BACKUP_NAMES = {
    "BackupInProgressError", "_backup_operation_lock", "_quick_snapshot_root",
    "_QUICK_SNAPSHOTS_DIR", "_QUICK_STATE_FILES", "_QUICK_DEFAULT_KEEP",
    "_snapshot_recovery_hint", "create_quick_snapshot",
    "_create_quick_snapshot_locked", "_prune_quick_snapshots",
}
ATOMIC_NAMES = {
    "_DIR_FSYNC_UNSUPPORTED", "_fsync_file", "_fsync_staged_dir", "_sync_tree",
    "_normalize_private_modes", "publish_private_tree",
}
REQUIRED = {
    "config.yaml": b"synthetic config: " + b"x" * 128 + b"\n",
    "cron/jobs.json": b'{"jobs":[]}\n',
    "kanban/boards/a/metadata.json": b'{"board":"A"}\n',
    "kanban/boards/b/metadata.json": b'{"board":"B"}\n',
}


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def read_pinned(root, filename):
    data = (root / "hermes_cli" / filename).read_bytes()
    if blob(data) != PINS[filename]:
        raise RuntimeError("PIN_MISMATCH " + filename + " " + blob(data))
    print("PIN", filename, blob(data), flush=True)
    return data


def load_selected(data, wanted, scope, filename):
    tree = ast.parse(data, filename)
    selected, found = [], set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names = {node.name}
        elif isinstance(node, ast.Assign):
            names = {t.id for t in node.targets if isinstance(t, ast.Name)}
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names = {node.target.id}
        else:
            continue
        if names & wanted:
            if names - wanted:
                raise RuntimeError("UNEXPECTED_ASSIGNMENT " + str(names))
            found |= names
            selected.append(node)
    if found != wanted:
        raise RuntimeError("MISSING_AST " + str(wanted - found))
    exec(compile(ast.Module(body=selected, type_ignores=[]), filename, "exec"), scope)


def outside_scope(*args, **kwargs):
    raise AssertionError("OUTSIDE_DEV_SCOPE")


def fsync_directory(path):
    # Test adapter: actual POSIX sync; not the upstream utils implementation.
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def make_scope(backup, atomic):
    scope = {
        "os": os, "shutil": shutil, "stat": stat, "errno": errno, "json": json,
        "time": time, "Path": Path, "Optional": Optional, "datetime": datetime,
        "UTC": UTC, "contextmanager": contextmanager, "suppress": suppress,
        "logger": logging.getLogger("m06-native-dev"),
        "fsync_directory": fsync_directory, "_format_size": str,
        "get_hermes_home": outside_scope, "_snapshot_db": outside_scope,
        "is_zeroed_sqlite_file": outside_scope,
    }
    load_selected(atomic, ATOMIC_NAMES, scope, "backup_atomic.py")
    load_selected(backup, BACKUP_NAMES, scope, "backup.py")
    return scope


def inventory(root):
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*") if p.is_file()
    }


def run_case(scope, name, strict):
    print("BEGIN_CASE", name, flush=True)
    with tempfile.TemporaryDirectory(prefix="m06-f24-") as directory:
        home = Path(directory) / "home"
        home.mkdir()
        for rel, data in REQUIRED.items():
            dest = home / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        root = home / "state-snapshots"
        create = scope["create_quick_snapshot"]
        opts = {"strict": True} if strict else {}
        first = create(label="baseline", hermes_home=home, keep=1, **opts)
        print("BASELINE_CREATED", name, first, flush=True)
        if not first:
            raise AssertionError("BASELINE_FIXTURE_NOT_CREATED")
        old = root / first
        old_inventory = inventory(old)
        if set(old_inventory) != set(REQUIRED) | {"manifest.json"}:
            raise AssertionError("BASELINE_FIXTURE_INCOMPLETE")
        target = {
            "root_error": "config.yaml",
            "nested_error": "kanban/boards/a/metadata.json",
            "partial_write": "cron/jobs.json",
        }.get(name)
        original = shutil.copy2
        faults = []

        def injected(src, dst, *args, **kwargs):
            rel = Path(src).relative_to(home).as_posix()
            if rel == target or name == "all_errors":
                faults.append(rel)
                if name == "partial_write":
                    Path(dst).write_bytes(b"partial")
                raise OSError(errno.EMFILE, "synthetic copy failure")
            return original(src, dst, *args, **kwargs)

        try:
            shutil.copy2 = injected
            result = create(
                label="candidate", hermes_home=home, keep=1,
                max_file_size=64 if name == "oversize" else None, **opts
            )
        finally:
            shutil.copy2 = original
        old_preserved = old.is_dir() and inventory(old) == old_inventory
        published = sorted(p.name for p in root.iterdir()
                           if p.is_dir() and not p.name.startswith(".") and p != old)
        staging = sorted(p.name for p in root.iterdir() if p.name.startswith("."))
        manifest = {}
        complete = False
        if result and (root / result / "manifest.json").is_file():
            manifest = json.loads((root / result / "manifest.json").read_text())["files"]
            complete = set(manifest) == set(REQUIRED) and all(
                (root / result / rel).read_bytes() == data
                for rel, data in REQUIRED.items()
            )
        expected_faults = 0 if name in {"nominal", "oversize"} else (
            len(REQUIRED) if name == "all_errors" else 1
        )
        source_intact = all((home / rel).read_bytes() == data for rel, data in REQUIRED.items())
        if name == "nominal":
            passed = bool(result) and complete and not old_preserved and len(published) == 1
        else:
            passed = result is None and old_preserved and not published
        passed = passed and source_intact and not staging and len(faults) == expected_faults
        observation = dict(case=name, strict=strict, result=result, old_preserved=old_preserved,
                           published=published, staging=staging, manifest=sorted(manifest),
                           faults=faults, source_intact=source_intact, passed=bool(passed))
        print("CASE", json.dumps(observation, sort_keys=True), flush=True)
        return bool(passed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Pinned Hermes checkout")
    parser.add_argument("--candidate", type=Path, help="Patched backup.py copy, never active source")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    faulthandler.dump_traceback_later(8, repeat=True)
    print("DEV_ENV", os.getuid(), os.getgid(), tempfile.gettempdir(), flush=True)
    backup = read_pinned(args.source, "backup.py")
    atomic = read_pinned(args.source, "backup_atomic.py")
    if args.candidate:
        backup = args.candidate.read_bytes()
        print("CANDIDATE_BLOB", blob(backup), "SHA256", hashlib.sha256(backup).hexdigest(), flush=True)
    scope = make_scope(backup, atomic)
    print("AST_LOADED", flush=True)
    strict = args.candidate is not None
    if strict and "strict" not in inspect.signature(scope["create_quick_snapshot"]).parameters:
        raise RuntimeError("CANDIDATE_STRICT_MODE_MISSING")
    cases = ["nominal", "root_error", "nested_error", "partial_write", "oversize", "all_errors"]
    results = [run_case(scope, case, strict) for case in cases]
    print("SUMMARY", json.dumps({"passed": sum(results), "total": len(results),
                                "strict": strict}), flush=True)
    faulthandler.cancel_dump_traceback_later()
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
