#!/usr/bin/env python3
"""F24 DEV: existing GnuPG as an optional encrypted transfer envelope.
Synthetic small snapshots only, independent SHA256 inventory, no persisted key,
no install, no live restore. Not selection of production backup engine.
"""
import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import secrets
import stat
import subprocess
import tarfile
import tempfile

LIMIT = 2 * 1024 * 1024
MAX_FILES = 32
GPG = "/usr/bin/gpg"
GPGCONF = "/usr/bin/gpgconf"


class Refused(Exception):
    pass


def sha(data):
    return hashlib.sha256(data).hexdigest()


def safe_name(name):
    p = PurePosixPath(name)
    if (not name or not p.parts or p.is_absolute() or str(p) != name or "\\" in name
            or any(x in ("", ".", "..") for x in p.parts)
            or p.name.lower() in (".env", "auth.json", "vault.key")):
        raise Refused("unsafe or secret path")
    return p


def check_entries(entries, expected):
    if not expected or len(expected) > MAX_FILES or set(entries) != set(expected):
        raise Refused("inventory mismatch")
    if sum(map(len, entries.values())) > LIMIT // 2:
        raise Refused("payload bound")
    for name, data in entries.items():
        safe_name(name)
        if sha(data) != expected[name]:
            raise Refused("digest mismatch")


def read_snapshot(root, expected):
    if not root.is_dir() or root.resolve() != root.absolute():
        raise Refused("invalid source")
    entries = {}
    for p in root.rglob("*"):
        if p.is_symlink():
            raise Refused("source symlink")
        if p.is_dir():
            continue
        s = p.lstat()
        if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or s.st_size > LIMIT // 2:
            raise Refused("source file type or size")
        name = p.relative_to(root).as_posix()
        safe_name(name)
        if name not in expected or len(entries) >= MAX_FILES:
            raise Refused("unexpected source file")
        if sum(map(len, entries.values())) + s.st_size > LIMIT // 2:
            raise Refused("source size")
        entries[name] = p.read_bytes()
    check_entries(entries, expected)
    return entries


def tar_bytes(entries):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, data in entries:
            member = tarfile.TarInfo(name)
            member.mode = 0o600
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))
    result = stream.getvalue()
    if len(result) > LIMIT:
        raise Refused("archive size")
    return result


def gpg_run(payload, key, home, encrypt):
    if not isinstance(key, bytes) or not 32 <= len(key) <= 256 or b"\n" in key or b"\r" in key:
        raise Refused("missing or malformed key")
    if len(payload) > LIMIT:
        raise Refused("input size")
    reader, writer = os.pipe()
    try:
        os.write(writer, key + b"\n")
    finally:
        os.close(writer)
    cmd = [GPG, "--no-options", "--homedir", str(home), "--batch", "--no-tty",
           "--no-symkey-cache", "--no-default-keyring", "--pinentry-mode", "loopback",
           "--passphrase-fd", str(reader), "--status-fd", "2", "--max-output", str(LIMIT), "--output", "-"]
    cmd += (["--symmetric", "--cipher-algo", "AES256", "--s2k-mode", "3",
             "--s2k-digest-algo", "SHA256", "--compress-algo", "none", "--force-mdc"]
            if encrypt else ["--decrypt"])
    try:
        p = subprocess.run(cmd, input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           pass_fds=(reader,), timeout=15, check=False)
    finally:
        os.close(reader)
    statuses = {line.split()[1] for line in p.stderr.splitlines() if line.startswith(b"[GNUPG:] ")}
    required = {b"END_ENCRYPTION"} if encrypt else {b"DECRYPTION_OKAY", b"GOODMDC"}
    if p.returncode != 0 or not required <= statuses or len(p.stdout) > LIMIT:
        raise Refused("GnuPG failed or integrity status absent")
    return p.stdout


def seal(snapshot, expected, key, home):
    entries = read_snapshot(snapshot, expected)
    return gpg_run(tar_bytes(sorted(entries.items())), key, home, True)


def open_bundle(ciphertext, expected, key, home, destination):
    if (destination.exists() or destination.is_symlink()
            or not destination.parent.is_dir()
            or destination.parent.resolve() != destination.parent.absolute()):
        raise Refused("destination not fresh/canonical")
    plain = gpg_run(ciphertext, key, home, False)
    entries = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(plain), mode="r:") as tar:
            for member in tar:
                name = member.name
                safe_name(name)
                if (not member.isreg() or name in entries or name not in expected
                        or len(entries) >= MAX_FILES or member.size > LIMIT // 2
                        or sum(map(len, entries.values())) + member.size > LIMIT // 2):
                    raise Refused("archive member refused")
                entries[name] = tar.extractfile(member).read()
    except (tarfile.TarError, OSError) as exc:
        raise Refused("invalid tar") from exc
    check_entries(entries, expected)
    destination.mkdir(mode=0o700)
    for name, data in entries.items():
        p = destination / name
        p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with p.open("xb") as f:
            f.write(data)
        p.chmod(0o600)
    assert read_snapshot(destination, expected) == entries
    return True


def main():
    version = subprocess.run([GPG, "--version"], capture_output=True, check=True, timeout=5).stdout.splitlines()[0]
    print("GPG_VERSION", version.decode(), flush=True)
    with tempfile.TemporaryDirectory(prefix="m06-gpg-") as temp:
        root = Path(temp)
        home = root / "gpg-home"
        home.mkdir(mode=0o700)
        key = secrets.token_urlsafe(32).encode()
        source = root / "snapshot"
        source.mkdir()
        data = {"config.yaml": b"synthetic-private-marker-M06\n",
                "kanban/boards/a/metadata.json": b'{"board":"A"}\n',
                "manifest.json": b'{"synthetic":true}\n'}
        expected = {name: sha(value) for name, value in data.items()}
        for name, value in data.items():
            p = source / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(value)
        try:
            cipher = seal(source, expected, key, home)
            assert data["config.yaml"] not in cipher
            archive = root / "snapshot.gpg"
            archive.write_bytes(cipher)
            archive.chmod(0o600)
            assert open_bundle(archive.read_bytes(), expected, key, home, root / "nominal")
            print("ENCRYPTED_CASE nominal PASS bytes", len(cipher), flush=True)
            cases = [
                ("wrong_key", cipher, secrets.token_urlsafe(32).encode(), expected),
                ("missing_key", cipher, b"", expected),
                ("oversized_key", cipher, b"x" * 65536, expected),
                ("tampered", cipher[:-12] + bytes([cipher[-12] ^ 1]) + cipher[-11:], key, expected),
                ("truncated", cipher[:len(cipher)//2], key, expected),
                ("wrong_inventory", cipher, key, {**expected, "extra": sha(b"extra")}),
                ("authenticated_wrong_digest", gpg_run(tar_bytes([*[(n, v) for n, v in data.items() if n != "config.yaml"], ("config.yaml", b"wrong")]), key, home, True), key, expected),
                ("authenticated_traversal", gpg_run(tar_bytes([*data.items(), ("../escape", b"x")]), key, home, True), key, expected),
                ("authenticated_duplicate", gpg_run(tar_bytes([*data.items(), ("config.yaml", data["config.yaml"])]), key, home, True), key, expected),
            ]
            for name, encrypted, secret, inventory in cases:
                target = root / name
                try:
                    open_bundle(encrypted, inventory, secret, home, target)
                except Refused:
                    assert not target.exists()
                else:
                    raise AssertionError(name)
                assert not (root.parent / "escape").exists()
                print("ENCRYPTED_CASE", name, "PASS", flush=True)
            target = root / "existing"
            target.mkdir()
            (target / "marker").write_bytes(b"unchanged")
            try:
                open_bundle(cipher, expected, key, home, target)
            except Refused:
                assert (target / "marker").read_bytes() == b"unchanged"
            else:
                raise AssertionError("existing accepted")
            print("ENCRYPTED_CASE existing PASS", flush=True)
            alias = root / "alias"
            alias.symlink_to(target, target_is_directory=True)
            try:
                open_bundle(cipher, expected, key, home, alias / "new")
            except Refused:
                assert not (target / "new").exists()
            else:
                raise AssertionError("aliased parent accepted")
            print("ENCRYPTED_CASE parent_symlink PASS", flush=True)
            (source / "auth.json").write_bytes(b"synthetic-excluded-secret")
            try:
                seal(source, expected, key, home)
            except Refused:
                pass
            else:
                raise AssertionError("unexpected source copied")
            print("ENCRYPTED_CASE unexpected_source PASS", flush=True)
            print("PASS_F24_ENCRYPTED_DEV=13/13", flush=True)
        finally:
            result = subprocess.run([GPGCONF, "--homedir", str(home), "--kill", "gpg-agent"],
                                    capture_output=True, timeout=5, check=False)
            print("OWN_GPG_AGENT_CLEANUP_EXIT", result.returncode, flush=True)
            assert result.returncode == 0


if __name__ == "__main__":
    main()
