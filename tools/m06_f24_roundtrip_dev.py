#!/usr/bin/env python3
"""F24 non-DB synthetic capture -> transfer -> quarantine restore DEV witness."""
import argparse
import errno
import hashlib
from pathlib import Path
import shutil
import tempfile

import m06_f24_snapshot_dev as capture
import m06_f24_strict_patch as patch
import m06_f24_restore_dev as restore


CASES = ("nominal", "failed_capture_recover_previous", "tampered_transfer")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--scenario", choices=("all", *CASES), default="all")
    args = parser.parse_args()
    source = args.source
    original = capture.read_pinned(source, "backup.py")
    atomic = capture.read_pinned(source, "backup_atomic.py")
    candidate = patch.patch_text(original.decode("utf-8")).encode("utf-8")
    print("CANDIDATE_BLOB", capture.blob(candidate), flush=True)
    assert capture.blob(candidate) == "f3d76b118907af80e427699ca6731ec20fc03023"
    scope = capture.make_scope(candidate, atomic)
    native = restore.native_for_test(source)
    cases = CASES if args.scenario == "all" else (args.scenario,)
    run_roundtrip(scope, native, cases)


def run_roundtrip(scope, native, cases=CASES):
    if not cases or len(set(cases)) != len(cases) or not set(cases) <= set(CASES):
        raise ValueError("invalid synthetic scenario")
    create = scope["create_quick_snapshot"]
    expected = {key: hashlib.sha256(data).hexdigest() for key, data in capture.REQUIRED.items()}
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="m06-f24-roundtrip-") as tmp:
            root = Path(tmp)
            home = root / "synthetic-source"
            home.mkdir()
            for key, data in capture.REQUIRED.items():
                dest = home / key
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
            # Inventory comes from the fixture, not from snapshot or manifest.
            (home / "auth.json").write_text("synthetic-excluded-marker")
            sid = create(label="first", hermes_home=home, keep=1, strict=True,
                         required_files=set(expected))
            assert sid
            snap = home / "state-snapshots" / sid
            before = capture.inventory(snap)
            assert set(before) == set(expected) | {"manifest.json"}
            assert all(before[k] == v for k, v in expected.items())
            if case == "failed_capture_recover_previous":
                changed = home / "kanban/boards/a/metadata.json"
                changed.write_bytes(b'{"board":"CHANGED"}\n')
                original_copy = shutil.copy2
                def fail(src, dst, *a, **kw):
                    if Path(src).relative_to(home).as_posix() == "kanban/boards/b/metadata.json":
                        raise OSError(errno.EIO, "synthetic failure")
                    return original_copy(src, dst, *a, **kw)
                shutil.copy2 = fail
                try:
                    failed = create(label="failed", hermes_home=home, keep=1, strict=True,
                                    required_files=set(expected))
                finally:
                    shutil.copy2 = original_copy
                assert failed is None
                assert list((home / "state-snapshots").iterdir()) == [snap]
                assert capture.inventory(snap) == before
                assert changed.read_bytes() == b'{"board":"CHANGED"}\n'
            quarantine = root / "fresh-quarantine"
            target = quarantine / "state-snapshots" / sid
            target.parent.mkdir(parents=True)
            shutil.copytree(snap, target)
            if case == "tampered_transfer":
                p = target / "config.yaml"
                data = p.read_bytes()
                p.write_bytes(bytes([data[0] ^ 1]) + data[1:])
            calls = []
            def invoke(snapshot_id, dest):
                calls.append(snapshot_id)
                return native(snapshot_id, dest)
            result = restore.restore_guarded(quarantine, sid, expected, invoke)
            if case == "tampered_transfer":
                assert result is False and not calls
                assert set(quarantine.iterdir()) == {quarantine / "state-snapshots"}
            else:
                assert result is True and calls == [sid]
                assert all((quarantine / k).read_bytes() == data
                           for k, data in capture.REQUIRED.items())
                assert not (quarantine / "auth.json").exists()
            assert capture.inventory(snap) == before
            assert (home / "auth.json").read_text() == "synthetic-excluded-marker"
            print("ROUNDTRIP", case, "result", result, "calls", len(calls), "PASS", flush=True)
    print(f"PASS_F24_SYNTHETIC_NON_DB_ROUNDTRIP={len(cases)}/{len(cases)}", flush=True)
    return len(cases)


if __name__ == "__main__":
    main()
