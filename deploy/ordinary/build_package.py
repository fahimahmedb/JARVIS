#!/usr/bin/env python3
"""Build a reproducible Debian package from the checked-in, pinned local files."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
PACKAGE = "jarvis-ordinary_0.1.0-1_all.deb"
RELEASE_EPOCH = "1797505200"
DATA_NAME = "usr/lib/jarvis-ordinary"


def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def stage(root):
    pin = json.loads((HERE / "CORE-PIN.json").read_text())
    core = (REPO / "jarvis/core.py").read_bytes()
    if pin["path"] != "jarvis/core.py" or git_blob(core) != pin["gitBlob"]:
        raise ValueError("PINNED_CORE_MISMATCH")
    paths = {
        DATA_NAME + "/core.py": (core, 0o644),
        DATA_NAME + "/CORE-PIN.json": ((HERE / "CORE-PIN.json").read_bytes(), 0o644),
        DATA_NAME + "/ordinary.py": ((HERE / "ordinary.py").read_bytes(), 0o644),
        "usr/lib/sysusers.d/jarvis-ordinary.conf": ((HERE / "jarvis-ordinary.conf").read_bytes(), 0o644),
    }
    for n in ("jarvis-ordinary.service", "jarvis-ordinary-init.service", "jarvis-ordinary.timer"):
        paths["usr/lib/systemd/system/" + n] = ((HERE / "systemd" / n).read_bytes(), 0o644)
    for n in ("control", "preinst", "postinst", "prerm", "postrm"):
        paths["DEBIAN/" + n] = ((HERE / "debian" / n).read_bytes(), 0o644 if n == "control" else 0o755)
    for n, (payload, mode) in paths.items():
        dest = root / n
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload)
        dest.chmod(mode)
    for d in (root, *[x for x in root.rglob("*") if x.is_dir()]):
        d.chmod(0o755)


def build(out):
    if out.name != PACKAGE or out.exists() or out.is_symlink() or not out.parent.is_dir():
        raise ValueError("OUTPUT_MUST_BE_A_NEW_PACKAGE")
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "SOURCE_DATE_EPOCH": RELEASE_EPOCH}
    with tempfile.TemporaryDirectory(prefix="ordinary-package-") as tmp:
        root = Path(tmp) / "pkg"
        stage(root)
        temporary_out = Path(tmp) / PACKAGE
        subprocess.run(["/usr/bin/dpkg-deb", "--root-owner-group", "-Zxz", "--build", str(root), str(temporary_out)],
                       check=True, env=env, stdout=subprocess.DEVNULL)
        payload = temporary_out.read_bytes()
        with out.open("xb") as f:
            f.write(payload)
    return hashlib.sha256(payload).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outdir", type=Path)
    args = parser.parse_args()
    file = args.outdir / PACKAGE
    print(build(file), " ", file.name, sep="")


if __name__ == "__main__":
    main()
