"""Synthetic-only process interruption at exact retained-pilot publication seams."""
import builtins
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

PIN = "0294dc4210aefe2e68ab22080bae84903feabc9d"
CASES = ("first-file", "second-file", "parent-fsync", "first-stdout", "nominal")

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def bundle(tag):
    archive = ("synthetic-not-encrypted:" + tag).encode()
    receipt = json.dumps({"snapshot": tag, "inventory": [], "archive_sha256": sha(archive)}, sort_keys=True).encode()
    return {"backup.gpg": archive, "receipt.json": receipt}

def load(path):
    raw = path.read_bytes()
    assert hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == PIN
    spec = importlib.util.spec_from_file_location("pilot", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def write(path, raw):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())

def die():
    os.kill(os.getpid(), signal.SIGKILL)
    raise AssertionError("SIGKILL returned")

def child(path, root, case):
    pilot = load(path)
    parent = root / "published"
    pilot.tempfile.tempdir = str(root)
    original_fsync = os.fsync
    target = parent.stat()

    class FixtureWorker:
        @staticmethod
        def worker(scratch, operation, key):
            assert operation == "produce" and key == b"fixture-only"
            retained = scratch / "retained"
            retained.mkdir(mode=0o700)
            for name, raw in bundle("new").items():
                write(retained / name, raw)
            return 0

        @staticmethod
        def durable_write(dest, raw):
            write(dest, raw)
            if (case, dest.name) in (("first-file", "backup.gpg"), ("second-file", "receipt.json")):
                die()

    def fsync(fd):
        original_fsync(fd)
        s = os.fstat(fd)
        if case == "parent-fsync" and (s.st_dev, s.st_ino) == (target.st_dev, target.st_ino):
            die()

    def print_hook(*args, **kwargs):
        builtins.print(*args, **kwargs)
        if case == "first-stdout" and str(args[0]).startswith("ARCHIVE_DIRECTORY="):
            die()

    pilot.os.fsync = fsync
    pilot.print = print_hook
    return pilot.create(parent, b"fixture-only", FixtureWorker())

def parent(path):
    pilot = load(path)
    print("PIN=" + PIN, "PYTHON=" + sys.version.split()[0], flush=True)
    for case in CASES:
        with tempfile.TemporaryDirectory(prefix="m06-f24-interruption-") as temp:
            root = Path(temp).resolve()
            published = root / "published"
            published.mkdir(mode=0o700)
            old = published / "jarvis-f24-pilot-previous"
            old.mkdir(mode=0o700)
            old_data = bundle("old")
            for name, raw in old_data.items():
                write(old / name, raw)
            result = subprocess.run([sys.executable, "-I", "-S", "-B", __file__, "child", str(path), str(root), case], capture_output=True, text=True, timeout=10, check=False)
            assert result.returncode == (0 if case == "nominal" else -signal.SIGKILL), (case, result.returncode, result.stderr)
            assert result.stderr == "", (case, result.stderr)
            lines = result.stdout.splitlines()
            expected_lines = 4 if case == "nominal" else (1 if case == "first-stdout" else 0)
            assert len(lines) == expected_lines, (case, lines)
            assert ("PILOT_CREATED_SYNTHETIC_ONLY" in lines) == (case == "nominal")
            assert any(line.startswith("RECEIPT_SHA256=") for line in lines) == (case == "nominal")
            dirs = set(published.iterdir()) - {old}
            assert len(dirs) == 1, (case, dirs)
            orphan = dirs.pop()
            assert orphan.is_dir()
            new_data = bundle("new")
            expected_digest = sha(new_data["receipt.json"])
            expected_files = {"backup.gpg"} if case == "first-file" else set(new_data)
            assert {p.name for p in orphan.iterdir()} == expected_files
            try:
                observed = pilot.read_bundle(orphan, expected_digest)
            except pilot.Refused as exc:
                assert case == "first-file" and str(exc) == "UNEXPECTED_ARCHIVE_CONTENTS"
                structural = "REFUSED_INCOMPLETE"
            else:
                assert case != "first-file" and observed == new_data
                structural = "MATCH_INDEPENDENT_FIXTURE_DIGEST"
            assert pilot.read_bundle(old, sha(old_data["receipt.json"])) == old_data
            if case == "nominal":
                assert lines[0] == "ARCHIVE_DIRECTORY=" + str(orphan)
                assert lines[1] == "RECEIPT_SHA256=" + expected_digest
                assert lines[2] == "ARCHIVE_SHA256=" + sha(new_data["backup.gpg"])
            elif case == "first-stdout":
                assert lines == ["ARCHIVE_DIRECTORY=" + str(orphan)]
            print(f"PASS {case}: exit={result.returncode} stdout_lines={len(lines)} files={len(expected_files)} structural={structural} prior=UNCHANGED", flush=True)
        assert not root.exists()
    print("PASS_SCOPE=5/5 SYNTHETIC_PUBLICATION_INTERRUPTION; SCRATCH_CLEANUP=5/5")
    return 0

if __name__ == "__main__":
    if sys.argv[1] == "child":
        raise SystemExit(child(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]))
    raise SystemExit(parent(Path(sys.argv[1]).resolve()))
