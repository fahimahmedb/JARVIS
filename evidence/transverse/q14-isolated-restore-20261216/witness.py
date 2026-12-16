#!/usr/bin/env python3
"""Synthetic Q14 witness: restore and verify a fixture in isolated scratch only.

No JARVIS source, real backup, host, project, Oracle, Quant-Trade, or network
is read or modified. This does not qualify a production restore mechanism.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import stat
import tempfile
from pathlib import Path, PurePosixPath


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_relative(value: str) -> bool:
    if not value or "\\" in value:
        return False
    p = PurePosixPath(value)
    return not p.is_absolute() and all(part not in ("", ".", "..") for part in p.parts)


def manifest_for(root: Path) -> list[dict[str, object]]:
    entries: list[dict[str, object]] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("symlink not permitted in fixture snapshot")
        if path.is_file():
            rel = path.relative_to(root).as_posix()
            if not safe_relative(rel):
                raise ValueError("unsafe relative path")
            info = path.stat(follow_symlinks=False)
            entries.append({
                "path": rel,
                "size": info.st_size,
                "mode": stat.S_IMODE(info.st_mode),
                "sha256": digest(path),
            })
        elif not path.is_dir():
            raise ValueError("non-regular filesystem object not permitted")
    return entries


def verify_tree(root: Path, manifest: list[dict[str, object]]) -> bool:
    if root.is_symlink() or not root.is_dir():
        return False
    expected: dict[str, dict[str, object]] = {}
    for entry in manifest:
        rel = str(entry["path"])
        if not safe_relative(rel) or rel in expected:
            return False
        expected[rel] = entry
    actual: set[str] = set()
    for path in root.rglob("*"):
        if path.is_symlink():
            return False
        if path.is_file():
            rel = path.relative_to(root).as_posix()
            actual.add(rel)
        elif not path.is_dir():
            return False
    if actual != set(expected):
        return False
    for rel, entry in expected.items():
        path = root.joinpath(*PurePosixPath(rel).parts)
        cursor = root
        for part in PurePosixPath(rel).parts:
            cursor = cursor / part
            if cursor.is_symlink():
                return False
        if not path.is_file():
            return False
        info = path.stat(follow_symlinks=False)
        if info.st_size != entry["size"]:
            return False
        if stat.S_IMODE(info.st_mode) != entry["mode"]:
            return False
        if digest(path) != entry["sha256"]:
            return False
    return True


def restore_into_scratch(
    snapshot: Path,
    manifest: list[dict[str, object]],
    target: Path,
    scratch_root: Path,
) -> None:
    root = scratch_root.resolve(strict=True)
    if snapshot.parent.resolve(strict=True) != root:
        raise ValueError("snapshot outside isolated scratch root")
    if target.parent.resolve(strict=True) != root:
        raise ValueError("restore target outside isolated scratch root")
    if target.exists() or target.is_symlink():
        raise FileExistsError("restore target must not exist")
    stage = root / f".{target.name}.stage"
    if stage.exists() or stage.is_symlink():
        raise FileExistsError("staging path already exists")
    if not verify_tree(snapshot, manifest):
        raise ValueError("snapshot verification failed")
    try:
        shutil.copytree(snapshot, stage, symlinks=False)
        if not verify_tree(stage, manifest):
            raise ValueError("staged restore verification failed")
        os.rename(stage, target)
    except Exception:
        if stage.exists() and not stage.is_symlink():
            shutil.rmtree(stage)
        raise


def check(name: str, condition: bool) -> None:
    if not condition:
        raise AssertionError(name)
    print(f"PASS {name}")


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="jarvis-q14-") as raw:
        root = Path(raw)
        source = root / "source"
        snapshot = root / "snapshot"
        target = root / "restored"
        source.mkdir()
        (source / "state.json").write_text('{"fixture":"synthetic","version":1}\n', encoding="utf-8")
        (source / "payload.bin").write_bytes(bytes(range(256)) * 17)
        os.chmod(source / "state.json", 0o640)
        os.chmod(source / "payload.bin", 0o600)
        before = manifest_for(source)
        shutil.copytree(source, snapshot)
        manifest = manifest_for(snapshot)

        check("snapshot_matches_source_manifest", verify_tree(snapshot, before))
        check("snapshot_manifest_matches_snapshot", before == manifest)

        restore_into_scratch(snapshot, manifest, target, root)
        check("restore_target_created_only_inside_scratch", target.parent.resolve() == root.resolve())
        check("restored_tree_matches_manifest", verify_tree(target, manifest))
        check("restored_payload_and_state_match_source", manifest_for(target) == before)
        check("source_tree_unchanged_after_restore", manifest_for(source) == before)

        occupied = root / "occupied"
        occupied.mkdir()
        marker = occupied / "keep.txt"
        marker.write_text("do not overwrite\n", encoding="utf-8")
        try:
            restore_into_scratch(snapshot, manifest, occupied, root)
            refused = False
        except FileExistsError:
            refused = True
        check("existing_destination_refused", refused)
        check("existing_destination_marker_preserved", marker.read_text(encoding="utf-8") == "do not overwrite\n")

        corrupt = root / "corrupt-snapshot"
        shutil.copytree(snapshot, corrupt)
        with (corrupt / "payload.bin").open("ab") as stream:
            stream.write(b"tamper")
        corrupt_target = root / "corrupt-restored"
        try:
            restore_into_scratch(corrupt, manifest, corrupt_target, root)
            refused = False
        except ValueError:
            refused = True
        check("corrupt_snapshot_refused_before_publish", refused)
        check("corrupt_restore_target_not_created", not corrupt_target.exists())
        check("corrupt_restore_staging_cleaned", not (root / ".corrupt-restored.stage").exists())

        symlink_snapshot = root / "symlink-snapshot"
        shutil.copytree(snapshot, symlink_snapshot)
        outside = root / "outside-sentinel.txt"
        outside.write_text("outside stays unchanged\n", encoding="utf-8")
        os.symlink(outside, symlink_snapshot / "escape")
        symlink_target = root / "symlink-restored"
        try:
            restore_into_scratch(symlink_snapshot, manifest, symlink_target, root)
            refused = False
        except ValueError:
            refused = True
        check("symlink_snapshot_refused", refused)
        check("symlink_restore_target_not_created", not symlink_target.exists())
        check("outside_sentinel_unchanged", outside.read_text(encoding="utf-8") == "outside stays unchanged\n")

        special_snapshot = root / "special-snapshot"
        shutil.copytree(snapshot, special_snapshot)
        os.mkfifo(special_snapshot / "named-pipe")
        special_target = root / "special-restored"
        check("nonregular_snapshot_object_refused", not verify_tree(special_snapshot, manifest))
        try:
            restore_into_scratch(special_snapshot, manifest, special_target, root)
            refused = False
        except ValueError:
            refused = True
        check("nonregular_restore_target_not_created", refused and not special_target.exists())

        traversal_manifest = [dict(manifest[0], path="../outside-sentinel.txt")]
        check("traversal_manifest_refused", not verify_tree(snapshot, traversal_manifest))

    check("temporary_scratch_removed_after_test", not Path(raw).exists())
    print("RESULT=PASS_SCOPE_Q14_SYNTHETIC_ISOLATED_RESTORE_18_ASSERTIONS")
    print("RUNTIME=CPython 3.13.5 Linux x86_64")
    print("SCOPE=temporary scratch only; no real backup, target, service, host, Oracle, Quant, or network")


if __name__ == "__main__":
    main()
