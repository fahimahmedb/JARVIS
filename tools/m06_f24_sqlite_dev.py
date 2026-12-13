#!/usr/bin/env python3
"""F24 SQLite DEV: reuse pinned Hermes native copy, restore and publication.

Synthetic, non-store SQLite only. No live state.db/shared-state.db, production
writer, credentials, full runtime import, service activation, or new backup engine.
The cross-DB epoch is a fixture oracle, not a new production state mechanism.
"""
import argparse
import ast
import contextlib
import hashlib
import logging
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import types
from typing import Optional

import m06_f24_snapshot_dev as capture
import m06_f24_strict_patch as patch

PINS = {
    "backup.py": "9a811b99d1112bf755cf1d6f16703408d71fe499",
    "backup_sqlite.py": "b9f537e56d5aa803ece3d76f9300a42833af175a",
    "backup_integrity.py": "72b93f87117288580018fe51e48ae5d331252dcf",
    "backup_restore.py": "a11030d132351ca817f0abb7f8ca14f493e0da94",
}
DBS = ("projects.db", "kanban/boards/a/board.db", "kanban/boards/b/board.db")
logger = logging.getLogger("m06.sqlite")


class RejectedSnapshot(Exception):
    pass


def pinned(source, name):
    raw = (source / "hermes_cli" / name).read_bytes()
    actual = capture.blob(raw)
    if actual != PINS[name]:
        raise ValueError(f"pin mismatch {name}: {actual}")
    print("PIN", name, actual, flush=True)
    return raw


def select(raw, names, env, filename):
    tree = ast.parse(raw, filename)
    nodes, found = [], set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            keys = {node.name}
        elif isinstance(node, ast.Assign):
            keys = {t.id for t in node.targets if isinstance(t, ast.Name)}
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            keys = {node.target.id}
        else:
            continue
        if names & keys:
            if keys - names:
                raise ValueError("unexpected assignment")
            nodes.append(node)
            found |= keys
    if found != names:
        raise ValueError(f"missing definitions: {names - found}")
    exec(compile(ast.Module(body=nodes, type_ignores=[]), filename, "exec"), env)


def deny(*args, **kwargs):
    raise AssertionError("OUTSIDE_DEV_SCOPE_STORE_OR_FALLBACK")


def read_uri(path):
    # Only for a finished, sidecar-free snapshot, not a live WAL source.
    return Path(path).resolve().as_uri() + "?mode=ro&immutable=1"


def native_parts(source):
    raw = pinned(source, "backup_sqlite.py")
    standalone = {"__name__": "m06_pinned_backup_sqlite"}
    exec(compile(raw, "backup_sqlite.py", "exec"), standalone)
    native_copy = standalone["_safe_copy_db"]

    env = dict(globals(), _safe_copy_db=native_copy,
               _close_quietly=standalone["_close_quietly"], open_store_admin=deny)
    raw_restore = pinned(source, "backup_restore.py")
    select(raw_restore, {"_STORE_FILE_NAMES", "_is_store_file"}, env, "backup_restore.py")

    # Explicit adapters for test-only ownership/tracking; no fallback or store admin.
    @contextlib.contextmanager
    def maintenance(_homes):
        yield
    class OwnershipConflict(Exception):
        pass
    def tracked(path, *, tracking_path, **kwargs):
        return sqlite3.connect(path, **kwargs)
    def header(path, length):
        with path.open("rb") as f:
            return f.read(length)

    env.update(connect_tracked=tracked, read_header_bytes_preopen=header,
               read_only_db_uri=read_uri)
    select(pinned(source, "backup_integrity.py"),
           {"_query_ro_sqlite", "_SQLITE_HEADER", "DEFAULT_INTEGRITY_CHECK_MAX_BYTES",
            "verify_sqlite_integrity"}, env, "backup_integrity.py")
    for package in ("gateway", "hermes_cli"):
        module = types.ModuleType(package)
        module.__path__ = []
        sys.modules[package] = module
    for name, members in (
        ("gateway.runtime_ownership", dict(exclusive_maintenance=maintenance, OwnershipConflict=OwnershipConflict)),
        ("hermes_cli.sqlite_safe_read", dict(connect_tracked=tracked)),
        ("hermes_cli.backup", dict(verify_sqlite_integrity=env["verify_sqlite_integrity"])),
    ):
        module = types.ModuleType(name)
        module.__dict__.update(members)
        sys.modules[name] = module
    select(raw_restore, {"_safe_restore_db", "_restore_db_pages"}, env, "backup_restore.py")
    select(pinned(source, "backup.py"), {"_snapshot_db"}, env, "backup.py")
    return env["_snapshot_db"], env["_safe_restore_db"], env["verify_sqlite_integrity"]


def expected_rows(rel, epoch):
    if rel == DBS[0]:
        return [("A", f"task-A-{epoch}", f"proof-A-{epoch}"),
                ("B", f"task-B-{epoch}", f"proof-B-{epoch}")]
    project = "A" if rel == DBS[1] else "B"
    return [(project, f"task-{project}-{epoch}", f"proof-{project}-{epoch}")]


def seed(home, stack):
    connections = {}
    for rel in DBS:
        path = home / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path)
        stack.callback(conn.close)
        assert conn.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        conn.execute("PRAGMA wal_autocheckpoint=0")
        conn.execute("CREATE TABLE epoch (generation INTEGER NOT NULL)")
        conn.execute("CREATE TABLE item (project TEXT PRIMARY KEY, task TEXT, proof TEXT)")
        conn.execute("PRAGMA user_version=1")
        conn.commit()
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        connections[rel] = conn
    return connections


def write_epoch(connections, epoch):
    for rel, conn in connections.items():
        with conn:
            conn.execute("DELETE FROM epoch")
            conn.execute("INSERT INTO epoch VALUES (?)", (epoch,))
            conn.execute("DELETE FROM item")
            conn.executemany("INSERT INTO item VALUES (?, ?, ?)", expected_rows(rel, epoch))


def state(path):
    with contextlib.closing(sqlite3.connect(read_uri(path), uri=True)) as conn:
        return (conn.execute("PRAGMA user_version").fetchone()[0],
                conn.execute("SELECT generation FROM epoch").fetchall(),
                conn.execute("SELECT project,task,proof FROM item ORDER BY project").fetchall())


def check_group(root, epoch, integrity):
    for rel in DBS:
        p = root / rel
        if not p.is_file() or p.is_symlink() or p.stat().st_nlink != 1:
            raise RejectedSnapshot(f"missing or linked {rel}")
        if any(Path(str(p) + s).exists() for s in ("-wal", "-shm", "-journal")):
            raise RejectedSnapshot(f"unexpected sidecars {rel}")
        result = integrity(p)
        if result["valid"] is not True:
            raise RejectedSnapshot(f"integrity {rel}: {result['message']}")
        version, generation, rows = state(p)
        if (version, generation, rows) != (1, [(epoch,)], expected_rows(rel, epoch)):
            raise RejectedSnapshot(f"schema/epoch/business mismatch {rel}: {version} {generation}")
    return True


def publish_checked(stage, final, epoch, integrity, publish):
    """Pre-publication hook for a caller with a frozen authorized fixture oracle.
    Native publisher remains responsible for atomic visibility and fsync.
    """
    try:
        check_group(stage, epoch, integrity)
    except (RejectedSnapshot, OSError, sqlite3.Error):
        shutil.rmtree(stage)
        raise
    publish(stage, final)


def capture_checked(scope, home, label, epoch, integrity):
    original = scope["publish_private_tree"]
    scope["publish_private_tree"] = lambda stage, final: publish_checked(
        stage, final, epoch, integrity, original)
    try:
        return scope["create_quick_snapshot"](label=label, hermes_home=home, keep=1,
                                              strict=True, required_files=set(DBS))
    except (RejectedSnapshot, OSError, sqlite3.Error) as exc:
        print("CAPTURE_REFUSED", str(exc), flush=True)
        return None
    finally:
        scope["publish_private_tree"] = original


def recover(snapshot, target, expected_hashes, epoch, integrity, native_restore):
    """Quarantine-only DEV adapter; never promote on any mismatch."""
    if target.exists() or set(capture.inventory(snapshot)) != set(expected_hashes):
        return False
    if capture.inventory(snapshot) != expected_hashes:
        return False
    try:
        check_group(snapshot, epoch, integrity)
        target.mkdir()
        for rel in DBS:
            dst = target / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if not native_restore(snapshot / rel, dst):
                return False
        return check_group(target, epoch, integrity) and capture.inventory(snapshot) == expected_hashes
    except (RejectedSnapshot, OSError, sqlite3.Error):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    source = parser.parse_args().source
    original = capture.read_pinned(source, "backup.py")
    atomic = capture.read_pinned(source, "backup_atomic.py")
    candidate = patch.patch_text(original.decode("utf-8")).encode("utf-8")
    assert capture.blob(candidate) == "f3d76b118907af80e427699ca6731ec20fc03023"
    scope = capture.make_scope(candidate, atomic)
    native_copy, native_restore, integrity = native_parts(source)
    scope["_snapshot_db"] = native_copy
    scope["is_zeroed_sqlite_file"] = lambda path: not any(path.read_bytes())
    for case in ("wal_roundtrip", "torn_native", "torn_guarded", "schema_mismatch",
                 "failed_db_copy", "corrupt_transfer", "wrong_expected_epoch", "existing_target"):
        with tempfile.TemporaryDirectory(prefix="m06-sqlite-") as tmp, contextlib.ExitStack() as stack:
            root = Path(tmp)
            home = root / "home"
            home.mkdir()
            connections = seed(home, stack)
            write_epoch(connections, 1)
            assert all(Path(str(home / rel) + "-wal").stat().st_size > 32 for rel in DBS)
            # Demonstrate at least one committed row is absent from the main file alone.
            with contextlib.closing(sqlite3.connect(read_uri(home / DBS[0]), uri=True)) as ro:
                assert ro.execute("SELECT COUNT(*) FROM epoch").fetchone() == (0,)
            first = capture_checked(scope, home, "baseline", 1, integrity)
            assert first
            snapshots = home / "state-snapshots"
            saved = snapshots / first
            hashes = capture.inventory(saved)
            assert set(hashes) == set(DBS) | {"manifest.json"}
            assert check_group(saved, 1, integrity)
            if case in ("torn_native", "torn_guarded", "schema_mismatch", "failed_db_copy"):
                write_epoch(connections, 2)
                if case == "schema_mismatch":
                    connections[DBS[1]].execute("PRAGMA user_version=2")
                count = [0]
                def interpose(src, dst):
                    count[0] += 1
                    if case == "failed_db_copy" and src == home / DBS[1]:
                        return False
                    outcome = native_copy(src, dst)
                    if case.startswith("torn") and count[0] == 1:
                        write_epoch(connections, 3)
                    return outcome
                scope["_snapshot_db"] = interpose
                try:
                    if case == "torn_native":
                        newer = scope["create_quick_snapshot"](
                            label="torn", hermes_home=home, keep=1, strict=True,
                            required_files=set(DBS))
                        assert newer and not saved.exists()
                        torn = snapshots / newer
                        assert all(integrity(torn / rel)["valid"] for rel in DBS)
                        generations = [state(torn / rel)[1][0][0] for rel in DBS]
                        assert set(generations) == {2, 3}
                        print("TORN_NATIVE_GENERATIONS", generations, flush=True)
                    else:
                        newer = capture_checked(scope, home, "rejected", 2, integrity)
                        assert newer is None and list(snapshots.iterdir()) == [saved]
                        assert capture.inventory(saved) == hashes
                        assert recover(saved, root / "quarantine", hashes, 1, integrity, native_restore)
                finally:
                    scope["_snapshot_db"] = native_copy
            else:
                transfer = root / "transfer"
                shutil.copytree(saved, transfer)
                target = root / "quarantine"
                if case == "corrupt_transfer":
                    p = transfer / DBS[1]
                    data = p.read_bytes()
                    p.write_bytes(bytes([data[0] ^ 1]) + data[1:])
                if case == "existing_target":
                    target.mkdir()
                    (target / "marker").write_text("unchanged")
                result = recover(transfer, target, hashes,
                                 2 if case == "wrong_expected_epoch" else 1,
                                 integrity, native_restore)
                assert result is (case == "wal_roundtrip")
                if case == "existing_target":
                    assert list(target.iterdir()) == [target / "marker"]
                    assert (target / "marker").read_text() == "unchanged"
                elif case != "wal_roundtrip":
                    assert not target.exists()
                assert capture.inventory(saved) == hashes
            print("SQLITE_CASE", case, "PASS", flush=True)
    print("PASS_F24_SQLITE_DEV=8/8", flush=True)


if __name__ == "__main__":
    main()
