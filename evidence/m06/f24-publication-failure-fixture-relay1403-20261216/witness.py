#!/usr/bin/env python3
"""Synthetic F24 publication seam only; no GPG, DB, real durable worker or project."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

PIN = "0294dc4210aefe2e68ab22080bae84903feabc9d"

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def load(path):
    raw = path.read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    assert blob == PIN, (blob, PIN)
    spec = importlib.util.spec_from_file_location("pinned_pilot", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m, blob

def private_write(path, data):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)

def make_data(label):
    arc = ("SYNTHETIC-NOT-GPG:" + label).encode()
    return {"backup.gpg": arc, "receipt.json": json.dumps(
        {"snapshot": "fixture", "inventory": {}, "archive_sha256": sha(arc)},
        sort_keys=True).encode()}

class FakeDurable:
    def __init__(self, parent, data, fail_at=None, worker_fail=False):
        self.parent, self.data = parent, data
        self.fail_at, self.worker_fail = fail_at, worker_fail
        self.final_writes = 0

    def worker(self, scratch, action, key):
        assert action == "produce" and key == b"fixture-only"
        if self.worker_fail:
            return 17
        retained = scratch / "retained"
        retained.mkdir(mode=0o700)
        for name, raw in self.data.items():
            private_write(retained / name, raw)
        return 0

    def durable_write(self, path, raw):
        assert path.parent.parent == self.parent
        self.final_writes += 1
        private_write(path, raw)
        if self.final_writes == self.fail_at:
            raise OSError("fixture write failure")

def test(pilot):
    old_data, new_data = make_data("old"), make_data("new")
    count = 0
    with tempfile.TemporaryDirectory(prefix="m06-publication-fixture-") as temp:
        parent = Path(temp).resolve()
        old = parent / (pilot.PREFIX + "old")
        old.mkdir(mode=0o700)
        for name, raw in old_data.items():
            private_write(old / name, raw)

        def preserve(expected):
            assert set(parent.iterdir()) == set(expected)
            assert pilot.read_bundle(old, sha(old_data["receipt.json"])) == old_data

        def mark(name):
            nonlocal count
            count += 1
            print(name + " PASS")

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            assert pilot.create(parent, b"fixture-only", FakeDurable(parent, new_data)) == 0
        output = buf.getvalue()
        assert "PILOT_CREATED_SYNTHETIC_ONLY" in output
        final = next(p for p in parent.iterdir() if p != old)
        assert pilot.read_bundle(final, sha(new_data["receipt.json"])) == new_data
        preserve([old, final])
        mark("nominal publication; old unchanged")

        def failed(name, d, expected, parent_fsync=False):
            stdout = io.StringIO()
            try:
                with contextlib.redirect_stdout(stdout):
                    if parent_fsync:
                        with patch.object(pilot.os, "fsync", side_effect=OSError("fixture parent fsync")) as mocked:
                            try:
                                pilot.create(parent, b"fixture-only", d)
                            finally:
                                assert mocked.call_count == 1
                    else:
                        pilot.create(parent, b"fixture-only", d)
            except expected as exc:
                if isinstance(exc, pilot.Refused):
                    assert str(exc) == "CAPTURE_FAILED"
                assert "PILOT_CREATED_SYNTHETIC_ONLY" not in stdout.getvalue()
                preserve([old, final])
                assert pilot.read_bundle(final, sha(new_data["receipt.json"])) == new_data
                mark(name)
            else:
                raise AssertionError("unexpected publication success")

        failed("first final write exception; cleanup", FakeDurable(parent, new_data, 1), OSError)
        failed("second final write exception; cleanup", FakeDurable(parent, new_data, 2), OSError)
        failed("parent fsync exception; cleanup", FakeDurable(parent, new_data), OSError, True)
        for name in ("backup.gpg", "receipt.json"):
            partial = parent / (pilot.PREFIX + "partial")
            partial.mkdir(mode=0o700)
            private_write(partial / name, new_data[name])
            try:
                pilot.read_bundle(partial, sha(new_data["receipt.json"]))
            except pilot.Refused as exc:
                assert str(exc) == "UNEXPECTED_ARCHIVE_CONTENTS"
            else:
                raise AssertionError("partial accepted")
            assert list(partial.iterdir()) == [partial / name]
            (partial / name).unlink()
            partial.rmdir()
            preserve([old, final])
            mark("partial " + name + " only refused")
        failed("failed worker before publication", FakeDurable(parent, new_data, worker_fail=True), pilot.Refused)
    assert not parent.exists()
    print("SYNTHETIC_SCRATCH_CLEANED=YES")
    assert count == 7
    print("PASS_F24_PUBLICATION_SEAM=" + str(count) + "/7")

if __name__ == "__main__":
    pilot, blob = load(Path(sys.argv[1]))
    print("PILOT_BLOB=" + blob + " PYTHON=" + sys.version.split()[0])
    test(pilot)
