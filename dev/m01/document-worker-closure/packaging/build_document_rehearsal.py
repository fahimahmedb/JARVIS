#!/usr/bin/env python3
"""Build a reproducible extraction-only fixture image, never install it."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
VERSION="0.0.1-1"
ARCHIVE=f"jarvis-doc-dev-rehearsal_{VERSION}_all.deb"
CANDIDATE="7354bf88426ca349b01f10253039593ff5230131"
ENTRY_SHA="75916a96c75f7b7d33be5c1126728932433663fd3fae19ee59e9befcbcc71b76"
CONTROL=f"""Package: jarvis-doc-dev-rehearsal
Version: {VERSION}
Architecture: all
Maintainer: JARVIS DEV <dev@example.invalid>
Section: devel
Priority: optional
Depends: python3 (>= 3.12), git, openssl
Description: Extraction-only synthetic documentary worker for JARVIS DEV
 Includes a closed fixture worker and inert example units. It is not a
 production package and creates no account, state, timer, service or route.
"""
APP_REL="usr/lib/jarvis-doc-dev"
EXAMPLES="usr/share/doc/jarvis-doc-dev-rehearsal/examples"


def exact(p):
    require(p.is_file() and p==p.resolve(),"UNPINNED_SOURCE_PATH")
    return p.read_bytes()


def require(value,reason):
    if not value:
        raise ValueError(reason)


def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()


def verify_units(service,timer):
    for name in (service,timer):
        require(not name.is_symlink() and name.is_file(),"MISSING_UNIT_EXAMPLE")
    # Parser check only; no live systemd manager, child process, install or start.
    proc=subprocess.run(["/usr/bin/systemd-analyze","verify","--man=no",str(service),str(timer)],
                        text=True,capture_output=True,timeout=10)
    require(proc.returncode==0 and not proc.stderr.strip(),"SYSTEMD_STATIC_VERIFY_FAILED")
    return proc.returncode


def build(ref,pins,worker,output):
    manifest=json.loads(exact(pins))
    require(manifest["candidate"]==CANDIDATE,"CANDIDATE_PIN_MISMATCH")
    require(output.is_dir() and output==output.resolve(),"OUTPUT_DIRECTORY_REQUIRED")
    dest=output/ARCHIVE
    require(not os.path.lexists(dest),"FRESH_OUTPUT_REQUIRED")
    payload=exact(worker)
    require(hashlib.sha256(payload).hexdigest()==ENTRY_SHA,"WORKER_PIN_MISMATCH")
    for unit in ("jarvis-doc-dev.service","jarvis-doc-dev.timer"):
        require(b"[Install]" not in exact(HERE/unit),"EXAMPLE_ONLY")
    with tempfile.TemporaryDirectory(prefix="document-deb-") as directory:
        root=Path(directory)/"root"
        def put(name,raw):
            p=root/name
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(raw)
            p.chmod(0o644)
        put("DEBIAN/control",CONTROL.encode())
        put(APP_REL+"/fixture_worker.py",payload)
        for name,expected in manifest["files"].items():
            p=Path(name)
            require(not p.is_absolute() and ".." not in p.parts and name.startswith(("jarvis/","dev/","tests/")),
                    "UNPINNED_SOURCE_PATH")
            raw=exact(ref/p)
            require(blob(raw)==expected,"SOURCE_BLOB_MISMATCH")
            if not name.startswith("tests/"):
                put(APP_REL+"/"+name,raw)
        for unit in ("jarvis-doc-dev.service","jarvis-doc-dev.timer"):
            put(EXAMPLES+"/"+unit,exact(HERE/unit))
        for d in (root,*(p for p in root.rglob("*") if p.is_dir())):
            d.chmod(0o755)
        archive=Path(directory)/ARCHIVE
        subprocess.run(["/usr/bin/dpkg-deb","--root-owner-group","-Zxz","--build",str(root),str(archive)],
            env={"PATH":"/usr/bin:/bin","LC_ALL":"C","SOURCE_DATE_EPOCH":"1797505200"},
            check=True,stdout=subprocess.DEVNULL,timeout=15)
        with dest.open("xb") as f:
            f.write(archive.read_bytes())
    return dest


def main():
    if len(sys.argv)!=5 or os.geteuid()==0:
        raise SystemExit("DEV only: build_document_rehearsal.py SOURCE_ROOT PINS WORKER OUTPUT_DIRECTORY")
    path=build(*(Path(p).resolve() for p in sys.argv[1:]))
    print(json.dumps({"archive":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}))


if __name__=="__main__":
    main()
