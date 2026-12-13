#!/usr/bin/env python3
"""F24 DEV: process-independent encrypted synthetic snapshot on disk.

Reuses the exact offline pilot, strict capture, native restore and GPG envelope.
No real projects or persistent key; parent holds a fixture key only in memory.
Not proof of physical host loss, independent remote storage or live authority.
"""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import types

ROOT = Path(__file__).resolve().parent
PILOT_PIN = "c8b65f2fc05e4f26b9e3bf05831db6e640db5cf2"
ENC_PIN = "4b9bd44cb5cb9ea4a5d20a313e3411355ae76310"


def load_exact(name, filename, expected):
    p = ROOT / filename
    raw = p.read_bytes()
    actual = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    assert actual == expected and not p.is_symlink() and p.resolve() == p.absolute()
    module = types.ModuleType(name)
    module.__file__ = str(p)
    sys.modules[name] = module
    exec(compile(raw, str(p), "exec"), module.__dict__)
    return module


def parts():
    pilot = load_exact("m06_f24_owner_pilot", "m06_f24_owner_pilot.py", PILOT_PIN)
    data = pilot.verified_bytes()
    cap = pilot.load("m06_f24_snapshot_dev", "m06_f24_snapshot_dev.py", data)
    patch = pilot.load("m06_f24_strict_patch", "m06_f24_strict_patch.py", data)
    guard = pilot.load("m06_f24_restore_dev", "m06_f24_pilot_assets/m06_f24_restore_guard_excerpt.py", data)
    enc = load_exact("m06_f24_encrypted_dev", "m06_f24_encrypted_dev.py", ENC_PIN)
    candidate = patch.patch_text(data["m06_f24_pilot_assets/backup_subset.py"].decode()).encode()
    assert hashlib.sha256(candidate).hexdigest() == "52df7a28d51bbbcd077fac095dccb456485890c005731aafe9cd4e074f2acd6a"
    scope = cap.make_scope(candidate, data["m06_f24_pilot_assets/atomic_subset.py"])
    @contextlib.contextmanager
    def maintenance(_homes):
        yield
    sys.modules["gateway"] = types.ModuleType("gateway")
    ownership = types.ModuleType("gateway.runtime_ownership")
    ownership.exclusive_maintenance = maintenance
    sys.modules["gateway.runtime_ownership"] = ownership
    env = dict(guard.__dict__, Optional=__import__("typing").Optional,
               _quick_snapshot_root=scope["_quick_snapshot_root"],
               _is_trusted_root_auth_alias=lambda *_: False,
               _restore_destination_epoch=cap.outside_scope,
               _safe_restore_db=cap.outside_scope, _restore_auth_json=cap.outside_scope,
               drop_other_access=lambda p: p.chmod(0o600))
    cap.load_selected(data["m06_f24_pilot_assets/restore_subset.py"],
                      {"_snapshot_epochs_restorable", "quick_snapshot_dir",
                       "_restore_quick_snapshot_exclusive", "_restore_snapshot_entry"}, env, "restore_subset.py")
    return cap, scope, guard, env["_restore_quick_snapshot_exclusive"], enc


def durable_write(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def worker(root, case, key):
    assert root.name.startswith("m06-f24-durable-") and root.is_dir()
    assert root.resolve() == root.absolute() and root.stat().st_uid == os.getuid()
    assert root.stat().st_mode & 0o777 == 0o700
    cap, scope, guard, native, enc = parts()
    expected = {p: hashlib.sha256(data).hexdigest() for p, data in cap.REQUIRED.items()}
    retained = root / "retained"
    archive, receipt = retained / "backup.gpg", retained / "receipt.json"
    with tempfile.TemporaryDirectory(prefix="g-", dir=root) as temp:
        ghome = Path(temp)
        try:
            if case == "produce":
                source = root / "source"
                source.mkdir()
                for rel, data in cap.REQUIRED.items():
                    dest = source / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(data)
                (source / "auth.json").write_bytes(b"synthetic-excluded-marker")
                sid = scope["create_quick_snapshot"](label="durable", hermes_home=source,
                        keep=1, strict=True, required_files=set(expected))
                assert sid
                snapshot = source / "state-snapshots" / sid
                inventory = cap.inventory(snapshot)
                assert set(inventory) == set(expected) | {"manifest.json"}
                assert all(inventory[k] == v for k, v in expected.items())
                cipher = enc.seal(snapshot, inventory, key, ghome)
                retained.mkdir(mode=0o700)
                durable_write(archive, cipher)
                durable_write(receipt, json.dumps({"snapshot": sid, "inventory": inventory,
                    "archive_sha256": enc.sha(cipher)}, sort_keys=True).encode())
                fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
                print("PRODUCER", os.getpid(), "ARCHIVE_FSYNC", enc.sha(cipher), flush=True)
                return 0
            assert not (root / "source").exists()
            meta = json.loads(receipt.read_bytes())
            sid, inventory = meta["snapshot"], meta["inventory"]
            assert re.fullmatch(r"[A-Za-z0-9_-]+", sid)
            assert set(inventory) == set(expected) | {"manifest.json"}
            assert all(inventory[k] == v for k, v in expected.items())
            cipher = archive.read_bytes()
            assert enc.sha(cipher) == meta["archive_sha256"]
            if case == "tampered":
                cipher = cipher[:-12] + bytes([cipher[-12] ^ 1]) + cipher[-11:]
            with tempfile.TemporaryDirectory(prefix="q-", dir=root) as q:
                home = Path(q) / "quarantine"
                target = home / "state-snapshots" / sid
                target.parent.mkdir(parents=True)
                try:
                    enc.open_bundle(cipher, inventory, key, ghome, target)
                except enc.Refused:
                    assert not target.exists()
                    print("RECOVERY", os.getpid(), case, "REFUSED_BEFORE_RESTORE", flush=True)
                    return 2
                assert case == "nominal"
                assert guard.restore_guarded(home, sid, expected, native)
                assert all((home / p).read_bytes() == data for p, data in cap.REQUIRED.items())
                assert not (home / "auth.json").exists()
                assert cap.inventory(target) == inventory
                print("RECOVERY", os.getpid(), case, "NATIVE_RESTORE_BYTES_EXACT", flush=True)
                return 0
        finally:
            stopped = subprocess.run([enc.GPGCONF, "--homedir", str(ghome), "--kill", "gpg-agent"],
                                     capture_output=True, timeout=5, check=False)
            assert stopped.returncode == 0
            print("OWN_GPG_AGENT_CLEANUP_EXIT", stopped.returncode, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scratch-parent", type=Path, default=Path(tempfile.gettempdir()))
    parser.add_argument("--worker", choices=("produce", "nominal", "wrong_key", "missing_key", "tampered"))
    parser.add_argument("--root", type=Path)
    args = parser.parse_args()
    assert __debug__ and sys.flags.isolated
    if args.worker:
        assert args.root is not None
        return worker(args.root, args.worker, sys.stdin.buffer.read(257))
    parent = args.scratch_parent.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="m06-f24-durable-", dir=parent) as tmp:
        root = Path(tmp)
        key = secrets.token_urlsafe(32).encode()
        def launch(case, secret, expected_exit):
            result = subprocess.run([sys.executable, "-I", "-B", __file__, "--worker", case,
                "--root", str(root)], input=secret, capture_output=True, timeout=30)
            print(result.stdout.decode(), end="", flush=True)
            assert result.returncode == expected_exit, result.stderr.decode()
        launch("produce", key, 0)
        retained = root / "retained"
        archive = retained / "backup.gpg"
        receipt = retained / "receipt.json"
        before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (archive, receipt)}
        assert all(p.stat().st_mode & 0o777 == 0o600 for p in (archive, receipt))
        assert sorted(p.name for p in root.iterdir()) == ["retained", "source"]
        shutil.rmtree(root / "source")
        assert not (root / "source").exists()
        print("PRODUCER_EXITED_SOURCE_REMOVED_ARCHIVE_RETAINED", before["backup.gpg"], flush=True)
        for case, secret, code in (("nominal", key, 0), ("wrong_key", secrets.token_urlsafe(32).encode(), 2),
                                   ("missing_key", b"", 2), ("tampered", key, 2)):
            launch(case, secret, code)
            assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (archive, receipt)} == before
            assert [p.name for p in root.iterdir()] == ["retained"]
        print("PASS_F24_PROCESS_RESTART_DURABLE_DEV=4/4", flush=True)
        print("PHYSICAL_HOST_LOSS=NOT_EXECUTED OWNER_KEY_LIFECYCLE=UNKNOWN", flush=True)
    print("OWN_SCRATCH_CLEANED", not root.exists(), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
