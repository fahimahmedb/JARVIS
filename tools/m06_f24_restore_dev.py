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


def pinned_module(source, filename, names, env):
    raw = (source / "hermes_cli" / filename).read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    assert blob == PINS[filename], (filename, blob)
    print("PIN", filename, blob, flush=True)
    tree = ast.parse(raw, filename=filename)
    selected = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            selected.append(node)
        elif isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in node.targets):
            selected.append(node)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in names:
            selected.append(node)
    exec(compile(ast.Module(body=selected, type_ignores=[]), filename, "exec"), env)
    assert names <= env.keys(), names - env.keys()


def native_for_test(source):
    # Explicit test doubles only for maintenance and config permissions.
    # No Hermes import, DB, auth, or production path is admitted in this witness.
    @contextlib.contextmanager
    def maintenance(_homes):
        yield
    gateway = types.ModuleType("gateway")
    ownership = types.ModuleType("gateway.runtime_ownership")
    ownership.exclusive_maintenance = maintenance
    sys.modules["gateway"] = gateway
    sys.modules["gateway.runtime_ownership"] = ownership
    def forbidden(*args, **kwargs):
        raise AssertionError("out of non-DB witness scope")
    env = dict(globals(), Optional=__import__("typing").Optional,
               _is_trusted_root_auth_alias=lambda *_: False,
               get_hermes_home=forbidden, _restore_destination_epoch=forbidden,
               _safe_restore_db=forbidden, _restore_auth_json=forbidden,
               drop_other_access=lambda p: p.chmod(0o600))
    pinned_module(source, "backup_restore.py", {"_restore_snapshot_entry"}, env)
    pinned_module(source, "backup.py", {"_QUICK_SNAPSHOTS_DIR", "_quick_snapshot_root",
        "quick_snapshot_dir", "_snapshot_epochs_restorable", "_restore_quick_snapshot_exclusive"}, env)
    return env["_restore_quick_snapshot_exclusive"]


PAYLOAD = {"config.yaml": b"mode: synthetic\n", "boards/A.md": b"alpha\n", "boards/B.md": b"bravo\n"}


def exercise(case, native, guarded):
    with tempfile.TemporaryDirectory(prefix="m06-restore-") as tmp:
        base = Path(tmp)
        home = base / "quarantine"
        snapshot = home / "state-snapshots" / "fixture"
        snapshot.mkdir(parents=True)
        for key, data in PAYLOAD.items():
            p = snapshot / key
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        expected = {key: hashlib.sha256(data).hexdigest() for key, data in PAYLOAD.items()}
        files = {key: len(data) for key, data in PAYLOAD.items()}
        if case == "missing":
            (snapshot / "boards/B.md").unlink()
        elif case == "same_size_corrupt":
            (snapshot / "boards/B.md").write_bytes(b"WRONG\n")
        elif case == "manifest_omission":
            del files["boards/B.md"]
        elif case == "traversal":
            files["../escape"] = 1
        elif case == "unlisted":
            (snapshot / "extra.txt").write_text("extra")
        elif case == "symlink":
            target = base / "outside-fixture"
            target.write_bytes(PAYLOAD["boards/B.md"])
            (snapshot / "boards/B.md").unlink()
            (snapshot / "boards/B.md").symlink_to(target)
        elif case == "hardlink":
            target = base / "outside-fixture"
            target.write_bytes(PAYLOAD["boards/B.md"])
            (snapshot / "boards/B.md").unlink()
            os.link(target, snapshot / "boards/B.md")
        elif case == "nonfresh":
            (home / "config.yaml").write_text("previous")
        elif case == "no_inventory":
            expected = {}
        (snapshot / "manifest.json").write_text(json.dumps({"files": files}))
        calls = []
        def invoke(sid, dest):
            calls.append(sid)
            original = shutil.copy2
            def inject(src, dst, *args, **kwargs):
                if str(src).endswith("boards/B.md"):
                    raise OSError("synthetic copy error")
                return original(src, dst, *args, **kwargs)
            if case == "copy_error":
                shutil.copy2 = inject
            try:
                return native(sid, dest)
            finally:
                shutil.copy2 = original
        if guarded:
            result = restore_guarded(home, "fixture", expected, invoke)
        else:
            result = invoke("fixture", home)
        outputs = {key: (home/key).read_bytes() for key in PAYLOAD if (home/key).is_file()}
        if guarded:
            if case == "nominal":
                assert result is True and outputs == PAYLOAD and len(calls) == 1
            elif case == "copy_error":
                assert result is False and len(calls) == 1 and "boards/B.md" not in outputs
            elif case == "nonfresh":
                assert result is False and not calls and outputs == {"config.yaml": b"previous"}
            else:
                assert result is False and not calls and not outputs
        else:
            assert result is True and outputs != PAYLOAD, (case, result, outputs)
        assert not (base / "escape").exists()
        print(("GUARDED" if guarded else "NATIVE"), case, "result", result,
              "native_calls", len(calls), "outputs", sorted(outputs), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    native = native_for_test(args.source)
    for case in ("missing", "same_size_corrupt", "manifest_omission", "copy_error"):
        exercise(case, native, False)
    cases = ("nominal", "missing", "same_size_corrupt", "manifest_omission", "traversal",
             "unlisted", "symlink", "hardlink", "nonfresh", "no_inventory", "copy_error")
    for case in cases:
        exercise(case, native, True)
    print("PASS_NATIVE_FALSE_SUCCESS_REPRODUCED=4/4")
    print("PASS_GUARDED_NON_DB_RESTORE=11/11")


if __name__ == "__main__":
    main()
