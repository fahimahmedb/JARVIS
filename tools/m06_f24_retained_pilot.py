#!/usr/bin/env python3
"""F24 OWNER synthetic-only retained archive. No real project or active restore.

Create and check recovery in separate CLI invocations. The operator keeps the
receipt SHA256 and passphrase independently. Trusted local POSIX directory;
not a security boundary against a concurrent process of the same UID.
"""
import argparse
import getpass
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import types
import warnings

ROOT = Path(__file__).resolve().parent
DURABLE_PIN = "468ea91399da5bc6c0afb168de8c89eb278c86c1"
FILES = {"backup.gpg": 2 * 1024 * 1024, "receipt.json": 65536}
PREFIX = "jarvis-f24-pilot-"

class Refused(Exception):
    pass


def require(ok, reason):
    if not ok:
        raise Refused(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def durable_module():
    p = ROOT / "m06_f24_durable_dev.py"
    raw = p.read_bytes()
    require(not p.is_symlink() and p.resolve() == p.absolute(), "NONCANONICAL_COMPONENT")
    require(hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == DURABLE_PIN,
            "COMPONENT_DRIFT")
    m = types.ModuleType("m06_f24_durable_dev")
    m.__file__ = str(p)
    sys.modules[m.__name__] = m
    exec(compile(raw, str(p), "exec"), m.__dict__)
    return m


def key_from_input(pipe):
    if pipe:
        require(not sys.stdin.isatty(), "KEY_STDIN_REQUIRES_PIPE")
        raw = sys.stdin.buffer.read(258)
        if raw.endswith(b"\n"):
            raw = raw[:-1]
    else:
        require(sys.stdin.isatty(), "KEY_REQUIRES_TTY_OR_EXPLICIT_PIPE")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            raw = getpass.getpass("Phrase secrete (32-256 octets, non affichee): ").encode()
    require(32 <= len(raw) <= 256 and b"\n" not in raw and b"\r" not in raw and b"\0" not in raw,
            "KEY_MISSING_OR_MALFORMED")
    return raw


def canonical_dir(path, private=False):
    p = path.absolute()
    require(p.resolve(strict=True) == p and p.is_dir(), "NONCANONICAL_DIRECTORY")
    if private:
        s = p.stat()
        require(p.name.startswith(PREFIX) and s.st_uid == os.getuid() and stat.S_IMODE(s.st_mode) == 0o700,
                "NOT_PRIVATE_SYNTHETIC_ARCHIVE_DIRECTORY")
    return p


def read_private(path, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        s = os.fstat(f.fileno())
        require(stat.S_ISREG(s.st_mode) and s.st_uid == os.getuid() and s.st_nlink == 1
                and stat.S_IMODE(s.st_mode) == 0o600 and 0 < s.st_size <= limit, "UNSAFE_ARCHIVE_FILE")
        raw = f.read(limit + 1)
    require(len(raw) == s.st_size, "ARCHIVE_SIZE_DRIFT")
    return raw


def read_bundle(directory, expected_receipt):
    directory = canonical_dir(directory, private=True)
    require(re.fullmatch(r"[0-9a-f]{64}", expected_receipt) is not None, "RECEIPT_SHA256_REQUIRED")
    require({p.name for p in directory.iterdir()} == set(FILES), "UNEXPECTED_ARCHIVE_CONTENTS")
    receipt = read_private(directory / "receipt.json", FILES["receipt.json"])
    require(sha(receipt) == expected_receipt, "INDEPENDENT_RECEIPT_MISMATCH")
    archive = read_private(directory / "backup.gpg", FILES["backup.gpg"])
    import json
    try:
        meta = json.loads(receipt)
    except (ValueError, UnicodeError) as exc:
        raise Refused("INVALID_RECEIPT") from exc
    require(type(meta) is dict and set(meta) == {"snapshot", "inventory", "archive_sha256"}
            and meta["archive_sha256"] == sha(archive), "ARCHIVE_DIGEST_MISMATCH")
    return {"backup.gpg": archive, "receipt.json": receipt}


def create(parent, key, durable):
    parent = canonical_dir(parent)
    with tempfile.TemporaryDirectory(prefix="m06-f24-durable-") as temp:
        scratch = Path(temp).resolve()
        require(durable.worker(scratch, "produce", key) == 0, "CAPTURE_FAILED")
        retained = scratch / "retained"
        data = {n: read_private(retained / n, limit) for n, limit in FILES.items()}
        # An exclusive directory, never overwrite or delete any prior archive.
        final = Path(tempfile.mkdtemp(prefix=PREFIX, dir=parent))
        try:
            # mkdtemp can inherit setgid from a shared parent; normalize only our new directory.
            final.chmod(0o700)
            for n, raw in data.items():
                durable.durable_write(final / n, raw)
            require(read_bundle(final, sha(data["receipt.json"])) == data, "PUBLISH_VERIFY_FAILED")
            fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except BaseException:
            # Only the fresh private directory created by this invocation.
            shutil.rmtree(final)
            raise
    print("ARCHIVE_DIRECTORY=" + str(final), flush=True)
    print("RECEIPT_SHA256=" + sha(data["receipt.json"]), flush=True)
    print("ARCHIVE_SHA256=" + sha(data["backup.gpg"]), flush=True)
    print("PILOT_CREATED_SYNTHETIC_ONLY", flush=True)
    return 0


def recover(directory, receipt_sha, key, durable):
    data = read_bundle(directory, receipt_sha)
    with tempfile.TemporaryDirectory(prefix="m06-f24-durable-") as temp:
        scratch = Path(temp).resolve()
        retained = scratch / "retained"
        retained.mkdir(mode=0o700)
        for n, raw in data.items():
            durable.durable_write(retained / n, raw)
        code = durable.worker(scratch, "nominal", key)
        require(read_bundle(directory, receipt_sha) == data, "RETAINED_ARCHIVE_CHANGED")
        if code != 0:
            raise Refused("DECRYPTION_REFUSED")
    print("PILOT_RECOVERY_VERIFIED_SYNTHETIC_ONLY", flush=True)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    a = sub.add_parser("create")
    a.add_argument("--output-parent", required=True, type=Path)
    b = sub.add_parser("recover")
    b.add_argument("--directory", required=True, type=Path)
    b.add_argument("--receipt-sha256", required=True)
    for p in (a, b):
        p.add_argument("--key-stdin", action="store_true", help="Read key from explicit pipe, never from argv")
    args = parser.parse_args()
    try:
        require(__debug__ and sys.flags.isolated and os.name == "posix", "PYTHON_ISOLATED_REQUIRED")
        require(all(os.path.isfile(p) and os.access(p, os.X_OK) for p in ("/usr/bin/gpg", "/usr/bin/gpgconf")),
                "BLOCK_GPG_NOT_AVAILABLE")
        durable = durable_module()
        tempfile.tempdir = str(Path(tempfile.gettempdir()).resolve())
        key = key_from_input(args.key_stdin)
        return create(args.output_parent, key, durable) if args.action == "create" else recover(args.directory, args.receipt_sha256, key, durable)
    except Refused as exc:
        print("PILOT_REFUSED: " + str(exc), file=sys.stderr, flush=True)
        return 2
    except Exception as exc:
        # No key or traceback emitted. The worker's fixture diagnostics are separate.
        print("PILOT_BLOCK: " + type(exc).__name__, file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
